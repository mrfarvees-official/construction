"""Tenant registry for company-owned business data."""

from sqlalchemy import Boolean, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from src.infrastructure.database.business.base import BusinessBase


class Tenant(BusinessBase):
    __tablename__ = "tenants"
    __table_args__ = (
        UniqueConstraint("tenant_key", name="uq_tenants_key"),
        UniqueConstraint("registration_number", name="uq_tenants_registration_number"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_key: Mapped[str] = mapped_column(String(64), nullable=False)
    company_name: Mapped[str] = mapped_column(String(200), nullable=False)
    registration_number: Mapped[str] = mapped_column(String(100), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[str] = mapped_column(String(40), nullable=False)
