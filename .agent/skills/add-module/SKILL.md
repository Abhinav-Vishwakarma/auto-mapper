---
name: add-module
description: Procedure to add a new workflow module/tab to EPFO Processing Assistant while preserving Clean Architecture and low coupling.
---

# Adding a New Workflow Module

1. **Domain Layer (`src/epfo_assistant/domain/`)**:
   - Define pure dataclasses/entities for inputs/outputs and a `Protocol` interface for any external dependency.
2. **Application Layer (`src/epfo_assistant/application/`)**:
   - Create a dedicated service class accepting only `domain` protocols (e.g., `SessionStoreProtocol`, `LoggerProtocol`, `RepositoryProtocol`).
3. **Infrastructure Layer (`src/epfo_assistant/infrastructure/`)**:
   - Implement the protocol in the appropriate subpackage (`files/`, `epfo/`, `database/`).
   - Ensure all UAN/Aadhaar/session data is masked before logging.
4. **UI Layer (`src/epfo_assistant/ui/tabs/`)**:
   - Create a standalone `QWidget` tab using shared widgets from `ui/widgets/` (large buttons, status badges, friendly error dialogs).
   - Emit signals to update the Dashboard counts/statuses rather than mutating `MainWindow` directly.
5. **Composition Root (`src/epfo_assistant/main.py`)**:
   - Wire the infrastructure adapter -> application service -> UI tab.
6. **Tests (`tests/`)**:
   - Add unit tests for the domain/application logic and a smoke test for the UI tab.
