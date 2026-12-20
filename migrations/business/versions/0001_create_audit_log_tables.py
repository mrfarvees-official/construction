"""Create portable feature audit log tables."""

import sqlalchemy as sa
from alembic import op

revision = "0001_audit_logs"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "resources",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("resource_key", sa.String(length=100), nullable=False),
        sa.Column("display_name", sa.String(length=150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_resources"),
        sa.UniqueConstraint("resource_key", name="uq_resources_key"),
    )
    op.create_table(
        "actions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("action_key", sa.String(length=40), nullable=False),
        sa.Column("display_name", sa.String(length=100), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_actions"),
        sa.UniqueConstraint("action_key", name="uq_actions_key"),
    )
    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("resource_id", sa.Integer(), nullable=False),
        sa.Column("action_id", sa.Integer(), nullable=False),
        sa.Column("record_id", sa.String(length=255), nullable=True),
        sa.Column("actor_id", sa.String(length=150), nullable=True),
        sa.Column("outcome", sa.String(length=16), nullable=False),
        sa.Column("occurred_at", sa.String(length=40), nullable=False),
        sa.Column("before_state", sa.Text(), nullable=True),
        sa.Column("after_state", sa.Text(), nullable=True),
        sa.Column("metadata_json", sa.Text(), nullable=True),
        sa.Column("error_type", sa.String(length=150), nullable=True),
        sa.Column("error_summary", sa.String(length=255), nullable=True),
        sa.Column("correlation_id", sa.String(length=100), nullable=True),
        sa.CheckConstraint(
            "outcome IN ('success', 'failure')",
            name="ck_audit_logs_outcome",
        ),
        sa.ForeignKeyConstraint(
            ["action_id"], ["actions.id"], name="fk_audit_logs_action_id_actions"
        ),
        sa.ForeignKeyConstraint(
            ["resource_id"],
            ["resources.id"],
            name="fk_audit_logs_resource_id_resources",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_audit_logs"),
    )
    op.create_index("ix_audit_logs_occurred_at", "audit_logs", ["occurred_at"])
    op.create_index(
        "ix_audit_logs_resource_record",
        "audit_logs",
        ["resource_id", "record_id"],
    )
    op.create_index(
        "ix_audit_logs_action_outcome",
        "audit_logs",
        ["action_id", "outcome"],
    )


def downgrade() -> None:
    op.drop_index("ix_audit_logs_action_outcome", table_name="audit_logs")
    op.drop_index("ix_audit_logs_resource_record", table_name="audit_logs")
    op.drop_index("ix_audit_logs_occurred_at", table_name="audit_logs")
    op.drop_table("audit_logs")
    op.drop_table("actions")
    op.drop_table("resources")
