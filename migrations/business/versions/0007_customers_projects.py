"""Create tenant scoped customers, worklocations, and projects."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_customers_projects"
down_revision: str | None = "0006_tenant_isolation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "customers",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("tenant_id", sa.Integer(), nullable=False),
        sa.Column("contact", sa.String(200), nullable=False),
        sa.Column("full_name", sa.String(200), nullable=False),
        sa.Column("address_line1", sa.String(300), nullable=False),
        sa.Column("address_line2", sa.String(300), nullable=False),
        sa.Column("address_line3", sa.String(300), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], name="fk_customers_tenant_id_tenants"),
        sa.PrimaryKeyConstraint("id", name="pk_customers"),
    )
    op.create_table(
        "worklocations",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("tenant_id", sa.Integer(), nullable=False),
        sa.Column("coordinates", sa.String(200), nullable=True),
        sa.Column("address_line1", sa.String(300), nullable=False),
        sa.Column("address_line2", sa.String(300), nullable=False),
        sa.Column("address_line3", sa.String(300), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], name="fk_worklocations_tenant_id_tenants"),
        sa.PrimaryKeyConstraint("id", name="pk_worklocations"),
    )
    op.create_table(
        "projects",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("tenant_id", sa.Integer(), nullable=False),
        sa.Column("customer_id", sa.Integer(), nullable=False),
        sa.Column("worklocation_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("project_type", sa.String(30), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.CheckConstraint("project_type IN ('new_construction', 'renovation')", name="ck_projects_type"),
        sa.ForeignKeyConstraint(["customer_id"], ["customers.id"], name="fk_projects_customer_id_customers"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], name="fk_projects_tenant_id_tenants"),
        sa.ForeignKeyConstraint(["worklocation_id"], ["worklocations.id"], name="fk_projects_worklocation_id_worklocations"),
        sa.PrimaryKeyConstraint("id", name="pk_projects"),
    )
    bind = op.get_bind()
    tenants = bind.execute(sa.text("SELECT id FROM tenants")).scalars().all()
    names = (("customers", "Customers"), ("worklocations", "Worklocations"), ("projects", "Projects"))
    for tenant_id in tenants:
        for key, display in names:
            exists = bind.execute(sa.text("SELECT id FROM resources WHERE tenant_id = :tenant AND resource_key = :key").bindparams(tenant=tenant_id, key=key)).first()
            if not exists:
                bind.execute(sa.text("INSERT INTO resources (tenant_id, resource_key, display_name, enabled) VALUES (:tenant, :key, :display, :enabled)").bindparams(tenant=tenant_id, key=key, display=display, enabled=True))


def downgrade() -> None:
    op.drop_table("projects")
    op.drop_table("worklocations")
    op.drop_table("customers")
