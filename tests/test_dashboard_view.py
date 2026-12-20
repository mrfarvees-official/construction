import os
from pathlib import Path
from unittest.mock import patch

from alembic import command
from alembic.config import Config
from keyring.errors import KeyringError
from PySide6.QtCore import QPoint, QRect, QSize, Qt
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
from src.ui.features.settings.settings_view import SettingsView, _parse_odbc_connection_string
from src.ui.shared.theme_manager import maximum_font_size_for_dimensions


def test_font_size_limit_increases_for_larger_displays():
    laptop_max = maximum_font_size_for_dimensions(1366, 768)
    desktop_max = maximum_font_size_for_dimensions(1920, 1080)

    assert laptop_max < desktop_max <= 32


def test_window_position_is_centered_in_display_geometry():
    position = _centered_position(QRect(200, 100, 1920, 1080), QSize(1280, 800))

    assert position == QPoint(520, 240)


def test_access_odbc_connection_string_parser_handles_braced_values():
    fields = _parse_odbc_connection_string(
        "DRIVER={Microsoft Access Driver (*.mdb, *.accdb)};"
        "DBQ={C:\\data\\archive;construction.accdb};"
        "UID=worker;PWD={secret;with}}brace};"
    )

    assert fields == {
        "DRIVER": "Microsoft Access Driver (*.mdb, *.accdb)",
        "DBQ": "C:\\data\\archive;construction.accdb",
        "UID": "worker",
        "PWD": "secret;with}brace",
    }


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

        dashboard.profile_button.menu().actions()[0].trigger()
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
        assert "QComboBox::drop-down" in app.styleSheet()
        assert "QSpinBox::up-button, QSpinBox::down-button" in app.styleSheet()
        assert "QComboBox::down-arrow" in app.styleSheet()
        assert "QSpinBox::up-arrow" in app.styleSheet()
        assert "chevron-down.svg" in app.styleSheet()
        assert len(data_controller.list("audit_logs")) == 1

        appearance_settings.theme.setCurrentIndex(appearance_settings.theme.findData("dark"))
        save_button.click()
        assert configuration_service.get_setting("ui.theme") == "dark"
        assert app.palette().color(QPalette.ColorRole.Text).name() == "#f2f4f7"
        assert "#1d2939" in app.styleSheet()
        assert "chevron-down-on-dark.svg" in app.styleSheet()
        assert len(data_controller.list("audit_logs")) == 2

        app.setFont(QFont(selected_font, 9))
        dashboard.theme_manager.apply_saved()
        assert app.font().pointSize() == min(
            selected_size,
            dashboard.theme_manager.font_size_limits()[1],
        )
        assert app.palette().color(QPalette.ColorRole.Text).name() == "#f2f4f7"

        database_settings = settings.local_settings.database_tab
        settings.settings_tabs.setCurrentWidget(settings.local_settings)
        settings.local_settings.tabs.setCurrentWidget(database_settings)
        qtbot.wait(10)
        assert database_settings.form_layout.columnCount() == 2
        assert database_settings.form_layout.horizontalSpacing() == 24
        assert database_settings.form_layout.verticalSpacing() == 14
        heading_item = database_settings.card_layout.itemAt(0)
        description_item = database_settings.card_layout.itemAt(1)
        assert heading_item is not None
        assert description_item is not None
        heading = heading_item.widget()
        description = description_item.widget()
        assert heading is not None
        assert description is not None
        assert (
            description.geometry().top() - heading.geometry().bottom()
            <= database_settings.card_layout.spacing() + 1
        )
        assert database_settings.scroll_area.widget() is database_settings.card
        assert database_settings.scroll_area.widgetResizable()
        assert (
            database_settings.scroll_area.verticalScrollBarPolicy()
            == Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )
        database_settings.backend.setCurrentIndex(database_settings.backend.findData("mysql"))
        qtbot.wait(10)
        assert abs(database_settings.host.width() - database_settings.port.width()) <= 1
        assert abs(database_settings.username.width() - database_settings.password.width()) <= 1
        assert database_settings.username.y() == database_settings.password.y()
        assert database_settings.database_name_label.y() > max(
            database_settings.host.geometry().bottom(),
            database_settings.port.geometry().bottom(),
        )
        assert (
            database_settings.database_name.y()
            > database_settings.database_name_label.geometry().bottom()
        )
        assert (
            database_settings.pool_fields.geometry().top()
            >= database_settings.credentials_fields.geometry().bottom()
        )
        for backend_name in ("postgresql", "mysql", "mariadb"):
            database_settings.backend.setCurrentIndex(
                database_settings.backend.findData(backend_name)
            )
            qtbot.wait(1)
            assert not database_settings.sqlserver_driver_row.isVisible()
            assert not database_settings.sqlserver_driver_label.isVisible()
        database_settings.backend.setCurrentIndex(database_settings.backend.findData("sqlserver"))
        qtbot.wait(1)
        assert database_settings.sqlserver_driver_row.isVisible()
        database_settings.backend.setCurrentIndex(database_settings.backend.findData("mysql"))
        qtbot.wait(1)
        database_save_button = next(
            button
            for button in database_settings.findChildren(QPushButton)
            if button.text() == "Save changes"
        )
        database_save_button.click()
        assert "username" in database_settings.status.text()
        assert configuration_service.get_setting("database.backend") == "sqlite"

        database_settings.host.setText("db.example.test")
        database_settings.database_name.setText("construction")
        database_settings.username.setText("construction_app")
        database_settings.password.setText("db-secret")
        with patch.object(
            configuration_service.credential_service,
            "store",
            side_effect=KeyringError("credential manager unavailable"),
        ):
            database_save_button.click()
        assert configuration_service.get_setting("database.backend") == "sqlite"
        assert "could not be saved" in database_settings.status.text()
        assert database_settings.password.text() == "db-secret"

        with patch.object(configuration_service.credential_service, "store") as store_password:
            database_save_button.click()
        store_password.assert_called_once_with("business-database", "db-secret")
        assert configuration_service.get_setting("database.backend") == "mysql"
        assert configuration_service.get_setting("database.connection_mode") == "fields"
        assert "db-secret" not in str(configuration_service.get_setting("database.url"))
        with patch.object(
            configuration_service.credential_service,
            "retrieve",
            return_value="db-secret",
        ):
            connection_spec = configuration_service.get_connection_spec()
        database_url = connection_spec.options["url"]
        assert database_url.drivername == "mysql+pymysql"
        assert database_url.host == "db.example.test"
        assert database_url.database == "construction"
        assert database_url.username == "construction_app"
        assert database_url.password == "db-secret"
        assert "db-secret" not in str(data_controller.list("audit_logs"))

        database_settings.backend.setCurrentIndex(database_settings.backend.findData("sqlite"))
        database_settings.pool_recycle.setValue(600)
        database_save_button.click()
        assert configuration_service.get_setting("database.pool_recycle_seconds") == 600
        assert len(data_controller.list("audit_logs")) == 5
        assert business_url not in str(data_controller.list("audit_logs"))
        database_settings.scroll_area.setMaximumHeight(180)
        qtbot.wait(10)
        assert database_settings.scroll_area.verticalScrollBar().maximum() > 0
    finally:
        data_controller.close()
        local_database.dispose()
