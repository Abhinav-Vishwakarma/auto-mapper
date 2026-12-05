---
trigger: always_on
---

# UI & UX Rules (Non-Technical Operations Executive)

1. **Theme & Typography**:
   - Clean Microsoft Office-style Light Theme.
   - Large, readable fonts (12pt–14pt) across labels, tables, inputs, and buttons.
2. **Controls & Navigation**:
   - Left sidebar navigation for the 8 workflow tabs.
   - Persistent top Dashboard with green/red status indicators (`Logged In`, `Session Status`, `Records Loaded`, `Errors Found`, `Records Validated`).
   - Large, obvious action buttons (`Login`, `Select File`, `Process`, `Upload`, `Download`, `Validate`, `Export`).
3. **Friendly Error Messages**:
   - Never display raw stack traces, HTTP status codes (e.g., `HTTP 401`), or technical jargon to the user.
   - Always translate exceptions into clear, actionable guidance (e.g., *"Session expired. Please login again."*).
