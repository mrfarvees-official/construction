import os
from pathlib import Path
from unittest.mock import patch

from alembic import command
from alembic.config import Config
from PySide6.QtWidgets import QPushButton
from src.core.operating_mode import OperatingMode
from src.core.paths import AppPaths
from src.infrastructure.database.local.base import LocalBase
from src.infrastructure.database.local.connection import LocalDatabase
from src.infrastructure.database.providers import ConnectionSpec
from src.services.audit_log_service import AuditLogService
from src.services.auth_service import AuthenticatedUser
from src.services.configuration_service import ConfigurationService
from src.services.data_controller import DataController
from src.ui.features.dashboard.dashboard_view import SIDEBAR_WIDTH, DashboardView
from src.ui.features.settings.settings_view import SettingsView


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
        assert [settings.scope_tabs.tabText(i) for i in range(2)] == ["Local", "Cloud"]
        assert [
            settings.local_settings.tabs.tabText(i)
            for i in range(settings.local_settings.tabs.count())
        ] == ["General", "Database", "Host", "Client"]

        settings.scope_tabs.setCurrentIndex(1)
        assert settings.scope_tabs.currentWidget() is settings.cloud_settings
        assert (
            configuration_service.get_application_configuration().mode == OperatingMode.STANDALONE
        )
        settings.scope_tabs.setCurrentIndex(0)
        assert settings.scope_tabs.currentWidget() is settings.local_settings

        general_settings = settings.local_settings.general_tab
        general_settings.theme.setCurrentIndex(general_settings.theme.findData("light"))
        save_button = next(
            button
            for button in general_settings.findChildren(QPushButton)
            if button.text() == "Save changes"
        )
        save_button.click()
        assert configuration_service.get_setting("ui.theme") == "light"
        assert len(data_controller.list("audit_logs")) == 1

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
        assert len(data_controller.list("audit_logs")) == 2
        assert business_url not in str(data_controller.list("audit_logs"))
    finally:
        data_controller.close()
        local_database.dispose()
