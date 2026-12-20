import os
from pathlib import Path
from unittest.mock import patch

from alembic import command
from alembic.config import Config
from PySide6.QtCore import QPoint, QRect, QSize
from PySide6.QtGui import QFont, QPalette
from PySide6.QtWidgets import QApplication, QPushButton
from src.core.operating_mode import OperatingMode
from src.core.paths import AppPaths
from src.infrastructure.database.local.base import LocalBase
from src.infrastructure.database.local.connection import LocalDatabase
from src.infrastructure.database.providers import ConnectionSpec
from src.services.audit_log_service import AuditLogService
from src.services.auth_service import AuthenticatedUser
from src.services.configuration_service import ConfigurationService
from src.services.data_controller import DataController
from src.ui.features.auth.auth_window import _centered_position
from src.ui.features.dashboard.dashboard_view import SIDEBAR_WIDTH, DashboardView
from src.ui.features.settings.settings_view import SettingsView
from src.ui.shared.theme_manager import maximum_font_size_for_dimensions


def test_font_size_limit_increases_for_larger_displays():
    laptop_max = maximum_font_size_for_dimensions(1366, 768)
    desktop_max = maximum_font_size_for_dimensions(1920, 1080)

    assert laptop_max < desktop_max <= 32


def test_window_position_is_centered_in_display_geometry():
    position = _centered_position(QRect(200, 100, 1920, 1080), QSize(1280, 800))

    assert position == QPoint(520, 240)


