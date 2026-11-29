"""Staff attestation of an existing candidate email; no verification-link or send side effect."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Body, Query
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
from sqlalchemy import select

from app.audit.service import record
from app.db.models import EmailRecipientDecision, Membership, User
from app.identity.api import Actor, Db
from app.identity.service import reject
from app.notifications.smtp import _mailbox
from app.question_bank.review import access

router = APIRouter(prefix="/api/v1/tenants/{tenant_id}/exam-email-recipients", tags=["exam email recipients"])
Revision = Annotated[int, Field(strict=True, ge=0, le=999999)]


class ConfirmBody(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    action: Literal["confirm"]
    expected_revision: Revision
    email: SecretStr
    confirmation_basis: Literal["institution_offline_check"]

    @field_validator("email")
    @classmethod
    def valid_email(cls, value):
        raw = value.get_secret_value()
        if raw != raw.strip().lower() or not _mailbox(raw):
            raise ValueError("Use the exact normalized account address")
        return value


class RevokeBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["revoke"]
    expected_revision: Revision


DecisionBody = Annotated[ConfirmBody | RevokeBody, Body(discriminator="action")]


def current(db, tenant, candidate):
    return db.scalar(
        select(EmailRecipientDecision)
        .where(
            EmailRecipientDecision.tenant_id == tenant,
            EmailRecipientDecision.candidate_user_id == candidate,
        )
        .order_by(EmailRecipientDecision.revision.desc())
        .limit(1)
    )


def target(db, tenant, candidate):
    row = db.execute(
        select(Membership, User.email, User.is_active)
        .join(User, User.id == Membership.user_id)
        .where(
            Membership.tenant_id == tenant,
            Membership.user_id == candidate,
        )
    ).one_or_none()
    if row is None:
        reject(404, "email_recipient_not_found", "Recipient not found")
    return row


def receipt(row):
    return {
        "id": row.id,
        "candidate_user_id": row.candidate_user_id,
        "revision": row.revision,
        "action": row.action,
        "confirmation_basis": "institution_offline_check" if row.action == "confirm" else None,
        "created_by": row.created_by,
        "created_at": row.created_at,
    }


def state(db, tenant, candidate):
    member, account_email, user_active = target(db, tenant, candidate)
    latest = current(db, tenant, candidate)
    active = member.role == "candidate" and member.status == "active" and user_active
    return {
        "candidate_user_id": candidate,
        "revision": latest.revision if latest else 0,
        "institution_confirmed": bool(
            active and latest and latest.action == "confirm" and latest.email == account_email
        ),
        "confirmation": receipt(latest) if latest else None,
    }


@router.get("/{candidate_user_id}")
def get_state(tenant_id: UUID, candidate_user_id: UUID, actor: Actor, db: Db):
    access(db, tenant_id, actor, permission="exams.manage")
    result = state(db, tenant_id, candidate_user_id)
    db.commit()
    return result


@router.put("/{candidate_user_id}/decisions/{decision_id}")
def decide(
    tenant_id: UUID, candidate_user_id: UUID, decision_id: UUID, body: DecisionBody, actor: Actor, db: Db
):
    access(db, tenant_id, actor, lock=True, permission="exams.manage")
    member, account_email, user_active = target(db, tenant_id, candidate_user_id)
    old = db.get(EmailRecipientDecision, (tenant_id, decision_id))
    if old is not None:
        if (
            old.candidate_user_id != candidate_user_id
            or old.created_by != actor.user_id
            or old.action != body.action
            or old.revision != body.expected_revision + 1
            or (body.action == "confirm" and old.email != body.email.get_secret_value())
        ):
            reject(409, "email_recipient_conflict", "Recipient decision ID contains different data")
        result = receipt(old)
        db.commit()
        return result
    latest = current(db, tenant_id, candidate_user_id)
    if body.expected_revision != (latest.revision if latest else 0):
        reject(409, "email_recipient_stale", "Recipient decision changed; refresh before retrying")
    if body.action == "confirm":
        if member.role != "candidate" or member.status != "active" or not user_active:
            reject(409, "candidate_unavailable", "Candidate is not eligible in this institution")
        email = body.email.get_secret_value()
        if email != account_email:
            reject(409, "email_recipient_stale", "Recipient decision changed; refresh before retrying")
    else:
        if latest is None or latest.action != "confirm":
            reject(409, "email_recipient_conflict", "No confirmed recipient to revoke")
        email = latest.email
    row = EmailRecipientDecision(
        tenant_id=tenant_id,
        id=decision_id,
        candidate_user_id=candidate_user_id,
        revision=body.expected_revision + 1,
        action=body.action,
        email=email,
        created_by=actor.user_id,
    )
    db.add(row)
    db.flush()
    record(
        db,
        "exam.email_recipient_" + ("confirmed" if body.action == "confirm" else "revoked"),
        actor=actor.user_id,
        tenant=tenant_id,
        subject=str(row.id),
    )
    result = receipt(row)
    db.commit()
    return result


@router.get("/{candidate_user_id}/history")
def history(
    tenant_id: UUID,
    candidate_user_id: UUID,
    actor: Actor,
    db: Db,
    offset: Annotated[int, Query(ge=0, le=1000000)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
):
    access(db, tenant_id, actor, permission="exams.manage")
    target(db, tenant_id, candidate_user_id)
    rows = db.scalars(
        select(EmailRecipientDecision)
        .where(
            EmailRecipientDecision.tenant_id == tenant_id,
            EmailRecipientDecision.candidate_user_id == candidate_user_id,
        )
        .order_by(EmailRecipientDecision.revision.desc())
        .offset(offset)
        .limit(limit + 1)
    ).all()
    result = {
        "items": [receipt(row) for row in rows[:limit]],
        "offset": offset,
        "limit": limit,
        "has_more": len(rows) > limit,
    }
    db.commit()
    return result
