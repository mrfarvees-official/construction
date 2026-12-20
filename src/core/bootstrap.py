
from alembic import command
from alembic.config import Config
from pathlib import Path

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

    def shutdown(self) -> None:
        self.local_database.dispose()
