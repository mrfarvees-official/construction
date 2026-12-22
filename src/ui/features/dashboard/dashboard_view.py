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
from src.services.authorization_service import AuthorizationService
from src.services.company_profile_service import CompanyProfileService
from src.services.configuration_service import ConfigurationService
from src.ui.features.settings.settings_view import SettingsView
from src.services.user_management_service import UserManagementService
from src.services.construction_records_service import ConstructionRecordsService
from src.ui.features.projects.records_view import RecordsView
from src.ui.features.users.user_management_view import UserManagementView
from src.ui.shared.theme_manager import ThemeManager

SIDEBAR_WIDTH = 248
_NAVIGATION = (
    ("Dashboard", "Dashboard"),
    ("Customers", "Customer records"),
    ("Worklocations", "Project locations"),
    ("Projects", "Construction projects"),
    ("Users", "Company users"),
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
        authorization: AuthorizationService | None = None,
    ) -> None:
        super().__init__()
        self.user = user
        self.configuration_service = configuration_service
        self.authorization = authorization
        self.audit_log = audit_log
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
        if authorization is not None:
            records_service = ConstructionRecordsService(authorization.data_controller, audit_log, authorization)
            for name, resource in (("Customers", "customers"), ("Worklocations", "worklocations"), ("Projects", "projects")):
                if authorization.can(user.roles, resource, "view", user_id=user.id):
                    self._add_page(name, RecordsView(user, records_service, resource))
        self._add_page(
            "Settings",
            SettingsView(
                configuration_service,
                audit_log,
                self.theme_manager,
                actor=user,
                business_data=authorization.data_controller if authorization else None,
                authorization=authorization,
            ),
        )
        if authorization is not None and authorization.can(
            user.roles, "users", "view", user_id=user.id
        ):
            user_service = UserManagementService(
                authorization.data_controller, audit_log, authorization
            )
            self._add_page("Users", UserManagementView(user, user_service))
        self._show_page("Dashboard")

    def _build_sidebar(
        self,
    ) -> QFrame:
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(SIDEBAR_WIDTH)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(16, 22, 16, 16)
        sidebar_spacing = self.configuration_service.get_setting("ui.layout.sidebar_spacing_px")
        layout.setSpacing(sidebar_spacing if isinstance(sidebar_spacing, int) else 2)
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
            if name in ("Worklocations", "Projects"):
                continue
            resource_key = name.casefold().replace(" ", "_")
            if self.authorization and not self.authorization.can(
                self.user.roles, resource_key, "view", user_id=self.user.id
            ):
                continue
            button = QPushButton(name)
            button.setObjectName("sidebarNav")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(self._on_navigation_clicked)
            self.navigation_buttons[name] = button
            layout.addWidget(button)

        project_children = []
        for name in ("Worklocations", "Projects"):
            resource_key = name.casefold()
            if self.authorization and not self.authorization.can(
                self.user.roles, resource_key, "view", user_id=self.user.id
            ):
                continue
            project_children.append(name)
        if project_children:
            group_button = QPushButton("▾  Projects")
            group_button.setObjectName("sidebarNav")
            group_button.setCheckable(True)
            group_button.setChecked(True)
            group_button.setCursor(Qt.CursorShape.PointingHandCursor)
            layout.addWidget(group_button)
            child_buttons = []
            for name in project_children:
                button = QPushButton("    " + name)
                button.setObjectName("sidebarNav")
                button.setProperty("pageName", name)
                button.setCursor(Qt.CursorShape.PointingHandCursor)
                button.clicked.connect(self._on_navigation_clicked)
                self.navigation_buttons[name] = button
                layout.addWidget(button)
                child_buttons.append(button)

            def toggle_project_group(expanded: bool) -> None:
                group_button.setText(("▾" if expanded else "▸") + "  Projects")
                for child in child_buttons:
                    child.setVisible(expanded)

            group_button.toggled.connect(toggle_project_group)

        layout.addStretch(1)
        separator = QFrame()
        separator.setFrameShape(QFrame.Shape.HLine)
        layout.addWidget(separator)

        profile_button = QToolButton()
        profile_button.setObjectName("profileButton")
        profile_button.setText(f"  {self.user.full_name}\n  {self.user.email}")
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
        if (
            self.authorization is not None
            and set(self.user.roles).intersection({"admin", "system_developer"})
            and self.authorization.can(
                self.user.roles, "company_profiles", "view", user_id=self.user.id
            )
        ):
            company_action = profile_menu.addAction("Company information")
            company_action.triggered.connect(self._show_company_profile)
            profile_menu.addSeparator()
        settings_action = profile_menu.addAction("Settings")
        settings_action.triggered.connect(lambda: self._show_page("Settings"))
        profile_menu.addSeparator()
        sign_out_action = profile_menu.addAction("Sign out")
        sign_out_action.triggered.connect(self.logged_out.emit)
        profile_button.setMenu(profile_menu)
        self.profile_button = profile_button
        layout.addWidget(profile_button)
        return sidebar

    def _show_company_profile(self) -> None:
        if self.authorization is None:
            return
        if not set(self.user.roles).intersection({"admin", "system_developer"}):
            return
        if not self.authorization.can(
            self.user.roles, "company_profiles", "view", user_id=self.user.id
        ):
            return
        from src.ui.features.company.company_profile_dialog import CompanyProfileDialog

        service = CompanyProfileService(
            self.authorization.data_controller, self.audit_log, self.authorization
        )
        CompanyProfileDialog(self.user, service, self).exec()

    def _on_navigation_clicked(self) -> None:
        button = self.sender()
        if isinstance(button, QPushButton):
            page_name = button.property("pageName") or button.text()
            self._show_page(str(page_name).strip())

    def _add_page(self, name: str, page: QWidget) -> None:
        self.pages[name] = page
        self.page_stack.addWidget(page)

    def _show_page(self, name: str) -> None:
        if name == "Users" and (
            self.authorization is None
            or not self.authorization.can(
                self.user.roles, "users", "view", user_id=self.user.id
            )
        ):
            return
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
        subtitle = QLabel(f"Welcome back, {user_name}. Here is your project summary.")
        subtitle.setObjectName("mutedText")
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
        activity_title.setObjectName("activityTitle")
        activity_empty = QLabel("Activity will appear here as your team works on projects.")
        activity_empty.setObjectName("mutedText")
        activity_empty.setObjectName("emptyHint")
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
        caption.setObjectName("metricCaption")
        number = QLabel(value)
        number.setObjectName("metricValue")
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
        subtitle = QLabel(description)
        subtitle.setObjectName("mutedText")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        empty_panel = QFrame()
        empty_panel.setObjectName("emptyPanel")
        empty_layout = QVBoxLayout(empty_panel)
        empty_layout.setContentsMargins(24, 24, 24, 24)
        empty_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        message = QLabel(f"{title_text} workspace")
        message.setObjectName("emptyMessage")
        note = QLabel("This workspace will be available in a future update.")
        note.setObjectName("mutedText")
        empty_layout.addWidget(message)
        empty_layout.addWidget(note)
        layout.addWidget(empty_panel, 1)
