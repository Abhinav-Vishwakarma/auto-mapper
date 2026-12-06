"""BeautifulSoup4 parser for EPFO getAadhaarInfo modal HTML responses."""

from bs4 import BeautifulSoup

from epfo_assistant.domain.models import SystemMemberDetails


def _normalize_system_gender(val: str) -> str:
    low = val.strip().lower()
    if low in ("m", "male"):
        return "M"
    if low in ("f", "female"):
        return "F"
    return val.strip()


def parse_aadhaar_info_html(html: str) -> SystemMemberDetails:
    """Extract system Name, DOB, Gender, Aadhaar status, and alert message from HTML."""
    soup = BeautifulSoup(html, "html.parser")

    fields: dict[str, str] = {}
    table = soup.select_one("table.verified-member-table")
    if table is not None:
        for row in table.select("tr"):
            th = row.find("th")
            td = row.find("td")
            if th and td:
                key = " ".join(th.get_text(" ", strip=True).split()).lower()
                val = " ".join(td.get_text(" ", strip=True).split())
                fields[key] = val

    status_input = soup.select_one("input#aadhaarVerificationStatus")
    aadhaar_status = str(status_input.get("value", "")).strip() if status_input else ""

    alert_msg = ""
    alert_el = soup.select_one("div.alert-danger, div.alert-warning, div.alert-success, div.alert")
    if alert_el is not None:
        alert_msg = " ".join(alert_el.get_text(" ", strip=True).split())

    hidden_alert = soup.select_one("input#alertMsg")
    if not alert_msg and hidden_alert is not None:
        alert_msg = str(hidden_alert.get("value", "")).strip()

    is_danger = soup.select_one("div.alert-danger") is not None
    is_verified = (aadhaar_status.upper() == "S" or "matched" in alert_msg.lower()) and not is_danger

    return SystemMemberDetails(
        system_name=fields.get("name", ""),
        system_dob=fields.get("date of birth", fields.get("dob", "")),
        system_gender=_normalize_system_gender(fields.get("gender", "")),
        aadhaar_masked=fields.get("aadhaar", ""),
        aadhaar_status=aadhaar_status or ("S" if is_verified else "F"),
        alert_message=alert_msg or ("Validation successful" if is_verified else "Validation failed"),
        is_verified=is_verified,
    )
