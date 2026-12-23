import os
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

os.environ["ENABLE_BACKGROUND_WORKERS"] = "false"
os.environ["SECRET_KEY"] = "test-barberia-iot-jwt-secret"
os.environ["ADMIN_USERNAME"] = "admin"
os.environ["ADMIN_PASSWORD"] = "admin123"

import main  # noqa: E402


@pytest.fixture(autouse=True)
def reset_iot_state(monkeypatch):
    main.sensor_state.update(
        {
            "temperatura": 0.0,
            "humedad": 0.0,
            "luz_oscuridad": 0,
            "luz_porcentaje": 0.0,
            "presencia_camara": 0,
            "alarma_activa": False,
        }
    )
    main.actuator_state.update({"extractor": 0, "luces": 0})
    main.latest_frame = b""
    publish_mock = MagicMock()
    monkeypatch.setattr(main.mqtt_client, "publish", publish_mock)
    yield publish_mock


@pytest.fixture
def publish_mock(reset_iot_state):
    return reset_iot_state


@pytest.fixture
def client():
    with TestClient(main.app) as test_client:
        yield test_client


@pytest.fixture
def access_token(client):
    res = client.post("/token", data={"username": "admin", "password": "admin123"})
    assert res.status_code == 200
    return res.json()["access_token"]


@pytest.fixture
def auth_headers(access_token):
    return {"Authorization": f"Bearer {access_token}"}
