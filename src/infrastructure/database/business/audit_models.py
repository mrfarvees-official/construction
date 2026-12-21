"""Portable database models for feature and action audit logging."""

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column
from src.infrastructure.database.business.base import BusinessBase


class Resource(BusinessBase):
    """A reusable feature/resource catalog entry."""

    __tablename__ = "resources"
    __table_args__ = (
        UniqueConstraint("tenant_id", "resource_key", name="uq_resources_tenant_key"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), nullable=False)
    resource_key: Mapped[str] = mapped_column(String(100), nullable=False)
    display_name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Action(BusinessBase):
    """A reusable operation catalog entry such as create, import, or print."""

    __tablename__ = "actions"
    __table_args__ = (
        UniqueConstraint("tenant_id", "action_key", name="uq_actions_tenant_key"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), nullable=False)
    action_key: Mapped[str] = mapped_column(String(40), nullable=False)
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class AuditLog(BusinessBase):
    """One immutable result for one feature action on one resource record."""

    __tablename__ = "audit_logs"
    __table_args__ = (
        CheckConstraint("outcome IN ('success', 'failure')", name="ck_audit_logs_outcome"),
        Index("ix_audit_logs_occurred_at", "occurred_at"),
        Index("ix_audit_logs_resource_record", "resource_id", "record_id"),
        Index("ix_audit_logs_action_outcome", "action_id", "outcome"),
        Index("ix_audit_logs_tenant_id", "tenant_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), nullable=False)
    resource_id: Mapped[int] = mapped_column(
        ForeignKey("resources.id"),
        nullable=False,
    )
    action_id: Mapped[int] = mapped_column(
        ForeignKey("actions.id"),
        nullable=False,
    )
    record_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    actor_id: Mapped[str | None] = mapped_column(String(150), nullable=True)
    outcome: Mapped[str] = mapped_column(String(16), nullable=False)
    occurred_at: Mapped[str] = mapped_column(String(40), nullable=False)
    before_state: Mapped[str | None] = mapped_column(Text, nullable=True)
    after_state: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_type: Mapped[str | None] = mapped_column(String(150), nullable=True)
    error_summary: Mapped[str | None] = mapped_column(String(255), nullable=True)
    correlation_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
