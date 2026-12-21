"""create user accounts

Revision ID: c79147931fe5
Revises: 0001_audit_logs
Create Date: 2026-12-20 20:25:56.690319
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c79147931fe5"
down_revision: str | None = "0001_audit_logs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("full_name", sa.String(length=150), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.String(length=40), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email", name="uq_users_email"),
    )
    actions = sa.table(
        "actions",
        sa.column("action_key", sa.String(length=40)),
        sa.column("display_name", sa.String(length=100)),
        sa.column("enabled", sa.Boolean()),
    )
    login_exists = sa.select(1).select_from(actions).where(actions.c.action_key == "login")
    op.execute(
        sa.insert(actions).from_select(
            ["action_key", "display_name", "enabled"],
            sa.select(
                sa.literal("login", type_=sa.String(length=40)),
                sa.literal("Login", type_=sa.String(length=100)),
                sa.true(),
            ).where(~sa.exists(login_exists)),
        )
    )


def downgrade() -> None:
    op.drop_table("users")
    # Keep the login action because immutable audit log rows may reference it.