def test_sidebar_navigation_and_settings_scope(qtbot, tmp_path):
    paths = AppPaths(
        data_dir=tmp_path / "data",
        config_dir=tmp_path / "config",
        cache_dir=tmp_path / "cache",
        log_dir=tmp_path / "logs",
    )
    local_database = LocalDatabase(paths.local_database)
    local_database.initialize()
    LocalBase.metadata.create_all(local_database.engine)
    configuration_service = ConfigurationService(local_database)
    business_url = f"sqlite:///{tmp_path / 'business.db'}"
    configuration_service.set_settings(
        {
            "database.backend": "sqlite",
            "database.url": business_url,
            "database.pool_pre_ping": True,
            "database.pool_recycle_seconds": 1800,
        }
    )
    project_root = Path(__file__).resolve().parents[1]
    migration_config = Config(str(project_root / "alembic-business.ini"))
    with patch.dict(os.environ, {"CONSTRUCTION_DATABASE_URL": business_url}):
        command.upgrade(migration_config, "head")
    data_controller = DataController.from_connection(
        ConnectionSpec("sqlite", {"url": business_url})
    )
    dashboard = DashboardView(
        AuthenticatedUser(1, "riley@example.com", "Riley Example"),
        configuration_service,
        AuditLogService(data_controller),
    )
    qtbot.addWidget(dashboard)
    dashboard.show()
    qtbot.wait(10)

    try:
        root_layout = dashboard.layout()
        assert root_layout is not None
        sidebar_item = root_layout.itemAt(0)
        assert sidebar_item is not None
        sidebar = sidebar_item.widget()
        assert sidebar is not None
        assert sidebar.minimumWidth() == SIDEBAR_WIDTH
        assert sidebar.maximumWidth() == SIDEBAR_WIDTH

        dashboard.navigation_buttons["Projects"].click()
        assert dashboard.page_stack.currentWidget() is dashboard.pages["Projects"]

        dashboard.navigation_buttons["Settings"].click()
        settings = dashboard.pages["Settings"]
        assert isinstance(settings, SettingsView)
        assert [settings.settings_tabs.tabText(i) for i in range(3)] == [
            "Local",
            "Cloud",
            "Appearance",
        ]
        assert [
            settings.local_settings.tabs.tabText(i)
            for i in range(settings.local_settings.tabs.count())
        ] == ["General", "Database", "Host", "Client"]

        settings.settings_tabs.setCurrentIndex(1)
        assert settings.settings_tabs.currentWidget() is settings.cloud_settings
        assert (
            configuration_service.get_application_configuration().mode == OperatingMode.STANDALONE
        )
        settings.settings_tabs.setCurrentIndex(0)
        assert settings.settings_tabs.currentWidget() is settings.local_settings

        settings.settings_tabs.setCurrentWidget(settings.appearance_settings)
        appearance_settings = settings.appearance_settings
        assert appearance_settings.form_layout.columnCount() == 4
        assert (
            appearance_settings.form_layout.itemAtPosition(0, 1).widget()
            is appearance_settings.theme
        )
        assert (
            appearance_settings.form_layout.itemAtPosition(0, 3).widget()
            is appearance_settings.font_family
        )
        accent_picker = next(
            button
            for button in appearance_settings.findChildren(QPushButton)
            if button.text() == "Choose..."
        )
        with patch.object(appearance_settings, "_choose_color") as choose_color:
            accent_picker.click()
            choose_color.assert_called_once_with(appearance_settings.color_fields["accent"])
        appearance_settings.theme.setCurrentIndex(appearance_settings.theme.findData("light"))
        appearance_settings.color_fields["accent"].setText("#336699")
        appearance_settings.color_fields["background"].setText("#EEF2F6")
        selected_size = appearance_settings.font_size.maximum()
        appearance_settings.font_size.setValue(selected_size)
        selected_font = appearance_settings.font_family.currentFont().family()
        save_button = next(
            button
            for button in appearance_settings.findChildren(QPushButton)
            if button.text() == "Save changes"
        )
        save_button.click()
        assert configuration_service.get_setting("ui.theme") == "light"
        assert configuration_service.get_setting("ui.colors.accent") == "#336699"
        assert configuration_service.get_setting("ui.font.family") == selected_font
        assert configuration_service.get_setting("ui.font.size") == selected_size
        app = QApplication.instance()
        assert app is not None
        assert app.font().family() == selected_font
        assert app.font().pointSize() == selected_size
        assert app.palette().color(QPalette.ColorRole.Window).name() == "#eef2f6"
        assert "#336699" in app.styleSheet()
        assert "min-height:" in app.styleSheet()
        assert "QComboBox::down-arrow" in app.styleSheet()
        assert "QSpinBox::up-arrow" in app.styleSheet()
        assert "QSpinBox::down-arrow" in app.styleSheet()
        assert len(data_controller.list("audit_logs")) == 1

        appearance_settings.theme.setCurrentIndex(appearance_settings.theme.findData("dark"))
        save_button.click()
        assert configuration_service.get_setting("ui.theme") == "dark"
        assert app.palette().color(QPalette.ColorRole.Text).name() == "#f2f4f7"
        assert "#1d2939" in app.styleSheet()
        assert len(data_controller.list("audit_logs")) == 2

        app.setFont(QFont(selected_font, 9))
        dashboard.theme_manager.apply_saved()
        assert app.font().pointSize() == min(
            selected_size,
            dashboard.theme_manager.font_size_limits()[1],
        )
        assert app.palette().color(QPalette.ColorRole.Text).name() == "#f2f4f7"

        database_settings = settings.local_settings.database_tab
        database_settings.backend.setCurrentIndex(database_settings.backend.findData("mysql"))
        database_save_button = next(
            button
            for button in database_settings.findChildren(QPushButton)
            if button.text() == "Save changes"
        )
        database_save_button.click()
        assert "dialect" in database_settings.status.text()
        assert configuration_service.get_setting("database.backend") == "sqlite"

        database_settings.backend.setCurrentIndex(database_settings.backend.findData("sqlite"))
        database_settings.pool_recycle.setValue(600)
        database_save_button.click()
        assert configuration_service.get_setting("database.pool_recycle_seconds") == 600
        assert len(data_controller.list("audit_logs")) == 3
        assert business_url not in str(data_controller.list("audit_logs"))
    finally:
        data_controller.close()
        local_database.dispose()
