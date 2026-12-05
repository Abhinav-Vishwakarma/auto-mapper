"""Microsoft Office-style Light Theme QSS for high readability (12-14pt)."""

OFFICE_LIGHT_QSS = """
QMainWindow {
    background-color: #F3F2F1;
    color: #201F1E;
    font-family: "Segoe UI", Arial, sans-serif;
    font-size: 12pt;
}

QWidget {
    color: #201F1E;
    font-family: "Segoe UI", Arial, sans-serif;
    font-size: 11.5pt;
}

QLabel {
    background-color: transparent;
}

QDialog, QMessageBox {
    background-color: #FFFFFF;
    color: #201F1E;
}

QMessageBox QLabel {
    color: #201F1E;
    font-size: 11.5pt;
}

QMessageBox QPushButton {
    background-color: #0F6CBD;
    color: #FFFFFF;
    border: none;
    border-radius: 5px;
    padding: 6px 20px;
    min-width: 80px;
    min-height: 32px;
    font-weight: 600;
}

QMessageBox QPushButton:hover {
    background-color: #115EA3;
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
    font-size: 12.5pt;
    padding: 8px 6px;
}

QListWidget#NavList::item {
    padding: 11px 14px;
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
    font-size: 15pt;
    font-weight: 700;
    color: #201F1E;
}

QLabel#PageSubtitle {
    font-size: 11.5pt;
    color: #605E5C;
}

/* Inputs & Dropdowns */
QComboBox, QSpinBox, QLineEdit {
    background-color: #FFFFFF;
    border: 1px solid #8A8886;
    border-radius: 5px;
    padding: 5px 10px;
    min-height: 24px;
    font-size: 11pt;
}

QComboBox:focus, QSpinBox:focus, QLineEdit:focus {
    border: 1.5px solid #0F6CBD;
}

QScrollArea {
    background-color: #FAF9F8;
    border: 1px solid #E1DFDD;
    border-radius: 6px;
}

QScrollArea > QWidget > QWidget {
    background-color: #FAF9F8;
}

QScrollBar:vertical {
    background: #F3F2F1;
    width: 12px;
    margin: 0px;
    border-radius: 6px;
}

QScrollBar::handle:vertical {
    background: #C8C6C4;
    min-height: 28px;
    border-radius: 6px;
}

QScrollBar::handle:vertical:hover {
    background: #8A8886;
}

QScrollBar:horizontal {
    background: #F3F2F1;
    height: 12px;
    margin: 0px;
    border-radius: 6px;
}

QScrollBar::handle:horizontal {
    background: #C8C6C4;
    min-width: 28px;
    border-radius: 6px;
}

QScrollBar::handle:horizontal:hover {
    background: #8A8886;
}

QSplitter::handle:vertical {
    background-color: #E1DFDD;
    height: 8px;
    margin: 4px 0px;
    border-radius: 4px;
}

QSplitter::handle:vertical:hover {
    background-color: #0F6CBD;
}

QTabWidget::pane {
    border: 1px solid #E1DFDD;
    border-radius: 6px;
    background-color: #FFFFFF;
    padding: 6px;
}

QTabBar::tab {
    background-color: #F3F2F1;
    border: 1px solid #E1DFDD;
    border-bottom: none;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    padding: 8px 16px;
    font-weight: 600;
    color: #323130;
}

QTabBar::tab:selected {
    background-color: #FFFFFF;
    color: #0F6CBD;
    border-bottom: 2px solid #0F6CBD;
}

/* Large Accessible Buttons */
QPushButton#PrimaryButton {
    background-color: #0F6CBD;
    color: #FFFFFF;
    border: none;
    border-radius: 6px;
    padding: 10px 24px;
    font-size: 12.5pt;
    font-weight: 600;
    min-height: 42px;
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
    padding: 7px 16px;
    font-size: 11.5pt;
    font-weight: 600;
    min-height: 34px;
}

QPushButton#SecondaryButton:hover {
    background-color: #F3F2F1;
}

QPushButton#CompactButton {
    background-color: #FFFFFF;
    color: #201F1E;
    border: 1px solid #8A8886;
    border-radius: 5px;
    padding: 4px 12px;
    font-size: 10.5pt;
    font-weight: 600;
    min-height: 26px;
}

QPushButton#CompactButton:hover {
    background-color: #F3F2F1;
}

/* Status Bar & Progress */
QStatusBar {
    background-color: #FFFFFF;
    border-top: 1px solid #E1DFDD;
    color: #323130;
    font-size: 11pt;
    padding: 4px 12px;
}

QProgressBar {
    border: 1px solid #D2D0CE;
    border-radius: 5px;
    text-align: center;
    background-color: #EDEBE9;
    min-height: 18px;
    font-size: 10pt;
    font-weight: 600;
}

QProgressBar::chunk {
    background-color: #0F6CBD;
    border-radius: 4px;
}
"""
