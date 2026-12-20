"""Application shell with sidebar navigation and replaceable feature panels."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from src.services.audit_log_service import AuditLogService
from src.services.auth_service import AuthenticatedUser
from src.services.configuration_service import ConfigurationService
from src.ui.features.settings.settings_view import SettingsView

SIDEBAR_WIDTH = 248
_NAVIGATION = (
    ("Dashboard", "Dashboard"),
    ("Projects", "Projects"),
    ("Work Orders", "Work Orders"),
    ("Schedule", "Schedule"),
    ("Team", "Team"),
    ("Reports", "Reports"),
)


class DashboardView(QWidget):
    """Signed-in application shell."""

    logged_out = Signal()

    def __init__(
        self,
        user: AuthenticatedUser,
        configuration_service: ConfigurationService,
        audit_log: AuditLogService,
    ) -> None:
        super().__init__()
        self.user = user
        self.pages: dict[str, QWidget] = {}
        self.navigation_buttons: dict[str, QPushButton] = {}

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_sidebar())

        self.page_stack = QStackedWidget()
        self.page_stack.setObjectName("contentPanel")
        self.page_stack.setStyleSheet("#contentPanel { background: #F7F9FC; }")
        root.addWidget(self.page_stack, 1)

        self._add_page("Dashboard", _OverviewPage(user.full_name))
        for name, description in _NAVIGATION[1:]:
            self._add_page(name, _PlaceholderPage(name, description))
        self._add_page(
            "Settings",
            SettingsView(configuration_service, audit_log),
        )
        self._show_page("Dashboard")

    def _build_sidebar(
        self,
    ) -> QFrame:
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(SIDEBAR_WIDTH)
        sidebar.setStyleSheet(
            """
            QFrame#sidebar {
                background: #FFFFFF;
                border-right: 1px solid #E5EAF1;
            }
            QLabel#brand {
                color: #172B4D;
                font-size: 17px;
                font-weight: 700;
                letter-spacing: 1px;
            }
            QLabel#brandSubtitle {
                color: #7A8699;
                font-size: 10px;
                font-weight: 600;
                letter-spacing: 1px;
            }
            QLabel#sectionLabel {
                color: #7A8699;
                font-size: 10px;
                font-weight: 700;
                letter-spacing: 1px;
                padding: 18px 12px 6px;
            }
            QPushButton {
                border: 0;
                border-radius: 6px;
                color: #475467;
                background: transparent;
                font-size: 13px;
                font-weight: 500;
                padding: 11px 12px;
                text-align: left;
            }
            QPushButton:hover {
                color: #172B4D;
                background: #F2F4F7;
            }
            QPushButton[active="true"] {
                color: #155EEF;
                background: #EFF4FF;
                font-weight: 600;
            }
            QPushButton#sidebarSecondary {
                color: #667085;
            }
            """
        )

        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(16, 22, 16, 16)
        layout.setSpacing(4)
        brand = QLabel("CONSTRUCTION")
        brand.setObjectName("brand")
        subtitle = QLabel("PROJECT MANAGEMENT")
        subtitle.setObjectName("brandSubtitle")
        layout.addWidget(brand)
        layout.addWidget(subtitle)

        section = QLabel("WORKSPACE")
        section.setObjectName("sectionLabel")
        layout.addWidget(section)
        for name, _ in _NAVIGATION:
            button = QPushButton(name)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(self._on_navigation_clicked)
            self.navigation_buttons[name] = button
            layout.addWidget(button)

        layout.addStretch(1)
        separator = QFrame()
        separator.setFrameShape(QFrame.Shape.HLine)
        separator.setStyleSheet("color: #EAECF0;")
        layout.addWidget(separator)

        settings_button = QPushButton("Settings")
        settings_button.setCursor(Qt.CursorShape.PointingHandCursor)
        settings_button.clicked.connect(self._on_navigation_clicked)
        self.navigation_buttons["Settings"] = settings_button
        layout.addWidget(settings_button)

        profile = QFrame()
        profile.setStyleSheet("QFrame { background: #F8FAFC; border-radius: 8px; }")
        profile_layout = QVBoxLayout(profile)
        profile_layout.setContentsMargins(10, 10, 10, 10)
        name = QLabel(self.user.full_name)
        name.setStyleSheet("color: #344054; font-weight: 600;")
        email = QLabel(self.user.email)
        email.setStyleSheet("color: #667085; font-size: 11px;")
        email.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        profile_layout.addWidget(name)
        profile_layout.addWidget(email)
        layout.addWidget(profile)

        sign_out_button = QPushButton("Sign out")
        sign_out_button.setObjectName("sidebarSecondary")
        sign_out_button.setCursor(Qt.CursorShape.PointingHandCursor)
        sign_out_button.clicked.connect(self.logged_out.emit)
        layout.addWidget(sign_out_button)
        return sidebar

    def _on_navigation_clicked(self) -> None:
        button = self.sender()
        if isinstance(button, QPushButton):
            self._show_page(button.text())

    def _add_page(self, name: str, page: QWidget) -> None:
        self.pages[name] = page
        self.page_stack.addWidget(page)

    def _show_page(self, name: str) -> None:
        self.page_stack.setCurrentWidget(self.pages[name])
        for page_name, button in self.navigation_buttons.items():
            active = page_name == name
            button.setProperty("active", active)
            button.style().unpolish(button)
            button.style().polish(button)


class _OverviewPage(QWidget):
    def __init__(self, user_name: str) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 30, 32, 32)
        layout.setSpacing(22)

        heading = QLabel("Dashboard")
        heading.setStyleSheet("color: #172B4D; font-size: 25px; font-weight: 700;")
        subtitle = QLabel(f"Welcome back, {user_name}. Here is your project summary.")
        subtitle.setStyleSheet("color: #667085; font-size: 13px;")
        layout.addWidget(heading)
        layout.addWidget(subtitle)

        metrics = QGridLayout()
        metrics.setSpacing(16)
        for index, (label, value) in enumerate(
            (
                ("Active projects", "—"),
                ("Open work orders", "—"),
                ("Upcoming milestones", "—"),
                ("Team members", "—"),
            )
        ):
            card = _MetricCard(label, value)
            metrics.addWidget(card, 0, index)
        layout.addLayout(metrics)

        activity = QFrame()
        activity.setStyleSheet(
            "QFrame { background: #FFFFFF; border: 1px solid #EAECF0; border-radius: 8px; }"
        )
        activity_layout = QVBoxLayout(activity)
        activity_layout.setContentsMargins(20, 18, 20, 20)
        activity_title = QLabel("Recent activity")
        activity_title.setStyleSheet("color: #344054; font-size: 15px; font-weight: 600;")
        activity_empty = QLabel("Activity will appear here as your team works on projects.")
        activity_empty.setStyleSheet("color: #667085; padding-top: 20px;")
        activity_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        activity_layout.addWidget(activity_title)
        activity_layout.addWidget(activity_empty, 1)
        layout.addWidget(activity, 1)


class _MetricCard(QFrame):
    def __init__(self, label: str, value: str) -> None:
        super().__init__()
        self.setMinimumHeight(112)
        self.setStyleSheet(
            "QFrame { background: #FFFFFF; border: 1px solid #EAECF0; border-radius: 8px; }"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 15, 16, 15)
        layout.setSpacing(12)
        caption = QLabel(label)
        caption.setStyleSheet("color: #667085; font-size: 12px;")
        number = QLabel(value)
        number.setStyleSheet("color: #172B4D; font-size: 24px; font-weight: 700;")
        layout.addWidget(caption)
        layout.addWidget(number)


class _PlaceholderPage(QWidget):
    def __init__(self, title_text: str, description: str) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 30, 32, 32)
        layout.setSpacing(10)

        title = QLabel(title_text)
        title.setStyleSheet("color: #172B4D; font-size: 25px; font-weight: 700;")
        subtitle = QLabel(description)
        subtitle.setStyleSheet("color: #667085; font-size: 13px;")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        empty_panel = QFrame()
        empty_panel.setStyleSheet(
            "QFrame { background: #FFFFFF; border: 1px solid #EAECF0; border-radius: 8px; }"
        )
        empty_layout = QVBoxLayout(empty_panel)
        empty_layout.setContentsMargins(24, 24, 24, 24)
        empty_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        message = QLabel(f"{title_text} workspace")
        message.setStyleSheet("color: #344054; font-size: 16px; font-weight: 600;")
        note = QLabel("This workspace will be available in a future update.")
        note.setStyleSheet("color: #667085;")
        empty_layout.addWidget(message)
        empty_layout.addWidget(note)
        layout.addWidget(empty_panel, 1)
