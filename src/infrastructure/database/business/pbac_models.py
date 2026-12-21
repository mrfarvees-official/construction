"""Portable policy based access control models."""

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from src.infrastructure.database.business.base import BusinessBase


class Subject(BusinessBase):
    __tablename__ = "subjects"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "subject_type", "subject_key", name="uq_subjects_tenant_key"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), nullable=False)
    subject_type: Mapped[str] = mapped_column(String(30), nullable=False)
    subject_key: Mapped[str] = mapped_column(String(100), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Policy(BusinessBase):
    __tablename__ = "policies"
    __table_args__ = (CheckConstraint("effect IN ('allow', 'deny')", name="ck_policies_effect"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), nullable=False)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id"), nullable=False)
    resource_key: Mapped[str] = mapped_column(String(100), nullable=False, default="*")
    action_key: Mapped[str] = mapped_column(String(40), nullable=False, default="*")
    effect: Mapped[str] = mapped_column(String(10), nullable=False, default="allow")
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Condition(BusinessBase):
    __tablename__ = "conditions"
    __table_args__ = (CheckConstraint("language = 'cel'", name="ck_conditions_language"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), nullable=False)
    policy_id: Mapped[int] = mapped_column(ForeignKey("policies.id"), nullable=False)
    language: Mapped[str] = mapped_column(String(30), nullable=False, default="cel")
    expression: Mapped[str] = mapped_column(Text, nullable=False)


class UserRole(BusinessBase):
    __tablename__ = "user_roles"
    __table_args__ = (UniqueConstraint("user_id", "role_id", name="uq_user_roles_assignment"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    role_id: Mapped[int] = mapped_column(ForeignKey("subjects.id"), nullable=False)
