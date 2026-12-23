import os
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

import main

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "scripts")))
import simulate_iot_demo  # noqa: E402


def _msg(topic: str, payload: str):
    return SimpleNamespace(topic=topic, payload=payload.encode("utf-8"))


def test_perceptron_luz_acts_as_presence_and_darkness_gate():
    assert main.perceptron_luz.predict(0, 0) == 0
    assert main.perceptron_luz.predict(1, 0) == 0
    assert main.perceptron_luz.predict(0, 1) == 0
    assert main.perceptron_luz.predict(1, 1) == 1


def test_perceptron_clima_thresholds():
    # 22°C (0.44) y 40% hum (0.40) -> 0.6*0.44 + 0.6*0.40 - 0.8 = -0.296 -> 0
    assert main.perceptron_clima.predict(22.0 / 50.0, 40.0 / 100.0) == 0
    # 38°C (0.76) y 75% hum (0.75) -> 0.6*0.76 + 0.6*0.75 - 0.8 = +0.106 -> 1
    assert main.perceptron_clima.predict(38.0 / 50.0, 75.0 / 100.0) == 1


def test_mqtt_on_message_updates_sensors_and_publishes_actuator_changes():
    fake_mqtt = MagicMock()

    main.on_message(fake_mqtt, None, _msg("barberia/sensores/temp", "39.0"))
    main.on_message(fake_mqtt, None, _msg("barberia/sensores/hum", "80.0"))
    assert main.sensor_state["temperatura"] == 39.0
    assert main.sensor_state["humedad"] == 80.0
    assert main.actuator_state["extractor"] == 1
    fake_mqtt.publish.assert_called_once_with("barberia/control/extractor", "1")

    fake_mqtt.publish.reset_mock()
    main.on_message(fake_mqtt, None, _msg("barberia/sensores/luz_raw", "12.5"))
    main.on_message(fake_mqtt, None, _msg("barberia/sensores/luz", "1"))
    main.on_message(fake_mqtt, None, _msg("barberia/sensores/presencia", "1"))
    assert main.sensor_state["luz_porcentaje"] == 12.5
    assert main.actuator_state["luces"] == 1
    fake_mqtt.publish.assert_called_once_with("barberia/control/luces", "1")


def test_simulator_renders_valid_jpeg_frames():
    normal_jpeg = simulate_iot_demo.render_surveillance_frame(alarma_activa=False, luces_ia=False, tick=0)
    alert_jpeg = simulate_iot_demo.render_surveillance_frame(alarma_activa=True, luces_ia=True, tick=1)
    assert normal_jpeg.startswith(b"\xff\xd8")
    assert alert_jpeg.startswith(b"\xff\xd8")
    assert len(alert_jpeg) > 1000
