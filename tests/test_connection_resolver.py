import pytest
from src.core.exceptions import ConfigurationError
from src.infrastructure.database.providers import (
    SQL_DATABASE_BACKENDS,
    ConnectionSpec,
)
from src.services.connection_resolver import ConnectionResolver


class StaticConfiguration:
    def __init__(self, spec: ConnectionSpec) -> None:
        self.spec = spec

    def get_connection_spec(self) -> ConnectionSpec:
        return self.spec


@pytest.mark.parametrize("backend", SQL_DATABASE_BACKENDS)
def test_resolver_accepts_configured_sql_backends(backend):
    spec = ConnectionSpec(backend, {"url": "sqlite:///business.db"})

    resolver = ConnectionResolver(StaticConfiguration(spec))

    assert resolver.resolve_spec() == spec


@pytest.mark.parametrize("backend", ["host_api", "cloud_api"])
def test_resolver_rejects_unimplemented_remote_authentication(backend):
    spec = ConnectionSpec(backend, {"base_url": "https://api.example.test"})

    with pytest.raises(ConfigurationError, match="host/cloud authentication"):
        ConnectionResolver(StaticConfiguration(spec)).resolve_spec()
