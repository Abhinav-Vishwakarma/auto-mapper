"""Windows Credential Manager adapter backed by keyring."""

from typing import Optional

import keyring
from keyring.errors import KeyringError

from epfo_assistant.domain.exceptions import CredentialError


class KeyringCredentialStore:
    """Stores and retrieves non-session credentials using Windows Credential Manager."""

    SERVICE_NAME = "EPFO_Processing_Assistant"

    def save_username(self, service_key: str, username: str) -> None:
        """Save a username under the application's Windows Credential Manager entry."""
        try:
            keyring.set_password(self.SERVICE_NAME, service_key, username)
        except KeyringError as exc:
            raise CredentialError(
                user_message="Could not save credential to Windows Credential Manager.",
                detail=str(exc),
            ) from exc

    def get_username(self, service_key: str) -> Optional[str]:
        """Retrieve a saved username from Windows Credential Manager."""
        try:
            return keyring.get_password(self.SERVICE_NAME, service_key)
        except KeyringError as exc:
            raise CredentialError(
                user_message="Could not read credential from Windows Credential Manager.",
                detail=str(exc),
            ) from exc

    def delete_credentials(self, service_key: str) -> None:
        """Delete a stored credential entry if it exists."""
        try:
            existing = keyring.get_password(self.SERVICE_NAME, service_key)
            if existing is not None:
                keyring.delete_password(self.SERVICE_NAME, service_key)
        except KeyringError as exc:
            raise CredentialError(
                user_message="Could not remove credential from Windows Credential Manager.",
                detail=str(exc),
            ) from exc
