from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    MetaData,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_name)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


class Institution(Base):
    __tablename__ = "institutions"
    __table_args__ = (
        CheckConstraint("slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'", name="slug_format"),
        CheckConstraint("length(trim(name)) > 0", name="name_not_blank"),
        CheckConstraint("status IN ('active', 'suspended')", name="status_values"),
        UniqueConstraint("slug"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    slug: Mapped[str] = mapped_column(String(80), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class User(Base):
    """Global identity; credentials are never serialized in API responses."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("email = lower(trim(email)) AND length(email) > 3", name="email_normalized"),
        CheckConstraint("length(trim(display_name)) > 0", name="name_not_blank"),
        UniqueConstraint("email"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    password_hash: Mapped[str | None] = mapped_column(String(512), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Membership(Base):
    """Tenant-scoped membership; evaluated on every protected request."""

    __tablename__ = "memberships"
    __table_args__ = (
        UniqueConstraint("tenant_id", "user_id"),
        CheckConstraint("status IN ('active', 'suspended')", name="status_values"),
        CheckConstraint(
            "role IN ('admin', 'coordinator', 'author', 'reviewer', 'invigilator', 'examiner', 'candidate')",
            name="role_values",
        ),
        Index("ix_memberships_user_id", "user_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("institutions.id", ondelete="RESTRICT"), nullable=False
    )
    user_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    role: Mapped[str] = mapped_column(String(30), nullable=False, server_default="candidate")
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AuthSession(Base):
    __tablename__ = "auth_sessions"
    __table_args__ = (
        UniqueConstraint("token_hash"),
        CheckConstraint("token_hash ~ '^[0-9a-f]{64}$'", name="token_hash_format"),
        CheckConstraint("expires_at > created_at", name="expiry_after_creation"),
        Index("ix_auth_sessions_user_id", "user_id"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class LoginBucket(Base):
    __tablename__ = "login_buckets"
    __table_args__ = (CheckConstraint("attempts > 0", name="positive_attempts"),)
    bucket_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    window_started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False)


class SecurityEvent(Base):
    """Minimal append-only security history; general audit/outbox is P1-004."""

    __tablename__ = "security_events"
    __table_args__ = (Index("ix_security_events_tenant_id", "tenant_id"), {"implicit_returning": False})
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    actor_user_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    subject_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AuditRecord(Base):
    __tablename__ = "audit_records"
    __table_args__ = (
        UniqueConstraint("id", "scope_key"),
        CheckConstraint("scope_key = COALESCE(tenant_id::text, 'global')", name="scope_matches_tenant"),
        CheckConstraint(
            "jsonb_typeof(before_state) = 'object' AND jsonb_typeof(after_state) = 'object'",
            name="state_objects",
        ),
        CheckConstraint("actor_kind IN ('user', 'operator', 'anonymous')", name="actor_kind_values"),
        Index("ix_audit_records_tenant_created", "tenant_id", "created_at", "id"),
        {"implicit_returning": False},
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    scope_key: Mapped[str] = mapped_column(String(36), nullable=False)
    actor_user_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    actor_kind: Mapped[str] = mapped_column(String(20), nullable=False)
    actor_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    subject_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    before_state: Mapped[dict] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    after_state: Mapped[dict] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    request_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class OutboxEvent(Base):
    __tablename__ = "outbox_events"
    __table_args__ = (
        UniqueConstraint("audit_id"),
        ForeignKeyConstraint(
            ["audit_id", "scope_key"], ["audit_records.id", "audit_records.scope_key"], ondelete="RESTRICT"
        ),
        CheckConstraint("scope_key = COALESCE(tenant_id::text, 'global')", name="scope_matches_tenant"),
        CheckConstraint("jsonb_typeof(payload) = 'object'", name="payload_object"),
        {"implicit_returning": False},
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    audit_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    tenant_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    scope_key: Mapped[str] = mapped_column(String(36), nullable=False)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False)
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class OutboxDelivery(Base):
    __tablename__ = "outbox_deliveries"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'processing', 'delivered', 'dead')", name="status_values"),
        CheckConstraint(
            "max_attempts BETWEEN 1 AND 20 AND attempts BETWEEN 0 AND max_attempts", name="attempt_bounds"
        ),
        CheckConstraint(
            "(status = 'processing' AND lease_token IS NOT NULL AND lease_expires_at IS NOT NULL) OR (status <> 'processing' AND lease_token IS NULL AND lease_expires_at IS NULL)",
            name="lease_matches_status",
        ),
        CheckConstraint(
            "(status = 'delivered') = (delivered_at IS NOT NULL)", name="delivery_matches_status"
        ),
        Index("ix_outbox_deliveries_ready", "status", "available_at"),
        {"implicit_returning": False},
    )
    event_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("outbox_events.id", ondelete="RESTRICT"), primary_key=True
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="pending")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default="5")
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    lease_token: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)


class ConsumerReceipt(Base):
    __tablename__ = "consumer_receipts"
    __table_args__ = (CheckConstraint("payload_hash ~ '^[0-9a-f]{64}$'", name="hash_format"),)
    consumer: Mapped[str] = mapped_column(String(80), primary_key=True)
    event_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("outbox_events.id", ondelete="RESTRICT"), primary_key=True
    )
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    processed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Question(Base):
    """Stable ownership and a fenced pointer to the latest immutable saved draft."""

    __tablename__ = "questions"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        CheckConstraint("revision > 0", name="positive_revision"),
        ForeignKeyConstraint(
            ["tenant_id", "id", "revision"],
            [
                "question_versions.tenant_id",
                "question_versions.question_id",
                "question_versions.version_number",
            ],
            name="fk_questions_current_version",
            deferrable=True,
            initially="DEFERRED",
            use_alter=True,
        ),
        Index("ix_questions_tenant_created", "tenant_id", "created_at", "id"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("institutions.id", ondelete="RESTRICT"))
    created_by: Mapped[UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="RESTRICT"))
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class QuestionVersion(Base):
    __tablename__ = "question_versions"
    __table_args__ = (
        UniqueConstraint("tenant_id", "question_id", "version_number"),
        UniqueConstraint("tenant_id", "question_id", "id", name="uq_question_versions_taxonomy_binding"),
        UniqueConstraint(
            "tenant_id", "question_id", "id", "content_hash", name="uq_question_versions_review_binding"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "question_id"], ["questions.tenant_id", "questions.id"], ondelete="RESTRICT"
        ),
        CheckConstraint("version_number > 0", name="positive_version"),
        CheckConstraint("length(trim(title)) > 0", name="title_not_blank"),
        CheckConstraint("schema_version = 'question-content.v1'", name="schema_version"),
        CheckConstraint("jsonb_typeof(content) = 'object'", name="content_object"),
        CheckConstraint("content_hash ~ '^[0-9a-f]{64}$'", name="hash_format"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    question_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    schema_version: Mapped[str] = mapped_column(String(40), nullable=False)
    content: Mapped[dict] = mapped_column(JSONB, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    authored_by: Mapped[UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="RESTRICT"))
    created_txid: Mapped[int] = mapped_column(BigInteger, server_default=text("txid_current()"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class QuestionReviewEvent(Base):
    """Append-only decisions; the last sequence is the exact version's workflow state."""

    __tablename__ = "question_review_events"
    __table_args__ = (
        UniqueConstraint("tenant_id", "version_id", "sequence"),
        UniqueConstraint("tenant_id", "question_id", "version_id", "id", name="uq_review_selection_binding"),
        ForeignKeyConstraint(
            ["tenant_id", "question_id", "version_id", "content_hash"],
            [
                "question_versions.tenant_id",
                "question_versions.question_id",
                "question_versions.id",
                "question_versions.content_hash",
            ],
            ondelete="RESTRICT",
            name="fk_review_version_binding",
        ),
        CheckConstraint("sequence > 0 AND expected_revision > 0", name="positive_revisions"),
        CheckConstraint(
            "(action, state) IN (('submit','in_review'),('return','returned'),('approve','approved'),('retire','retired'),('supersede','superseded'))",
            name="action_state",
        ),
        CheckConstraint(
            "(action IN ('return','retire') AND reason IS NOT NULL AND length(trim(reason)) BETWEEN 1 AND 1000) OR (action NOT IN ('return','retire') AND reason IS NULL)",
            name="reason_required",
        ),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(Uuid)
    question_id: Mapped[UUID] = mapped_column(Uuid)
    version_id: Mapped[UUID] = mapped_column(Uuid)
    content_hash: Mapped[str] = mapped_column(String(64))
    originating_author: Mapped[UUID] = mapped_column(Uuid)
    actor_user_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="RESTRICT"))
    sequence: Mapped[int] = mapped_column(Integer)
    expected_revision: Mapped[int] = mapped_column(Integer)
    action: Mapped[str] = mapped_column(String(20))
    state: Mapped[str] = mapped_column(String(20))
    reason: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class QuestionSelection(Base):
    """Approved projection; its deferred source hash is SQL-private to runtime principals."""

    __tablename__ = "question_selections"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "question_id", "version_id", "last_event_id"],
            [
                "question_review_events.tenant_id",
                "question_review_events.question_id",
                "question_review_events.version_id",
                "question_review_events.id",
            ],
            ondelete="RESTRICT",
            name="fk_selection_review",
        ),
        CheckConstraint("state IN ('approved', 'retired')", name="state_values"),
        CheckConstraint("jsonb_typeof(public_content) = 'object'", name="public_object"),
        Index("ix_question_selections_tenant_version", "tenant_id", "version_id"),
        CheckConstraint("content_hash ~ '^[0-9a-f]{64}$'", name="selection_hash_format"),
    )
    version_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    tenant_id: Mapped[UUID] = mapped_column(Uuid)
    question_id: Mapped[UUID] = mapped_column(Uuid)
    title: Mapped[str] = mapped_column(String(200))
    public_content: Mapped[dict] = mapped_column(JSONB)
    content_hash: Mapped[str] = mapped_column(String(64), deferred=True)
    state: Mapped[str] = mapped_column(String(20))
    last_event_id: Mapped[UUID] = mapped_column(Uuid)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TaxonomyTerm(Base):
    __tablename__ = "taxonomy_terms"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        UniqueConstraint("tenant_id", "kind", "code", name="uq_taxonomy_kind_code"),
        ForeignKeyConstraint(
            ["tenant_id", "parent_id"],
            ["taxonomy_terms.tenant_id", "taxonomy_terms.id"],
            ondelete="RESTRICT",
            name="fk_taxonomy_parent",
        ),
        CheckConstraint("kind IN ('subject','topic','outcome','tag')", name="kind_values"),
        CheckConstraint("code ~ '^[a-z][a-z0-9_-]{0,63}$'", name="code_format"),
        CheckConstraint("length(trim(label)) BETWEEN 1 AND 200", name="label_not_blank"),
        CheckConstraint("state IN ('active','retired') AND revision > 0", name="state_revision"),
        CheckConstraint("(kind='topic') = (parent_id IS NOT NULL)", name="topic_parent"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("institutions.id", ondelete="RESTRICT"))
    kind: Mapped[str] = mapped_column(String(20))
    code: Mapped[str] = mapped_column(String(64))
    label: Mapped[str] = mapped_column(String(200))
    parent_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    state: Mapped[str] = mapped_column(String(20), server_default="active")
    revision: Mapped[int] = mapped_column(Integer, server_default="1")
    created_by: Mapped[UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class QuestionVersionTaxon(Base):
    """References and labels frozen within the saved version's creation transaction."""

    __tablename__ = "question_version_taxa"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "question_id", "version_id"],
            ["question_versions.tenant_id", "question_versions.question_id", "question_versions.id"],
            ondelete="RESTRICT",
            name="fk_version_taxon_version",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "term_id"],
            ["taxonomy_terms.tenant_id", "taxonomy_terms.id"],
            ondelete="RESTRICT",
            name="fk_version_taxon_term",
        ),
        CheckConstraint("term_revision > 0", name="positive_term_revision"),
        CheckConstraint("kind_snapshot IN ('subject','topic','outcome','tag')", name="kind_values"),
        Index("ix_version_taxa_term_version", "tenant_id", "term_id", "version_id"),
    )
    tenant_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    version_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    term_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    question_id: Mapped[UUID] = mapped_column(Uuid)
    kind_snapshot: Mapped[str] = mapped_column(String(20))
    code_snapshot: Mapped[str] = mapped_column(String(64))
    label_snapshot: Mapped[str] = mapped_column(String(200))
    parent_id_snapshot: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    term_revision: Mapped[int] = mapped_column(Integer)


