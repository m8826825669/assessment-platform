from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Connection
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings

EXPECTED_DATABASE_REVISION = "0022_invitation_dispatch"

# The runtime must be neither migration owner nor a role that can bypass row policies.
RUNTIME_ROLE_SAFE = text("""
SELECT NOT r.rolsuper AND NOT r.rolbypassrls AND NOT r.rolcreatedb
   AND NOT r.rolcreaterole AND NOT r.rolreplication
   AND NOT EXISTS (SELECT 1 FROM pg_auth_members m WHERE m.member = r.oid)
   AND NOT has_schema_privilege(current_user, 'public', 'CREATE')
   AND NOT has_database_privilege(current_user, current_database(), 'CREATE')
   AND NOT EXISTS (
       SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
       WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p')
       AND pg_has_role(current_user, c.relowner, 'MEMBER')
   )
FROM pg_roles r WHERE r.rolname = current_user
""")
RLS_CONFIGURED = text("""
SELECT count(*) = 30 AND bool_and(c.relrowsecurity AND c.relforcerowsecurity)
AND (SELECT count(*) = 37 AND bool_and(t.tgenabled = 'O') FROM pg_trigger t
     WHERE NOT t.tgisinternal AND
     ((t.tgrelid='public.invitation_dispatches'::regclass AND t.tgname IN ('mail_dispatch_guard','mail_dispatch_mutation_guard','mail_dispatch_truncate_guard','mail_history_append')) OR
      (t.tgrelid='public.invitation_dispatch_history'::regclass AND t.tgname IN ('mail_history_guard','mail_history_truncate_guard')) OR
      (t.tgrelid = 'public.email_recipient_decisions'::regclass AND t.tgname = 'email_recipient_guard') OR
      (t.tgrelid = 'public.email_recipient_decisions'::regclass AND t.tgname = 'email_recipient_truncate_guard') OR
      (t.tgrelid = 'public.publication_archives'::regclass AND t.tgname = 'publication_archive_guard') OR
      (t.tgrelid = 'public.publication_archives'::regclass AND t.tgname = 'archive_truncate_guard') OR
      (t.tgrelid = 'public.exam_sittings'::regclass AND t.tgname = 'sitting_publication_archive_guard') OR
      (t.tgrelid = 'public.exam_publications'::regclass AND t.tgname = 'publication_immutable_guard') OR
      (t.tgrelid = 'public.exam_publications'::regclass AND t.tgname = 'publication_truncate_guard') OR
      (t.tgrelid = 'public.exam_publications'::regclass AND t.tgname = 'publication_provenance_required') OR
      (t.tgrelid = 'public.publication_provenance'::regclass AND t.tgname = 'publication_provenance_guard') OR
      (t.tgrelid = 'public.publication_provenance'::regclass AND t.tgname = 'provenance_truncate_guard') OR
      (t.tgrelid = 'public.question_selections'::regclass AND t.tgname = 'selection_hash_guard') OR
      (t.tgrelid = 'public.questions'::regclass AND t.tgname = 'question_identity_guard') OR
      (t.tgrelid = 'public.question_versions'::regclass AND t.tgname = 'question_version_guard') OR
      (t.tgrelid = 'public.question_review_events'::regclass AND t.tgname = 'question_review_guard') OR
      (t.tgrelid = 'public.question_selections'::regclass AND t.tgname = 'question_selection_guard') OR
      (t.tgrelid = 'public.question_review_events'::regclass AND t.tgname = 'question_review_projection_guard') OR
      (t.tgrelid = 'public.taxonomy_terms'::regclass AND t.tgname = 'taxonomy_term_guard') OR
      (t.tgrelid = 'public.question_version_taxa'::regclass AND t.tgname = 'version_taxon_guard') OR
      (t.tgrelid = 'public.media_assets'::regclass AND t.tgname = 'media_asset_guard') OR
      (t.tgrelid = 'public.question_version_media'::regclass AND t.tgname = 'version_media_guard') OR
      (t.tgrelid = 'public.registration_acceptances'::regclass AND t.tgname = 'registration_acceptance_guard') OR
      (t.tgrelid = 'public.sitting_reschedules'::regclass AND t.tgname = 'sitting_reschedule_guard') OR
      (t.tgrelid = 'public.registration_changes'::regclass AND t.tgname = 'registration_change_guard') OR
      (t.tgrelid = 'public.registration_changes'::regclass AND t.tgname = 'registration_change_reason_required') OR
      (t.tgrelid = 'public.registration_change_reasons'::regclass AND t.tgname = 'registration_change_reason_guard') OR
      (t.tgrelid = 'public.sitting_cancellations'::regclass AND t.tgname = 'sitting_cancellation_guard') OR
      (t.tgrelid = 'public.sitting_registrations'::regclass AND t.tgname = 'registration_cancellation_guard') OR
      (t.tgrelid = 'public.exam_sittings'::regclass AND t.tgname = 'exam_sitting_guard') OR
      (t.tgrelid = 'public.sitting_registrations'::regclass AND t.tgname = 'sitting_registration_guard') OR
      (t.tgrelid = 'public.exam_blueprint_drafts'::regclass AND t.tgname = 'exam_draft_guard') OR
      (t.tgrelid = 'public.question_import_receipts'::regclass AND t.tgname = 'question_import_receipt_guard')))
FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'public' AND c.relname IN ('institutions', 'memberships', 'security_events', 'audit_records', 'outbox_events', 'outbox_deliveries', 'consumer_receipts', 'questions', 'question_versions', 'question_review_events', 'question_selections', 'taxonomy_terms', 'question_version_taxa', 'media_assets', 'question_version_media', 'question_import_receipts', 'exam_blueprint_drafts', 'exam_publications', 'publication_provenance', 'publication_archives', 'exam_sittings', 'sitting_registrations', 'sitting_cancellations', 'registration_changes', 'registration_change_reasons', 'sitting_reschedules', 'registration_acceptances', 'email_recipient_decisions', 'invitation_dispatches', 'invitation_dispatch_history')
""")


