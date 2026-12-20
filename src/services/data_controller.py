"""Generic CRUD controller for resolved local database or REST providers."""

from collections.abc import Mapping
from typing import Any

from src.infrastructure.database.providers import (
    ConnectionSpec,
    DataProvider,
    ProviderRegistry,
    default_provider_registry,
)


class DataController:
    """Owns a resolved provider and forwards CRUD operations to it."""

    def __init__(self, provider: DataProvider) -> None:
        self.provider = provider

    @classmethod
    def from_connection(
        cls,
        spec: ConnectionSpec,
        registry: ProviderRegistry | None = None,
    ) -> "DataController":
        provider = (registry or default_provider_registry()).resolve(spec)
        return cls(provider)

    @classmethod
    def from_configuration(
        cls,
        configuration_service: Any,
        registry: ProviderRegistry | None = None,
    ) -> "DataController":
        """Build a CRUD controller from the active application configuration."""
        spec = configuration_service.get_connection_spec()
        return cls.from_connection(spec, registry)

    def get(self, resource: str, record_id: str | int) -> Any:
        return self.provider.get(resource, record_id)

    def list(self, resource: str, filters: Mapping[str, Any] | None = None) -> Any:
        return self.provider.list(resource, filters)

    def create(self, resource: str, values: Mapping[str, Any]) -> Any:
        return self.provider.create(resource, values)

    def update(self, resource: str, record_id: str | int, values: Mapping[str, Any]) -> Any:
        return self.provider.update(resource, record_id, values)

    def delete(self, resource: str, record_id: str | int) -> Any:
        return self.provider.delete(resource, record_id)

    def close(self) -> None:
        self.provider.close()
