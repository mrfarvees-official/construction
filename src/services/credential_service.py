import keyring
from keyring.errors import PasswordDeleteError


class CredentialService:
    SERVICE_NAME = "Construction"

    def store(self, reference: str, secret: str) -> None:
        if not reference.strip():
            raise ValueError("Credential reference is required.")

        if not secret:
            raise ValueError("Credential cannot be empty.")

        keyring.set_password(
            self.SERVICE_NAME,
            reference,
            secret,
        )

    def retrieve(self, reference: str) -> str | None:
        return keyring.get_password(
            self.SERVICE_NAME,
            reference,
        )

    def delete(self, reference: str) -> None:
        try:
            keyring.delete_password(
                self.SERVICE_NAME,
                reference,
            )
        except PasswordDeleteError:
            pass
