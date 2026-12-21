"""Create configurable business field verification rules."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_verifications"
down_revision: str | None = "0004_company_profile"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "verifications",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("resource_key", sa.String(length=100), nullable=False),
        sa.Column("field_key", sa.String(length=100), nullable=False),
        sa.Column("rule_type", sa.String(length=30), nullable=False),
        sa.Column("rule_value", sa.Text(), nullable=True),
        sa.Column("failure_message", sa.String(length=255), nullable=False),
        sa.Column("enforced", sa.Boolean(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.CheckConstraint(
            "rule_type IN ('required', 'regex', 'email', 'url', 'min_length', "
            "'max_length', 'one_of', 'number_min', 'number_max', 'integer')",
            name="ck_verifications_rule_type",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_verifications"),
    )
    op.create_index(
        "ix_verifications_resource_field",
        "verifications",
        ["resource_key", "field_key"],
    )


def downgrade() -> None:
    op.drop_index("ix_verifications_resource_field", table_name="verifications")
    op.drop_table("verifications")
