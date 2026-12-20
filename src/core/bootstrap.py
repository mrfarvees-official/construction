
from alembic import command
from alembic.config import Config

from src.core.paths import AppPaths
from src.core.local_settings import LOCAL_SETTINGS
from src.infrastructure.database.local.connection import LocalDatabase
from src.services.configuration_service import ConfigurationService


class ApplicationBootstrap:
    def __init__(self) -> None:
        self.paths = AppPaths.create()

        self.local_database = LocalDatabase(
            self.paths.local_database
        )

        self.configuration_service = ConfigurationService(
            self.local_database
        )

    def initialize(self) -> None:
        self.local_database.initialize()

        migration_config = Config("alembic-local.ini")
        command.upgrade(migration_config, "head")
        self.configuration_service.backfill_settings(LOCAL_SETTINGS)

    def shutdown(self) -> None:
        self.local_database.dispose()
