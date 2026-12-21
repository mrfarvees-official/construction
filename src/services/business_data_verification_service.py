"""Apply configurable field verification rules to business data inputs."""

from __future__ import annotations

import json
import logging
import re
from decimal import Decimal, InvalidOperation
from typing import TYPE_CHECKING, Any
from urllib.parse import urlparse

from src.services.audit_log_service import AuditLogService
from src.services.authorization_service import AuthorizationService
from src.services.data_controller import DataController

if TYPE_CHECKING:
    from src.services.auth_service import AuthenticatedUser

logger = logging.getLogger(__name__)

RULE_TYPES = {
    "required",
    "regex",
    "email",
    "url",
    "min_length",
    "max_length",
    "one_of",
    "number_min",
    "number_max",
    "integer",
}
_ADMIN_ROLES = frozenset({"admin", "system_developer"})
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_TRANSIENT_FIELDS = {"users": frozenset({"password"})}


class BusinessDataValidationError(ValueError):
    """One or more enforced business data checks failed."""

    def __init__(self, messages: list[str]) -> None:
        self.messages = tuple(messages)
        super().__init__("\n".join(messages))


class BusinessDataVerificationService:
    """Validate create/update inputs and manage administrator-defined rules."""

    def __init__(
        self,
        data: DataController,
        audit: AuditLogService | None = None,
        authorization: AuthorizationService | None = None,
    ) -> None:
        self.data = data
        self.audit = audit
        self.authorization = authorization

    def validate(
        self,
        resource: str,
        values: dict[str, Any],
        *,
        operation: str,
    ) -> list[str]:
        """Always evaluate matching rules; only enforced failures block the write."""
        rules = self.data.list("verifications", {"resource_key": resource})
        failures: list[tuple[dict[str, Any], str]] = []
        for rule in rules:
            if not rule.get("enabled", True):
                continue
            field = rule["field_key"]
            if operation != "create" and field not in values:
                continue
            if (
                operation == "create"
                and field not in values
                and field in _TRANSIENT_FIELDS.get(resource, frozenset())
            ):
                continue
            value = values.get(field)
            try:
                passed = self._check(rule["rule_type"], rule.get("rule_value"), value)
            except Exception:
                # A malformed stored rule never permits an unchecked value.
                passed = False
            if not passed:
                message = rule.get("failure_message") or f"{field} did not pass verification."
                failures.append((rule, message))

        enforced = [message for rule, message in failures if rule.get("enforced", True)]
        advisory = [message for rule, message in failures if not rule.get("enforced", True)]
        for message in advisory:
            logger.warning("Non-enforced business data verification: %s", message)
        if enforced:
            raise BusinessDataValidationError(enforced)
        return advisory

    def list_rules(self, actor: AuthenticatedUser) -> list[dict[str, Any]]:
        self._require_manager(actor, "view")
        return self.data.list("verifications")

    def save_rule(
        self,
        actor: AuthenticatedUser,
        *,
        resource_key: str,
        field_key: str,
        rule_type: str,
        rule_value: str | None,
        failure_message: str,
        enforced: bool,
        enabled: bool,
        rule_id: int | None = None,
    ) -> dict[str, Any]:
        values = self._validate_rule(
            resource_key,
            field_key,
            rule_type,
            rule_value,
            failure_message,
            enforced,
            enabled,
        )
        action = "update" if rule_id is not None else "create"
        if self.audit is None:
            raise RuntimeError("Verification rule management requires audit logging.")
        with self.audit.track(
            resource="verifications",
            action=action,
            record_id=rule_id,
            actor_id=actor.id,
            metadata={"resource": resource_key, "field": field_key, "rule_type": rule_type},
        ) as event:
            self._require_manager(actor, action)
            if rule_id is None:
                record = self.data.create("verifications", values)
            else:
                before = self.data.get("verifications", rule_id)
                if before is None:
                    raise ValueError("The selected verification rule no longer exists.")
                event.before = self._snapshot(before)
                record = self.data.update("verifications", rule_id, values)
                if record is None:
                    raise ValueError("The verification rule could not be updated.")
            event.record_id = str(record["id"])
            event.after = self._snapshot(record)
        return record

    def delete_rule(self, actor: AuthenticatedUser, rule_id: int) -> None:
        if self.audit is None:
            raise RuntimeError("Verification rule management requires audit logging.")
        with self.audit.track(
            resource="verifications", action="delete", record_id=rule_id, actor_id=actor.id
        ) as event:
            self._require_manager(actor, "delete")
            before = self.data.get("verifications", rule_id)
            if before is None:
                raise ValueError("The selected verification rule no longer exists.")
            event.before = self._snapshot(before)
            if not self.data.delete("verifications", rule_id):
                raise ValueError("The verification rule could not be deleted.")
            event.after = {"id": rule_id, "deleted": True}

    def _require_manager(self, actor: AuthenticatedUser, action: str) -> None:
        if (
            not set(actor.roles).intersection(_ADMIN_ROLES)
            or self.authorization is None
            or not self.authorization.can(
                actor.roles, "verifications", action, user_id=actor.id
            )
        ):
            raise PermissionError("Verification settings are unavailable.")

    @staticmethod
    def _validate_rule(
        resource_key: str,
        field_key: str,
        rule_type: str,
        rule_value: str | None,
        failure_message: str,
        enforced: bool,
        enabled: bool,
    ) -> dict[str, Any]:
        resource_key = resource_key.strip()
        field_key = field_key.strip()
        failure_message = failure_message.strip()
        rule_value = rule_value.strip() if rule_value is not None else None
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,99}", resource_key):
            raise ValueError("Choose a valid business data area.")
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,99}", field_key):
            raise ValueError("Enter a valid field name using lowercase letters and underscores.")
        if rule_type not in RULE_TYPES:
            raise ValueError("Choose a supported verification type.")
        if not failure_message or len(failure_message) > 255:
            raise ValueError("Enter a failure message of 1 to 255 characters.")
        if rule_type in {"regex", "min_length", "max_length", "one_of", "number_min", "number_max"} and not rule_value:
            raise ValueError("Enter the value needed by this verification type.")
        if rule_type == "regex":
            if len(rule_value or "") > 512:
                raise ValueError("Regular expressions can contain at most 512 characters.")
            try:
                re.compile(rule_value or "")
            except re.error as exc:
                raise ValueError("Enter a valid regular expression.") from exc
        if rule_type in {"min_length", "max_length"}:
            try:
                if int(rule_value or "") < 0:
                    raise ValueError
            except ValueError as exc:
                raise ValueError("Length must be a whole number of zero or more.") from exc
        if rule_type in {"number_min", "number_max"}:
            try:
                number = Decimal(rule_value or "")
                if not number.is_finite():
                    raise InvalidOperation
            except InvalidOperation as exc:
                raise ValueError("Enter a valid number for this verification.") from exc
        if rule_type == "one_of":
            try:
                options = json.loads(rule_value or "")
            except json.JSONDecodeError:
                options = [item.strip() for item in (rule_value or "").split(",") if item.strip()]
            if not isinstance(options, list) or not options:
                raise ValueError("Enter at least one allowed value.")
            rule_value = json.dumps(options, ensure_ascii=False)
        return {
            "resource_key": resource_key,
            "field_key": field_key,
            "rule_type": rule_type,
            "rule_value": rule_value,
            "failure_message": failure_message,
            "enforced": bool(enforced),
            "enabled": bool(enabled),
        }

    @staticmethod
    def _check(rule_type: str, rule_value: str | None, value: Any) -> bool:
        if rule_type == "required":
            return value is not None and (not isinstance(value, str) or bool(value.strip()))
        if value is None or value == "":
            return True
        text = str(value)
        if rule_type == "regex":
            return re.fullmatch(rule_value or "", text) is not None
        if rule_type == "email":
            return _EMAIL.fullmatch(text) is not None
        if rule_type == "url":
            parsed = urlparse(text)
            return parsed.scheme in {"http", "https"} and bool(parsed.netloc)
        if rule_type == "min_length":
            return len(text) >= int(rule_value or "0")
        if rule_type == "max_length":
            return len(text) <= int(rule_value or "0")
        if rule_type == "one_of":
            options = json.loads(rule_value or "[]")
            return value in options or text in options
        if rule_type == "integer":
            return re.fullmatch(r"[+-]?\d+", text) is not None
        if rule_type == "number_min":
            return Decimal(text) >= Decimal(rule_value or "0")
        if rule_type == "number_max":
            return Decimal(text) <= Decimal(rule_value or "0")
        return False

    @staticmethod
    def _snapshot(record: dict[str, Any]) -> dict[str, Any]:
        return {
            key: record.get(key)
            for key in (
                "id",
                "resource_key",
                "field_key",
                "rule_type",
                "rule_value",
                "failure_message",
                "enforced",
                "enabled",
            )
        }
