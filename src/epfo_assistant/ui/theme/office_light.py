"""Microsoft Office-style Light Theme QSS for high readability (12-14pt)."""

OFFICE_LIGHT_QSS = """
QMainWindow, QWidget {
    background-color: #F3F2F1;
    color: #201F1E;
    font-family: "Segoe UI", Arial, sans-serif;
    font-size: 12pt;
}

/* Left Sidebar */
QFrame#Sidebar {
    background-color: #FFFFFF;
    border-right: 1px solid #E1DFDD;
}

QLabel#AppTitle {
    font-size: 14pt;
    font-weight: 700;
    color: #0F6CBD;
    padding: 16px 14px;
    border-bottom: 1px solid #E1DFDD;
}

QListWidget#NavList {
    background-color: #FFFFFF;
    border: none;
    outline: none;
    font-size: 13pt;
    padding: 8px 6px;
}

QListWidget#NavList::item {
    padding: 12px 14px;
    margin: 3px 4px;
    border-radius: 6px;
    color: #323130;
}

QListWidget#NavList::item:hover {
    background-color: #EFF6FC;
    color: #0F6CBD;
}

QListWidget#NavList::item:selected {
    background-color: #0F6CBD;
    color: #FFFFFF;
    font-weight: 600;
}

/* Dashboard Bar */
QFrame#DashboardBar {
    background-color: #FFFFFF;
    border: 1px solid #E1DFDD;
    border-radius: 8px;
}

QFrame#StatusCard {
    background-color: #FAF9F8;
    border: 1px solid #EDEBE9;
    border-radius: 6px;
    padding: 6px 12px;
}

QLabel#StatusCardTitle {
    font-size: 10pt;
    color: #605E5C;
    font-weight: 600;
}

QLabel#StatusCardValue {
    font-size: 13pt;
    font-weight: 700;
    color: #201F1E;
}

/* Content Cards */
QFrame#ContentCard {
    background-color: #FFFFFF;
    border: 1px solid #E1DFDD;
    border-radius: 8px;
}

QLabel#PageHeading {
    font-size: 16pt;
    font-weight: 700;
    color: #201F1E;
}

QLabel#PageSubtitle {
    font-size: 12pt;
    color: #605E5C;
}

/* Large Accessible Buttons */
QPushButton#PrimaryButton {
    background-color: #0F6CBD;
    color: #FFFFFF;
    border: none;
    border-radius: 6px;
    padding: 12px 28px;
    font-size: 13pt;
    font-weight: 600;
    min-height: 46px;
}

QPushButton#PrimaryButton:hover {
    background-color: #115EA3;
}

QPushButton#PrimaryButton:pressed {
    background-color: #0C3B5E;
}

QPushButton#PrimaryButton:disabled {
    background-color: #C8C6C4;
    color: #605E5C;
}

QPushButton#SecondaryButton {
    background-color: #FFFFFF;
    color: #201F1E;
    border: 1px solid #8A8886;
    border-radius: 6px;
    padding: 10px 22px;
    font-size: 12pt;
    font-weight: 600;
    min-height: 42px;
}

QPushButton#SecondaryButton:hover {
    background-color: #F3F2F1;
}

QProgressBar {
    border: 1px solid #D2D0CE;
    border-radius: 6px;
    text-align: center;
    background-color: #EDEBE9;
    min-height: 26px;
    font-size: 11pt;
    font-weight: 600;
}

QProgressBar::chunk {
    background-color: #0F6CBD;
    border-radius: 5px;
}
"""
