"""Account registration and authentication against the configured SQL database."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from sqlalchemy.exc import IntegrityError
from src.services.audit_log_service import AuditLogService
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


class AuthenticationService:
    """Register accounts and verify credentials without exposing password hashes."""

    def __init__(
        self,
        data_controller: DataController,
        credential_service: CredentialService | None = None,
    ) -> None:
        self.data_controller = data_controller
        self.audit_log = AuditLogService(data_controller)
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

    def register(self, email: str, full_name: str, password: str) -> AuthenticatedUser:
        normalized_email = _normalize_email(email)
        normalized_name = full_name.strip()
        if not normalized_name or len(normalized_name) > 150:
            raise AuthenticationError("Enter a name of 1 to 150 characters.")
        _validate_password(password)

        with self.audit_log.track(
            resource="users",
            action="create",
            metadata={"email": normalized_email},
        ) as event:
            if self.data_controller.list("users", {"email": normalized_email}):
                raise AccountAlreadyExistsError("An account with this email already exists.")

            try:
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
                if self.data_controller.list("users", {"email": normalized_email}):
                    raise AccountAlreadyExistsError(
                        "An account with this email already exists."
                    ) from None
                raise

            user = _to_authenticated_user(record)
            event.record_id = str(user.id)
            event.after = {"id": user.id, "email": user.email, "full_name": user.full_name}
        return user

    def login(self, email: str, password: str) -> AuthenticatedUser:
        normalized_email = _normalize_email(email)
        with self.audit_log.track(
            resource="users",
            action="login",
            metadata={"email": normalized_email},
        ) as event:
            records = self.data_controller.list("users", {"email": normalized_email})
            record = records[0] if records else None
            encoded_hash = record.get("password_hash") if record else self._dummy_hash
            is_valid = (
                isinstance(encoded_hash, str)
                and bool(password)
                and self._verify_password(encoded_hash, password)
            )
            if not record or not is_valid or not record.get("is_active", False):
                raise AuthenticationError("Email or password is incorrect.")

            user = _to_authenticated_user(record)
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

            records = self.data_controller.list("users", {"email": normalized_email})
            record = records[0] if records else None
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
    return AuthenticatedUser(id=user_id, email=email, full_name=full_name)