class MediaAsset(Base):
    __tablename__ = "media_assets"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        CheckConstraint("mime_type IN ('image/png','image/jpeg')", name="mime_type"),
        CheckConstraint("length(trim(description)) BETWEEN 3 AND 1000", name="description"),
        CheckConstraint(
            "state IN ('pending','quarantine','clean','rejected') AND revision > 0", name="state_revision"
        ),
        CheckConstraint(
            "(state='pending' AND object_key IS NULL AND object_version IS NULL AND digest IS NULL AND byte_length IS NULL AND width IS NULL AND height IS NULL) OR (state<>'pending' AND object_key IS NOT NULL AND object_version IS NOT NULL AND object_version <> 'null' AND digest IS NOT NULL AND byte_length IS NOT NULL AND width IS NOT NULL AND height IS NOT NULL AND digest ~ '^[0-9a-f]{64}$' AND byte_length BETWEEN 1 AND 8388608 AND width > 0 AND height > 0 AND width::bigint*height <= 20000000)",
            name="stored_bytes",
        ),
        Index("ix_media_assets_tenant_creator", "tenant_id", "created_by", "id"),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("institutions.id", ondelete="RESTRICT"))
    created_by: Mapped[UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="RESTRICT"))
    filename: Mapped[str] = mapped_column(String(160))
    mime_type: Mapped[str] = mapped_column(String(40))
    description: Mapped[str] = mapped_column(String(1000))
    state: Mapped[str] = mapped_column(String(20), server_default="pending")
    revision: Mapped[int] = mapped_column(Integer, server_default="1")
    object_key: Mapped[str | None] = mapped_column(String(160), nullable=True)
    object_version: Mapped[str | None] = mapped_column(String(256), nullable=True)
    digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    byte_length: Mapped[int | None] = mapped_column(Integer, nullable=True)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    scanner_version: Mapped[str | None] = mapped_column(String(200), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class QuestionVersionMedia(Base):
    __tablename__ = "question_version_media"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "question_id", "version_id"],
            ["question_versions.tenant_id", "question_versions.question_id", "question_versions.id"],
            ondelete="RESTRICT",
            name="fk_version_media_version",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "asset_id"],
            ["media_assets.tenant_id", "media_assets.id"],
            ondelete="RESTRICT",
            name="fk_version_media_asset",
        ),
        Index("ix_version_media_asset_version", "tenant_id", "asset_id", "version_id"),
    )
    tenant_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    version_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    asset_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    question_id: Mapped[UUID] = mapped_column(Uuid)


