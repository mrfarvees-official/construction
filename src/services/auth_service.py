"""Account registration and authentication against the configured SQL database."""

from __future__ import annotations

import json
import hashlib
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from sqlalchemy.exc import IntegrityError
from src.services.audit_log_service import AuditLogService
from src.services.business_data_verification_service import BusinessDataVerificationService
from src.services.credential_service import CredentialService
from src.services.data_controller import DataController

_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_REMEMBERED_LOGIN_REFERENCE = "remembered-local-login"


class AuthenticationError(ValueError):
    """An account input or authentication attempt was rejected."""


class AccountAlreadyExistsError(AuthenticationError):
    """Registration was rejected because the normalized email already exists."""


@dataclass(frozen=True, slots=True)
class AuthenticatedUser:
    id: int
    email: str
    full_name: str
    roles: tuple[str, ...] = ()
    tenant_id: int = 1


class AuthenticationService:
    """Register accounts and verify credentials without exposing password hashes."""

    def __init__(
        self,
        data_controller: DataController,
        credential_service: CredentialService | None = None,
    ) -> None:
        self.data_controller = data_controller
        self.audit_log = AuditLogService(data_controller)
        self.business_verification = BusinessDataVerificationService(data_controller)
        self.credential_service = credential_service or CredentialService()
        self.password_hasher = PasswordHasher()
        self._dummy_hash = self.password_hasher.hash("not-a-real-user-password")

    def get_remembered_login(self) -> tuple[str, str] | None:
        """Read saved sign-in details from the operating system credential store."""
        raw = self.credential_service.retrieve(_REMEMBERED_LOGIN_REFERENCE)
        if raw is None:
            return None
        try:
            details = json.loads(raw)
        except (TypeError, ValueError):
            return None
        email = details.get("email") if isinstance(details, dict) else None
        password = details.get("password") if isinstance(details, dict) else None
        if isinstance(email, str) and isinstance(password, str) and password:
            return email, password
        return None

    def remember_login(self, email: str, password: str) -> None:
        """Save local sign-in details in the operating system credential store."""
        if not password:
            raise AuthenticationError("Password is required to remember this sign-in.")
        self.credential_service.store(
            _REMEMBERED_LOGIN_REFERENCE,
            json.dumps({"email": _normalize_email(email), "password": password}),
        )

    def forget_login(self) -> None:
        """Remove saved sign-in details from the operating system credential store."""
        self.credential_service.delete(_REMEMBERED_LOGIN_REFERENCE)

    def register(
        self, email: str, full_name: str, password: str,
        company_name: str, registration_number: str,
    ) -> AuthenticatedUser:
        normalized_email = _normalize_email(email)
        normalized_name = full_name.strip()
        if not normalized_name or len(normalized_name) > 150:
            raise AuthenticationError("Enter a name of 1 to 150 characters.")
        company_name = company_name.strip()
        registration_number = registration_number.strip().casefold()
        if not company_name or len(company_name) > 200:
            raise AuthenticationError("Enter a company name of 1 to 200 characters.")
        if not registration_number or len(registration_number) > 100:
            raise AuthenticationError("Enter a company registration number of 1 to 100 characters.")
        _validate_password(password)

        with self.audit_log.track(
            resource="users",
            action="create",
            metadata={"email": normalized_email},
        ) as event:
            if self.data_controller.list_unscoped("users", {"email": normalized_email}):
                raise AccountAlreadyExistsError("An account with this email already exists.")
            if self.data_controller.list_unscoped("tenants", {"registration_number": registration_number}):
                raise AuthenticationError("A company account with this registration number already exists.")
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
                tenant = self.data_controller.create("tenants", {
                    "tenant_key": "company-" + hashlib.sha256(registration_number.encode("utf-8")).hexdigest()[:32],
                    "company_name": company_name,
                    "registration_number": registration_number,
                    "enabled": True,
                    "created_at": datetime.now(UTC).isoformat(timespec="microseconds"),
                })
                self.data_controller.set_tenant(tenant["id"])
                self._seed_tenant(company_name, registration_number)
                record = self.data_controller.create(
                    "users",
                    {
                        "email": normalized_email,
                        "full_name": normalized_name,
                        "password_hash": self.password_hasher.hash(password),
                        "is_active": True,
                        "created_at": datetime.now(UTC).isoformat(timespec="microseconds"),
                    },
                )
            except IntegrityError:
                self.data_controller.set_tenant(1)
                if self.data_controller.list_unscoped("users", {"email": normalized_email}):
                    raise AccountAlreadyExistsError(
                        "An account with this email already exists."
                    ) from None
                if self.data_controller.list_unscoped("tenants", {"registration_number": registration_number}):
                    raise AuthenticationError("A company account with this registration number already exists.") from None
                raise

            user = _to_authenticated_user(record)
            admin = self.data_controller.list("subjects", {"subject_type": "role", "subject_key": "admin"})
            self.data_controller.create("user_roles", {"user_id": user.id, "role_id": admin[0]["id"]})
            self.data_controller.create("company_profiles", {
                "profile_key": "primary", "company_name": company_name,
                "registration_number": registration_number,
            })
            user = AuthenticatedUser(user.id, user.email, user.full_name, ("admin",), tenant["id"])
            event.record_id = str(user.id)
            event.after = {"id": user.id, "email": user.email, "full_name": user.full_name}
        return user

    def _seed_tenant(self, company_name: str, registration_number: str) -> None:
        for role in ("system_developer", "admin"):
            subject = self.data_controller.create("subjects", {
                "subject_type": "role", "subject_key": role, "enabled": True,
            })
            self.data_controller.create("policies", {
                "subject_id": subject["id"], "resource_key": "*", "action_key": "*",
                "effect": "allow", "enabled": True,
            })
        for resource_key, display_name in (("users", "Users"), ("company_profiles", "Company information"), ("verifications", "Verifications"), ("subjects", "Roles"), ("policies", "Permissions"), ("customers", "Customers"), ("worklocations", "Worklocations"), ("projects", "Projects")):
            self.data_controller.create("resources", {"resource_key": resource_key, "display_name": display_name, "enabled": True})
        for action_key in ("view", "create", "update", "delete", "login"):
            self.data_controller.create("actions", {"action_key": action_key, "display_name": action_key.title(), "enabled": True})

    def login(self, email: str, password: str) -> AuthenticatedUser:
        normalized_email = _normalize_email(email)
        with self.audit_log.track(
            resource="users",
            action="login",
            metadata={"email": normalized_email},
        ) as event:
            records = self.data_controller.list_unscoped("users", {"email": normalized_email})
            record = records[0] if records else None
            if record:
                self.data_controller.set_tenant(record["tenant_id"])
                if not self.data_controller.list("tenants", {"id": record["tenant_id"], "enabled": True}):
                    record = None
                    self.data_controller.set_tenant(1)
            else:
                self.data_controller.set_tenant(1)
            encoded_hash = record.get("password_hash") if record else self._dummy_hash
            is_valid = (
                isinstance(encoded_hash, str)
                and bool(password)
                and self._verify_password(encoded_hash, password)
            )
            if not record or not is_valid or not record.get("is_active", False):
                raise AuthenticationError("Email or password is incorrect.")

            user = _to_authenticated_user(record)
            role_rows = self.data_controller.list("subjects", {"subject_type": "role"})
            role_ids = {row["id"]: row["subject_key"] for row in role_rows if row.get("enabled", True)}
            assignments = self.data_controller.list("user_roles", {"user_id": user.id})
            all_assignments = self.data_controller.list("user_roles")
            users = self.data_controller.list("users")
            if not all_assignments and users and user.id == min(row["id"] for row in users):
                admin_id = next(
                    (role_id for role_id, role_key in role_ids.items() if role_key == "admin"),
                    None,
                )
                if admin_id is not None:
                    with self.audit_log.track(
                        resource="users",
                        action="update",
                        record_id=user.id,
                        actor_id=user.id,
                        metadata={"operation": "initial_role_bootstrap"},
                    ) as role_event:
                        role_event.before = {"id": user.id, "roles": []}
                        self.data_controller.create(
                            "user_roles", {"user_id": user.id, "role_id": admin_id}
                        )
                        role_event.after = {"id": user.id, "roles": ["admin"]}
                    assignments = [{"role_id": admin_id}]
            user = AuthenticatedUser(
                user.id,
                user.email,
                user.full_name,
                tuple(role_ids[row["role_id"]] for row in assignments if row.get("role_id") in role_ids),
                user.tenant_id,
            )
            event.record_id = str(user.id)
            event.actor_id = str(user.id)
            event.after = {"id": user.id, "email": user.email}
        return user

    def change_local_password(
        self,
        email: str,
        current_password: str,
        new_password: str,
    ) -> None:
        """Change a local account password after verifying its current password."""
        with self.audit_log.track(
            resource="users",
            action="update",
            metadata={"operation": "password_change"},
        ) as event:
            normalized_email = _normalize_email(email)
            if not current_password or len(current_password) > 1024:
                raise AuthenticationError("Current password is incorrect.")
            _validate_password(new_password)
            event.metadata["email"] = normalized_email

            records = self.data_controller.list_unscoped("users", {"email": normalized_email})
            record = records[0] if records else None
            if record:
                self.data_controller.set_tenant(record["tenant_id"])
                self.business_verification.validate(
                    "users", {"password": new_password}, operation="update"
                )
            encoded_hash = record.get("password_hash") if record else self._dummy_hash
            is_valid = isinstance(encoded_hash, str) and self._verify_password(
                encoded_hash,
                current_password,
            )
            if not record or not is_valid or not record.get("is_active", False):
                raise AuthenticationError("Email or current password is incorrect.")

            user = _to_authenticated_user(record)
            event.record_id = str(user.id)
            event.before = {
                "id": user.id,
                "email": user.email,
                "password_changed": False,
            }
            updated = self.data_controller.update(
                "users",
                user.id,
                {"password_hash": self.password_hasher.hash(new_password)},
            )
            if not updated:
                raise AuthenticationError("The local password could not be updated.")
            event.after = {
                "id": user.id,
                "email": user.email,
                "password_changed": True,
            }

    def _verify_password(self, encoded_hash: str, password: str) -> bool:
        try:
            return self.password_hasher.verify(encoded_hash, password)
        except VerificationError:
            return False


def _normalize_email(email: str) -> str:
    normalized = email.strip().casefold()
    if len(normalized) > 254 or not _EMAIL_PATTERN.fullmatch(normalized):
        raise AuthenticationError("Enter a valid email address.")
    return normalized


def _validate_password(password: str) -> None:
    if not password:
        raise AuthenticationError("Password is required.")
    if len(password) > 1024:
        raise AuthenticationError("Password must contain no more than 1024 characters.")


def _to_authenticated_user(record: dict[str, Any]) -> AuthenticatedUser:
    user_id = record.get("id")
    email = record.get("email")
    full_name = record.get("full_name")
    if not isinstance(user_id, int) or not isinstance(email, str) or not isinstance(full_name, str):
        raise RuntimeError("The user database returned an invalid account record.")
    tenant_id = record.get("tenant_id")
    return AuthenticatedUser(id=user_id, email=email, full_name=full_name, tenant_id=tenant_id if isinstance(tenant_id, int) else 1)
