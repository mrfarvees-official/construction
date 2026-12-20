import httpx
import pytest
from sqlalchemy import create_engine
from src.core.operating_mode import OperatingMode
from src.infrastructure.database.local.base import LocalBase
from src.infrastructure.database.local.connection import LocalDatabase
from src.infrastructure.database.providers import (
    ConnectionSpec,
    RestApiProvider,
    SqlAlchemyProvider,
)
from src.services.configuration_service import ConfigurationService
from src.services.data_controller import DataController


@pytest.fixture
def configuration_service(tmp_path):
    database = LocalDatabase(tmp_path / "local-config.db")
    database.initialize()
    LocalBase.metadata.create_all(database.engine)
    yield ConfigurationService(database)
    database.dispose()


def test_rest_crud_uses_configured_api_base_path():
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.method == "GET" and request.url.path.endswith("/items"):
            return httpx.Response(200, json=[{"id": 1}])
        if request.method == "GET":
            return httpx.Response(200, json={"id": 1})
        if request.method == "POST":
            return httpx.Response(201, json={"id": 1, "name": "Item"})
        if request.method == "PATCH":
            return httpx.Response(200, json={"id": 1, "name": "Updated"})
        return httpx.Response(204)

    provider = RestApiProvider(
        "https://api.example.test/api/v1",
        transport=httpx.MockTransport(handler),
    )
    controller = DataController(provider)

    assert controller.get("items", 1) == {"id": 1}
    assert controller.list("items") == [{"id": 1}]
    assert controller.create("items", {"name": "Item"})["id"] == 1
    assert controller.update("items", 1, {"name": "Updated"})["name"] == "Updated"
    assert controller.delete("items", 1) is True
    controller.close()

    assert [request.method for request in requests] == ["GET", "GET", "POST", "PATCH", "DELETE"]
    assert all(request.url.path.startswith("/api/v1/items") for request in requests)


def test_sql_provider_crud_uses_configured_database_handler(tmp_path):
    url = f"sqlite:///{tmp_path / 'business.db'}"
    engine = create_engine(url)
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TABLE items (id INTEGER PRIMARY KEY, name VARCHAR(100) NOT NULL)"
        )
    engine.dispose()

    controller = DataController.from_connection(ConnectionSpec("sqlite", {"url": url}))

    created = controller.create("items", {"name": "Item"})
    assert created["name"] == "Item"
    record_id = created["id"]
    assert controller.get("items", record_id) == {"id": record_id, "name": "Item"}
    assert controller.list("items", {"name": "Item"}) == [{"id": record_id, "name": "Item"}]
    assert controller.update("items", record_id, {"name": "Updated"}) == {
        "id": record_id,
        "name": "Updated",
    }
    assert controller.delete("items", record_id) is True
    assert controller.get("items", record_id) is None
    assert isinstance(controller.provider, SqlAlchemyProvider)
    controller.close()


@pytest.mark.parametrize(
    ("mode", "backend", "name", "url"),
    [
        (
            OperatingMode.CLIENT,
            "host_api",
            "Office Host",
            "http://127.0.0.1:8765/api/v1",
        ),
        (
            OperatingMode.CLOUD,
            "cloud_api",
            "Cloud",
            "https://api.example.test/api/v1",
        ),
    ],
)
def test_api_modes_resolve_to_same_rest_provider(
    configuration_service,
    mode,
    backend,
    name,
    url,
):
    profile_id = configuration_service.save_profile(
        name=name,
        backend=backend,
        base_url=url,
    )
    configuration_service.configure_mode(mode, profile_id)

    controller = DataController.from_configuration(configuration_service)

    assert isinstance(controller.provider, RestApiProvider)
    assert str(controller.provider.client.base_url) == f"{url}/"
    controller.close()
