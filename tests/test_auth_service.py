import os
from pathlib import Path
from unittest.mock import patch

import pytest
from alembic import command
from alembic.config import Config
from PySide6.QtWidgets import QFrame
from src.infrastructure.database.providers import ConnectionSpec
from src.services.auth_service import AuthenticationError, AuthenticationService
from src.services.data_controller import DataController

PASSWORD = "correct horse battery staple"


@pytest.fixture
def authentication_service(tmp_path):
    url = f"sqlite:///{tmp_path / 'business.db'}"
    project_root = Path(__file__).resolve().parents[1]
    migration_config = Config(str(project_root / "alembic-business.ini"))
    with patch.dict(os.environ, {"CONSTRUCTION_DATABASE_URL": url}):
        command.upgrade(migration_config, "head")

    controller = DataController.from_connection(ConnectionSpec("sqlite", {"url": url}))
    yield AuthenticationService(controller), controller
    controller.close()


def test_registration_normalizes_email_hashes_password_and_login(authentication_service):
    service, controller = authentication_service

    registered = service.register("  Riley@Example.com ", "Riley Example", PASSWORD)

    assert registered.email == "riley@example.com"
    account = controller.list("users", {"email": "riley@example.com"})[0]
    assert account["password_hash"] != PASSWORD
    assert service.login("RILEY@example.com", PASSWORD) == registered

    assert controller.list("actions", {"action_key": "login"})
    logs = controller.list("audit_logs")
    assert [entry["outcome"] for entry in logs].count("success") == 2
    assert all(PASSWORD not in str(entry) for entry in logs)


def test_duplicate_registration_and_invalid_login_are_rejected(authentication_service):
    service, controller = authentication_service
    service.register("riley@example.com", "Riley Example", PASSWORD)

    with pytest.raises(AuthenticationError, match="already exists"):
        service.register("RILEY@example.com", "Another Name", PASSWORD)

    with pytest.raises(AuthenticationError, match="incorrect"):
        service.login("riley@example.com", "incorrect password")

    assert controller.list("users", {"email": "riley@example.com"})[0]["full_name"] == (
        "Riley Example"
    )
    assert [entry["outcome"] for entry in controller.list("audit_logs")].count("failure") == 2


def test_successful_login_opens_dashboard(qtbot, authentication_service, tmp_path):
    from src.infrastructure.database.local.base import LocalBase
    from src.infrastructure.database.local.connection import LocalDatabase
    from src.services.configuration_service import ConfigurationService
    from src.ui.features.auth.auth_window import AuthWindow

    service, _ = authentication_service
    service.register("riley@example.com", "Riley Example", PASSWORD)

    local_database = LocalDatabase(tmp_path / "local-settings.db")
    local_database.initialize()
    LocalBase.metadata.create_all(local_database.engine)
    configuration_service = ConfigurationService(local_database)
    configuration_service.set_setting("ui.start_maximized", True)
    window = AuthWindow(service, configuration_service)
    qtbot.addWidget(window)
    try:
        window.show()
        qtbot.wait(10)
        assert not window.isMaximized()
        login_panel = window.login_page.findChild(QFrame, "authPanel")
        assert login_panel is not None
        assert login_panel.width() == 480
        assert abs(login_panel.geometry().center().x() - window.login_page.rect().center().x()) <= 1

        window.login_email.setText("riley@example.com")
        window.login_password.setText(PASSWORD)

        window._login()

        assert window.isMaximized()
        assert window.dashboard is not None
        assert window.dashboard.page_stack.currentWidget() is window.dashboard.pages["Dashboard"]
        assert window.pages.currentWidget() is window.dashboard
        assert window.dashboard.user.full_name == "Riley Example"
    finally:
        local_database.dispose()
