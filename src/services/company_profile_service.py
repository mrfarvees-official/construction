"""Read and update company identity information with PBAC and audit logging."""

from __future__ import annotations

import re
from typing import Any

from src.services.audit_log_service import AuditLogService
from src.services.auth_service import AuthenticatedUser
from src.services.authorization_service import AuthorizationService
from src.services.data_controller import DataController

_ADMIN_ROLES = frozenset({"admin", "system_developer"})
_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_PROFILE_FIELDS = (
    "company_name",
    "legal_name",
    "registration_number",
    "tax_identifier",
    "industry",
    "contact_email",
    "phone",
    "website",
    "address_line_1",
    "address_line_2",
    "city",
    "region",
    "postal_code",
    "country",
    "description",
)
_FIELD_LIMITS = {
    "company_name": 200,
    "legal_name": 200,
    "registration_number": 100,
    "tax_identifier": 100,
    "industry": 100,
    "contact_email": 254,
    "phone": 50,
    "website": 255,
    "address_line_1": 200,
    "address_line_2": 200,
    "city": 100,
    "region": 100,
    "postal_code": 30,
    "country": 100,
    "description": 5000,
}


class CompanyProfileService:
    def __init__(
        self,
        data: DataController,
        audit: AuditLogService,
        authorization: AuthorizationService,
    ) -> None:
        self.data = data
        self.audit = audit
        self.authorization = authorization

    def get(self, actor: AuthenticatedUser) -> dict[str, Any]:
        self._require(actor, "view")
        records = self.data.list("company_profiles", {"profile_key": "primary"})
        return records[0] if records else {}

    def save(self, actor: AuthenticatedUser, values: dict[str, str]) -> dict[str, Any]:
        cleaned = self._validate(values)
        tenant = self.data.get("tenants", actor.tenant_id)
        if tenant and cleaned.get("registration_number") and not tenant["registration_number"].startswith("__"):
            if cleaned["registration_number"].strip().casefold() != tenant["registration_number"].casefold():
                raise ValueError("The company registration number is fixed when the account is created.")
        records = self.data.list("company_profiles", {"profile_key": "primary"})
        existing = records[0] if records else None
        action = "update" if existing else "create"
        with self.audit.track(
            resource="company_profiles",
            action=action,
            record_id=existing.get("id") if existing else None,
            actor_id=actor.id,
        ) as event:
            self._require(actor, action)
            if existing:
                event.before = self._snapshot(existing)
                saved = self.data.update("company_profiles", existing["id"], cleaned)
            else:
                saved = self.data.create(
                    "company_profiles", {"profile_key": "primary", **cleaned}
                )
            if saved is None:
                raise ValueError("Company information could not be saved.")
            event.record_id = str(saved["id"])
            event.after = self._snapshot(saved)
        return saved

    def _require(self, actor: AuthenticatedUser, action: str) -> None:
        if not set(actor.roles).intersection(_ADMIN_ROLES) or not self.authorization.can(
            actor.roles, "company_profiles", action, user_id=actor.id
        ):
            raise PermissionError("Company information is unavailable.")

    @staticmethod
    def _validate(values: dict[str, str]) -> dict[str, str | None]:
        result: dict[str, str | None] = {}
        for field in _PROFILE_FIELDS:
            value = values.get(field, "").strip()
            if len(value) > _FIELD_LIMITS[field]:
                raise ValueError(f"{field.replace('_', ' ').title()} is too long.")
            result[field] = value or None
        if not result["company_name"]:
            raise ValueError("Enter the company name.")
        if result["contact_email"] and not _EMAIL_PATTERN.fullmatch(result["contact_email"]):
            raise ValueError("Enter a valid company contact email.")
        return result

    @staticmethod
    def _snapshot(record: dict[str, Any]) -> dict[str, Any]:
        return {field: record.get(field) for field in _PROFILE_FIELDS} | {"id": record.get("id")}
