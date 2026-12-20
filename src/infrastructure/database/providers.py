"""Connection providers shared by local SQL databases and HTTP APIs."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Protocol, cast
from urllib.parse import quote

import httpx
from sqlalchemy import MetaData, Table, create_engine, delete, insert, select, text, update
from sqlalchemy.engine import URL, CursorResult, Engine
from sqlalchemy.orm import sessionmaker

SQL_DATABASE_BACKENDS = ("sqlite", "mysql", "postgresql", "mariadb", "access", "sqlserver")


@dataclass(frozen=True, slots=True)
class ConnectionSpec:
    """A backend identifier and its backend-specific connection options."""

    backend: str
    options: Mapping[str, Any]


class DataProvider(Protocol):
    def get(self, resource: str, record_id: str | int) -> Any: ...

    def list(self, resource: str, filters: Mapping[str, Any] | None = None) -> Any: ...

    def create(self, resource: str, values: Mapping[str, Any]) -> Any: ...

    def update(self, resource: str, record_id: str | int, values: Mapping[str, Any]) -> Any: ...

    def delete(self, resource: str, record_id: str | int) -> Any: ...

    def close(self) -> None: ...


class SqlAlchemyProvider:
    """SQL provider; works with SQLAlchemy-supported local or remote engines."""

    def __init__(self, url: str | URL, **engine_options: Any) -> None:
        engine_options.setdefault("pool_pre_ping", True)
        self.engine: Engine = create_engine(url, **engine_options)
        self.sessions = sessionmaker(self.engine, expire_on_commit=False)

    def check_connection(self) -> bool:
        with self.engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True

    def _table(self, resource: str) -> Table:
        if not resource.isidentifier():
            raise ValueError("Resource must be a valid table identifier.")
        try:
            return Table(resource, MetaData(), autoload_with=self.engine)
        except Exception as exc:
            raise ValueError(f"Unknown or unsupported database resource: {resource}") from exc

    def get(self, resource: str, record_id: str | int) -> dict[str, Any] | None:
        table = self._table(resource)
        if "id" not in table.c:
            raise ValueError(f"Database resource {resource!r} has no 'id' column.")
        with self.sessions() as session:
            row = session.execute(select(table).where(table.c.id == record_id)).mappings().first()
            return dict(row) if row else None

    def list(self, resource: str, filters: Mapping[str, Any] | None = None) -> list[dict[str, Any]]:
        table = self._table(resource)
        with self.sessions() as session:
            filters = filters or {}
            unknown = set(filters) - set(table.c.keys())
            if unknown:
                raise ValueError(f"Unknown filter columns: {', '.join(sorted(unknown))}")
            statement = select(table).filter_by(**dict(filters))
            return [dict(row) for row in session.execute(statement).mappings()]

    def create(self, resource: str, values: Mapping[str, Any]) -> dict[str, Any]:
        table = self._table(resource)
        if not values:
            raise ValueError("Create requires at least one value.")
        unknown = set(values) - set(table.c.keys())
        if unknown:
            raise ValueError(f"Unknown columns: {', '.join(sorted(unknown))}")
        with self.sessions.begin() as session:
            result = cast(
                CursorResult[Any],
                session.execute(insert(table).values(**dict(values))),
            )
            primary_key = result.inserted_primary_key
        if "id" in table.c and primary_key:
            return self.get(resource, primary_key[0]) or dict(values)
        return dict(values)

    def update(
        self, resource: str, record_id: str | int, values: Mapping[str, Any]
    ) -> dict[str, Any] | None:
        table = self._table(resource)
        if "id" not in table.c:
            raise ValueError(f"Database resource {resource!r} has no 'id' column.")
        if not values:
            raise ValueError("Update requires at least one value.")
        unknown = set(values) - set(table.c.keys())
        if unknown:
            raise ValueError(f"Unknown columns: {', '.join(sorted(unknown))}")
        with self.sessions.begin() as session:
            session.execute(update(table).where(table.c.id == record_id).values(**dict(values)))
        return self.get(resource, record_id)

    def delete(self, resource: str, record_id: str | int) -> bool:
        table = self._table(resource)
        if "id" not in table.c:
            raise ValueError(f"Database resource {resource!r} has no 'id' column.")
        with self.sessions.begin() as session:
            result = session.execute(delete(table).where(table.c.id == record_id))
            return cast(CursorResult[Any], result).rowcount > 0

    def close(self) -> None:
        self.engine.dispose()


class RestApiProvider:
    """REST provider using one configured API base path for all CRUD calls."""

    def __init__(self, base_url: str, **client_options: Any) -> None:
        self.client = httpx.Client(base_url=base_url.rstrip("/") + "/", **client_options)

    @staticmethod
    def _resource_path(resource: str) -> str:
        if not resource or "/" in resource or resource in {".", ".."}:
            raise ValueError("Resource must be a single non-empty path segment.")
        return quote(resource, safe="")

    @staticmethod
    def _record_path(record_id: str | int) -> str:
        return quote(str(record_id), safe="")

    def get(self, resource: str, record_id: str | int) -> Any:
        path = f"{self._resource_path(resource)}/{self._record_path(record_id)}"
        response = self.client.get(path)
        response.raise_for_status()
        return response.json() if response.content else None

    def list(self, resource: str, filters: Mapping[str, Any] | None = None) -> Any:
        response = self.client.get(self._resource_path(resource), params=dict(filters or {}))
        response.raise_for_status()
        return response.json() if response.content else []

    def create(self, resource: str, values: Mapping[str, Any]) -> Any:
        response = self.client.post(self._resource_path(resource), json=dict(values))
        response.raise_for_status()
        return response.json() if response.content else dict(values)

    def update(self, resource: str, record_id: str | int, values: Mapping[str, Any]) -> Any:
        path = f"{self._resource_path(resource)}/{self._record_path(record_id)}"
        response = self.client.patch(path, json=dict(values))
        response.raise_for_status()
        return response.json() if response.content else dict(values)

    def delete(self, resource: str, record_id: str | int) -> Any:
        path = f"{self._resource_path(resource)}/{self._record_path(record_id)}"
        response = self.client.delete(path)
        response.raise_for_status()
        return response.json() if response.content else True

    def close(self) -> None:
        self.client.close()


class ProviderRegistry:
    """Resolve backend keys to providers; new database products register here."""

    def __init__(self) -> None:
        self._factories: dict[str, Any] = {}

    def register(self, backend: str, factory: Any) -> None:
        self._factories[backend] = factory

    def resolve(self, spec: ConnectionSpec) -> DataProvider:
        try:
            factory = self._factories[spec.backend]
        except KeyError as exc:
            raise ValueError(f"Unsupported connection backend: {spec.backend}") from exc
        return factory(**dict(spec.options))


def default_provider_registry() -> ProviderRegistry:
    registry = ProviderRegistry()
    for backend in SQL_DATABASE_BACKENDS:
        registry.register(backend, SqlAlchemyProvider)
    registry.register("host_api", RestApiProvider)
    registry.register("cloud_api", RestApiProvider)
    return registry