class QuestionImportReceipt(Base):
    """Immutable success receipt: IDs only; no raw uploaded content or storage credentials."""

    __tablename__ = "question_import_receipts"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "actor_user_id", "idempotency_key", name="uq_question_import_actor_key"
        ),
        CheckConstraint("profile = 'assessment-question-import.v1'", name="profile"),
        CheckConstraint("request_hash ~ '^[0-9a-f]{64}$'", name="request_hash"),
        CheckConstraint("item_count BETWEEN 1 AND 50", name="item_count"),
        CheckConstraint(
            "jsonb_typeof(result) = 'array' AND jsonb_array_length(result) = item_count", name="result_array"
        ),
    )
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("institutions.id", ondelete="RESTRICT"))
    actor_user_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="RESTRICT"))
    idempotency_key: Mapped[UUID] = mapped_column(Uuid)
    profile: Mapped[str] = mapped_column(String(50))
    request_hash: Mapped[str] = mapped_column(String(64))
    item_count: Mapped[int] = mapped_column(Integer)
    result: Mapped[list] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ExamBlueprintDraft(Base):
    __tablename__ = "exam_blueprint_drafts"
    __table_args__ = (
        UniqueConstraint("tenant_id", "exam_id", "revision", name="uq_exam_draft_revision"),
        ForeignKeyConstraint(
            ["tenant_id", "exam_id"],
            ["exam_blueprint_drafts.tenant_id", "exam_blueprint_drafts.id"],
            name="fk_exam_draft_root",
            deferrable=True,
            initially="DEFERRED",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "parent_id"],
            ["exam_blueprint_drafts.tenant_id", "exam_blueprint_drafts.id"],
            name="fk_exam_draft_parent",
            ondelete="RESTRICT",
        ),
        CheckConstraint("revision >= 1", name="draft_revision_positive"),
        CheckConstraint(
            "(revision = 1 AND parent_id IS NULL AND exam_id = id) OR "
            "(revision > 1 AND parent_id IS NOT NULL)",
            name="draft_lineage",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        ForeignKey("institutions.id", ondelete="RESTRICT"), primary_key=True
    )
    id: Mapped[UUID] = mapped_column(primary_key=True)
    blueprint: Mapped[dict] = mapped_column(JSONB)
    exam_id: Mapped[UUID] = mapped_column(Uuid)
    revision: Mapped[int] = mapped_column(Integer, server_default=text("1"))
    parent_id: Mapped[UUID | None] = mapped_column(Uuid)


