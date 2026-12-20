
"""Create local application configuration tables."""

from alembic import op
import sqlalchemy as sa


revision = "0001_local_config"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "app_settings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("key", sa.String(150), nullable=False),
        sa.Column("value", sa.JSON(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.UniqueConstraint("key", name="uq_app_settings_key"),
    )
    op.create_index(
        "ix_app_settings_key",
        "app_settings",
        ["key"],
        unique=False,
    )

    op.create_table(
        "connection_profiles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("backend", sa.String(30), nullable=False),
        sa.Column("base_url", sa.String(500), nullable=False),
        sa.Column("credential_ref", sa.String(255), nullable=True),
        sa.Column("verify_tls", sa.Boolean(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.UniqueConstraint(
            "name",
            "backend",
            name="uq_profile_name_backend",
        ),
    )

    op.create_table(
        "operating_config",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("mode", sa.String(30), nullable=False),
        sa.Column("active_profile_id", sa.Integer(), nullable=True),
        sa.Column("configured", sa.Boolean(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["active_profile_id"],
            ["connection_profiles.id"],
            ondelete="SET NULL",
        ),
    )

    op.create_table(
        "host_config",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("bind_host", sa.String(255), nullable=False),
        sa.Column("port", sa.Integer(), nullable=False),
        sa.Column("auto_start", sa.Boolean(), nullable=False),
        sa.Column("discovery_enabled", sa.Boolean(), nullable=False),
        sa.Column("service_name", sa.String(100), nullable=False),
        sa.UniqueConstraint("port", name="uq_host_config_port"),
    )

    op.create_table(
        "client_config",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("auto_reconnect", sa.Boolean(), nullable=False),
        sa.Column("discovery_enabled", sa.Boolean(), nullable=False),
        sa.Column("connection_timeout", sa.Integer(), nullable=False),
        sa.Column("reconnect_interval", sa.Integer(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("client_config")
    op.drop_table("host_config")
    op.drop_table("operating_config")
    op.drop_table("connection_profiles")
    op.drop_index("ix_app_settings_key", table_name="app_settings")
    op.drop_table("app_settings")
