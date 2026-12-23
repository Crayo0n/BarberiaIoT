import main


def test_root_and_health(client):
    root = client.get("/")
    assert root.status_code == 200
    assert "Barbería 4.0" in root.json()["service"]

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"


def test_oauth2_login_and_dashboard_protection(client, auth_headers):
    bad_login = client.post("/token", data={"username": "admin", "password": "wrong"})
    assert bad_login.status_code == 401

    unauth_dash = client.get("/api/dashboard")
    assert unauth_dash.status_code == 401

    dash = client.get("/api/dashboard", headers=auth_headers)
    assert dash.status_code == 200
    body = dash.json()
    assert "sensores" in body and "actuadores" in body
    assert body["sensores"]["alarma_activa"] is False


def test_security_toggle_and_vision_presence_flow(client, auth_headers, publish_mock):
    # Oscuridad detectada en el local
    main.sensor_state["luz_oscuridad"] = 1

    # Activar vigilancia YOLO desde la app móvil
    toggle_on = client.post("/api/seguridad/toggle", headers=auth_headers)
    assert toggle_on.status_code == 200
    assert toggle_on.json() == {"alarma_activa": True}
    publish_mock.assert_called_with("barberia/control/camara", "1")

    # Microservicio YOLOv8 reporta presencia -> Perceptrón enciende foco de emergencia
    pres_res = client.post("/api/vision/presencia?presencia=1")
    assert pres_res.status_code == 200
    assert main.actuator_state["luces"] == 1
    publish_mock.assert_called_with("barberia/control/luces", "1")

    # Valor fuera de rango {0, 1} rechazado con 422
    invalid_pres = client.post("/api/vision/presencia?presencia=9")
    assert invalid_pres.status_code == 422

    # Desactivar vigilancia apaga alarma y limpia presencia / foco
    toggle_off = client.post("/api/seguridad/toggle", headers=auth_headers)
    assert toggle_off.status_code == 200
    assert toggle_off.json() == {"alarma_activa": False}
    assert main.actuator_state["luces"] == 0


def test_video_snapshot_jwt_and_frame_delivery(client, access_token):
    bad_token = client.get("/api/video/snapshot?token=invalid-jwt")
    assert bad_token.status_code == 401

    no_frame = client.get(f"/api/video/snapshot?token={access_token}")
    assert no_frame.status_code == 404

    fake_jpeg = b"\xff\xd8\xff\xe0fake-jpeg-content\xff\xd9"
    main.latest_frame = fake_jpeg
    ok_frame = client.get(f"/api/video/snapshot?token={access_token}")
    assert ok_frame.status_code == 200
    assert ok_frame.headers["content-type"] == "image/jpeg"
    assert ok_frame.content == fake_jpeg
