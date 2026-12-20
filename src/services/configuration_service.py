from collections.abc import Mapping
from dataclasses import dataclass

from keyring.errors import KeyringError
from sqlalchemy.engine import URL, make_url
from src.core.exceptions import ConfigurationError
from src.core.operating_mode import OperatingMode
from src.infrastructure.database.local.connection import LocalDatabase
from src.infrastructure.database.local.models import (
    ClientConfig,
    ConnectionProfile,
    HostConfig,
)
from src.infrastructure.database.providers import ConnectionSpec
from src.repositories.local_configuration import LocalConfigurationRepository
from src.services.credential_service import CredentialService


@dataclass(frozen=True, slots=True)
class ApplicationConfiguration:
    mode: OperatingMode
    configured: bool
    active_profile_id: int | None


class ConfigurationService:
    def __init__(
        self,
        database: LocalDatabase,
        credential_service: CredentialService | None = None,
    ) -> None:
        self.database = database
        self.credential_service = credential_service or CredentialService()

    def get_application_configuration(self) -> ApplicationConfiguration:
        with self.database.session() as session:
            repository = LocalConfigurationRepository(session)
            config = repository.get_operating_config()

            if config is None:
                return ApplicationConfiguration(
                    mode=OperatingMode.STANDALONE,
                    configured=False,
                    active_profile_id=None,
                )

            try:
                mode = OperatingMode(config.mode)
            except ValueError as exc:
                raise ConfigurationError(f"Unsupported operating mode: {config.mode}") from exc

            return ApplicationConfiguration(
                mode=mode,
                configured=config.configured,
                active_profile_id=config.active_profile_id,
            )

    def get_connection_spec(self) -> ConnectionSpec:
        """Resolve the selected SQL backend or host/cloud API profile."""
        with self.database.session() as session:
            repository = LocalConfigurationRepository(session)
            operating_config = repository.get_operating_config()

            if operating_config is not None and operating_config.mode in {
                OperatingMode.CLIENT.value,
                OperatingMode.CLOUD.value,
            }:
                profile = (
                    repository.get_profile(operating_config.active_profile_id)
                    if operating_config.active_profile_id is not None
                    else None
                )
                if profile is None or not profile.enabled:
                    raise ConfigurationError(
                        "The active API connection profile is missing or disabled."
                    )
                return ConnectionSpec(
                    backend=profile.backend,
                    options={
                        "base_url": profile.base_url,
                        "verify": profile.verify_tls,
                    },
                )

            backend_setting = repository.get_setting("database.backend")
            url_setting = repository.get_setting("database.url")
            connection_mode_setting = repository.get_setting("database.connection_mode")
            pool_pre_ping_setting = repository.get_setting("database.pool_pre_ping")
            pool_recycle_setting = repository.get_setting("database.pool_recycle_seconds")
            backend = backend_setting.value if backend_setting else "sqlite"
            connection_mode = connection_mode_setting.value if connection_mode_setting else "url"
            if not isinstance(backend, str):
                raise ConfigurationError("Database backend setting must be a string.")
            if connection_mode == "fields":
                url = self._build_database_url(repository, backend)
            elif connection_mode == "url":
                url = url_setting.value if url_setting else "sqlite:///business.db"
                if isinstance(url, str) and backend in {"mysql", "mariadb"}:
                    parsed_url = make_url(url)
                    if parsed_url.drivername == backend:
                        url = parsed_url.set(drivername=f"{backend}+pymysql")
            else:
                raise ConfigurationError("Unsupported database connection configuration mode.")
            pool_pre_ping = pool_pre_ping_setting.value if pool_pre_ping_setting else True
            pool_recycle = pool_recycle_setting.value if pool_recycle_setting else 1800
            if not isinstance(url, (str, URL)):
                raise ConfigurationError("Database connection URL setting has an invalid value.")
            if not isinstance(pool_pre_ping, bool):
                raise ConfigurationError("Database pool pre-ping setting must be a boolean.")
            if (
                not isinstance(pool_recycle, int)
                or isinstance(pool_recycle, bool)
                or pool_recycle < -1
            ):
                raise ConfigurationError("Database pool recycle setting must be -1 or greater.")
            return ConnectionSpec(
                backend=backend,
                options={
                    "url": url,
                    "pool_pre_ping": pool_pre_ping,
                    "pool_recycle": pool_recycle,
                },
            )

    def _build_database_url(self, repository: LocalConfigurationRepository, backend: str) -> URL:
        name_setting = repository.get_setting("database.name")
        database_name = name_setting.value if name_setting else ""
        if not isinstance(database_name, str) or not database_name.strip():
            raise ConfigurationError("Database name or file path is required.")

        if backend == "sqlite":
            return self.build_database_url(backend, database_name=database_name)

        username_setting = repository.get_setting("database.username")
        username = username_setting.value if username_setting else ""
        if not isinstance(username, str):
            raise ConfigurationError("Database username setting must be a string.")

        password_configured_setting = repository.get_setting("database.password_configured")
        password_configured = (
            password_configured_setting.value if password_configured_setting else False
        )
        if not isinstance(password_configured, bool):
            raise ConfigurationError("Database password configuration setting must be a boolean.")
        password: str | None = None
        if password_configured:
            reference_setting = repository.get_setting("database.password_reference")
            reference = reference_setting.value if reference_setting else "business-database"
            if not isinstance(reference, str) or not reference.strip():
                raise ConfigurationError("Database password reference is invalid.")
            try:
                password = self.credential_service.retrieve(reference)
            except KeyringError as exc:
                raise ConfigurationError(
                    "The database password could not be read from the OS credential manager."
                ) from exc
            if not password:
                raise ConfigurationError(
                    "The saved database password is unavailable in the OS credential manager."
                )

        if backend != "access" and not username.strip():
            raise ConfigurationError("Database username is required.")
        if backend not in {"access", "mysql", "mariadb"} and not password:
            raise ConfigurationError(
                "A database password is required and must be saved in the OS credential manager."
            )

        host_setting = repository.get_setting("database.host")
        host = host_setting.value if host_setting else ""
        port_setting = repository.get_setting("database.port")
        port = port_setting.value if port_setting else None
        if not isinstance(host, str):
            raise ConfigurationError("Database server host setting must be a string.")
        if backend != "access":
            if not host.strip():
                raise ConfigurationError("Database server host is required.")
            if not isinstance(port, int) or isinstance(port, bool) or not 1 <= port <= 65535:
                raise ConfigurationError("Database port must be between 1 and 65535.")
        elif not isinstance(port, int) or isinstance(port, bool):
            port = None

        access_file_setting = repository.get_setting("database.access_file")
        access_file = access_file_setting.value if access_file_setting else ""
        access_driver_setting = repository.get_setting("database.access_driver")
        access_driver = (
            access_driver_setting.value
            if access_driver_setting
            else "Microsoft Access Driver (*.mdb, *.accdb)"
        )
        sqlserver_driver_setting = repository.get_setting("database.sqlserver_driver")
        sqlserver_driver = (
            sqlserver_driver_setting.value
            if sqlserver_driver_setting
            else "ODBC Driver 18 for SQL Server"
        )
        if not isinstance(access_file, str):
            raise ConfigurationError("Access database file setting must be a string.")
        if not isinstance(access_driver, str) or not isinstance(sqlserver_driver, str):
            raise ConfigurationError("ODBC driver settings must be strings.")

        return self.build_database_url(
            backend,
            database_name=database_name,
            host=host,
            port=port,
            username=username,
            password=password,
            access_file=access_file,
            access_driver=access_driver,
            sqlserver_driver=sqlserver_driver,
        )

    @staticmethod
    def build_database_url(
        backend: str,
        *,
        database_name: str,
        host: str = "",
        port: int | None = None,
        username: str = "",
        password: str | None = None,
        access_file: str = "",
        access_driver: str = "Microsoft Access Driver (*.mdb, *.accdb)",
        sqlserver_driver: str = "ODBC Driver 18 for SQL Server",
    ) -> URL:
        if backend == "sqlite":
            return URL.create("sqlite", database=database_name)
        if backend == "access":
            file_path = access_file.strip() or database_name.strip()
            if not file_path:
                raise ConfigurationError("Select an Access database file.")
            if not access_driver.strip():
                raise ConfigurationError("An Access ODBC driver is required.")
            connection_parts = [
                f"DRIVER={_odbc_value(access_driver)}",
                f"DBQ={_odbc_value(file_path)}",
            ]
            if username:
                connection_parts.append(f"UID={_odbc_value(username)}")
            if password:
                connection_parts.append(f"PWD={_odbc_value(password)}")
            return URL.create(
                "access+pyodbc",
                query={"odbc_connect": ";".join(connection_parts) + ";"},
            )

        drivername = {
            "postgresql": "postgresql+psycopg",
            "mysql": "mysql+pymysql",
            "mariadb": "mariadb+pymysql",
            "sqlserver": "mssql+pyodbc",
        }.get(backend)
        if drivername is None:
            raise ConfigurationError(f"Unsupported SQL database backend: {backend}")
        if not host.strip() or not database_name.strip():
            raise ConfigurationError("Database server and name are required.")
        if not username.strip():
            raise ConfigurationError("Database username is required.")
        if port is None or isinstance(port, bool) or not 1 <= port <= 65535:
            raise ConfigurationError("Database port must be between 1 and 65535.")

        query: dict[str, str] = {}
        if backend == "sqlserver":
            if not sqlserver_driver.strip():
                raise ConfigurationError("A SQL Server ODBC driver is required.")
            query = {"driver": sqlserver_driver}
        return URL.create(
            drivername,
            username=username,
            password=password,
            host=host,
            port=port,
            database=database_name,
            query=query,
        )

    def configure_mode(
        self,
        mode: OperatingMode,
        active_profile_id: int | None = None,
    ) -> None:
        with self.database.session() as session:
            repository = LocalConfigurationRepository(session)

            if mode in (OperatingMode.CLIENT, OperatingMode.CLOUD):
                if active_profile_id is None:
                    raise ConfigurationError(f"{mode.value} mode requires a connection profile.")

                profile = repository.get_profile(active_profile_id)

                if profile is None or not profile.enabled:
                    raise ConfigurationError(
                        "The selected connection profile does not exist or is disabled."
                    )

                expected_backend = "host_api" if mode == OperatingMode.CLIENT else "cloud_api"

                if profile.backend != expected_backend:
                    raise ConfigurationError(
                        f"{mode.value} mode requires a {expected_backend} profile."
                    )

            elif active_profile_id is not None:
                raise ConfigurationError(
                    "Standalone and Host modes do not use remote connection profiles."
                )

            repository.save_operating_config(
                mode=mode.value,
                configured=True,
                active_profile_id=active_profile_id,
            )

    def save_profile(
        self,
        *,
        name: str,
        backend: str,
        base_url: str,
        credential_ref: str | None = None,
        verify_tls: bool = True,
    ) -> int:
        name = name.strip()
        base_url = base_url.strip().rstrip("/")

        if not name:
            raise ConfigurationError("Profile name is required.")

        if backend not in {"host_api", "cloud_api"}:
            raise ConfigurationError("Unsupported connection profile backend.")

        if not base_url.startswith(("http://", "https://")):
            raise ConfigurationError("A valid HTTP or HTTPS URL is required.")

        if backend == "cloud_api" and not base_url.startswith("https://"):
            raise ConfigurationError("Cloud API connections must use HTTPS.")

        if backend == "host_api" and verify_tls is False:
            # This is permitted for a controlled LAN development environment.
            # Production deployments should use trusted TLS certificates.
            pass

        with self.database.session() as session:
            repository = LocalConfigurationRepository(session)

            profile = ConnectionProfile(
                name=name,
                backend=backend,
                base_url=base_url,
                credential_ref=credential_ref,
                verify_tls=verify_tls,
            )

            repository.save_profile(profile)
            return profile.id

    def list_profiles(self) -> list[dict[str, object]]:
        with self.database.session() as session:
            repository = LocalConfigurationRepository(session)

            return [
                {
                    "id": profile.id,
                    "name": profile.name,
                    "backend": profile.backend,
                    "base_url": profile.base_url,
                    "verify_tls": profile.verify_tls,
                }
                for profile in repository.list_profiles()
            ]

    def save_host_settings(
        self,
        *,
        bind_host: str = "127.0.0.1",
        port: int = 8765,
        auto_start: bool = False,
        discovery_enabled: bool = True,
        service_name: str = "Construction Host",
    ) -> None:
        if not 1 <= port <= 65535:
            raise ConfigurationError("Port must be between 1 and 65535.")

        if not bind_host.strip():
            raise ConfigurationError("Host bind address is required.")

        if not service_name.strip():
            raise ConfigurationError("Host service name is required.")

        with self.database.session() as session:
            repository = LocalConfigurationRepository(session)
            config = repository.get_host_config()

            if config is None:
                config = HostConfig()

            config.bind_host = bind_host.strip()
            config.port = port
            config.auto_start = auto_start
            config.discovery_enabled = discovery_enabled
            config.service_name = service_name.strip()

            repository.save_host_config(config)

    def get_host_settings(self) -> dict[str, object]:
        with self.database.session() as session:
            repository = LocalConfigurationRepository(session)
            config = repository.get_host_config()

            if config is None:
                return {
                    "bind_host": "127.0.0.1",
                    "port": 8765,
                    "auto_start": False,
                    "discovery_enabled": True,
                    "service_name": "Construction Host",
                }

            return {
                "bind_host": config.bind_host,
                "port": config.port,
                "auto_start": config.auto_start,
                "discovery_enabled": config.discovery_enabled,
                "service_name": config.service_name,
            }

    def save_client_settings(
        self,
        *,
        auto_reconnect: bool = True,
        discovery_enabled: bool = True,
        connection_timeout: int = 10,
        reconnect_interval: int = 5,
    ) -> None:
        if connection_timeout < 1:
            raise ConfigurationError("Connection timeout must be positive.")

        if reconnect_interval < 1:
            raise ConfigurationError("Reconnect interval must be positive.")

        with self.database.session() as session:
            repository = LocalConfigurationRepository(session)
            config = repository.get_client_config()

            if config is None:
                config = ClientConfig()

            config.auto_reconnect = auto_reconnect
            config.discovery_enabled = discovery_enabled
            config.connection_timeout = connection_timeout
            config.reconnect_interval = reconnect_interval

            repository.save_client_config(config)

    def get_client_settings(self) -> dict[str, object]:
        with self.database.session() as session:
            repository = LocalConfigurationRepository(session)
            config = repository.get_client_config()

            if config is None:
                return {
                    "auto_reconnect": True,
                    "discovery_enabled": True,
                    "connection_timeout": 10,
                    "reconnect_interval": 5,
                }

            return {
                "auto_reconnect": config.auto_reconnect,
                "discovery_enabled": config.discovery_enabled,
                "connection_timeout": config.connection_timeout,
                "reconnect_interval": config.reconnect_interval,
            }

    def set_setting(
        self,
        key: str,
        value: object,
        description: str | None = None,
    ) -> None:
        with self.database.session() as session:
            repository = LocalConfigurationRepository(session)
            repository.set_setting(key, value, description)

    def set_settings(self, settings: Mapping[str, object]) -> None:
        """Save a related group of settings in one local database transaction."""
        with self.database.session() as session:
            repository = LocalConfigurationRepository(session)
            for key, value in settings.items():
                repository.set_setting(key, value)

    def backfill_settings(
        self,
        settings: dict[str, tuple[object, str | None]],
    ) -> int:
        """Add missing defaults without replacing existing user-configured values."""
        with self.database.session() as session:
            repository = LocalConfigurationRepository(session)
            return repository.backfill_settings(settings)

    def get_setting(self, key: str) -> object | None:
        with self.database.session() as session:
            repository = LocalConfigurationRepository(session)
            setting = repository.get_setting(key)
            return setting.value if setting else None


def _odbc_value(value: str) -> str:
    return "{" + value.replace("}", "}}") + "}"
