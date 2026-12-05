"""Domain exceptions carrying user-friendly messages for non-technical operators."""


class EpfoAssistantError(Exception):
    """Base exception with a plain-language message safe for UI display."""

    def __init__(self, user_message: str, detail: str = "") -> None:
        self.user_message = user_message
        self.detail = detail or user_message
        super().__init__(self.detail)


class SessionExpiredError(EpfoAssistantError):
    """Raised when the EPFO portal session has expired or is missing."""

    def __init__(self, detail: str = "") -> None:
        super().__init__(
            user_message="Session expired. Please login again.",
            detail=detail,
        )


class FileValidationError(EpfoAssistantError):
    """Raised when an input Excel or TXT file is missing, unreadable, or invalid."""


class DuplicateUanError(EpfoAssistantError):
    """Raised when duplicate UAN entries are detected and blocked."""


class CredentialError(EpfoAssistantError):
    """Raised when Windows Credential Manager access fails."""


class NetworkRecoveryError(EpfoAssistantError):
    """Raised when a network request fails after retries."""
