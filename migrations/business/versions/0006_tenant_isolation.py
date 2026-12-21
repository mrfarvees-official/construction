"""Add tenant ownership to every business table and isolate legacy data."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_tenant_isolation"
down_revision: str | None = "0005_verifications"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLES = (
    "resources", "actions", "audit_logs", "users", "subjects", "policies",
    "conditions", "user_roles", "company_profiles", "verifications",
)


def upgrade() -> None:
    bind = op.get_bind()
    if not sa.inspect(bind).has_table("tenants"):
        op.create_table(
            "tenants",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("tenant_key", sa.String(64), nullable=False),
            sa.Column("company_name", sa.String(200), nullable=False),
            sa.Column("registration_number", sa.String(100), nullable=False),
            sa.Column("enabled", sa.Boolean(), nullable=False),
            sa.Column("created_at", sa.String(40), nullable=False),
            sa.PrimaryKeyConstraint("id", name="pk_tenants"),
            sa.UniqueConstraint("tenant_key", name="uq_tenants_key"),
            sa.UniqueConstraint("registration_number", name="uq_tenants_registration_number"),
        )
    tenants = sa.table(
        "tenants", sa.column("id", sa.Integer()), sa.column("tenant_key", sa.String()),
        sa.column("company_name", sa.String()), sa.column("registration_number", sa.String()),
        sa.column("enabled", sa.Boolean()), sa.column("created_at", sa.String()),
    )
    for key, company, registration in (
        ("system", "System", "__system__"),
        ("legacy", "Legacy company", "__legacy__"),
    ):
        exists = bind.execute(
            sa.select(tenants.c.id).where(tenants.c.tenant_key == key)
        ).first()
        if not exists:
            bind.execute(sa.insert(tenants).values(
                tenant_key=key,
                company_name=company,
                registration_number=registration,
                enabled=True,
                created_at="1970-01-01T00:00:00+00:00",
            ))
    legacy_id = bind.execute(sa.select(tenants.c.id).where(tenants.c.tenant_key == "legacy")).scalar_one()
    profile = sa.table(
        "company_profiles",
        sa.column("profile_key", sa.String(length=20)),
        sa.column("registration_number", sa.String(length=100)),
    )
    old_registration = bind.execute(
        sa.select(profile.c.registration_number).where(profile.c.profile_key == "primary")
    ).scalar_one_or_none()
    if old_registration and old_registration.strip():
        bind.execute(
            sa.update(tenants).where(tenants.c.id == legacy_id).values(
                registration_number=old_registration.strip().casefold()
            )
        )
    for table in _TABLES:
        with op.batch_alter_table(table) as batch:
            batch.add_column(sa.Column("tenant_id", sa.Integer(), nullable=True))
        op.get_bind().execute(sa.text(f"UPDATE {table} SET tenant_id = :tenant_id").bindparams(tenant_id=legacy_id))
        with op.batch_alter_table(table) as batch:
            batch.alter_column("tenant_id", existing_type=sa.Integer(), nullable=False)
            batch.create_foreign_key(f"fk_{table}_tenant_id_tenants", "tenants", ["tenant_id"], ["id"])

    with op.batch_alter_table("resources") as batch:
        batch.drop_constraint("uq_resources_key", type_="unique")
        batch.create_unique_constraint("uq_resources_tenant_key", ["tenant_id", "resource_key"])
    with op.batch_alter_table("actions") as batch:
        batch.drop_constraint("uq_actions_key", type_="unique")
        batch.create_unique_constraint("uq_actions_tenant_key", ["tenant_id", "action_key"])
    with op.batch_alter_table("subjects") as batch:
        batch.drop_constraint("uq_subjects_key", type_="unique")
        batch.create_unique_constraint("uq_subjects_tenant_key", ["tenant_id", "subject_type", "subject_key"])
    with op.batch_alter_table("company_profiles") as batch:
        batch.drop_constraint("uq_company_profiles_key", type_="unique")
        batch.create_unique_constraint("uq_company_profiles_tenant_key", ["tenant_id", "profile_key"])
    op.create_index("ix_audit_logs_tenant_id", "audit_logs", ["tenant_id"])


def downgrade() -> None:
    op.drop_index("ix_audit_logs_tenant_id", table_name="audit_logs")
    for table, name in (
        ("resources", "uq_resources_tenant_key"),
        ("actions", "uq_actions_tenant_key"),
        ("subjects", "uq_subjects_tenant_key"),
        ("company_profiles", "uq_company_profiles_tenant_key"),
    ):
        with op.batch_alter_table(table) as batch:
            batch.drop_constraint(name, type_="unique")
    for table in reversed(_TABLES):
        with op.batch_alter_table(table) as batch:
            batch.drop_constraint(f"fk_{table}_tenant_id_tenants", type_="foreignkey")
            batch.drop_column("tenant_id")
    op.drop_table("tenants")
