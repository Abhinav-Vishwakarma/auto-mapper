---
trigger: always_on
---

# Security & Privacy Rules

1. **Credentials**:
   - NEVER store usernames, passwords, OTPs, or session tokens in Excel files, TXT files, logs, SQLite, config JSON, or source code.
   - Use `KeyringCredentialStore` (`keyring`, Windows Credential Manager) exclusively if credential persistence is needed.
2. **Session Tokens**:
   - `JSESSIONID`, `HDIV_STATE`, and `MODIFY_HDIV_STATE` must be stored ONLY in the in-memory `SessionStore`.
   - Never write session cookies or tokens to disk.
   - Clear all session data automatically on application exit or session expiry.
3. **Masked Logging**:
   - Allowed in logs: timestamps, file names, operation status (success/failure), UAN counts, and masked UANs (`UAN: ******4567`).
   - Forbidden in logs: full 12-digit UANs, Aadhaar numbers, session cookies, HDIV states, passwords, or OTPs.
