"""Application service managing live Dashboard state."""

from epfo_assistant.domain.models import DashboardState
from epfo_assistant.domain.protocols import SessionStoreProtocol


class DashboardService:
    """Maintains and exposes the dashboard metrics without coupling to UI widgets."""

    def __init__(self, session_store: SessionStoreProtocol) -> None:
        self._session_store = session_store
        self._state = DashboardState()

    def get_state(self) -> DashboardState:
        is_active = self._session_store.is_active()
        self._state.logged_in = is_active
        self._state.session_status = "Session Active" if is_active else "Not Logged In"
        return DashboardState(
            logged_in=self._state.logged_in,
            session_status=self._state.session_status,
            records_loaded=self._state.records_loaded,
            errors_found=self._state.errors_found,
            records_validated=self._state.records_validated,
        )

    def update_counts(
        self,
        *,
        records_loaded: int | None = None,
        errors_found: int | None = None,
        records_validated: int | None = None,
    ) -> DashboardState:
        if records_loaded is not None:
            self._state.records_loaded = max(0, records_loaded)
        if errors_found is not None:
            self._state.errors_found = max(0, errors_found)
        if records_validated is not None:
            self._state.records_validated = max(0, records_validated)
        return self.get_state()