class ExamPublication(Base):
    __tablename__ = "exam_publications"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "id"],
            ["exam_blueprint_drafts.tenant_id", "exam_blueprint_drafts.id"],
            name="fk_exam_publication_draft",
            ondelete="RESTRICT",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    id: Mapped[UUID] = mapped_column(primary_key=True)
    snapshot: Mapped[dict] = mapped_column(JSONB)
    provenance_required: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))


class PublicationProvenance(Base):
    __tablename__ = "publication_provenance"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "publication_id"],
            ["exam_publications.tenant_id", "exam_publications.id"],
            name="fk_provenance_publication",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "schema_version=1 AND jsonb_typeof(items)='array' AND jsonb_array_length(items) BETWEEN 1 AND 2000",
            name="provenance_profile",
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    publication_id: Mapped[UUID] = mapped_column(primary_key=True)
    schema_version: Mapped[int] = mapped_column(Integer, server_default="1")
    items: Mapped[list] = mapped_column(JSONB)


class PublicationArchive(Base):
    __tablename__ = "publication_archives"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "publication_id"],
            ["exam_publications.tenant_id", "exam_publications.id"],
            name="fk_archive_publication",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "reason_code IN ('superseded','content_review','no_longer_needed')", name="archive_reason"
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(primary_key=True)
    publication_id: Mapped[UUID] = mapped_column(primary_key=True)
    reason_code: Mapped[str] = mapped_column(String(24))
    created_by: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ExamSitting(Base):
    __tablename__ = "exam_sittings"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "publication_id"],
            ["exam_publications.tenant_id", "exam_publications.id"],
            name="fk_sitting_publication",
            ondelete="RESTRICT",
        ),
        CheckConstraint("length(trim(title)) BETWEEN 1 AND 160", name="sitting_title"),
        CheckConstraint("duration_minutes BETWEEN 1 AND 1440", name="sitting_duration"),
        CheckConstraint(
            "closes_at >= opens_at + duration_minutes * interval '1 minute'", name="sitting_window"
        ),
        CheckConstraint(
            "display_timezone ~ '^UTC([+-]((0[0-9]|1[0-3]):[0-5][0-9]|14:00))?$'", name="sitting_timezone"
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    publication_id: Mapped[UUID] = mapped_column(Uuid)
    title: Mapped[str] = mapped_column(String(160))
    opens_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    closes_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    display_timezone: Mapped[str] = mapped_column(String(9))
    duration_minutes: Mapped[int] = mapped_column(Integer)
    policy: Mapped[dict] = mapped_column(JSONB)
    created_by: Mapped[UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SittingRegistration(Base):
    __tablename__ = "sitting_registrations"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "sitting_id"],
            ["exam_sittings.tenant_id", "exam_sittings.id"],
            name="fk_registration_sitting",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "candidate_user_id"],
            ["memberships.tenant_id", "memberships.user_id"],
            name="fk_registration_candidate",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "sitting_id", "candidate_user_id", name="uq_sitting_candidate"),
        CheckConstraint(
            "extra_minutes BETWEEN 0 AND 240 AND allowed_minutes BETWEEN 1 AND 1680",
            name="registration_duration",
        ),
        CheckConstraint(
            "(extra_minutes=0 AND accommodation_reason IS NULL) OR "
            "(extra_minutes>0 AND length(trim(accommodation_reason)) BETWEEN 3 AND 500 AND accommodation_reason IS NOT NULL)",
            name="registration_reason",
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    sitting_id: Mapped[UUID] = mapped_column(Uuid)
    candidate_user_id: Mapped[UUID] = mapped_column(Uuid)
    extra_minutes: Mapped[int] = mapped_column(Integer)
    allowed_minutes: Mapped[int] = mapped_column(Integer)
    accommodation_reason: Mapped[str | None] = mapped_column(String(500))
    created_by: Mapped[UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SittingCancellation(Base):
    __tablename__ = "sitting_cancellations"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "sitting_id"],
            ["exam_sittings.tenant_id", "exam_sittings.id"],
            name="fk_cancellation_sitting",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "reason_code IN ('administrative', 'schedule_error', 'operational')", name="cancellation_reason"
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    sitting_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    reason_code: Mapped[str] = mapped_column(String(20))
    created_by: Mapped[UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class RegistrationChange(Base):
    __tablename__ = "registration_changes"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "registration_id"],
            ["sitting_registrations.tenant_id", "sitting_registrations.id"],
            name="fk_change_registration",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "registration_id", "revision", name="uq_registration_change_revision"),
        CheckConstraint("revision BETWEEN 2 AND 1000000", name="change_revision"),
        CheckConstraint("action IN ('amend_accommodation', 'withdraw')", name="change_action"),
        CheckConstraint(
            "extra_minutes BETWEEN 0 AND 240 AND allowed_minutes BETWEEN 1 AND 1680", name="change_duration"
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    registration_id: Mapped[UUID] = mapped_column(Uuid)
    sitting_id: Mapped[UUID] = mapped_column(Uuid)
    candidate_user_id: Mapped[UUID] = mapped_column(Uuid)
    revision: Mapped[int] = mapped_column(Integer)
    action: Mapped[str] = mapped_column(String(24))
    extra_minutes: Mapped[int] = mapped_column(Integer)
    allowed_minutes: Mapped[int] = mapped_column(Integer)
    created_by: Mapped[UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class RegistrationChangeReason(Base):
    __tablename__ = "registration_change_reasons"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "change_id"],
            ["registration_changes.tenant_id", "registration_changes.id"],
            name="fk_change_reason",
            ondelete="RESTRICT",
        ),
        CheckConstraint("length(trim(reason)) BETWEEN 3 AND 500", name="change_reason_length"),
    )
    tenant_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    change_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    reason: Mapped[str] = mapped_column(String(500))


