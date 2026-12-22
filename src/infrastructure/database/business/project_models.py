"""Customer, worklocation, and project records."""

from sqlalchemy import CheckConstraint, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from src.infrastructure.database.business.base import BusinessBase


class Customer(BusinessBase):
    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), nullable=False)
    contact: Mapped[str] = mapped_column(String(200), nullable=False)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    address_line1: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    address_line2: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    address_line3: Mapped[str] = mapped_column(String(300), nullable=False, default="")


class Worklocation(BusinessBase):
    __tablename__ = "worklocations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), nullable=False)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), nullable=False)
    coordinates: Mapped[str | None] = mapped_column(String(200), nullable=True)
    address_line1: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    address_line2: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    address_line3: Mapped[str] = mapped_column(String(300), nullable=False, default="")


class Project(BusinessBase):
    __tablename__ = "projects"
    __table_args__ = (
        CheckConstraint("project_type IN ('new_construction', 'renovation')", name="ck_projects_type"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), nullable=False)
    worklocation_id: Mapped[int] = mapped_column(ForeignKey("worklocations.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    project_type: Mapped[str] = mapped_column(String(30), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
