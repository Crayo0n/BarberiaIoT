import asyncio
import contextlib
import os
from contextlib import asynccontextmanager
from datetime import timedelta
from typing import Optional

import paho.mqtt.client as mqtt
import zmq
import zmq.asyncio
from fastapi import Depends, FastAPI, Header, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse
from fastapi.security import OAuth2PasswordRequestForm
from jose import jwt

from security import (
    ACCESS_TOKEN_EXPIRE_MINUTES,
    ALGORITHM,
    SECRET_KEY,
    Token,
    User,
    create_access_token,
    fake_users_db,
    get_current_active_user,
    verify_password,
)

# --- Configuración de Red y Servicios ---
MQTT_BROKER = os.environ.get("MQTT_BROKER", "localhost")
MQTT_PORT = int(os.environ.get("MQTT_PORT", "1883"))
ZMQ_BIND_ADDR = os.environ.get("ZMQ_BIND_ADDR", "tcp://0.0.0.0:5555")
VISION_API_TOKEN = os.environ.get("VISION_API_TOKEN", "").strip()
ENABLE_BACKGROUND_WORKERS = os.environ.get("ENABLE_BACKGROUND_WORKERS", "true").lower() == "true"
CORS_ORIGINS = [
    origin.strip()
    for origin in os.environ.get("CORS_ORIGINS", "*").split(",")
    if origin.strip()
]


# --- Perceptron Models ---
class Perceptron:
    def __init__(self, w1: float, w2: float, bias: float):
        self.w1 = w1
        self.w2 = w2
        self.bias = bias

    def predict(self, x1: float, x2: float) -> int:
        suma = (x1 * self.w1) + (x2 * self.w2) + self.bias
        return 1 if suma >= 0 else 0


perceptron_clima = Perceptron(w1=0.6, w2=0.6, bias=-0.8)
perceptron_luz = Perceptron(w1=1.0, w2=1.0, bias=-1.5)

sensor_state = {
    "temperatura": 0.0,
    "humedad": 0.0,
    "luz_oscuridad": 0,
    "luz_porcentaje": 0.0,
    "presencia_camara": 0,
    "alarma_activa": False,
}
actuator_state = {
    "extractor": 0,
    "luces": 0,
}


# --- Configuración MQTT ---
def on_connect(client, userdata, flags, rc):
    print(f"Conectado a MQTT con código {rc}")
    client.subscribe("barberia/sensores/#")


def _evaluate_actuators(client) -> None:
    t_norm = min(max(sensor_state["temperatura"] / 50.0, 0.0), 1.0)
    h_norm = min(max(sensor_state["humedad"] / 100.0, 0.0), 1.0)

    nuevo_extractor = perceptron_clima.predict(t_norm, h_norm)
    if nuevo_extractor != actuator_state["extractor"]:
        actuator_state["extractor"] = nuevo_extractor
        client.publish("barberia/control/extractor", str(nuevo_extractor))

    nueva_luz = perceptron_luz.predict(sensor_state["presencia_camara"], sensor_state["luz_oscuridad"])
    if nueva_luz != actuator_state["luces"]:
        actuator_state["luces"] = nueva_luz
        client.publish("barberia/control/luces", str(nueva_luz))


def on_message(client, userdata, msg):
    topic = msg.topic
    payload = msg.payload.decode("utf-8").strip()

    try:
        if topic == "barberia/sensores/temp":
            sensor_state["temperatura"] = float(payload)
        elif topic == "barberia/sensores/hum":
            sensor_state["humedad"] = float(payload)
        elif topic == "barberia/sensores/luz":
            sensor_state["luz_oscuridad"] = 1 if int(float(payload)) else 0
        elif topic == "barberia/sensores/luz_raw":
            sensor_state["luz_porcentaje"] = float(payload)
        elif topic == "barberia/sensores/presencia":
            sensor_state["presencia_camara"] = 1 if int(float(payload)) else 0

        _evaluate_actuators(client)
    except Exception as e:
        print(f"Error procesando mensaje MQTT: {e}")


def _create_mqtt_client() -> mqtt.Client:
    if hasattr(mqtt, "CallbackAPIVersion"):
        return mqtt.Client(mqtt.CallbackAPIVersion.VERSION1)
    return mqtt.Client()


mqtt_client = _create_mqtt_client()
mqtt_client.on_connect = on_connect
mqtt_client.on_message = on_message


def start_mqtt() -> None:
    try:
        mqtt_client.connect(MQTT_BROKER, MQTT_PORT, 60)
        mqtt_client.loop_start()
    except Exception as e:
        print(f"No se pudo conectar al broker MQTT: {e}")


# --- Video Streaming (ZeroMQ) ---
latest_frame = b""


