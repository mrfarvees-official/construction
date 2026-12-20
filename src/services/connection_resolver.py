"""Resolve the active SQL business connection for local authentication."""

from typing import Protocol

from src.core.exceptions import ConfigurationError
from src.infrastructure.database.providers import (
    SQL_DATABASE_BACKENDS,
    ConnectionSpec,
    ProviderRegistry,
)
from src.services.data_controller import DataController

_API_BACKENDS = {"host_api", "cloud_api"}


class ConnectionConfiguration(Protocol):
    def get_connection_spec(self) -> ConnectionSpec: ...


class ConnectionResolver:
    """Build a data controller for the configured SQL business database."""

    def __init__(
        self,
        configuration_service: ConnectionConfiguration,
        registry: ProviderRegistry | None = None,
    ) -> None:
        self.configuration_service = configuration_service
        self.registry = registry

    def resolve_spec(self) -> ConnectionSpec:
        spec = self.configuration_service.get_connection_spec()
        if spec.backend in _API_BACKENDS:
            raise ConfigurationError(
                "Sign-up and login require a SQL database; host/cloud authentication "
                "is not available until an authentication API is implemented."
            )
        if spec.backend not in SQL_DATABASE_BACKENDS:
            raise ConfigurationError(f"Unsupported SQL database backend: {spec.backend}")
        return spec

    def resolve_connection(self) -> DataController:
        return DataController.from_connection(self.resolve_spec(), self.registry)
