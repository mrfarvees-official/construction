"""Add PBAC policies, subjects, conditions, and user role assignments."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b43ad17f2c90"
down_revision: str | None = "c79147931fe5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "subjects",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("subject_type", sa.String(30), nullable=False),
        sa.Column("subject_key", sa.String(100), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_subjects"),
        sa.UniqueConstraint("subject_type", "subject_key", name="uq_subjects_key"),
    )
    op.create_table(
        "policies",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("subject_id", sa.Integer(), nullable=False),
        sa.Column("resource_key", sa.String(100), nullable=False),
        sa.Column("action_key", sa.String(40), nullable=False),
        sa.Column("effect", sa.String(10), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.CheckConstraint("effect IN ('allow', 'deny')", name="ck_policies_effect"),
        sa.ForeignKeyConstraint(["subject_id"], ["subjects.id"], name="fk_policies_subject_id_subjects"),
        sa.PrimaryKeyConstraint("id", name="pk_policies"),
    )
    op.create_table(
        "conditions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("policy_id", sa.Integer(), nullable=False),
        sa.Column("language", sa.String(30), nullable=False),
        sa.Column("expression", sa.Text(), nullable=False),
        sa.CheckConstraint("language = 'cel'", name="ck_conditions_language"),
        sa.ForeignKeyConstraint(["policy_id"], ["policies.id"], name="fk_conditions_policy_id_policies"),
        sa.PrimaryKeyConstraint("id", name="pk_conditions"),
    )
    op.create_table(
        "user_roles",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("role_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_user_roles_user_id_users"),
        sa.ForeignKeyConstraint(["role_id"], ["subjects.id"], name="fk_user_roles_role_id_subjects"),
        sa.PrimaryKeyConstraint("id", name="pk_user_roles"),
        sa.UniqueConstraint("user_id", "role_id", name="uq_user_roles_assignment"),
    )
    subjects = sa.table(
        "subjects",
        sa.column("subject_type", sa.String(30)),
        sa.column("subject_key", sa.String(100)),
        sa.column("enabled", sa.Boolean()),
    )
    for role in ("system_developer", "admin"):
        op.execute(sa.insert(subjects).values(subject_type="role", subject_key=role, enabled=True))
    policies = sa.table(
        "policies",
        sa.column("subject_id", sa.Integer()),
        sa.column("resource_key", sa.String(100)),
        sa.column("action_key", sa.String(40)),
        sa.column("effect", sa.String(10)),
        sa.column("enabled", sa.Boolean()),
    )
    for role in ("system_developer", "admin"):
        subject_table = sa.table(
            "subjects",
            sa.column("id", sa.Integer()),
            sa.column("subject_type", sa.String(30)),
            sa.column("subject_key", sa.String(100)),
        )
        subject_id = op.get_bind().execute(
            sa.select(subject_table.c.id).where(
                subject_table.c.subject_type == "role",
                subject_table.c.subject_key == role,
            )
        ).scalar_one()
        op.execute(
            sa.insert(policies).values(
                subject_id=subject_id,
                resource_key="*",
                action_key="*",
                effect="allow",
                enabled=True,
            )
        )

    user_table = sa.table("users", sa.column("id", sa.Integer()))
    user_role_table = sa.table(
        "user_roles",
        sa.column("user_id", sa.Integer()),
        sa.column("role_id", sa.Integer()),
    )
    existing_user_ids = op.get_bind().execute(sa.select(user_table.c.id)).scalars().all()
    admin_subject_id = op.get_bind().execute(
        sa.select(subject_table.c.id).where(
            subject_table.c.subject_type == "role", subject_table.c.subject_key == "admin"
        )
    ).scalar_one()
    if existing_user_ids:
        op.execute(
            sa.insert(user_role_table).values(
                user_id=min(existing_user_ids), role_id=admin_subject_id
            )
        )


def downgrade() -> None:
    op.drop_table("user_roles")
    op.drop_table("conditions")
    op.drop_table("policies")
    op.drop_table("subjects")
