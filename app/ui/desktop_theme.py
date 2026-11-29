"""Hybrid Lite Tactical styles and lightweight icons for the desktop shell."""

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QPolygonF

BACKGROUND = "#12191d"
SURFACE = "#192328"
RAISED = "#202d32"
BORDER = "#34454b"
CONTROL_BORDER = "#52666e"
TEXT = "#edf2ef"
MUTED = "#a9bbc1"
OLIVE = "#bdd393"
OLIVE_DARK = "#405b47"
AMBER = "#e0b47c"
DISABLED = "#829196"

SMALL = 8
SPACING = 12
CARD_PADDING = 18
PAGE_PADDING = 24
DASHBOARD_MAX_WIDTH = 1360

NAVIGATION = (
    ("home", "Home"), ("my_pmc", "My PMC"), ("quests", "Quests"),
    ("items", "Items"), ("flea", "Flea Market"), ("maps", "Maps"),
    ("settings", "Settings"),
)

# Each stroke uses the same 24-unit viewbox. Render once per button, including
# high-DPI and disabled states.
_STROKES = {
    "brand": (((4, 7), (12, 3), (20, 7), (20, 15), (12, 21), (4, 15), (4, 7)),
              ((8, 14), (12, 10), (16, 14))),
    "home": (((3, 11), (12, 4), (21, 11)), ((6, 10), (6, 20), (18, 20), (18, 10)),
             ((10, 20), (10, 14), (14, 14), (14, 20))),
    "my_pmc": (((5, 6), (12, 3), (19, 6), (18, 15), (12, 21), (6, 15), (5, 6)),
               ((9, 12), (11, 14), (15, 9))),
    "quests": (((6, 4), (16, 4), (19, 7), (19, 20), (6, 20), (6, 4)),
               ((9, 9), (15, 9)), ((9, 13), (16, 13)), ((9, 16), (14, 16))),
    "items": (((4, 8), (12, 4), (20, 8), (20, 16), (12, 20), (4, 16), (4, 8), (12, 12), (20, 8)),
              ((12, 12), (12, 20))),
    "flea": (((4, 8), (20, 8), (16, 4)), ((20, 16), (4, 16), (8, 20))),
    "maps": (((4, 7), (9, 4), (15, 7), (20, 4), (20, 17), (15, 20), (9, 17), (4, 20), (4, 7)),
             ((9, 4), (9, 17)), ((15, 7), (15, 20))),
    "pin": (((8, 4), (16, 4), (15, 7), (15, 10), (18, 13), (18, 15), (6, 15),
             (6, 13), (9, 10), (9, 7), (8, 4)), ((12, 15), (12, 21))),
    "companion": (((3, 5), (21, 5), (21, 17), (3, 17), (3, 5)),
                  ((8, 21), (16, 21)), ((12, 17), (12, 21)), ((7, 12), (10, 12), (12, 9), (15, 12), (17, 12))),
    "refresh": (((20, 5), (20, 10), (15, 10)),
                ((20, 10), (17, 6), (12, 4), (7, 6), (4, 10)),
                ((4, 19), (4, 14), (9, 14)),
                ((4, 14), (7, 18), (12, 20), (17, 18), (20, 14))),
    "settings": (((5, 6), (19, 6)), ((5, 12), (19, 12)), ((5, 18), (19, 18)),
                 ((9, 4), (9, 8)), ((15, 10), (15, 14)), ((10, 16), (10, 20))),
}


