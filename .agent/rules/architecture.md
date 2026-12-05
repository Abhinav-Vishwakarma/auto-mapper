---
trigger: always_on
---

# Clean Architecture & Modularity Rules

1. **Strict Dependency Direction**: `ui -> application -> domain <- infrastructure`.
   - `domain/` must have ZERO imports from `PySide6`, `playwright`, `pandas`, `openpyxl`, `requests`, `bs4`, `sqlite3`, or `keyring`.
   - `application/` depends only on `domain/` protocols/interfaces and standard library types.
   - `infrastructure/` implements `domain/` protocols.
   - `ui/` depends on `application/` services and `domain/` DTOs/entities, never directly on `infrastructure/` adapters.
   - `main.py` is the sole composition root that wires `infrastructure` implementations into `application` services and `ui` tabs.
2. **Low Coupling**:
   - Each workflow tab in `ui/tabs/` must be self-contained and communicate via `application/` services or Qt signals.
   - Never hardcode file paths, EPFO URLs, or column mappings inside business logic; read them from `config/settings.json` or user-saved profiles.
3. **No Premature Business Logic**:
   - Do not invent EPFO portal selectors, Excel column names, or error-file parsing rules without verified sample files or explicit user confirmation.
