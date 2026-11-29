"""Look of the application (Qt style sheet)."""

ACCENT = '#009FDA'
NAVY = '#0B2545'
BG = '#F3F5F8'

QSS = f"""
* {{ font-family: 'Segoe UI', 'Noto Sans', 'DejaVu Sans'; font-size: 10pt; }}
QMainWindow, QWidget#content {{ background: {BG}; }}
QWidget#sidebar {{ background: {NAVY}; }}
QLabel#brand {{ color: white; font-size: 15pt; font-weight: 700; padding: 18px 16px 2px 16px; }}
QLabel#brandsub {{ color: #9FB3C8; font-size: 8.5pt; padding: 0 16px 14px 16px; }}
QListWidget#nav {{ background: transparent; border: none; color: #D6E2EE; outline: 0; }}
QListWidget#nav::item {{ padding: 11px 14px; margin: 2px 8px; border-radius: 8px; }}
QListWidget#nav::item:hover {{ background: #173A63; }}
QListWidget#nav::item:selected {{ background: {ACCENT}; color: white; font-weight: 600; }}
QLabel#pagetitle {{ font-size: 17pt; font-weight: 700; color: {NAVY}; }}
QLabel#pagesub {{ color: #5B6B7B; }}
QFrame#card {{ background: white; border: 1px solid #E1E6EC; border-radius: 12px; }}
QLabel#cardtitle {{ font-size: 11pt; font-weight: 700; color: {NAVY}; }}
QLabel#hint {{ color: #6B7B8B; font-size: 9pt; }}
QLabel#statnum {{ font-size: 20pt; font-weight: 700; color: {ACCENT}; }}
QLabel#statlbl {{ color: #5B6B7B; font-size: 9pt; }}
QPushButton {{ background: white; border: 1px solid #C9D3DD; border-radius: 7px; padding: 6px 14px; color: {NAVY}; }}
QPushButton:hover {{ border-color: {ACCENT}; color: {ACCENT}; }}
QPushButton#primary {{ background: {ACCENT}; border: none; color: white; font-weight: 600; padding: 8px 18px; }}
QPushButton#primary:hover {{ background: #0089BD; color: white; }}
QPushButton#primary:disabled {{ background: #9FD3EA; }}
QLineEdit, QPlainTextEdit, QComboBox, QDoubleSpinBox, QSpinBox {{
    background: white; border: 1px solid #C9D3DD; border-radius: 6px; padding: 5px 7px; }}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus {{ border: 1px solid {ACCENT}; }}
QTableWidget, QTreeWidget {{ background: white; border: 1px solid #E1E6EC; border-radius: 8px;
    gridline-color: #EEF1F5; selection-background-color: #D7EEF8; selection-color: {NAVY}; }}
QHeaderView::section {{ background: #EEF3F8; color: {NAVY}; font-weight: 600; border: none;
    border-right: 1px solid #E1E6EC; padding: 6px; }}
QTabWidget::pane {{ border: none; }}
QTabBar::tab {{ background: transparent; padding: 7px 16px; color: #5B6B7B; border-bottom: 2px solid transparent; }}
QTabBar::tab:selected {{ color: {NAVY}; border-bottom: 2px solid {ACCENT}; font-weight: 600; }}
QProgressBar {{ border: none; background: #E1E6EC; border-radius: 4px; height: 8px; text-align: center; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 4px; }}
QStatusBar {{ background: white; color: #5B6B7B; }}
QCheckBox::indicator {{ width: 16px; height: 16px; }}
QScrollArea {{ border: none; background: transparent; }}
"""

SEV_COLORS = {'ERROR': '#F8CBAD', 'WARNING': '#FFF2CC', 'INFO': '#DDEBF7'}
CRITERIA_COLORS = {'Intolerable': '#F8CBAD', 'ALARP': '#FFF2CC', 'Broadly acceptable': '#E2F0D9',
                   'Exceeds criterion': '#F8CBAD', 'Within criterion': '#E2F0D9'}
