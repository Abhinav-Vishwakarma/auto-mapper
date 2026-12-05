"""Configuration loader for non-sensitive application settings."""

import json
from pathlib import Path

from epfo_assistant.domain.models import AppSettings, EpfoConfig, UiConfig


def load_settings(config_path: str | Path = "config/settings.json") -> AppSettings:
    """Load AppSettings from JSON, falling back to defaults if missing."""
    path = Path(config_path)
    if not path.exists():
        return AppSettings()

    with path.open("r", encoding="utf-8") as handle:
        raw = json.load(handle)

    epfo_raw = raw.get("epfo", {})
    ui_raw = raw.get("ui", {})

    return AppSettings(
        app_name=raw.get("app_name", "EPFO Processing Assistant"),
        version=raw.get("version", "0.1.0"),
        database_path=raw.get("database_path", "data/epfo_assistant.db"),
        log_dir=raw.get("log_dir", "logs"),
        downloads_dir=raw.get("downloads_dir", "Downloads/ErrorFiles"),
        epfo=EpfoConfig(
            base_url=epfo_raw.get("base_url", "https://unifiedportal-emp.epfindia.gov.in"),
            login_url=epfo_raw.get("login_url", "https://unifiedportal-emp.epfindia.gov.in/epfo/"),
            upload_url=epfo_raw.get("upload_url", ""),
            error_download_url=epfo_raw.get("error_download_url", ""),
            get_aadhaar_info_url=epfo_raw.get("get_aadhaar_info_url", ""),
            login_timeout_seconds=int(epfo_raw.get("login_timeout_seconds", 300)),
        ),
        ui=UiConfig(
            theme=ui_raw.get("theme", "office_light"),
            font_family=ui_raw.get("font_family", "Segoe UI"),
            base_font_size_pt=int(ui_raw.get("base_font_size_pt", 12)),
            button_font_size_pt=int(ui_raw.get("button_font_size_pt", 13)),
        ),
    )
