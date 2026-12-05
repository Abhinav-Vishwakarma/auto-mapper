---
name: package-app
description: Procedure to package EPFO Processing Assistant as a standalone Windows executable using PyInstaller.
---

# Packaging with PyInstaller

1. Activate the project virtual environment:
   ```powershell
   .\venv\Scripts\Activate.ps1
   ```
2. Run the full test suite before packaging:
   ```powershell
   .\venv\Scripts\python.exe -m pytest
   ```
3. Build using the spec file in `build/`:
   ```powershell
   .\venv\Scripts\pyinstaller.exe --noconfirm build/epfo_assistant.spec
   ```
4. Verify the output in `dist/` launches cleanly, loads `config/settings.json`, uses the MS Office Light Theme, and writes no secrets or unmasked UANs to `logs/`.
