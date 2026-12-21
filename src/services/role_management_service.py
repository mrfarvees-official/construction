"""Policy protected management of role subjects."""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy.exc import IntegrityError

from src.services.audit_log_service import AuditLogService
from src.services.auth_service import AuthenticatedUser
from src.services.authorization_service import AuthorizationService
from src.services.data_controller import DataController

_ROLE_KEY = re.compile(r"^[a-z][a-z0-9_]{1,49}$")
_BUILT_IN_ROLES = frozenset({"admin", "system_developer"})


class RoleManagementService:
    def __init__(
        self, data: DataController, audit: AuditLogService, authorization: AuthorizationService
    ) -> None:
        self.data = data
        self.audit = audit
        self.authorization = authorization

    def list_roles(self, actor: AuthenticatedUser) -> list[dict[str, Any]]:
        self._require(actor, "view")
        users = self.data.list("user_roles")
        policies = self.data.list("policies")
        result = []
        for role in self.data.list("subjects", {"subject_type": "role"}):
            role_id = role["id"]
            result.append(
                {
                    "id": role_id,
                    "role_key": role["subject_key"],
                    "built_in": role["subject_key"] in _BUILT_IN_ROLES,
                    "assigned_users": sum(row["role_id"] == role_id for row in users),
                    "policy_count": sum(row["subject_id"] == role_id for row in policies),
                }
            )
        return sorted(result, key=lambda role: (not role["built_in"], role["role_key"]))

    def create_role(self, actor: AuthenticatedUser, role_key: str) -> dict[str, Any]:
        normalized = self._validate_key(role_key)
        with self.audit.track(
            resource="roles", action="create", actor_id=actor.id, metadata={"role": normalized}
        ) as event:
            self._require(actor, "create")
            try:
                role = self.data.create(
                    "subjects",
                    {"subject_type": "role", "subject_key": normalized, "enabled": True},
                )
            except IntegrityError:
                raise ValueError("A role with this name already exists.") from None
            event.record_id = str(role["id"])
            event.after = {"id": role["id"], "role_key": normalized}
        return {"id": role["id"], "role_key": normalized, "built_in": False}

    def rename_role(self, actor: AuthenticatedUser, role_id: int, role_key: str) -> None:
        normalized = self._validate_key(role_key)
        with self.audit.track(
            resource="roles", action="update", record_id=role_id, actor_id=actor.id
        ) as event:
            self._require(actor, "update")
            role = self._get_role(role_id)
            if role is None:
                raise ValueError("The selected role no longer exists.")
            before = self._snapshot(role)
            if before["role_key"] in _BUILT_IN_ROLES:
                raise ValueError("Built-in roles cannot be changed.")
            conflicts = self.data.list(
                "subjects", {"subject_type": "role", "subject_key": normalized}
            )
            if conflicts and conflicts[0]["id"] != role_id:
                raise ValueError("A role with this name already exists.")
            event.before = before
            updated = self.data.update("subjects", role_id, {"subject_key": normalized})
            if updated is None:
                raise ValueError("The role could not be updated.")
            event.after = self._snapshot(updated)

    def delete_role(self, actor: AuthenticatedUser, role_id: int) -> None:
        with self.audit.track(
            resource="roles", action="delete", record_id=role_id, actor_id=actor.id
        ) as event:
            self._require(actor, "delete")
            role = self._get_role(role_id)
            if role is None:
                raise ValueError("The selected role no longer exists.")
            before = self._snapshot(role)
            if before["role_key"] in _BUILT_IN_ROLES:
                raise ValueError("Built-in roles cannot be deleted.")
            if self.data.list("user_roles", {"role_id": role_id}):
                raise ValueError("Reassign every user before deleting this role.")
            event.before = before
            for policy in self.data.list("policies", {"subject_id": role_id}):
                for condition in self.data.list("conditions", {"policy_id": policy["id"]}):
                    self.data.delete("conditions", condition["id"])
                self.data.delete("policies", policy["id"])
            if not self.data.delete("subjects", role_id):
                raise ValueError("The role could not be deleted.")
            event.after = {"id": role_id, "deleted": True}

    def _require(self, actor: AuthenticatedUser, action: str) -> None:
        if not set(actor.roles).intersection(_BUILT_IN_ROLES) or not self.authorization.can(
            actor.roles, "roles", action, user_id=actor.id
        ):
            raise PermissionError(f"You do not have permission to {action} roles.")

    def _get_role(self, role_id: int) -> dict[str, Any] | None:
        role = self.data.get("subjects", role_id)
        if role is None or role.get("subject_type") != "role":
            return None
        return role

    @staticmethod
    def _snapshot(role: dict[str, Any]) -> dict[str, Any]:
        return {"id": role["id"], "role_key": role["subject_key"]}

    @staticmethod
    def _validate_key(role_key: str) -> str:
        normalized = role_key.strip().casefold()
        if not _ROLE_KEY.fullmatch(normalized):
            raise ValueError("Use 2–50 lowercase letters, numbers, or underscores; start with a letter.")
        return normalized