API_GRANTS_READY = text("""
SELECT has_table_privilege(current_user, 'invitation_dispatches','SELECT')
   AND has_table_privilege(current_user, 'invitation_dispatches','INSERT')
   AND NOT has_any_column_privilege(current_user,'invitation_dispatches','UPDATE')
   AND NOT has_table_privilege(current_user,'invitation_dispatches','DELETE,TRUNCATE')
   AND has_table_privilege(current_user,'invitation_dispatch_history','SELECT')
   AND NOT has_any_column_privilege(current_user,'invitation_dispatch_history','INSERT,UPDATE')
   AND NOT has_table_privilege(current_user,'invitation_dispatch_history','DELETE,TRUNCATE')
   AND has_function_privilege(current_user,'public.mail_resolve(uuid,uuid,integer,text)','EXECUTE')
   AND NOT has_function_privilege(current_user,'public.mail_claim(uuid)','EXECUTE')
   AND NOT has_function_privilege(current_user,'public.mail_begin(uuid,uuid,uuid)','EXECUTE')
   AND NOT has_function_privilege(current_user,'public.mail_finish(uuid,uuid,uuid,text)','EXECUTE')
   AND NOT has_function_privilege(current_user,'public.mail_recover()','EXECUTE')
   AND NOT has_function_privilege(current_user,'public.mail_queue_status()','EXECUTE')
   AND has_table_privilege(current_user, 'audit_records', 'SELECT')
   AND has_table_privilege(current_user, 'audit_records', 'INSERT')
   AND has_table_privilege(current_user, 'outbox_events', 'INSERT')
   AND has_table_privilege(current_user, 'outbox_deliveries', 'INSERT')
   AND has_table_privilege(current_user, 'users', 'SELECT')
   AND NOT has_table_privilege(current_user, 'outbox_deliveries', 'SELECT')
   AND NOT has_table_privilege(current_user, 'consumer_receipts', 'INSERT')
   AND has_table_privilege(current_user, 'questions', 'SELECT')
   AND has_table_privilege(current_user, 'questions', 'INSERT')
   AND has_column_privilege(current_user, 'questions', 'revision', 'UPDATE')
   AND has_table_privilege(current_user, 'question_versions', 'SELECT')
   AND has_table_privilege(current_user, 'question_versions', 'INSERT')
   AND NOT has_table_privilege(current_user, 'question_versions', 'UPDATE, DELETE, TRUNCATE')
   AND NOT has_table_privilege(current_user, 'questions', 'DELETE, TRUNCATE')
   AND NOT has_column_privilege(current_user, 'questions', 'created_by', 'UPDATE')
   AND NOT has_column_privilege(current_user, 'questions', 'tenant_id', 'UPDATE')
   AND NOT has_column_privilege(current_user, 'questions', 'id', 'UPDATE')
   AND NOT has_column_privilege(current_user, 'questions', 'created_at', 'UPDATE')
   AND NOT has_any_column_privilege(current_user, 'question_versions', 'UPDATE')
   AND has_table_privilege(current_user, 'question_review_events', 'SELECT')
   AND has_table_privilege(current_user, 'question_review_events', 'INSERT')
   AND NOT has_any_column_privilege(current_user, 'question_review_events', 'UPDATE')
   AND NOT has_table_privilege(current_user, 'question_review_events', 'DELETE, TRUNCATE')
   AND has_column_privilege(current_user, 'question_selections', 'version_id', 'SELECT')
   AND has_column_privilege(current_user, 'question_selections', 'tenant_id', 'SELECT')
   AND has_column_privilege(current_user, 'question_selections', 'question_id', 'SELECT')
   AND has_column_privilege(current_user, 'question_selections', 'title', 'SELECT')
   AND has_column_privilege(current_user, 'question_selections', 'public_content', 'SELECT')
   AND has_column_privilege(current_user, 'question_selections', 'state', 'SELECT')
   AND has_column_privilege(current_user, 'question_selections', 'last_event_id', 'SELECT')
   AND has_column_privilege(current_user, 'question_selections', 'created_at', 'SELECT')
   AND NOT has_column_privilege(current_user, 'question_selections', 'content_hash', 'SELECT')
   AND has_table_privilege(current_user, 'question_selections', 'INSERT')
   AND has_column_privilege(current_user, 'question_selections', 'state', 'UPDATE')
   AND has_column_privilege(current_user, 'question_selections', 'last_event_id', 'UPDATE')
   AND NOT has_table_privilege(current_user, 'question_selections', 'DELETE, TRUNCATE')
   AND NOT has_column_privilege(current_user, 'question_selections', 'public_content', 'UPDATE')
   AND NOT has_column_privilege(current_user, 'question_selections', 'title', 'UPDATE')
   AND NOT has_column_privilege(current_user, 'question_selections', 'version_id', 'UPDATE')
   AND NOT has_column_privilege(current_user, 'question_selections', 'tenant_id', 'UPDATE')
   AND NOT has_column_privilege(current_user, 'question_selections', 'question_id', 'UPDATE')
   AND NOT has_column_privilege(current_user, 'question_selections', 'created_at', 'UPDATE')
   AND has_table_privilege(current_user, 'taxonomy_terms', 'SELECT')
   AND has_table_privilege(current_user, 'taxonomy_terms', 'INSERT')
   AND has_column_privilege(current_user, 'taxonomy_terms', 'label', 'UPDATE')
   AND has_column_privilege(current_user, 'taxonomy_terms', 'state', 'UPDATE')
   AND has_column_privilege(current_user, 'taxonomy_terms', 'revision', 'UPDATE')
   AND NOT has_column_privilege(current_user, 'taxonomy_terms', 'id', 'UPDATE')
   AND NOT has_column_privilege(current_user, 'taxonomy_terms', 'tenant_id', 'UPDATE')
   AND NOT has_column_privilege(current_user, 'taxonomy_terms', 'parent_id', 'UPDATE')
   AND NOT has_column_privilege(current_user, 'taxonomy_terms', 'kind', 'UPDATE')
   AND NOT has_column_privilege(current_user, 'taxonomy_terms', 'code', 'UPDATE')
   AND NOT has_column_privilege(current_user, 'taxonomy_terms', 'created_by', 'UPDATE')
   AND NOT has_column_privilege(current_user, 'taxonomy_terms', 'created_at', 'UPDATE')
   AND NOT has_table_privilege(current_user, 'taxonomy_terms', 'DELETE, TRUNCATE')
   AND has_table_privilege(current_user, 'question_version_taxa', 'SELECT')
   AND has_table_privilege(current_user, 'question_version_taxa', 'INSERT')
   AND NOT has_any_column_privilege(current_user, 'question_version_taxa', 'UPDATE')
   AND NOT has_table_privilege(current_user, 'question_version_taxa', 'DELETE, TRUNCATE')
   AND has_table_privilege(current_user, 'media_assets', 'SELECT')
   AND has_table_privilege(current_user, 'media_assets', 'INSERT')
   AND has_table_privilege(current_user, 'question_version_media', 'SELECT')
   AND has_table_privilege(current_user, 'question_version_media', 'INSERT')
   AND NOT has_any_column_privilege(current_user, 'question_version_media', 'UPDATE')
   AND NOT has_table_privilege(current_user, 'media_assets', 'DELETE, TRUNCATE')
   AND NOT has_table_privilege(current_user, 'question_version_media', 'DELETE, TRUNCATE')
   AND has_column_privilege(current_user, 'media_assets', 'state', 'UPDATE')
   AND has_column_privilege(current_user, 'media_assets', 'revision', 'UPDATE')
   AND has_column_privilege(current_user, 'media_assets', 'object_key', 'UPDATE')
   AND has_column_privilege(current_user, 'media_assets', 'object_version', 'UPDATE')
   AND has_column_privilege(current_user, 'media_assets', 'digest', 'UPDATE')
   AND has_column_privilege(current_user, 'media_assets', 'byte_length', 'UPDATE')
   AND has_column_privilege(current_user, 'media_assets', 'width', 'UPDATE')
   AND has_column_privilege(current_user, 'media_assets', 'height', 'UPDATE')
   AND has_column_privilege(current_user, 'media_assets', 'scanner_version', 'UPDATE')
   AND has_column_privilege(current_user, 'media_assets', 'error_code', 'UPDATE')
   AND NOT has_column_privilege(current_user, 'media_assets', 'id', 'UPDATE')
   AND NOT has_column_privilege(current_user, 'media_assets', 'tenant_id', 'UPDATE')
   AND NOT has_column_privilege(current_user, 'media_assets', 'created_by', 'UPDATE')
   AND NOT has_column_privilege(current_user, 'media_assets', 'filename', 'UPDATE')
   AND NOT has_column_privilege(current_user, 'media_assets', 'mime_type', 'UPDATE')
   AND NOT has_column_privilege(current_user, 'media_assets', 'description', 'UPDATE')
   AND NOT has_column_privilege(current_user, 'media_assets', 'created_at', 'UPDATE')
   AND has_table_privilege(current_user, 'exam_blueprint_drafts', 'SELECT')
   AND has_table_privilege(current_user, 'exam_publications', 'SELECT')
   AND has_table_privilege(current_user, 'exam_blueprint_drafts', 'INSERT')
   AND has_table_privilege(current_user, 'exam_publications', 'INSERT')
   AND NOT has_any_column_privilege(current_user, 'publication_provenance', 'SELECT')
   AND has_table_privilege(current_user, 'publication_provenance', 'INSERT')
   AND has_table_privilege(current_user, 'email_recipient_decisions', 'SELECT')
   AND has_table_privilege(current_user, 'email_recipient_decisions', 'INSERT')
   AND NOT has_any_column_privilege(current_user, 'email_recipient_decisions', 'UPDATE')
   AND NOT has_table_privilege(current_user, 'email_recipient_decisions', 'DELETE, TRUNCATE')
   AND has_table_privilege(current_user, 'publication_archives', 'SELECT')
   AND has_table_privilege(current_user, 'publication_archives', 'INSERT')
   AND NOT has_any_column_privilege(current_user, 'publication_archives', 'UPDATE')
   AND NOT has_table_privilege(current_user, 'publication_archives', 'DELETE, TRUNCATE')
   AND NOT has_any_column_privilege(current_user, 'publication_provenance', 'UPDATE')
   AND NOT has_table_privilege(current_user, 'publication_provenance', 'DELETE, TRUNCATE')
   AND NOT has_column_privilege(current_user, 'question_selections', 'content_hash', 'UPDATE')
   AND has_table_privilege(current_user, 'exam_sittings', 'SELECT')
   AND has_table_privilege(current_user, 'exam_sittings', 'INSERT')
   AND NOT has_any_column_privilege(current_user, 'exam_sittings', 'UPDATE')
   AND NOT has_table_privilege(current_user, 'exam_sittings', 'DELETE, TRUNCATE')
   AND has_table_privilege(current_user, 'registration_acceptances', 'SELECT')
   AND has_table_privilege(current_user, 'registration_acceptances', 'INSERT')
   AND NOT has_any_column_privilege(current_user, 'registration_acceptances', 'UPDATE')
   AND NOT has_table_privilege(current_user, 'registration_acceptances', 'DELETE, TRUNCATE')
   AND has_table_privilege(current_user, 'sitting_reschedules', 'SELECT')
   AND has_table_privilege(current_user, 'sitting_reschedules', 'INSERT')
   AND NOT has_any_column_privilege(current_user, 'sitting_reschedules', 'UPDATE')
   AND NOT has_table_privilege(current_user, 'sitting_reschedules', 'DELETE, TRUNCATE')
   AND has_table_privilege(current_user, 'registration_changes', 'SELECT')
   AND has_table_privilege(current_user, 'registration_changes', 'INSERT')
   AND NOT has_any_column_privilege(current_user, 'registration_changes', 'UPDATE')
   AND NOT has_table_privilege(current_user, 'registration_changes', 'DELETE, TRUNCATE')
   AND has_table_privilege(current_user, 'registration_change_reasons', 'SELECT')
   AND has_table_privilege(current_user, 'registration_change_reasons', 'INSERT')
   AND NOT has_any_column_privilege(current_user, 'registration_change_reasons', 'UPDATE')
   AND NOT has_table_privilege(current_user, 'registration_change_reasons', 'DELETE, TRUNCATE')
   AND has_table_privilege(current_user, 'sitting_cancellations', 'SELECT')
   AND has_table_privilege(current_user, 'sitting_cancellations', 'INSERT')
   AND NOT has_any_column_privilege(current_user, 'sitting_cancellations', 'UPDATE')
   AND NOT has_table_privilege(current_user, 'sitting_cancellations', 'DELETE, TRUNCATE')
   AND has_table_privilege(current_user, 'sitting_registrations', 'SELECT')
   AND has_table_privilege(current_user, 'sitting_registrations', 'INSERT')
   AND NOT has_any_column_privilege(current_user, 'sitting_registrations', 'UPDATE')
   AND NOT has_table_privilege(current_user, 'sitting_registrations', 'DELETE, TRUNCATE')
   AND NOT has_any_column_privilege(current_user, 'exam_blueprint_drafts', 'UPDATE')
   AND NOT has_any_column_privilege(current_user, 'exam_publications', 'UPDATE')
   AND NOT has_table_privilege(current_user, 'exam_blueprint_drafts', 'DELETE, TRUNCATE')
   AND NOT has_table_privilege(current_user, 'exam_publications', 'DELETE, TRUNCATE')
   AND has_table_privilege(current_user, 'question_import_receipts', 'SELECT')
   AND has_table_privilege(current_user, 'question_import_receipts', 'INSERT')
   AND NOT has_any_column_privilege(current_user, 'question_import_receipts', 'UPDATE')
   AND NOT has_table_privilege(current_user, 'question_import_receipts', 'DELETE, TRUNCATE')
""")
WORKER_GRANTS_READY = text("""
SELECT NOT has_function_privilege(current_user,'public.mail_claim(uuid)','EXECUTE')
   AND NOT has_function_privilege(current_user,'public.mail_begin(uuid,uuid,uuid)','EXECUTE')
   AND NOT has_function_privilege(current_user,'public.mail_finish(uuid,uuid,uuid,text)','EXECUTE')
   AND NOT has_function_privilege(current_user,'public.mail_recover()','EXECUTE')
   AND NOT has_function_privilege(current_user,'public.mail_queue_status()','EXECUTE')
   AND NOT has_any_column_privilege(current_user,'invitation_dispatches','SELECT,INSERT,UPDATE')
   AND NOT has_any_column_privilege(current_user,'invitation_dispatch_history','SELECT,INSERT,UPDATE')
   AND NOT has_table_privilege(current_user,'invitation_dispatches','DELETE,TRUNCATE')
   AND NOT has_table_privilege(current_user,'invitation_dispatch_history','DELETE,TRUNCATE')
   AND has_table_privilege(current_user, 'outbox_events', 'SELECT')
   AND has_table_privilege(current_user, 'outbox_deliveries', 'SELECT')
   AND has_column_privilege(current_user, 'outbox_deliveries', 'status', 'UPDATE')
   AND has_table_privilege(current_user, 'consumer_receipts', 'SELECT')
   AND has_table_privilege(current_user, 'consumer_receipts', 'INSERT')
   AND NOT has_table_privilege(current_user, 'users', 'SELECT')
   AND NOT has_table_privilege(current_user, 'audit_records', 'INSERT')
   AND NOT has_table_privilege(current_user, 'questions', 'SELECT, INSERT, UPDATE, DELETE, TRUNCATE')
   AND NOT has_table_privilege(current_user, 'question_versions', 'SELECT, INSERT, UPDATE, DELETE, TRUNCATE')
   AND NOT has_any_column_privilege(current_user, 'questions', 'SELECT, INSERT, UPDATE')
   AND NOT has_any_column_privilege(current_user, 'question_versions', 'SELECT, INSERT, UPDATE')
   AND NOT has_any_column_privilege(current_user, 'question_review_events', 'SELECT, INSERT, UPDATE')
   AND NOT has_any_column_privilege(current_user, 'question_selections', 'SELECT, INSERT, UPDATE')
   AND NOT has_table_privilege(current_user, 'question_review_events', 'DELETE, TRUNCATE')
   AND NOT has_table_privilege(current_user, 'question_selections', 'DELETE, TRUNCATE')
   AND NOT has_any_column_privilege(current_user, 'taxonomy_terms', 'SELECT, INSERT, UPDATE')
   AND NOT has_any_column_privilege(current_user, 'question_version_taxa', 'SELECT, INSERT, UPDATE')
   AND NOT has_table_privilege(current_user, 'taxonomy_terms', 'DELETE, TRUNCATE')
   AND NOT has_table_privilege(current_user, 'question_version_taxa', 'DELETE, TRUNCATE')
   AND NOT has_any_column_privilege(current_user, 'media_assets', 'SELECT, INSERT, UPDATE')
   AND NOT has_table_privilege(current_user, 'media_assets', 'DELETE, TRUNCATE')
   AND NOT has_any_column_privilege(current_user, 'question_version_media', 'SELECT, INSERT, UPDATE')
   AND NOT has_table_privilege(current_user, 'question_version_media', 'DELETE, TRUNCATE')
   AND NOT has_any_column_privilege(current_user, 'exam_blueprint_drafts', 'SELECT, INSERT, UPDATE')
   AND NOT has_any_column_privilege(current_user, 'exam_publications', 'SELECT, INSERT, UPDATE')
   AND NOT has_any_column_privilege(current_user, 'publication_provenance', 'SELECT, INSERT, UPDATE')
   AND NOT has_any_column_privilege(current_user, 'email_recipient_decisions', 'SELECT, INSERT, UPDATE')
   AND NOT has_table_privilege(current_user, 'email_recipient_decisions', 'DELETE, TRUNCATE')
   AND NOT has_any_column_privilege(current_user, 'publication_archives', 'SELECT, INSERT, UPDATE')
   AND NOT has_table_privilege(current_user, 'publication_archives', 'DELETE, TRUNCATE')
   AND NOT has_table_privilege(current_user, 'publication_provenance', 'DELETE, TRUNCATE')
   AND NOT has_table_privilege(current_user, 'exam_blueprint_drafts', 'DELETE, TRUNCATE')
   AND NOT has_table_privilege(current_user, 'exam_publications', 'DELETE, TRUNCATE')
   AND NOT has_any_column_privilege(current_user, 'exam_sittings', 'SELECT, INSERT, UPDATE')
   AND NOT has_table_privilege(current_user, 'exam_sittings', 'DELETE, TRUNCATE')
   AND NOT has_any_column_privilege(current_user, 'registration_acceptances', 'SELECT, INSERT, UPDATE')
   AND NOT has_table_privilege(current_user, 'registration_acceptances', 'DELETE, TRUNCATE')
   AND NOT has_any_column_privilege(current_user, 'sitting_reschedules', 'SELECT, INSERT, UPDATE')
   AND NOT has_table_privilege(current_user, 'sitting_reschedules', 'DELETE, TRUNCATE')
   AND NOT has_any_column_privilege(current_user, 'registration_changes', 'SELECT, INSERT, UPDATE')
   AND NOT has_table_privilege(current_user, 'registration_changes', 'DELETE, TRUNCATE')
   AND NOT has_any_column_privilege(current_user, 'registration_change_reasons', 'SELECT, INSERT, UPDATE')
   AND NOT has_table_privilege(current_user, 'registration_change_reasons', 'DELETE, TRUNCATE')
   AND NOT has_any_column_privilege(current_user, 'sitting_cancellations', 'SELECT, INSERT, UPDATE')
   AND NOT has_table_privilege(current_user, 'sitting_cancellations', 'DELETE, TRUNCATE')
   AND NOT has_any_column_privilege(current_user, 'sitting_registrations', 'SELECT, INSERT, UPDATE')
   AND NOT has_table_privilege(current_user, 'sitting_registrations', 'DELETE, TRUNCATE')
   AND NOT has_any_column_privilege(current_user, 'question_import_receipts', 'SELECT, INSERT, UPDATE')
   AND NOT has_table_privilege(current_user, 'question_import_receipts', 'DELETE, TRUNCATE')
""")


