import pytest
from src.core.exceptions import ConfigurationError
from src.core.operating_mode import OperatingMode
from src.infrastructure.database.local.base import LocalBase
from src.infrastructure.database.local.connection import LocalDatabase
from src.services.configuration_service import ConfigurationService


@pytest.fixture
def configuration_service(tmp_path):
    database = LocalDatabase(tmp_path / "test.db")
    database.initialize()

    LocalBase.metadata.create_all(database.engine)

    yield ConfigurationService(database)

    database.dispose()


def test_default_mode_is_standalone(configuration_service):
    config = configuration_service.get_application_configuration()

    assert config.mode == OperatingMode.STANDALONE
    assert config.configured is False


def test_configure_standalone_mode(configuration_service):
    configuration_service.configure_mode(OperatingMode.STANDALONE)

    config = configuration_service.get_application_configuration()

    assert config.mode == OperatingMode.STANDALONE
    assert config.configured is True


def test_client_mode_requires_profile(configuration_service):
    with pytest.raises(ConfigurationError):
        configuration_service.configure_mode(OperatingMode.CLIENT)


def test_client_mode_accepts_host_profile(configuration_service):
    profile_id = configuration_service.save_profile(
        name="Office Host",
        backend="host_api",
        base_url="http://192.168.1.10:8765",
    )

    configuration_service.configure_mode(
        OperatingMode.CLIENT,
        active_profile_id=profile_id,
    )

    config = configuration_service.get_application_configuration()

    assert config.mode == OperatingMode.CLIENT
    assert config.active_profile_id == profile_id


def test_client_mode_rejects_cloud_profile(configuration_service):
    profile_id = configuration_service.save_profile(
        name="Production Cloud",
        backend="cloud_api",
        base_url="https://api.example.com",
    )

    with pytest.raises(ConfigurationError):
        configuration_service.configure_mode(
            OperatingMode.CLIENT,
            active_profile_id=profile_id,
        )


def test_cloud_mode_requires_https(configuration_service):
    with pytest.raises(ConfigurationError):
        configuration_service.save_profile(
            name="Insecure Cloud",
            backend="cloud_api",
            base_url="http://api.example.com",
        )


def test_save_and_read_application_setting(configuration_service):
    configuration_service.set_setting(
        "ui.theme",
        "dark",
        "Application color theme",
    )

    assert configuration_service.get_setting("ui.theme") == "dark"


def test_set_settings_saves_a_group_in_one_operation(configuration_service):
    configuration_service.set_settings(
        {
            "ui.theme": "light",
            "ui.language": "en",
        }
    )

    assert configuration_service.get_setting("ui.theme") == "light"
    assert configuration_service.get_setting("ui.language") == "en"


def test_backfill_preserves_user_values_and_adds_missing_defaults(configuration_service):
    configuration_service.set_setting("ui.theme", "dark", "Old description")

    changed = configuration_service.backfill_settings(
        {
            "ui.theme": ("system", "Application color theme"),
            "ui.font.size": (10, "Application font size in points"),
        }
    )

    assert changed == 2
    assert configuration_service.get_setting("ui.theme") == "dark"
    assert configuration_service.get_setting("ui.font.size") == 10


def test_connection_spec_uses_database_pool_settings(configuration_service):
    configuration_service.set_settings(
        {
            "database.backend": "sqlite",
            "database.url": "sqlite:///business.db",
            "database.pool_pre_ping": False,
            "database.pool_recycle_seconds": 240,
        }
    )

    spec = configuration_service.get_connection_spec()

    assert spec.options == {
        "url": "sqlite:///business.db",
        "pool_pre_ping": False,
        "pool_recycle": 240,
    }


@pytest.mark.parametrize(
    ("backend", "drivername", "port"),
    [
        ("postgresql", "postgresql+psycopg", 5432),
        ("mysql", "mysql+pymysql", 3306),
        ("mariadb", "mariadb+pymysql", 3306),
        ("sqlserver", "mssql+pyodbc", 1433),
    ],
)
def test_build_database_url_supports_server_backends(backend, drivername, port):
    url = ConfigurationService.build_database_url(
        backend,
        database_name="construction",
        host="db.example.test",
        port=port,
        username="construction_app",
    )

    assert url.drivername == drivername
    assert url.host == "db.example.test"
    assert url.port == port
    assert url.database == "construction"
    if backend == "sqlserver":
        assert url.query["driver"] == "ODBC Driver 18 for SQL Server"


def test_structured_connection_spec_retrieves_password_from_keyring(
    configuration_service,
):
    configuration_service.set_settings(
        {
            "database.backend": "postgresql",
            "database.connection_mode": "fields",
            "database.name": "construction",
            "database.host": "db.example.test",
            "database.port": 5432,
            "database.username": "construction_app",
            "database.password_reference": "business-database",
            "database.password_configured": True,
            "database.url": "postgresql+psycopg://construction_app@db.example.test/construction",
        }
    )

    def retrieve_password(reference: str) -> str | None:
        assert reference == "business-database"
        return "db-secret"

    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setattr(
            configuration_service.credential_service,
            "retrieve",
            retrieve_password,
        )
        spec = configuration_service.get_connection_spec()

    url = spec.options["url"]
    assert url.drivername == "postgresql+psycopg"
    assert url.password == "db-secret"
    assert "db-secret" not in str(configuration_service.get_setting("database.url"))
    assert "db-secret" not in url.render_as_string(hide_password=True)


def test_build_access_url_braces_odbc_values():
    url = ConfigurationService.build_database_url(
        "access",
        database_name="C:\\data\\construction;archive.accdb",
        access_file="C:\\data\\construction;archive.accdb",
        access_driver="Microsoft Access Driver (*.mdb, *.accdb)",
    )

    assert url.drivername == "access+pyodbc"
    assert url.query["odbc_connect"] == (
        "DRIVER={Microsoft Access Driver (*.mdb, *.accdb)};"
        "DBQ={C:\\data\\construction;archive.accdb};"
    )


def test_host_settings(configuration_service):
    configuration_service.save_host_settings(
        bind_host="127.0.0.1",
        port=9000,
        auto_start=True,
        discovery_enabled=False,
    )

    settings = configuration_service.get_host_settings()

    assert settings["port"] == 9000
    assert settings["auto_start"] is True
    assert settings["discovery_enabled"] is False


def test_client_settings(configuration_service):
    configuration_service.save_client_settings(
        auto_reconnect=False,
        discovery_enabled=True,
        connection_timeout=20,
        reconnect_interval=8,
    )

    settings = configuration_service.get_client_settings()

    assert settings["auto_reconnect"] is False
    assert settings["connection_timeout"] == 20
    assert settings["reconnect_interval"] == 8


def test_invalid_port_is_rejected(configuration_service):
    with pytest.raises(ConfigurationError):
        configuration_service.save_host_settings(port=70000)


def test_profile_listing(configuration_service):
    configuration_service.save_profile(
        name="Office",
        backend="host_api",
        base_url="http://192.168.1.10:8765",
    )

    profiles = configuration_service.list_profiles()

    assert len(profiles) == 1
    assert profiles[0]["name"] == "Office"
