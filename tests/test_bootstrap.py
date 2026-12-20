from unittest.mock import patch

from src.core.bootstrap import ApplicationBootstrap
from src.core.paths import AppPaths


def test_business_database_initializes_from_saved_sql_configuration(tmp_path):
    paths = AppPaths(
        data_dir=tmp_path / "data",
        config_dir=tmp_path / "config",
        cache_dir=tmp_path / "cache",
        log_dir=tmp_path / "logs",
    )
    with patch("src.core.bootstrap.AppPaths.create", return_value=paths):
        bootstrap = ApplicationBootstrap()

    try:
        bootstrap.initialize()
        business_url = f"sqlite:///{tmp_path / 'business.db'}"
        bootstrap.configuration_service.set_setting("database.backend", "sqlite")
        bootstrap.configuration_service.set_setting("database.url", business_url)

        controller = bootstrap.initialize_business_database()

        assert controller.list("users") == []
        assert controller.list("actions", {"action_key": "login"})
    finally:
        bootstrap.shutdown()
