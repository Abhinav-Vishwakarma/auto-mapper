"""Application service for EPFO portal login and session lifecycle."""

from epfo_assistant.domain.models import EpfoConfig, SessionTokens
from epfo_assistant.domain.protocols import (
    EpfoLoginAdapterProtocol,
    LoggerProtocol,
    SessionStoreProtocol,
)


class LoginService:
    """Coordinates interactive EPFO login and in-memory session storage."""

    def __init__(
        self,
        login_adapter: EpfoLoginAdapterProtocol,
        session_store: SessionStoreProtocol,
        logger: LoggerProtocol,
        epfo_config: EpfoConfig,
    ) -> None:
        self._login_adapter = login_adapter
        self._session_store = session_store
        self._logger = logger
        self._epfo_config = epfo_config

    def login(self) -> SessionTokens:
        """Open EPFO portal, wait for user authentication, and store tokens in memory."""
        self._logger.info("Starting interactive EPFO portal login.")
        tokens = self._login_adapter.launch_and_wait_for_login(
            login_url=self._epfo_config.login_url,
            timeout_seconds=self._epfo_config.login_timeout_seconds,
        )
        self._session_store.set_tokens(tokens)
        self._logger.info("EPFO portal login successful. Session is now active.")
        return tokens

    def is_logged_in(self) -> bool:
        """Return True if an active session exists in memory."""
        return self._session_store.is_active()

    def logout(self) -> None:
        """Clear in-memory session tokens and close the browser context."""
        self._session_store.clear()
        self._login_adapter.close()
        self._logger.info("EPFO session cleared and browser closed.")
