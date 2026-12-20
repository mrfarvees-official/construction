"""Feature-level audit logging with per-record snapshots and outcomes."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from src.services.data_controller import DataController

AUDITABLE_ACTIONS: dict[str, str] = {
    "create": "Create",
    "update": "Update",
    "delete": "Delete",
    "restore": "Restore",
    "login": "Login",
    "print": "Print",
    "import": "Import",
    "export": "Export",
}

_RESOURCE_KEY = re.compile(r"^[a-z][a-z0-9_.-]{0,99}$")
_SENSITIVE_KEY_PARTS = (
    "password",
    "secret",
    "token",
    "authorization",
    "apikey",
    "credential",
    "privatekey",
)


class AuditLoggingError(RuntimeError):
    """An operation succeeded but its audit record could not be persisted."""


class AuditLogService:
    """Persist one audit result for each attempted resource action.

    Give the service the same configured data controller used by the feature.
    Host and cloud modes therefore write through the configured API path, while
    standalone and host modes use the selected SQL database provider.
    """

    def __init__(self, data_controller: DataController) -> None:
        self.data_controller = data_controller

    def track(
        self,
        *,
        resource: str,
        action: str,
        record_id: str | int | None = None,
        actor_id: str | int | None = None,
        before: Any = None,
        metadata: Mapping[str, Any] | None = None,
        correlation_id: str | None = None,
    ) -> AuditOperation:
        """Start an operation scope; set ``after`` after a successful change."""
        if action not in AUDITABLE_ACTIONS:
            raise ValueError(f"Unsupported audit action: {action}")
        if not _RESOURCE_KEY.fullmatch(resource):
            raise ValueError("Resource key must be a lowercase stable identifier.")
        return AuditOperation(
            service=self,
            resource=resource,
            action=action,
            record_id=str(record_id) if record_id is not None else None,
            actor_id=str(actor_id) if actor_id is not None else None,
            before=before,
            metadata=dict(metadata or {}),
            correlation_id=correlation_id,
        )

    def _catalog_id(self, table: str, key_column: str, key: str, display_name: str) -> int:
        matches = self.data_controller.list(table, {key_column: key})
        if matches:
            if not matches[0].get("enabled", True):
                raise AuditLoggingError(f"Catalog entry {table}.{key} is disabled.")
            entry_id = matches[0].get("id")
            if isinstance(entry_id, int):
                return entry_id
            raise AuditLoggingError(f"Catalog entry {table}.{key} has no integer id.")

        try:
            self.data_controller.create(
                table,
                {key_column: key, "display_name": display_name, "enabled": True},
            )
        except Exception:
            # Another worker may have inserted this unique catalog key first.
            matches = self.data_controller.list(table, {key_column: key})
            if not matches:
                raise
            if not matches[0].get("enabled", True):
                raise AuditLoggingError(f"Catalog entry {table}.{key} is disabled.") from None
        matches = self.data_controller.list(table, {key_column: key})
        if not matches or not isinstance(matches[0].get("id"), int):
            raise AuditLoggingError(f"Catalog entry {table}.{key} could not be resolved.")
        return matches[0]["id"]

    def _write(self, operation: AuditOperation, error: BaseException | None) -> None:
        resource_id = self._catalog_id(
            "resources",
            "resource_key",
            operation.resource,
            operation.resource.replace("_", " ").title(),
        )
        action_id = self._catalog_id(
            "actions",
            "action_key",
            operation.action,
            AUDITABLE_ACTIONS[operation.action],
        )
        values = {
            "resource_id": resource_id,
            "action_id": action_id,
            "record_id": operation.record_id,
            "actor_id": operation.actor_id,
            "outcome": "failure" if error is not None else "success",
            "occurred_at": datetime.now(UTC).isoformat(timespec="microseconds"),
            "before_state": _encode_snapshot(operation.before),
            "after_state": _encode_snapshot(operation.after),
            "metadata_json": _encode_snapshot(operation.metadata),
            "error_type": type(error).__name__[:150] if error is not None else None,
            # Raw exception messages may contain credentials or personal data.
            "error_summary": "Action failed; see protected application diagnostics."
            if error is not None
            else None,
            "correlation_id": operation.correlation_id,
        }
        self.data_controller.create("audit_logs", values)


class AuditOperation:
    """Context manager that records success or failure when an action exits."""

    def __init__(
        self,
        *,
        service: AuditLogService,
        resource: str,
        action: str,
        record_id: str | None,
        actor_id: str | None,
        before: Any,
        metadata: dict[str, Any],
        correlation_id: str | None,
    ) -> None:
        self.service = service
        self.resource = resource
        self.action = action
        self.record_id = record_id
        self.actor_id = actor_id
        self.before = before
        self.after: Any = None
        self.metadata = metadata
        self.correlation_id = correlation_id

    def __enter__(self) -> AuditOperation:
        return self

    def __exit__(self, exc_type, exc, traceback) -> bool:
        try:
            self.service._write(self, exc)
        except Exception as audit_error:
            if exc is not None:
                if hasattr(exc, "add_note"):
                    exc.add_note(f"Audit persistence also failed: {type(audit_error).__name__}")
                return False
            raise AuditLoggingError(
                "The action completed but its audit record failed."
            ) from audit_error
        return False


def _encode_snapshot(value: Any) -> str | None:
    if value is None:
        return None
    return json.dumps(
        _redact(value), ensure_ascii=False, separators=(",", ":"), default=_json_default
    )


def _redact(value: Any) -> Any:
    if isinstance(value, Mapping):
        redacted: dict[str, Any] = {}
        for key, item in value.items():
            text_key = str(key)
            normalized = text_key.casefold().replace("_", "").replace("-", "")
            redacted[text_key] = (
                "[REDACTED]"
                if any(part in normalized for part in _SENSITIVE_KEY_PARTS)
                else _redact(item)
            )
        return redacted
    if isinstance(value, (list, tuple, set)):
        return [_redact(item) for item in value]
    return value


def _json_default(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, bytes):
        return "[BINARY DATA]"
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)