class SittingReschedule(Base):
    __tablename__ = "sitting_reschedules"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "sitting_id"],
            ["exam_sittings.tenant_id", "exam_sittings.id"],
            name="fk_reschedule_original",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "replacement_id"],
            ["exam_sittings.tenant_id", "exam_sittings.id"],
            name="fk_reschedule_replacement",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "replacement_id", name="uq_reschedule_replacement"),
        CheckConstraint("sitting_id <> replacement_id", name="reschedule_distinct"),
        CheckConstraint(
            "reason_code IN ('administrative', 'schedule_error', 'operational')", name="reschedule_reason"
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    sitting_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    replacement_id: Mapped[UUID] = mapped_column(Uuid)
    reason_code: Mapped[str] = mapped_column(String(20))
    created_by: Mapped[UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class RegistrationAcceptance(Base):
    __tablename__ = "registration_acceptances"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "registration_id"],
            ["sitting_registrations.tenant_id", "sitting_registrations.id"],
            name="fk_acceptance_registration",
            ondelete="RESTRICT",
        ),
        CheckConstraint("registration_revision BETWEEN 1 AND 1000000", name="acceptance_revision"),
    )
    tenant_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    registration_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    sitting_id: Mapped[UUID] = mapped_column(Uuid)
    candidate_user_id: Mapped[UUID] = mapped_column(Uuid)
    registration_revision: Mapped[int] = mapped_column(Integer)
    accepted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class EmailRecipientDecision(Base):
    __tablename__ = "email_recipient_decisions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "candidate_user_id"],
            ["memberships.tenant_id", "memberships.user_id"],
            name="fk_email_recipient_membership",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "candidate_user_id", "revision", name="uq_email_recipient_revision"),
        CheckConstraint("revision BETWEEN 1 AND 1000000", name="email_recipient_revision"),
        CheckConstraint("action IN ('confirm','revoke')", name="email_recipient_action"),
        CheckConstraint(
            "email=lower(trim(email)) AND length(email) BETWEEN 3 AND 254", name="email_recipient_address"
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    candidate_user_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    action: Mapped[str] = mapped_column(String(12), nullable=False)
    email: Mapped[str] = mapped_column(String(254), nullable=False)
    created_by: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class InvitationDispatch(Base):
    __tablename__ = "invitation_dispatches"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "registration_id"],
            ["sitting_registrations.tenant_id", "sitting_registrations.id"],
            name="fk_dispatch_registration",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "confirmation_id"],
            ["email_recipient_decisions.tenant_id", "email_recipient_decisions.id"],
            name="fk_dispatch_confirmation",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("id", name="uq_dispatch_global_id"),
        UniqueConstraint(
            "tenant_id",
            "registration_id",
            "registration_revision",
            "confirmation_id",
            "template_version",
            name="uq_dispatch_binding",
        ),
        CheckConstraint("registration_revision > 0 AND template_version=1", name="dispatch_binding"),
        CheckConstraint(
            "status IN ('pending','processing','sending','accepted','rejected','suppressed','uncertain')",
            name="dispatch_status",
        ),
        CheckConstraint("attempts BETWEEN 0 AND 3 AND sequence >= 0", name="dispatch_counters"),
        CheckConstraint(
            "(status IN ('processing','sending') AND lease_token IS NOT NULL AND lease_expires_at IS NOT NULL) OR (status NOT IN ('processing','sending') AND lease_token IS NULL AND lease_expires_at IS NULL)",
            name="dispatch_lease",
        ),
        Index("ix_dispatch_available", "status", "available_at"),
    )
    tenant_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    registration_id: Mapped[UUID] = mapped_column(Uuid)
    registration_revision: Mapped[int] = mapped_column(Integer)
    confirmation_id: Mapped[UUID] = mapped_column(Uuid)
    template_version: Mapped[int] = mapped_column(Integer, server_default="1")
    created_by: Mapped[UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    status: Mapped[str] = mapped_column(String(24), server_default="pending")
    sequence: Mapped[int] = mapped_column(Integer, server_default="0")
    attempts: Mapped[int] = mapped_column(Integer, server_default="0")
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    lease_token: Mapped[UUID | None] = mapped_column(Uuid)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class InvitationDispatchHistory(Base):
    __tablename__ = "invitation_dispatch_history"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "dispatch_id"],
            ["invitation_dispatches.tenant_id", "invitation_dispatches.id"],
            name="fk_dispatch_history",
            ondelete="RESTRICT",
        ),
        CheckConstraint("sequence >= 0", name="dispatch_history_sequence"),
        CheckConstraint(
            "event IN ('queued','claimed','sending','accepted','retryable','rejected','suppressed','uncertain','resolved_accepted','resolved_rejected')",
            name="dispatch_history_event",
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    dispatch_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    sequence: Mapped[int] = mapped_column(Integer, primary_key=True)
    event: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
