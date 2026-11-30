"""SCH-01 explicit invitation mail intent and safe staff status; never sends SMTP."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, func, or_, select, text

from app.audit.service import record
from app.db.models import InvitationDispatch, InvitationDispatchHistory, SittingRegistration
from app.identity.api import Actor, Db
from app.identity.service import reject
from app.notifications.recipient_api import current, state
from app.question_bank.review import access
from app.scheduling.api import get_sitting, registration_status

router = APIRouter(prefix="/api/v1/tenants/{tenant_id}/invitation-dispatches", tags=["invitation dispatch"])


class DispatchBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    registration_id: UUID
    registration_revision: Annotated[int, Field(strict=True, ge=1, le=1000000)]
    confirmation_id: UUID


class ResolutionBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_sequence: Annotated[int, Field(strict=True, ge=1, le=1000000)]
    outcome: Literal["accepted", "rejected"]
    basis: Literal["provider_evidence_reviewed"]


def view(row):
    return {
        key: getattr(row, key)
        for key in (
            "id",
            "registration_id",
            "registration_revision",
            "confirmation_id",
            "template_version",
            "created_by",
            "created_at",
            "status",
            "sequence",
            "attempts",
        )
    }


def get_dispatch(db, tenant, identity):
    row = db.get(InvitationDispatch, (tenant, identity))
    if row is None:
        reject(404, "dispatch_not_found", "Dispatch not found")
    return row


@router.put("/{dispatch_id}")
def enqueue(tenant_id: UUID, dispatch_id: UUID, body: DispatchBody, actor: Actor, db: Db):
    access(db, tenant_id, actor, lock=True, permission="exams.manage")
    if dispatch_id.int == 0:
        reject(409, "dispatch_conflict", "Use a nonzero dispatch UUID")
    old = db.get(InvitationDispatch, (tenant_id, dispatch_id))
    if old is not None:
        if old.created_by != actor.user_id or any(
            getattr(old, key) != value for key, value in body.model_dump().items()
        ):
            reject(409, "dispatch_conflict", "Dispatch identity contains different data")
        result = view(old)
        db.commit()
        return result
    registration = db.get(SittingRegistration, (tenant_id, body.registration_id))
    if registration is None:
        reject(404, "registration_not_found", "Registration not found")
    sitting = get_sitting(db, tenant_id, registration.sitting_id)
    effective = registration_status(db, registration)
    recipient = state(db, tenant_id, registration.candidate_user_id)
    confirmation = current(db, tenant_id, registration.candidate_user_id)
    from app.db.models import SittingCancellation

    if (
        effective["revision"] != body.registration_revision
        or effective["status"] != "active"
        or not recipient["institution_confirmed"]
        or confirmation.id != body.confirmation_id
        or db.scalar(select(func.clock_timestamp())) >= sitting.closes_at
        or db.get(SittingCancellation, (tenant_id, sitting.id)) is not None
    ):
        reject(409, "dispatch_unavailable", "Current confirmed invitation required")
    duplicate = db.scalar(
        select(InvitationDispatch.id).where(
            InvitationDispatch.tenant_id == tenant_id,
            InvitationDispatch.registration_id == body.registration_id,
            or_(
                and_(
                    InvitationDispatch.registration_revision == body.registration_revision,
                    InvitationDispatch.confirmation_id == body.confirmation_id,
                ),
                InvitationDispatch.status.in_(["pending", "processing", "sending", "uncertain"]),
            ),
        )
    )
    if duplicate is not None:
        reject(409, "dispatch_conflict", "An intent already exists for this exact invitation binding")
    row = InvitationDispatch(
        tenant_id=tenant_id, id=dispatch_id, created_by=actor.user_id, **body.model_dump()
    )
    db.add(row)
    db.flush()
    record(
        db,
        "exam.invitation_dispatch_requested",
        actor=actor.user_id,
        tenant=tenant_id,
        subject=str(dispatch_id),
    )
    result = view(row)
    db.commit()
    return result


@router.get("/{dispatch_id}")
def detail(tenant_id: UUID, dispatch_id: UUID, actor: Actor, db: Db):
    access(db, tenant_id, actor, permission="exams.manage")
    return view(get_dispatch(db, tenant_id, dispatch_id))


@router.get("/{dispatch_id}/history")
def history(
    tenant_id: UUID,
    dispatch_id: UUID,
    actor: Actor,
    db: Db,
    offset: Annotated[int, Query(ge=0, le=1000000)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
):
    access(db, tenant_id, actor, permission="exams.manage")
    get_dispatch(db, tenant_id, dispatch_id)
    rows = db.scalars(
        select(InvitationDispatchHistory)
        .where(
            InvitationDispatchHistory.tenant_id == tenant_id,
            InvitationDispatchHistory.dispatch_id == dispatch_id,
        )
        .order_by(InvitationDispatchHistory.sequence.desc())
        .offset(offset)
        .limit(limit + 1)
    ).all()
    return {
        "items": [
            {"sequence": r.sequence, "event": r.event, "created_at": r.created_at} for r in rows[:limit]
        ],
        "offset": offset,
        "limit": limit,
        "has_more": len(rows) > limit,
    }


@router.post("/{dispatch_id}/resolve")
def resolve(tenant_id: UUID, dispatch_id: UUID, body: ResolutionBody, actor: Actor, db: Db):
    access(db, tenant_id, actor, lock=True, permission="exams.manage")
    row = get_dispatch(db, tenant_id, dispatch_id)
    # Exact replay is read-only, including actor identity from the audit history.
    if row.sequence == body.expected_sequence + 1 and row.status == body.outcome:
        from app.db.models import AuditRecord

        saved = db.scalar(
            select(AuditRecord.id).where(
                AuditRecord.tenant_id == tenant_id,
                AuditRecord.subject_id == dispatch_id,
                AuditRecord.action == "exam.invitation_dispatch_resolved",
                AuditRecord.actor_user_id == actor.user_id,
            )
        )
        if saved is not None:
            return view(row)
    changed = db.scalar(
        text("SELECT public.mail_resolve(:t,:d,:n,:s)"),
        {"t": tenant_id, "d": dispatch_id, "n": body.expected_sequence, "s": body.outcome},
    )
    if not changed:
        reject(409, "dispatch_stale", "Only the current uncertain dispatch can be resolved")
    record(
        db,
        "exam.invitation_dispatch_resolved",
        actor=actor.user_id,
        tenant=tenant_id,
        subject=str(dispatch_id),
    )
    db.expire(row)
    result = view(row)
    db.commit()
    return result


@router.get("")
def listing(
    tenant_id: UUID,
    registration_id: UUID,
    actor: Actor,
    db: Db,
    offset: Annotated[int, Query(ge=0, le=1000000)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
):
    access(db, tenant_id, actor, permission="exams.manage")
    if db.get(SittingRegistration, (tenant_id, registration_id)) is None:
        reject(404, "registration_not_found", "Registration not found")
    rows = db.scalars(
        select(InvitationDispatch)
        .where(
            InvitationDispatch.tenant_id == tenant_id, InvitationDispatch.registration_id == registration_id
        )
        .order_by(InvitationDispatch.created_at.desc(), InvitationDispatch.id.desc())
        .offset(offset)
        .limit(limit + 1)
    ).all()
    return {
        "items": [view(row) for row in rows[:limit]],
        "offset": offset,
        "limit": limit,
        "has_more": len(rows) > limit,
    }
