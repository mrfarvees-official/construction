
from dataclasses import dataclass
from pathlib import Path

from platformdirs import PlatformDirs


@dataclass(frozen=True, slots=True)
class AppPaths:
    data_dir: Path
    config_dir: Path
    cache_dir: Path
    log_dir: Path

    @property
    def local_database(self) -> Path:
        return self.config_dir / "app.db"

    @classmethod
    def create(cls, app_name: str = "Construction") -> "AppPaths":
        directories = PlatformDirs(
            appname=app_name,
            appauthor=False,
        )

        paths = cls(
            data_dir=Path(directories.user_data_dir),
            config_dir=Path(directories.user_config_dir),
            cache_dir=Path(directories.user_cache_dir),
            log_dir=Path(directories.user_log_dir),
        )

        for directory in (
            paths.data_dir,
            paths.config_dir,
            paths.cache_dir,
            paths.log_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)

        return paths