async def zmq_listener(zmq_sub: zmq.asyncio.Socket) -> None:
    global latest_frame
    try:
        while True:
            latest_frame = await zmq_sub.recv()
    except asyncio.CancelledError:
        pass


@asynccontextmanager
async def lifespan(app: FastAPI):
    zmq_ctx: Optional[zmq.asyncio.Context] = None
    zmq_sub: Optional[zmq.asyncio.Socket] = None
    zmq_task: Optional[asyncio.Task] = None

    if ENABLE_BACKGROUND_WORKERS:
        start_mqtt()
        zmq_ctx = zmq.asyncio.Context()
        zmq_sub = zmq_ctx.socket(zmq.SUB)
        zmq_sub.setsockopt_string(zmq.SUBSCRIBE, "")
        zmq_sub.bind(ZMQ_BIND_ADDR)
        zmq_task = asyncio.create_task(zmq_listener(zmq_sub))

    try:
        yield
    finally:
        if zmq_task is not None:
            zmq_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await zmq_task
        if zmq_sub is not None:
            zmq_sub.close(linger=0)
        if zmq_ctx is not None:
            zmq_ctx.term()
        if ENABLE_BACKGROUND_WORKERS:
            with contextlib.suppress(Exception):
                mqtt_client.loop_stop()
                mqtt_client.disconnect()


app = FastAPI(
    title="Barbería 4.0 IoT API",
    description="Backend central de domótica IoT (MQTT + Perceptrones IA + Visión Artificial YOLOv8 vía ZeroMQ).",
    version="1.0.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials="*" not in CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/", tags=["Sistema"])
async def root():
    return {
        "service": "Barbería 4.0 IoT API",
        "status": "online",
        "docs": "/docs",
    }


@app.get("/health", tags=["Sistema"])
async def health_check():
    return {
        "status": "ok",
        "service": "barberia-iot-api",
        "mqtt_broker": f"{MQTT_BROKER}:{MQTT_PORT}",
    }


# --- Auth Endpoints ---
def authenticate_user(db: dict, username: str, password: str):
    user = db.get(username)
    if not user:
        return False
    if not verify_password(password, user["hashed_password"]):
        return False
    return user


@app.post("/token", response_model=Token, tags=["Autenticación"])
async def login_for_access_token(form_data: OAuth2PasswordRequestForm = Depends()):
    user = authenticate_user(fake_users_db, form_data.username, form_data.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user["username"]}, expires_delta=access_token_expires
    )
    return {"access_token": access_token, "token_type": "bearer"}


# --- API Endpoints ---
@app.get("/api/dashboard", tags=["Domótica & Sensores"])
async def get_dashboard(current_user: User = Depends(get_current_active_user)):
    return {
        "sensores": sensor_state,
        "actuadores": actuator_state,
    }


@app.post("/api/seguridad/toggle", tags=["Seguridad & Visión"])
async def toggle_security(current_user: User = Depends(get_current_active_user)):
    sensor_state["alarma_activa"] = not sensor_state["alarma_activa"]
    mqtt_client.publish("barberia/control/camara", "1" if sensor_state["alarma_activa"] else "0")
    if not sensor_state["alarma_activa"]:
        sensor_state["presencia_camara"] = 0
        _evaluate_actuators(mqtt_client)
    return {"alarma_activa": sensor_state["alarma_activa"]}


@app.post("/api/vision/presencia", tags=["Seguridad & Visión"])
async def update_presence(
    presencia: int = Query(..., ge=0, le=1),
    x_vision_token: Optional[str] = Header(default=None),
):
    if VISION_API_TOKEN and x_vision_token != VISION_API_TOKEN:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid vision token")

    sensor_state["presencia_camara"] = presencia
    nueva_luz = perceptron_luz.predict(sensor_state["presencia_camara"], sensor_state["luz_oscuridad"])
    if nueva_luz != actuator_state["luces"]:
        actuator_state["luces"] = nueva_luz
        mqtt_client.publish("barberia/control/luces", str(nueva_luz))
    return {"status": "ok"}


async def video_frame_generator():
    try:
        while True:
            if latest_frame:
                yield (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n\r\n" + latest_frame + b"\r\n"
                )
            await asyncio.sleep(0.05)
    except asyncio.CancelledError:
        pass


@app.get("/api/video/stream", tags=["Seguridad & Visión"])
async def video_stream(token: str):
    try:
        jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid token for stream")

    return StreamingResponse(
        video_frame_generator(),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


@app.get("/api/video/snapshot", tags=["Seguridad & Visión"])
async def video_snapshot(token: str):
    try:
        jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid token")

    if not latest_frame:
        raise HTTPException(status_code=404, detail="No frame available")

    return Response(content=latest_frame, media_type="image/jpeg")
