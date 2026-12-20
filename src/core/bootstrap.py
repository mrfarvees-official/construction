import os
from pathlib import Path
from unittest.mock import patch

from alembic import command
from alembic.config import Config
from sqlalchemy.engine import URL
from src.core.local_settings import LOCAL_SETTINGS
from src.core.paths import AppPaths
from src.infrastructure.database.local.connection import LocalDatabase
from src.infrastructure.database.providers import ConnectionSpec
from src.services.configuration_service import ConfigurationService
from src.services.connection_resolver import ConnectionResolver
from src.services.data_controller import DataController


class ApplicationBootstrap:
    def __init__(self) -> None:
        self.paths = AppPaths.create()

        self.local_database = LocalDatabase(self.paths.local_database)

        self.configuration_service = ConfigurationService(self.local_database)
        self.business_data_controller: DataController | None = None

    def initialize(self, *, backfill: bool = True) -> None:
        self.local_database.initialize()

        project_root = Path(__file__).resolve().parents[2]
        migration_config = Config(str(project_root / "alembic-local.ini"))
        migration_config.set_main_option(
            "sqlalchemy.url",
            str(self.local_database.engine.url).replace("%", "%%"),
        )
        command.upgrade(migration_config, "head")
        if backfill:
            self.configuration_service.backfill_settings(LOCAL_SETTINGS)

    def initialize_business_database(self) -> DataController:
        resolver = ConnectionResolver(self.configuration_service)
        spec: ConnectionSpec = resolver.resolve_spec()
        url = spec.options.get("url")
        if isinstance(url, URL):
            migration_url = url.render_as_string(hide_password=False)
        elif isinstance(url, str) and url:
            migration_url = url
        else:
            raise ValueError("The configured SQL database URL is missing.")

        project_root = Path(__file__).resolve().parents[2]
        migration_config = Config(str(project_root / "alembic-business.ini"))
        with patch.dict(os.environ, {"CONSTRUCTION_DATABASE_URL": migration_url}):
            command.upgrade(migration_config, "head")

        self.business_data_controller = resolver.resolve_connection()
        return self.business_data_controller

    def shutdown(self) -> None:
        try:
            if self.business_data_controller is not None:
                self.business_data_controller.close()
        finally:
            self.local_database.dispose()
