"""Configurable validation rules for business data fields."""

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from src.infrastructure.database.business.base import BusinessBase


class VerificationRule(BusinessBase):
    __tablename__ = "verifications"
    __table_args__ = (
        CheckConstraint(
            "rule_type IN ('required', 'regex', 'email', 'url', 'min_length', "
            "'max_length', 'one_of', 'number_min', 'number_max', 'integer')",
            name="ck_verifications_rule_type",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), nullable=False)
    resource_key: Mapped[str] = mapped_column(String(100), nullable=False)
    field_key: Mapped[str] = mapped_column(String(100), nullable=False)
    rule_type: Mapped[str] = mapped_column(String(30), nullable=False)
    rule_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    failure_message: Mapped[str] = mapped_column(String(255), nullable=False)
    enforced: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
