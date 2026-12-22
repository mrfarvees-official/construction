"""Make worklocations belong to customers."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008_worklocation_customer"
down_revision: str | None = "0007_customers_projects"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("worklocations", sa.Column("customer_id", sa.Integer(), nullable=True))
    bind = op.get_bind()
    worklocations = sa.table(
        "worklocations",
        sa.column("id", sa.Integer()),
        sa.column("tenant_id", sa.Integer()),
        sa.column("customer_id", sa.Integer()),
    )
    projects = sa.table(
        "projects",
        sa.column("worklocation_id", sa.Integer()),
        sa.column("customer_id", sa.Integer()),
    )
    customers = sa.table(
        "customers",
        sa.column("id", sa.Integer()),
        sa.column("tenant_id", sa.Integer()),
        sa.column("full_name", sa.String(200)),
        sa.column("contact", sa.String(200)),
        sa.column("address_line1", sa.String(300)),
        sa.column("address_line2", sa.String(300)),
        sa.column("address_line3", sa.String(300)),
    )
    for location in bind.execute(sa.select(worklocations.c.id, worklocations.c.tenant_id)):
        existing_customer_ids = bind.execute(
            sa.select(projects.c.customer_id)
            .where(projects.c.worklocation_id == location.id)
            .distinct()
        ).scalars().all()
        if len({value for value in existing_customer_ids if value is not None}) > 1:
            raise RuntimeError(
                "A worklocation is linked to projects for multiple customers. "
                "Resolve those project customer links before applying this migration."
            )
        customer_id = next(
            (value for value in existing_customer_ids if value is not None), None
        )
        if customer_id is None:
            placeholder_name = f"Unassigned worklocation owner #{location.id}"
            bind.execute(
                sa.insert(customers).values(
                    tenant_id=location.tenant_id,
                    full_name=placeholder_name,
                    contact="Not provided",
                    address_line1="",
                    address_line2="",
                    address_line3="",
                )
            )
            customer_id = bind.execute(
                sa.select(customers.c.id).where(
                    customers.c.tenant_id == location.tenant_id,
                    customers.c.full_name == placeholder_name,
                )
            ).scalar_one()
        bind.execute(
            sa.update(worklocations)
            .where(worklocations.c.id == location.id)
            .values(customer_id=customer_id)
        )

    with op.batch_alter_table("worklocations") as batch:
        batch.alter_column("customer_id", existing_type=sa.Integer(), nullable=False)
        batch.create_foreign_key(
            "fk_worklocations_customer_id_customers", "customers", ["customer_id"], ["id"]
        )
    with op.batch_alter_table("projects") as batch:
        batch.drop_constraint("fk_projects_customer_id_customers", type_="foreignkey")
        batch.drop_column("customer_id")


def downgrade() -> None:
    op.add_column("projects", sa.Column("customer_id", sa.Integer(), nullable=True))
    bind = op.get_bind()
    projects = sa.table(
        "projects",
        sa.column("worklocation_id", sa.Integer()),
        sa.column("customer_id", sa.Integer()),
    )
    worklocations = sa.table(
        "worklocations",
        sa.column("id", sa.Integer()),
        sa.column("customer_id", sa.Integer()),
    )
    bind.execute(
        sa.update(projects).values(
            customer_id=sa.select(worklocations.c.customer_id)
            .where(worklocations.c.id == projects.c.worklocation_id)
            .scalar_subquery()
        )
    )
    with op.batch_alter_table("projects") as batch:
        batch.alter_column("customer_id", existing_type=sa.Integer(), nullable=False)
        batch.create_foreign_key(
            "fk_projects_customer_id_customers", "customers", ["customer_id"], ["id"]
        )
    with op.batch_alter_table("worklocations") as batch:
        batch.drop_constraint("fk_worklocations_customer_id_customers", type_="foreignkey")
        batch.drop_column("customer_id")