class UnsafeRuntimeRole(SQLAlchemyError):
    pass


def assert_runtime_role(connection: Connection) -> None:
    if not connection.scalar(RUNTIME_ROLE_SAFE) or not connection.scalar(RLS_CONFIGURED):
        raise UnsafeRuntimeRole("Restricted runtime role and forced tenant row policies are required")


class RuntimeSession(Session):
    """Reject privileged credentials at each transaction boundary."""


@event.listens_for(RuntimeSession, "after_begin")
def guard_runtime_transaction(session, transaction, connection):
    assert_runtime_role(connection)
    policy = WORKER_GRANTS_READY if session.info.get("role") == "worker" else API_GRANTS_READY
    if not connection.scalar(policy):
        raise UnsafeRuntimeRole("Required role-specific grants are missing or not separated")


class Database:
    def __init__(self, settings: Settings, *, role: str = "api") -> None:
        if role not in {"api", "worker"}:
            raise ValueError("Unknown database role mode")
        self.role = role
        self.engine = create_engine(
            settings.database_url.get_secret_value(),
            pool_pre_ping=True,
            pool_size=5,
            max_overflow=5,
            pool_timeout=settings.database_pool_timeout,
            hide_parameters=True,
            connect_args={
                "connect_timeout": settings.database_connect_timeout,
                "options": f"-c timezone=UTC -c search_path=public -c statement_timeout={settings.database_statement_timeout_ms}",
            },
        )
        self.sessions = sessionmaker(
            bind=self.engine, class_=RuntimeSession, expire_on_commit=False, info={"role": role}
        )

    def readiness(self) -> dict[str, str]:
        try:
            with self.engine.connect() as connection:
                connection.execute(text("SELECT 1"))
                try:
                    revisions = set(
                        connection.execute(text("SELECT version_num FROM alembic_version")).scalars()
                    )
                    tables_exist = connection.scalar(
                        text(
                            "SELECT to_regclass('institutions') IS NOT NULL AND to_regclass('users') IS NOT NULL "
                            "AND to_regclass('memberships') IS NOT NULL AND to_regclass('auth_sessions') IS NOT NULL "
                            "AND to_regclass('login_buckets') IS NOT NULL AND to_regclass('security_events') IS NOT NULL "
                            "AND to_regclass('audit_records') IS NOT NULL AND to_regclass('outbox_events') IS NOT NULL "
                            "AND to_regclass('outbox_deliveries') IS NOT NULL AND to_regclass('consumer_receipts') IS NOT NULL "
                            "AND to_regclass('questions') IS NOT NULL AND to_regclass('question_versions') IS NOT NULL "
                            "AND to_regclass('question_review_events') IS NOT NULL AND to_regclass('question_selections') IS NOT NULL "
                            "AND to_regclass('taxonomy_terms') IS NOT NULL AND to_regclass('question_version_taxa') IS NOT NULL "
                            "AND to_regclass('media_assets') IS NOT NULL AND to_regclass('question_version_media') IS NOT NULL "
                            "AND to_regclass('question_import_receipts') IS NOT NULL AND to_regclass('exam_blueprint_drafts') IS NOT NULL"
                            " AND to_regclass('exam_publications') IS NOT NULL AND to_regclass('publication_provenance') IS NOT NULL AND to_regclass('publication_archives') IS NOT NULL AND to_regclass('email_recipient_decisions') IS NOT NULL"
                            " AND to_regclass('registration_acceptances') IS NOT NULL"
                            " AND to_regclass('sitting_reschedules') IS NOT NULL"
                            " AND to_regclass('registration_changes') IS NOT NULL AND to_regclass('registration_change_reasons') IS NOT NULL"
                            " AND to_regclass('sitting_cancellations') IS NOT NULL AND to_regclass('exam_sittings') IS NOT NULL AND to_regclass('sitting_registrations') IS NOT NULL"
                            " AND NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname='public' "
                            "AND tablename='question_versions' AND policyname='question_version_publication_read')"
                        )
                    )
                    if revisions != {EXPECTED_DATABASE_REVISION} or not tables_exist:
                        return {"postgresql": "ok", "schema": "not_ready", "runtime_role": "unknown"}
                except SQLAlchemyError:
                    return {"postgresql": "ok", "schema": "not_ready", "runtime_role": "unknown"}
                try:
                    assert_runtime_role(connection)
                    role = (
                        "ok"
                        if connection.scalar(
                            WORKER_GRANTS_READY if self.role == "worker" else API_GRANTS_READY
                        )
                        else "missing_grants"
                    )
                except UnsafeRuntimeRole:
                    role = "unsafe"
                return {"postgresql": "ok", "schema": "ok", "runtime_role": role}
        except SQLAlchemyError:
            return {"postgresql": "unavailable", "schema": "unknown", "runtime_role": "unknown"}

    def close(self) -> None:
        self.engine.dispose()
