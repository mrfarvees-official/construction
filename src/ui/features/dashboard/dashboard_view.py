"""Application shell with sidebar navigation and replaceable feature panels."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from src.services.audit_log_service import AuditLogService
from src.services.auth_service import AuthenticatedUser
from src.services.configuration_service import ConfigurationService
from src.ui.features.settings.settings_view import SettingsView
from src.ui.shared.theme_manager import ThemeManager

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
        theme_manager: ThemeManager | None = None,
    ) -> None:
        super().__init__()
        self.user = user
        self.theme_manager = theme_manager or ThemeManager(configuration_service)
        if theme_manager is None:
            self.theme_manager.apply_saved()
        self.pages: dict[str, QWidget] = {}
        self.navigation_buttons: dict[str, QPushButton] = {}

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_sidebar())

        self.page_stack = QStackedWidget()
        self.page_stack.setObjectName("contentPanel")
        root.addWidget(self.page_stack, 1)

        self._add_page("Dashboard", _OverviewPage(user.full_name))
        for name, description in _NAVIGATION[1:]:
            self._add_page(name, _PlaceholderPage(name, description))
        self._add_page(
            "Settings",
            SettingsView(configuration_service, audit_log, self.theme_manager),
        )
        self._show_page("Dashboard")

    def _build_sidebar(
        self,
    ) -> QFrame:
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(SIDEBAR_WIDTH)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(16, 22, 16, 16)
        layout.setSpacing(4)
        brand = QLabel("CONSTRUCTION")
        brand.setObjectName("brand")
        brand.setStyleSheet("font-size: 17px; font-weight: 700; letter-spacing: 1px;")
        subtitle = QLabel("PROJECT MANAGEMENT")
        subtitle.setObjectName("brandSubtitle")
        subtitle.setStyleSheet("font-size: 10px; font-weight: 600; letter-spacing: 1px;")
        layout.addWidget(brand)
        layout.addWidget(subtitle)

        section = QLabel("WORKSPACE")
        section.setObjectName("sectionLabel")
        section.setStyleSheet("font-size: 10px; font-weight: 700; padding: 18px 12px 6px;")
        layout.addWidget(section)
        for name, _ in _NAVIGATION:
            button = QPushButton(name)
            button.setObjectName("sidebarNav")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(self._on_navigation_clicked)
            self.navigation_buttons[name] = button
            layout.addWidget(button)

        layout.addStretch(1)
        separator = QFrame()
        separator.setFrameShape(QFrame.Shape.HLine)
        layout.addWidget(separator)

        profile_button = QToolButton()
        profile_button.setObjectName("profileButton")
        profile_button.setText(f"{self.user.full_name}\n{self.user.email}")
        icon_path = Path(__file__).resolve().parents[2] / "shared" / "icons" / "user.svg"
        profile_button.setIcon(QIcon(str(icon_path)))
        profile_button.setIconSize(QSize(20, 20))
        profile_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        profile_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        profile_button.setCursor(Qt.CursorShape.PointingHandCursor)
        profile_button.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Fixed,
        )
        profile_button.setMinimumHeight(58)
        profile_menu = QMenu(profile_button)
        settings_action = profile_menu.addAction("Settings")
        settings_action.triggered.connect(lambda: self._show_page("Settings"))
        profile_menu.addSeparator()
        sign_out_action = profile_menu.addAction("Sign out")
        sign_out_action.triggered.connect(self.logged_out.emit)
        profile_button.setMenu(profile_menu)
        self.profile_button = profile_button
        layout.addWidget(profile_button)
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
        heading.setObjectName("heading")
        heading.setStyleSheet("font-size: 25px; font-weight: 700;")
        subtitle = QLabel(f"Welcome back, {user_name}. Here is your project summary.")
        subtitle.setObjectName("mutedText")
        subtitle.setStyleSheet("font-size: 13px;")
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
        activity.setObjectName("activityCard")
        activity_layout = QVBoxLayout(activity)
        activity_layout.setContentsMargins(20, 18, 20, 20)
        activity_title = QLabel("Recent activity")
        activity_title.setStyleSheet("font-size: 15px; font-weight: 600;")
        activity_empty = QLabel("Activity will appear here as your team works on projects.")
        activity_empty.setObjectName("mutedText")
        activity_empty.setStyleSheet("padding-top: 20px;")
        activity_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        activity_layout.addWidget(activity_title)
        activity_layout.addWidget(activity_empty, 1)
        layout.addWidget(activity, 1)


class _MetricCard(QFrame):
    def __init__(self, label: str, value: str) -> None:
        super().__init__()
        self.setMinimumHeight(112)
        self.setObjectName("metricCard")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 15, 16, 15)
        layout.setSpacing(12)
        caption = QLabel(label)
        caption.setObjectName("mutedText")
        caption.setStyleSheet("font-size: 12px;")
        number = QLabel(value)
        number.setStyleSheet("font-size: 24px; font-weight: 700;")
        layout.addWidget(caption)
        layout.addWidget(number)


class _PlaceholderPage(QWidget):
    def __init__(self, title_text: str, description: str) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 30, 32, 32)
        layout.setSpacing(10)

        title = QLabel(title_text)
        title.setObjectName("heading")
        title.setStyleSheet("font-size: 25px; font-weight: 700;")
        subtitle = QLabel(description)
        subtitle.setObjectName("mutedText")
        subtitle.setStyleSheet("font-size: 13px;")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        empty_panel = QFrame()
        empty_panel.setObjectName("emptyPanel")
        empty_layout = QVBoxLayout(empty_panel)
        empty_layout.setContentsMargins(24, 24, 24, 24)
        empty_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        message = QLabel(f"{title_text} workspace")
        message.setStyleSheet("font-size: 16px; font-weight: 600;")
        note = QLabel("This workspace will be available in a future update.")
        note.setObjectName("mutedText")
        empty_layout.addWidget(message)
        empty_layout.addWidget(note)
        layout.addWidget(empty_panel, 1)
