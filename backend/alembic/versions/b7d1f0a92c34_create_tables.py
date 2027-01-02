"""Create every table.

Servers used to create their tables at startup without recording it here. Tables that
already exist are therefore skipped, and only missing ones are added.

Revision ID: b7d1f0a92c34
Revises: e3521211cbef
"""
import sqlalchemy as sa
from alembic import op

revision = "b7d1f0a92c34"
down_revision = "e3521211cbef"
branch_labels = None
depends_on = None

TABLES = [
    "compliance_frameworks",
    "organizations",
    "permissions",
    "roles",
    "token_blacklist",
    "compliance_controls",
    "role_permissions",
    "users",
    "audit_logs",
    "auth_sessions",
    "devices",
    "email_verification_tokens",
    "notifications",
    "org_invites",
    "org_members",
    "password_reset_tokens",
    "policies",
    "reports",
    "scans",
    "scan_checks",
]


def upgrade() -> None:
    existing = set(sa.inspect(op.get_bind()).get_table_names())

    if "compliance_frameworks" not in existing:
        op.create_table(
            "compliance_frameworks",
            sa.Column("id", sa.UUID(as_uuid=False), nullable=False),
            sa.Column("name", sa.String(length=100), nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("version", sa.String(length=20), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("name"),
        )

    if "organizations" not in existing:
        op.create_table(
            "organizations",
            sa.Column("id", sa.UUID(as_uuid=False), nullable=False),
            sa.Column("name", sa.String(length=120), nullable=False),
            sa.Column("slug", sa.String(length=60), nullable=False),
            sa.Column("plan", sa.String(length=20), nullable=False),
            sa.Column("device_limit", sa.Integer(), nullable=True),
            sa.Column("stripe_customer_id", sa.String(length=80), nullable=True),
            sa.Column("stripe_subscription_id", sa.String(length=80), nullable=True),
            sa.Column("stripe_subscription_status", sa.String(length=30), nullable=True),
            sa.Column("stripe_current_period_end", sa.DateTime(), nullable=True),
            sa.Column("settings", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("slug"),
        )

    if "permissions" not in existing:
        op.create_table(
            "permissions",
            sa.Column("id", sa.UUID(as_uuid=False), nullable=False),
            sa.Column("name", sa.String(length=100), nullable=False),
            sa.Column("description", sa.String(length=255), nullable=True),
            sa.Column("resource", sa.String(length=50), nullable=False),
            sa.Column("action", sa.String(length=20), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("name"),
        )

    if "roles" not in existing:
        op.create_table(
            "roles",
            sa.Column("id", sa.UUID(as_uuid=False), nullable=False),
            sa.Column("name", sa.String(length=50), nullable=False),
            sa.Column("description", sa.String(length=255), nullable=True),
            sa.Column("is_system", sa.Boolean(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("name"),
        )

    if "token_blacklist" not in existing:
        op.create_table(
            "token_blacklist",
            sa.Column("id", sa.UUID(as_uuid=False), nullable=False),
            sa.Column("jti", sa.String(length=64), nullable=False),
            sa.Column("token_type", sa.String(length=20), nullable=False),
            sa.Column("reason", sa.String(length=100), nullable=False),
            sa.Column("expires_at", sa.DateTime(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_token_blacklist_expires_at", "token_blacklist", ["expires_at"], unique=False)
        op.create_index("ix_token_blacklist_jti", "token_blacklist", ["jti"], unique=True)

    if "compliance_controls" not in existing:
        op.create_table(
            "compliance_controls",
            sa.Column("id", sa.UUID(as_uuid=False), nullable=False),
            sa.Column("framework_id", sa.UUID(as_uuid=False), nullable=False),
            sa.Column("control_id", sa.String(length=100), nullable=False),
            sa.Column("title", sa.String(length=255), nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("check_ids", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(["framework_id"], ["compliance_frameworks.id"], ),
            sa.PrimaryKeyConstraint("id"),
        )

    if "role_permissions" not in existing:
        op.create_table(
            "role_permissions",
            sa.Column("id", sa.UUID(as_uuid=False), nullable=False),
            sa.Column("role_id", sa.UUID(as_uuid=False), nullable=False),
            sa.Column("permission_id", sa.UUID(as_uuid=False), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(["permission_id"], ["permissions.id"], ),
            sa.ForeignKeyConstraint(["role_id"], ["roles.id"], ),
            sa.PrimaryKeyConstraint("id"),
        )

    if "users" not in existing:
        op.create_table(
            "users",
            sa.Column("id", sa.UUID(as_uuid=False), nullable=False),
            sa.Column("email", sa.String(length=255), nullable=False),
            sa.Column("hashed_password", sa.String(length=255), nullable=False),
            sa.Column("org_id", sa.UUID(as_uuid=False), nullable=True),
            sa.Column("role", sa.String(length=20), nullable=True),
            sa.Column("full_name", sa.String(length=120), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=True),
            sa.Column("email_verified", sa.Boolean(), nullable=True),
            sa.Column("email_verified_at", sa.DateTime(), nullable=True),
            sa.Column("password_changed_at", sa.DateTime(), nullable=True),
            sa.Column("failed_login_attempts", sa.Integer(), nullable=True),
            sa.Column("locked_until", sa.DateTime(), nullable=True),
            sa.Column("last_login_at", sa.DateTime(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(["org_id"], ["organizations.id"], ),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_users_email", "users", ["email"], unique=True)

    if "audit_logs" not in existing:
        op.create_table(
            "audit_logs",
            sa.Column("id", sa.UUID(as_uuid=False), nullable=False),
            sa.Column("org_id", sa.UUID(as_uuid=False), nullable=False),
            sa.Column("user_id", sa.UUID(as_uuid=False), nullable=True),
            sa.Column("action", sa.String(length=100), nullable=False),
            sa.Column("resource_type", sa.String(length=50), nullable=False),
            sa.Column("resource_id", sa.String(length=255), nullable=True),
            sa.Column("old_values", sa.JSON(), nullable=True),
            sa.Column("new_values", sa.JSON(), nullable=True),
            sa.Column("ip_address", sa.String(length=45), nullable=True),
            sa.Column("user_agent", sa.String(length=500), nullable=True),
            sa.Column("status", sa.String(length=20), nullable=True),
            sa.Column("error_message", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(["org_id"], ["organizations.id"], ),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("idx_audit_org_created", "audit_logs", ["org_id", "created_at"], unique=False)
        op.create_index("idx_audit_user_created", "audit_logs", ["user_id", "created_at"], unique=False)
        op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"], unique=False)
        op.create_index("ix_audit_logs_org_id", "audit_logs", ["org_id"], unique=False)
        op.create_index("ix_audit_logs_user_id", "audit_logs", ["user_id"], unique=False)

    if "auth_sessions" not in existing:
        op.create_table(
            "auth_sessions",
            sa.Column("id", sa.UUID(as_uuid=False), nullable=False),
            sa.Column("session_id", sa.String(length=64), nullable=False),
            sa.Column("user_id", sa.UUID(as_uuid=False), nullable=False),
            sa.Column("org_id", sa.UUID(as_uuid=False), nullable=False),
            sa.Column("refresh_jti", sa.String(length=64), nullable=False),
            sa.Column("csrf_token", sa.String(length=128), nullable=False),
            sa.Column("remember_me", sa.Boolean(), nullable=True),
            sa.Column("ip_address", sa.String(length=45), nullable=True),
            sa.Column("user_agent", sa.String(length=500), nullable=True),
            sa.Column("expires_at", sa.DateTime(), nullable=False),
            sa.Column("revoked_at", sa.DateTime(), nullable=True),
            sa.Column("last_used_at", sa.DateTime(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(["org_id"], ["organizations.id"], ),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_auth_sessions_org_id", "auth_sessions", ["org_id"], unique=False)
        op.create_index("ix_auth_sessions_refresh_jti", "auth_sessions", ["refresh_jti"], unique=True)
        op.create_index("ix_auth_sessions_session_id", "auth_sessions", ["session_id"], unique=True)
        op.create_index("ix_auth_sessions_user_id", "auth_sessions", ["user_id"], unique=False)

    if "devices" not in existing:
        op.create_table(
            "devices",
            sa.Column("id", sa.UUID(as_uuid=False), nullable=False),
            sa.Column("device_id", sa.String(length=100), nullable=True),
            sa.Column("org_id", sa.UUID(as_uuid=False), nullable=True),
            sa.Column("user_id", sa.UUID(as_uuid=False), nullable=True),
            sa.Column("hostname", sa.String(length=255), nullable=False),
            sa.Column("os_type", sa.String(length=20), nullable=True),
            sa.Column("os_version", sa.String(length=100), nullable=True),
            sa.Column("ip_address", sa.String(length=64), nullable=True),
            sa.Column("mac_address", sa.String(length=17), nullable=True),
            sa.Column("agent_version", sa.String(length=20), nullable=True),
            sa.Column("agent_status", sa.String(length=20), nullable=True),
            sa.Column("compliance_score", sa.Float(), nullable=True),
            sa.Column("critical_findings", sa.Integer(), nullable=True),
            sa.Column("high_findings", sa.Integer(), nullable=True),
            sa.Column("medium_findings", sa.Integer(), nullable=True),
            sa.Column("low_findings", sa.Integer(), nullable=True),
            sa.Column("first_seen", sa.DateTime(), nullable=True),
            sa.Column("last_seen", sa.DateTime(), nullable=True),
            sa.Column("last_scan_timestamp", sa.DateTime(), nullable=True),
            sa.Column("last_scan_status", sa.String(length=20), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=True),
            sa.Column("tags", sa.JSON(), nullable=True),
            sa.Column("metadata", sa.JSON(), nullable=True),
            sa.Column("risk_score", sa.Float(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(["org_id"], ["organizations.id"], ),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("device_id"),
        )
        op.create_index("idx_device_last_seen", "devices", ["last_seen"], unique=False)
        op.create_index("idx_device_org_active", "devices", ["org_id", "is_active"], unique=False)
        op.create_index("ix_devices_created_at", "devices", ["created_at"], unique=False)
        op.create_index("ix_devices_org_id", "devices", ["org_id"], unique=False)

    if "email_verification_tokens" not in existing:
        op.create_table(
            "email_verification_tokens",
            sa.Column("id", sa.UUID(as_uuid=False), nullable=False),
            sa.Column("user_id", sa.UUID(as_uuid=False), nullable=False),
            sa.Column("token_hash", sa.String(length=128), nullable=False),
            sa.Column("expires_at", sa.DateTime(), nullable=False),
            sa.Column("verified_at", sa.DateTime(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_email_verification_tokens_expires_at", "email_verification_tokens", ["expires_at"], unique=False)
        op.create_index("ix_email_verification_tokens_token_hash", "email_verification_tokens", ["token_hash"], unique=True)
        op.create_index("ix_email_verification_tokens_user_id", "email_verification_tokens", ["user_id"], unique=False)

    if "notifications" not in existing:
        op.create_table(
            "notifications",
            sa.Column("id", sa.UUID(as_uuid=False), nullable=False),
            sa.Column("org_id", sa.UUID(as_uuid=False), nullable=False),
            sa.Column("user_id", sa.UUID(as_uuid=False), nullable=False),
            sa.Column("title", sa.String(length=255), nullable=False),
            sa.Column("message", sa.Text(), nullable=False),
            sa.Column("notification_type", sa.String(length=50), nullable=False),
            sa.Column("trigger", sa.String(length=100), nullable=False),
            sa.Column("related_resource_type", sa.String(length=50), nullable=True),
            sa.Column("related_resource_id", sa.String(length=255), nullable=True),
            sa.Column("is_read", sa.Boolean(), nullable=True),
            sa.Column("read_at", sa.DateTime(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(["org_id"], ["organizations.id"], ),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("idx_notification_user_read", "notifications", ["user_id", "is_read"], unique=False)
        op.create_index("ix_notifications_created_at", "notifications", ["created_at"], unique=False)
        op.create_index("ix_notifications_org_id", "notifications", ["org_id"], unique=False)
        op.create_index("ix_notifications_user_id", "notifications", ["user_id"], unique=False)

    if "org_invites" not in existing:
        op.create_table(
            "org_invites",
            sa.Column("id", sa.UUID(as_uuid=False), nullable=False),
            sa.Column("org_id", sa.UUID(as_uuid=False), nullable=False),
            sa.Column("email", sa.String(length=255), nullable=False),
            sa.Column("role", sa.String(length=20), nullable=True),
            sa.Column("token", sa.String(length=80), nullable=False),
            sa.Column("invited_by", sa.UUID(as_uuid=False), nullable=False),
            sa.Column("expires_at", sa.DateTime(), nullable=False),
            sa.Column("accepted", sa.Boolean(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(["invited_by"], ["users.id"], ),
            sa.ForeignKeyConstraint(["org_id"], ["organizations.id"], ),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("token"),
        )
        op.create_index("ix_org_invites_org_id", "org_invites", ["org_id"], unique=False)

    if "org_members" not in existing:
        op.create_table(
            "org_members",
            sa.Column("id", sa.UUID(as_uuid=False), nullable=False),
            sa.Column("org_id", sa.UUID(as_uuid=False), nullable=False),
            sa.Column("user_id", sa.UUID(as_uuid=False), nullable=False),
            sa.Column("role", sa.String(length=20), nullable=True),
            sa.Column("invited_by", sa.UUID(as_uuid=False), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(["invited_by"], ["users.id"], ),
            sa.ForeignKeyConstraint(["org_id"], ["organizations.id"], ),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_org_members_org_id", "org_members", ["org_id"], unique=False)
        op.create_index("ix_org_members_user_id", "org_members", ["user_id"], unique=False)

    if "password_reset_tokens" not in existing:
        op.create_table(
            "password_reset_tokens",
            sa.Column("id", sa.UUID(as_uuid=False), nullable=False),
            sa.Column("user_id", sa.UUID(as_uuid=False), nullable=False),
            sa.Column("token_hash", sa.String(length=128), nullable=False),
            sa.Column("expires_at", sa.DateTime(), nullable=False),
            sa.Column("used_at", sa.DateTime(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_password_reset_tokens_expires_at", "password_reset_tokens", ["expires_at"], unique=False)
        op.create_index("ix_password_reset_tokens_token_hash", "password_reset_tokens", ["token_hash"], unique=True)
        op.create_index("ix_password_reset_tokens_user_id", "password_reset_tokens", ["user_id"], unique=False)

    if "policies" not in existing:
        op.create_table(
            "policies",
            sa.Column("id", sa.UUID(as_uuid=False), nullable=False),
            sa.Column("org_id", sa.UUID(as_uuid=False), nullable=False),
            sa.Column("created_by", sa.UUID(as_uuid=False), nullable=False),
            sa.Column("name", sa.String(length=255), nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("policy_type", sa.String(length=50), nullable=False),
            sa.Column("rules", sa.JSON(), nullable=False),
            sa.Column("severity", sa.String(length=20), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(["created_by"], ["users.id"], ),
            sa.ForeignKeyConstraint(["org_id"], ["organizations.id"], ),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_policies_org_id", "policies", ["org_id"], unique=False)

    if "reports" not in existing:
        op.create_table(
            "reports",
            sa.Column("id", sa.UUID(as_uuid=False), nullable=False),
            sa.Column("org_id", sa.UUID(as_uuid=False), nullable=False),
            sa.Column("created_by", sa.UUID(as_uuid=False), nullable=False),
            sa.Column("title", sa.String(length=255), nullable=False),
            sa.Column("report_type", sa.String(length=50), nullable=False),
            sa.Column("framework", sa.String(length=100), nullable=True),
            sa.Column("format", sa.String(length=20), nullable=True),
            sa.Column("file_path", sa.String(length=500), nullable=True),
            sa.Column("file_size", sa.Integer(), nullable=True),
            sa.Column("status", sa.String(length=20), nullable=True),
            sa.Column("schedule", sa.String(length=50), nullable=True),
            sa.Column("last_generated_at", sa.DateTime(), nullable=True),
            sa.Column("next_scheduled_at", sa.DateTime(), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(["created_by"], ["users.id"], ),
            sa.ForeignKeyConstraint(["org_id"], ["organizations.id"], ),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_reports_org_id", "reports", ["org_id"], unique=False)

    if "scans" not in existing:
        op.create_table(
            "scans",
            sa.Column("id", sa.UUID(as_uuid=False), nullable=False),
            sa.Column("device_id", sa.UUID(as_uuid=False), nullable=False),
            sa.Column("scan_timestamp", sa.DateTime(), nullable=True),
            sa.Column("total_checks", sa.Integer(), nullable=True),
            sa.Column("passed_checks", sa.Integer(), nullable=True),
            sa.Column("failed_checks", sa.Integer(), nullable=True),
            sa.Column("warned_checks", sa.Integer(), nullable=True),
            sa.Column("skipped_checks", sa.Integer(), nullable=True),
            sa.Column("compliance_score", sa.Float(), nullable=True),
            sa.Column("score", sa.Float(), nullable=True),
            sa.Column("passed", sa.Integer(), nullable=True),
            sa.Column("failed", sa.Integer(), nullable=True),
            sa.Column("warnings", sa.Integer(), nullable=True),
            sa.Column("framework", sa.String(length=100), nullable=True),
            sa.Column("duration_seconds", sa.Integer(), nullable=True),
            sa.Column("agent_version", sa.String(length=20), nullable=True),
            sa.Column("status", sa.String(length=20), nullable=True),
            sa.Column("error_message", sa.Text(), nullable=True),
            sa.Column("critical_count", sa.Integer(), nullable=True),
            sa.Column("high_count", sa.Integer(), nullable=True),
            sa.Column("medium_count", sa.Integer(), nullable=True),
            sa.Column("low_count", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(["device_id"], ["devices.id"], ),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("idx_scan_created", "scans", ["created_at"], unique=False)
        op.create_index("idx_scan_device_timestamp", "scans", ["device_id", "scan_timestamp"], unique=False)
        op.create_index("ix_scans_created_at", "scans", ["created_at"], unique=False)
        op.create_index("ix_scans_device_id", "scans", ["device_id"], unique=False)
        op.create_index("ix_scans_scan_timestamp", "scans", ["scan_timestamp"], unique=False)

    if "scan_checks" not in existing:
        op.create_table(
            "scan_checks",
            sa.Column("id", sa.UUID(as_uuid=False), nullable=False),
            sa.Column("scan_id", sa.UUID(as_uuid=False), nullable=False),
            sa.Column("check_id", sa.String(length=50), nullable=False),
            sa.Column("title", sa.String(length=255), nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("status", sa.String(length=20), nullable=True),
            sa.Column("severity", sa.String(length=20), nullable=True),
            sa.Column("remediation", sa.Text(), nullable=True),
            sa.Column("actual_value", sa.String(length=500), nullable=True),
            sa.Column("expected_value", sa.String(length=500), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(["scan_id"], ["scans.id"], ),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_scan_checks_scan_id", "scan_checks", ["scan_id"], unique=False)


def downgrade() -> None:
    for name in reversed(TABLES):
        op.drop_table(name)
