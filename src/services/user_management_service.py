"""Policy protected user administration with per-user audit records."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from argon2 import PasswordHasher
from sqlalchemy.exc import IntegrityError

from src.services.audit_log_service import AuditLogService
from src.services.auth_service import AuthenticatedUser
from src.services.authorization_service import AuthorizationService
from src.services.business_data_verification_service import BusinessDataVerificationService
from src.services.data_controller import DataController

_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class UserManagementService:
    def __init__(
        self, data: DataController, audit: AuditLogService, authorization: AuthorizationService
    ) -> None:
        self.data = data
        self.audit = audit
        self.authorization = authorization
        self.hasher = PasswordHasher()
        self.business_verification = BusinessDataVerificationService(data)

    def list_users(self, actor: AuthenticatedUser) -> list[dict[str, Any]]:
        if not self.authorization.can(actor.roles, "users", "view", user_id=actor.id):
            raise PermissionError("You do not have permission to view users.")
        roles = self._role_names()
        result = []
        for user in self.data.list("users"):
            assignments = self.data.list("user_roles", {"user_id": user["id"]})
            result.append(
                {
                    "id": user["id"],
                    "email": user["email"],
                    "full_name": user["full_name"],
                    "is_active": user["is_active"],
                    "roles": [roles[row["role_id"]] for row in assignments if row["role_id"] in roles],
                }
            )
        return result

    def create_user(
        self,
        actor: AuthenticatedUser,
        email: str,
        full_name: str,
        password: str,
        roles: list[str],
    ) -> dict[str, Any]:
        normalized_email = email.strip().casefold()
        normalized_name = full_name.strip()
        if len(normalized_email) > 254 or not _EMAIL_PATTERN.fullmatch(normalized_email):
            raise ValueError("Enter a valid email address.")
        if not normalized_name or len(normalized_name) > 150:
            raise ValueError("Enter a name of 1 to 150 characters.")
        if not password or len(password) > 1024:
            raise ValueError("Enter an initial password of 1 to 1024 characters.")
        self._validate_roles(roles)
        with self.audit.track(
            resource="users", action="create", actor_id=actor.id, metadata={"email": normalized_email}
        ) as event:
            self._require(actor, "create")
            if self.data.list("users", {"email": normalized_email}):
                raise ValueError("A user with this email already exists.")
            self.business_verification.validate(
                "users",
                {
                    "email": normalized_email,
                    "full_name": normalized_name,
                    "password": password,
                },
                operation="create",
            )
            try:
                record = self.data.create(
                    "users",
                    {
                        "email": normalized_email,
                        "full_name": normalized_name,
                        "password_hash": self.hasher.hash(password),
                        "is_active": True,
                        "created_at": datetime.now(UTC).isoformat(timespec="microseconds"),
                    },
                )
            except IntegrityError:
                raise ValueError("A user with this email already exists.") from None
            self._replace_roles(record["id"], roles)
            event.record_id = str(record["id"])
            event.after = self._snapshot(record, roles)
        return {**self._snapshot(record, roles)}

    def set_active(self, actor: AuthenticatedUser, user_id: int, active: bool) -> None:
        action = "update"
        with self.audit.track(
            resource="users", action=action, record_id=user_id, actor_id=actor.id
        ) as event:
            self._require(actor, action)
            record = self._get_user(user_id)
            if record is None:
                raise ValueError("The selected user no longer exists.")
            if actor.id == user_id and not active:
                raise ValueError("You cannot suspend your own signed-in account.")
            roles = self._assigned_role_names(user_id)
            event.before = self._snapshot(record, roles)
            updated = self.data.update("users", user_id, {"is_active": active})
            if updated is None:
                raise ValueError("The user could not be updated.")
            event.after = self._snapshot(updated, roles)

    def update_details(
        self, actor: AuthenticatedUser, user_id: int, email: str, full_name: str
    ) -> None:
        normalized_email = email.strip().casefold()
        normalized_name = full_name.strip()
        if len(normalized_email) > 254 or not _EMAIL_PATTERN.fullmatch(normalized_email):
            raise ValueError("Enter a valid email address.")
        if not normalized_name or len(normalized_name) > 150:
            raise ValueError("Enter a name of 1 to 150 characters.")
        with self.audit.track(
            resource="users", action="update", record_id=user_id, actor_id=actor.id
        ) as event:
            self._require(actor, "update")
            record = self._get_user(user_id)
            if record is None:
                raise ValueError("The selected user no longer exists.")
            conflicts = self.data.list("users", {"email": normalized_email})
            if conflicts and conflicts[0]["id"] != user_id:
                raise ValueError("A user with this email already exists.")
            roles = self._assigned_role_names(user_id)
            event.before = self._snapshot(record, roles)
            updated = self.data.update(
                "users", user_id, {"email": normalized_email, "full_name": normalized_name}
            )
            if updated is None:
                raise ValueError("The user could not be updated.")
            event.after = self._snapshot(updated, roles)

    def set_roles(self, actor: AuthenticatedUser, user_id: int, roles: list[str]) -> None:
        self._validate_roles(roles)
        with self.audit.track(
            resource="users", action="update", record_id=user_id, actor_id=actor.id
        ) as event:
            self._require(actor, "update")
            record = self._get_user(user_id)
            if record is None:
                raise ValueError("The selected user no longer exists.")
            before = self._assigned_role_names(user_id)
            event.before = self._snapshot(record, before)
            self._replace_roles(user_id, roles)
            event.after = self._snapshot(record, roles)

    def delete_user(self, actor: AuthenticatedUser, user_id: int) -> None:
        with self.audit.track(
            resource="users", action="delete", record_id=user_id, actor_id=actor.id
        ) as event:
            self._require(actor, "delete")
            if actor.id == user_id:
                raise ValueError("You cannot delete your own signed-in account.")
            record = self._get_user(user_id)
            if record is None:
                raise ValueError("The selected user no longer exists.")
            before = self._snapshot(record, self._assigned_role_names(user_id))
            event.before = before
            for assignment in self.data.list("user_roles", {"user_id": user_id}):
                self.data.delete("user_roles", assignment["id"])
            direct_subjects = self.data.list(
                "subjects", {"subject_type": "user", "subject_key": str(user_id)}
            )
            for subject in direct_subjects:
                for policy in self.data.list("policies", {"subject_id": subject["id"]}):
                    for condition in self.data.list("conditions", {"policy_id": policy["id"]}):
                        self.data.delete("conditions", condition["id"])
                    self.data.delete("policies", policy["id"])
                self.data.delete("subjects", subject["id"])
            if not self.data.delete("users", user_id):
                raise ValueError("The user could not be deleted.")
            event.after = {"id": user_id, "deleted": True}

    def _require(self, actor: AuthenticatedUser, action: str) -> None:
        if not self.authorization.can(actor.roles, "users", action, user_id=actor.id):
            raise PermissionError(f"You do not have permission to {action} users.")

    def _get_user(self, user_id: int) -> dict[str, Any] | None:
        return self.data.get("users", user_id)

    def _role_names(self) -> dict[int, str]:
        return {
            row["id"]: row["subject_key"]
            for row in self.data.list("subjects", {"subject_type": "role"})
            if row.get("enabled", True)
        }

    def _assigned_role_names(self, user_id: int) -> list[str]:
        role_names = self._role_names()
        return [
            role_names[row["role_id"]]
            for row in self.data.list("user_roles", {"user_id": user_id})
            if row["role_id"] in role_names
        ]

    def _validate_roles(self, roles: list[str]) -> None:
        available = set(self._role_names().values())
        if len(roles) != 1 or roles[0] not in available:
            raise ValueError("Choose exactly one valid user role.")

    def _replace_roles(self, user_id: int, roles: list[str]) -> None:
        subjects = {name: id_ for id_, name in self._role_names().items()}
        for assignment in self.data.list("user_roles", {"user_id": user_id}):
            self.data.delete("user_roles", assignment["id"])
        for role in roles:
            self.data.create("user_roles", {"user_id": user_id, "role_id": subjects[role]})

    @staticmethod
    def _snapshot(record: dict[str, Any], roles: list[str]) -> dict[str, Any]:
        return {
            "id": record["id"],
            "email": record["email"],
            "full_name": record["full_name"],
            "is_active": record["is_active"],
            "roles": roles,
        }
