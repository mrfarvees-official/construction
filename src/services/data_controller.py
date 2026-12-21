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
        self._verification_service: Any = None
        self.tenant_id = 1

    def set_tenant(self, tenant_id: int) -> None:
        if not isinstance(tenant_id, int) or tenant_id < 1:
            raise ValueError("Tenant ID must be a positive integer.")
        self.tenant_id = tenant_id

    def list_unscoped(self, resource: str, filters: Mapping[str, Any] | None = None) -> Any:
        return self.provider.list(resource, filters)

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
        records = self.list(resource, {"id": record_id})
        return records[0] if records else None

    def list(self, resource: str, filters: Mapping[str, Any] | None = None) -> Any:
        supplied = dict(filters or {})
        if resource != "tenants":
            supplied["tenant_id"] = self.tenant_id
        return self.provider.list(resource, supplied)

    def create(self, resource: str, values: Mapping[str, Any]) -> Any:
        self._validate_business_input(resource, values, "create")
        supplied = dict(values)
        if resource != "tenants":
            supplied.pop("tenant_id", None)
            supplied["tenant_id"] = self.tenant_id
        return self.provider.create(resource, supplied)

    def update(self, resource: str, record_id: str | int, values: Mapping[str, Any]) -> Any:
        self._validate_business_input(resource, values, "update")
        if resource != "tenants" and self.get(resource, record_id) is None:
            return None
        supplied = dict(values)
        if resource != "tenants":
            supplied.pop("tenant_id", None)
        return self.provider.update(resource, record_id, supplied)

    def delete(self, resource: str, record_id: str | int) -> Any:
        self._validate_business_input(resource, {"id": record_id}, "delete")
        if resource != "tenants" and self.get(resource, record_id) is None:
            return False
        return self.provider.delete(resource, record_id)

    def _validate_business_input(
        self, resource: str, values: Mapping[str, Any], operation: str
    ) -> None:
        if self._verification_service is None:
            from src.services.business_data_verification_service import (
                BusinessDataVerificationService,
            )

            self._verification_service = BusinessDataVerificationService(self)
        self._verification_service.validate(resource, dict(values), operation=operation)

    def close(self) -> None:
        self.provider.close()