def icon(name, size=18, *, color_override=None):
    result = QIcon()
    for mode, state, color in (
        (QIcon.Mode.Normal, QIcon.State.Off, MUTED),
        (QIcon.Mode.Active, QIcon.State.Off, OLIVE),
        (QIcon.Mode.Normal, QIcon.State.On, OLIVE),
        (QIcon.Mode.Disabled, QIcon.State.Off, DISABLED),
        (QIcon.Mode.Disabled, QIcon.State.On, DISABLED),
    ):
        for scale in (1, 2):
            pixmap = QPixmap(size * scale, size * scale)
            pixmap.fill(Qt.GlobalColor.transparent)
            painter = QPainter(pixmap)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.scale(size * scale / 24, size * scale / 24)
            stroke_color = color_override or (OLIVE if name == "brand" else color)
            painter.setPen(QPen(QColor(stroke_color), 1.6, Qt.PenStyle.SolidLine,
                                Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            for stroke in _STROKES[name]:
                painter.drawPolyline(QPolygonF([QPointF(x, y) for x, y in stroke]))
            painter.end()
            pixmap.setDevicePixelRatio(scale)
            result.addPixmap(pixmap, mode, state)
    return result


PMC_STATUS_COLORS = {
    "positive": OLIVE, "warning": AMBER, "negative": "#f0a5a0", "muted": MUTED,
    "active": "#b2cee0", "available": "#a6c7ae",
}
PMC_DETAIL_CSS = f"body {{color: {TEXT}; font-size: 14px;}} a {{color: {OLIVE};}}"
CATALOG_DETAIL_CSS = PMC_DETAIL_CSS + (
    f"h3 {{color: {OLIVE}; margin-top: 14px; margin-bottom: 5px;}} "
    f"h4 {{color: {TEXT}; margin-bottom: 4px;}} "
    f"small {{color: {MUTED};}}"
)
PMC_TASK_EMPTY = (
    f'<p style="color:{OLIVE}; font-size:16px;"><b>Quest details</b></p>'
    f'<p style="color:{MUTED};">Select a quest to view known requirements and available actions.</p>'
)


DESKTOP_QSS = f"""
QWidget {{ background-color: {BACKGROUND}; color: {TEXT}; font-family: 'Segoe UI'; font-size: 13px; }}
QLabel {{ background-color: transparent; }}
QLabel[role="pageTitle"] {{ color: {TEXT}; font-size: 32px; font-weight: 700; }}
QLabel[role="sectionTitle"] {{ color: {TEXT}; font-size: 17px; font-weight: 600; }}
QLabel[role="muted"] {{ color: {MUTED}; }}
QLabel[role="dashboardDetail"] {{ color: {MUTED}; font-size: 14px; }}
QLabel[role="identity"] {{ color: {TEXT}; font-size: 18px; font-weight: 600; }}
QLabel[role="status"] {{ color: {AMBER}; }}
QLabel[role="sandboxBadge"] {{
    color: {AMBER}; background-color: #2a2821; border: 1px solid #534636;
    border-radius: 4px; padding: 2px 5px; font-size: 11px;
}}
QLabel[role="brand"] {{ color: {TEXT}; font-size: 15px; font-weight: 700; }}
QLabel[role="brandEdition"] {{ color: {OLIVE}; font-size: 11px; font-weight: 700; }}
QLabel[role="empty"] {{ color: {MUTED}; padding: 13px 15px; }}
QFrame[role="divider"] {{ background-color: {BORDER}; }}

QWidget#Sidebar {{ background-color: {SURFACE}; border-right: 1px solid {BORDER}; }}
QWidget#Sidebar QWidget#BrandBlock {{ background-color: transparent; }}
QPushButton, QLineEdit, QComboBox {{
    background-color: {RAISED}; border: 1px solid {CONTROL_BORDER};
    border-radius: 6px; padding: 7px 10px;
}}
QComboBox {{ padding-right: 24px; }}
QComboBox::drop-down {{ width: 21px; subcontrol-origin: padding; subcontrol-position: top right; }}
QComboBox QAbstractItemView {{ background-color: {SURFACE}; selection-background-color: {OLIVE_DARK}; }}
QLineEdit {{ placeholder-text-color: {MUTED}; }}
QPushButton:hover, QLineEdit:hover, QComboBox:hover {{ background-color: #29383d; border-color: #718288; }}
QPushButton:checked, QPushButton:pressed {{ background-color: {OLIVE_DARK}; color: {TEXT}; }}
QPushButton[role="primary"] {{ background-color: {OLIVE}; color: {BACKGROUND}; border-color: {OLIVE}; font-weight: 600; }}
QPushButton[role="primary"]:hover {{ background-color: #cfdfa9; color: {BACKGROUND}; }}
QPushButton[role="primary"]:pressed {{ background-color: #a8bd82; }}
QPushButton#NavButton, QPushButton#CompanionAction {{
    color: {MUTED}; background-color: transparent; text-align: left; font-size: 14px;
    border: 1px solid transparent; border-radius: 6px; padding: 7px 9px;
}}
QPushButton#NavButton:hover, QPushButton#CompanionAction:hover {{ color: {TEXT}; background-color: #2a383d; }}
QPushButton#NavButton:checked {{
    color: {TEXT}; background-color: #2d4036; border-color: {OLIVE_DARK};
    border-left: 3px solid {OLIVE}; padding-left: 7px; font-weight: 600;
}}
QPushButton#CompanionAction {{ color: {OLIVE}; background-color: transparent; border-color: #63765f; }}
QPushButton#CompanionAction:hover {{ color: {OLIVE}; background-color: #293537; border-color: {OLIVE}; }}

QWidget#SidebarProfile {{ background-color: transparent; }}
QWidget#SidebarProfile QLabel[role="sidebarCaption"] {{
    color: {MUTED}; font-size: 10px; font-weight: 600; letter-spacing: 1px; padding-left: 9px;
}}
QWidget#SidebarProfile QLabel[role="sidebarSeason"],
QWidget#SidebarProfile QLabel[role="sidebarFeedback"] {{
    color: {MUTED}; font-size: 11px; padding-left: 9px;
}}
QComboBox#SidebarMode {{
    background-color: {RAISED}; border-color: {BORDER};
    padding: 4px 24px 4px 9px; font-weight: 600;
}}
QToolButton#SidebarSeasonAction {{
    color: {MUTED}; background-color: transparent; border: 1px solid transparent;
    border-radius: 6px; padding: 3px 7px; font-size: 11px;
}}
QComboBox#SidebarMode:hover, QToolButton#SidebarSeasonAction:hover {{
    color: {TEXT}; background-color: #2a383d;
}}
QComboBox#SidebarMode:focus, QToolButton#SidebarSeasonAction:focus {{ border-color: {OLIVE}; }}
QComboBox#SidebarMode:disabled, QToolButton#SidebarSeasonAction:disabled {{
    color: {DISABLED}; background-color: transparent; border-color: transparent;
}}

QPushButton[role="mapLocation"] {{
    background-color: {SURFACE}; border-color: {BORDER};
}}
QPushButton[role="mapLocation"]:hover {{ background-color: #29383d; border-color: #718288; }}
QPushButton[role="mapLocation"]:focus {{ border-color: {OLIVE}; }}
QPushButton[role="mapLocation"]:pressed {{ background-color: {OLIVE_DARK}; border-color: {OLIVE}; }}
QLabel[role="mapLocationTitle"] {{ font-size: 16px; font-weight: 700; }}
QLabel[role="settingsNote"] {{ color: #bdcbd0; font-size: 14px; }}
QGroupBox[role="settingsCard"], QGroupBox[role="settingsWarning"] {{
    background-color: {SURFACE}; border: 1px solid {BORDER};
    border-radius: 8px; margin-top: 13px; padding: 8px;
}}
QGroupBox[role="settingsCard"]::title, QGroupBox[role="settingsWarning"]::title {{
    subcontrol-origin: margin; left: 10px; padding: 0 4px;
    color: {OLIVE}; font-size: 14px; font-weight: 700;
}}
QGroupBox[role="settingsCard"] QGroupBox[role="settingsCard"]::title {{ color: {TEXT}; }}
QGroupBox[role="settingsWarning"]::title {{ color: {AMBER}; }}
QGroupBox[role="settingsCard"] QCheckBox {{ background-color: transparent; }}
QPushButton[role="destructive"]:enabled {{ color: {AMBER}; }}
QFrame[role="card"], QFrame#HomeQuestCard {{
    background-color: {SURFACE}; border: 1px solid {BORDER}; border-radius: 8px;
}}
QFrame#HomeHero {{
    background-color: #1d2b29; border: 1px solid #42574a;
    border-left: 3px solid {OLIVE}; border-radius: 8px;
}}
QFrame#HomeQuestCard QWidget {{ background-color: transparent; }}
QFrame#HomeQuestCard QPushButton {{ background-color: {RAISED}; }}
QFrame#HomeQuestCard QPushButton:hover {{ background-color: #29383d; }}
QFrame#HomeQuestCard QPushButton#PinnedQuest {{
    text-align: left; color: {TEXT}; background-color: transparent;
    border: 1px solid transparent; padding: 7px 11px; font-size: 14px;
}}
QFrame#HomeQuestCard QPushButton#PinnedQuest:hover {{ background-color: #293b33; }}
QFrame#HomeQuestCard QPushButton#PinnedQuest:focus {{ border-color: {OLIVE}; }}

QListWidget, QTextBrowser, QTableView {{
    background-color: {SURFACE}; alternate-background-color: {RAISED};
    border: 1px solid {BORDER}; border-radius: 6px;
    selection-background-color: #365041; selection-color: {TEXT};
}}
QListWidget::item {{ padding: 6px; }}
QListWidget::item:hover:!selected, QTableView::item:hover:!selected {{ background-color: #2a383d; }}
QHeaderView::section {{
    background-color: {RAISED}; color: {MUTED}; padding: 6px 8px;
    border: none; border-bottom: 1px solid {BORDER};
}}
QHeaderView[role="sortableHeader"]::section:hover {{ color: {TEXT}; background-color: {RAISED}; }}
QHeaderView[role="sortableHeader"]::up-arrow, QHeaderView[role="sortableHeader"]::down-arrow {{
    image: none; width: 0; height: 0;
}}
QPushButton:focus, QLineEdit:focus, QComboBox:focus,
QPushButton#NavButton:focus, QPushButton#CompanionAction:focus,
QListWidget:focus, QTableView:focus {{ border-color: {OLIVE}; }}
QPushButton:disabled, QLineEdit:disabled, QComboBox:disabled,
QPushButton#NavButton:disabled, QPushButton#CompanionAction:disabled {{
    color: {DISABLED}; background-color: {SURFACE}; border-color: {BORDER};
}}

QTabWidget[role="pmcTabs"]::pane {{ border: 1px solid {BORDER}; border-radius: 6px; }}
QTabWidget[role="pmcTabs"] QTabBar::tab {{
    background: {SURFACE}; color: {MUTED}; border: 1px solid {BORDER};
    padding: 6px 9px; margin-right: 2px; border-top-left-radius: 5px; border-top-right-radius: 5px;
}}
QTabWidget[role="pmcTabs"] QTabBar::tab:selected {{
    background: {OLIVE_DARK}; color: {TEXT}; border-bottom: 2px solid {OLIVE};
}}
QTabWidget[role="pmcTabs"] QTabBar::tab:hover:!selected {{ background: {RAISED}; color: {TEXT}; }}
QTabWidget[role="pmcTabs"] QTabBar::tab:focus {{ border-color: {OLIVE}; }}
QFrame[role="metricCard"] {{ background: {RAISED}; border: 1px solid {BORDER}; border-radius: 6px; }}
QLabel[role="metricValue"] {{ color: {OLIVE}; font-size: 22px; font-weight: 700; }}
QLabel[role="warning"] {{ color: {AMBER}; }}
QLabel[role="positive"] {{ color: {OLIVE}; }}
QLabel[role="negative"] {{ color: #f0a5a0; }}
QFrame[role="checklistRow"] {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 6px; }}
QFrame[role="checklistRow"][rowState="next"] {{ border-color: {OLIVE_DARK}; background: #22332b; }}
QFrame[role="checklistRow"][rowState="future"] QLabel[role="dashboardDetail"] {{ color: {MUTED}; }}
QFrame#HideoutStationCard, QFrame#MainGoalCard, QToolButton[role="pmcItem"] {{
    background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 7px;
}}
QFrame#HideoutStationCard[selected="true"], QFrame#MainGoalCard[selected="true"],
QToolButton[role="pmcItem"]:checked {{ background: #293832; border-color: {OLIVE}; }}
QToolButton[role="pmcItem"]:hover, QToolButton[role="pmcSection"]:hover {{ background: {RAISED}; }}
QToolButton[role="pmcSection"] {{ color: {OLIVE}; background: transparent; padding: 4px; font-weight: 600; }}
QTreeWidget[role="pmcList"], QTableWidget[role="pmcList"] {{
    background: {SURFACE}; alternate-background-color: {RAISED}; border: 1px solid {BORDER};
    selection-background-color: {OLIVE_DARK}; selection-color: {TEXT};
}}
QLabel[role="itemTitle"] {{ font-weight: 600; color: {TEXT}; }}
QToolButton[role="pmcItem"]:focus {{ border-color: {OLIVE}; }}
QToolButton[role="pmcSection"][tone="warning"] {{ color: {AMBER}; }}
QTableWidget[role="pmcList"]::item:selected, QTreeWidget[role="pmcList"]::item:selected {{
    background: {OLIVE_DARK}; color: {TEXT}; border: none;
}}

QLabel[role="pmcContext"] {{ color: {MUTED}; font-size: 14px; }}
QLabel[role="pmcLead"], QLabel[role="pmcNeed"] {{ color: {OLIVE}; font-size: 14px; font-weight: 600; }}
QLabel[role="pmcItemName"] {{ color: {TEXT}; font-size: 14px; font-weight: 600; }}
QLabel[role="pmcItemCounts"] {{ color: {MUTED}; font-size: 12px; }}
QLabel[role="pmcProgress"] {{ color: {OLIVE}; font-size: 14px; font-weight: 700; }}
QToolButton[role="pmcLevelStep"] {{
    background: {RAISED}; border: 1px solid {CONTROL_BORDER}; border-radius: 5px;
    color: {TEXT}; font-size: 15px; font-weight: 600;
}}
QToolButton[role="pmcLevelStep"]:hover, QToolButton[role="pmcLevelStep"]:focus {{ border-color: {OLIVE}; }}
QToolButton[role="pmcLevelStep"]:disabled {{ color: {DISABLED}; border-color: {BORDER}; }}
QFrame#MainGoalCard[selected="true"] {{ border-left: 3px solid {OLIVE}; }}
QTreeWidget[role="pmcList"]::item {{ padding: 2px 3px; }}

QScrollArea#QuestObjectives, QGraphicsView#QuestGuideImage {{
    background: {BACKGROUND}; border: 1px solid {BORDER}; border-radius: 6px;
}}


QLabel[role="catalogImage"] {{
    background: {BACKGROUND}; color: {MUTED}; border: 1px solid {BORDER}; border-radius: 6px;
}}
QLabel[role="marketValue"] {{ color: {OLIVE}; font-weight: 600; font-size: 16px; }}
QListWidget#CatalogResults::item:selected, QTableWidget#CatalogResults::item:selected {{
    background: {OLIVE_DARK}; color: {TEXT};
}}
QListWidget#CatalogResults::item:selected {{ border-left: 3px solid {OLIVE}; padding-left: 3px; }}
"""


# The overlay paints its own adjustable background. Style its controls and
# translucent surfaces without giving its children an opaque window fill.
COMPANION_QSS = f"""
QWidget#CompanionSecondScreen, QDialog#CompanionGuide {{ background-color: {BACKGROUND}; }}
QLabel, QPushButton, QLineEdit, QSpinBox, QListWidget, QCheckBox, QTabBar {{
    color: {TEXT}; font-family: 'Segoe UI'; font-size: 12px;
}}
QLabel {{ background: transparent; }}
QLabel[role="companionHeading"] {{ color: {OLIVE}; font-weight: 700; font-size: 15px; }}
QLabel[role="companionTitle"] {{ color: {TEXT}; font-weight: 700; font-size: 13px; }}
QLabel[role="companionMuted"] {{ color: {MUTED}; }}
QLabel[role="companionPositive"] {{ color: {OLIVE}; font-weight: 600; }}
QLabel[role="companionWarning"] {{ color: {AMBER}; }}
QScrollArea, QGraphicsView, QListWidget {{ background: transparent; border: none; }}
QPushButton, QLineEdit, QSpinBox {{
    background: rgba(32, 45, 50, 220); border: 1px solid {CONTROL_BORDER};
    border-radius: 5px; padding: 3px 7px;
}}
QLineEdit {{ padding: 4px 6px; }}
QPushButton:hover, QLineEdit:hover {{ background: #29383d; border-color: #718288; }}
QPushButton:pressed, QPushButton:checked {{ background: {OLIVE_DARK}; border-color: {OLIVE}; }}
QPushButton:focus, QLineEdit:focus, QSpinBox:focus, QListWidget:focus {{ border-color: {OLIVE}; }}
QPushButton:disabled {{ color: {DISABLED}; border-color: {BORDER}; }}
QPushButton[role="companionQuest"] {{ text-align: left; font-weight: 700; }}
QPushButton[role="companionAction"] {{ color: {OLIVE}; }}
QPushButton[role="companionExit"] {{ color: {AMBER}; }}
QPushButton#CompanionHandle {{
    background: #242B30; color: #E0E5E6; border: 1px solid #465057;
    border-radius: 7px; font-size: 11px; font-weight: 700; padding: 0;
}}
QPushButton#CompanionHandle:hover {{ background: #30383E; border-color: #626E75; }}
QPushButton#CompanionHandle:pressed {{ background: #1C2327; border-color: #626E75; }}
QTabBar::tab {{
    background: rgba(32, 45, 50, 200); color: {MUTED}; border: 1px solid {BORDER};
    padding: 3px 8px; margin-right: 2px; border-top-left-radius: 4px; border-top-right-radius: 4px;
}}
QTabBar::tab:hover {{ color: {TEXT}; border-color: {CONTROL_BORDER}; }}
QTabBar::tab:selected {{ background: {OLIVE_DARK}; color: {TEXT}; border-bottom: 2px solid {OLIVE}; }}
QFrame#QuestCard, QFrame#CompanionItem {{
    background: rgba(32, 45, 50, 145); border: 1px solid {BORDER}; border-radius: 6px;
}}
QFrame[role="companionDivider"] {{ background: {BORDER}; }}
QListWidget#CompanionMapList::item {{
    background: rgba(32, 45, 50, 145); border-bottom: 1px solid {BORDER}; padding: 6px 8px;
}}
QListWidget#CompanionMapList::item:hover {{ background: #29383d; }}
QListWidget#CompanionMapList::item:selected {{ background: {OLIVE_DARK}; color: {TEXT}; }}
QGraphicsView[role="companionImage"] {{ border: 1px solid {BORDER}; border-radius: 5px; }}
QLabel[role="companionQuickValue"] {{ color: {TEXT}; font-weight: 600; }}
QSlider::groove:horizontal {{ background: {BORDER}; height: 4px; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {OLIVE}; width: 12px; margin: -4px 0; border-radius: 5px; }}
"""
