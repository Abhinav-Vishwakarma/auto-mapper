"""In-memory session token store. Tokens are never written to disk."""

import atexit
from threading import Lock

from epfo_assistant.domain.models import SessionTokens


class InMemorySessionStore:
    """Thread-safe in-memory store for EPFO session tokens."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._tokens = SessionTokens()
        atexit.register(self.clear)

    def set_tokens(self, tokens: SessionTokens) -> None:
        """Store captured session tokens in memory."""
        with self._lock:
            self._tokens = SessionTokens(
                jsessionid=tokens.jsessionid,
                hdiv_state=tokens.hdiv_state,
                modify_hdiv_state=tokens.modify_hdiv_state,
                captured_at=tokens.captured_at,
            )

    def get_tokens(self) -> SessionTokens:
        """Return a copy of the current in-memory session tokens."""
        with self._lock:
            return SessionTokens(
                jsessionid=self._tokens.jsessionid,
                hdiv_state=self._tokens.hdiv_state,
                modify_hdiv_state=self._tokens.modify_hdiv_state,
                captured_at=self._tokens.captured_at,
            )

    def is_active(self) -> bool:
        """Return True if a session token is currently active in memory."""
        with self._lock:
            return self._tokens.is_active

    def clear(self) -> None:
        """Wipe all session tokens from memory."""
        with self._lock:
            self._tokens = SessionTokens()
