import asyncio
import json
import zmq
import zmq.asyncio
from fastapi import FastAPI, Depends, HTTPException, status, BackgroundTasks
from fastapi.security import OAuth2PasswordRequestForm
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
import paho.mqtt.client as mqtt

from security import (
    Token,
    ACCESS_TOKEN_EXPIRE_MINUTES,
    create_access_token,
    get_current_active_user,
    fake_users_db,
    verify_password,
    SECRET_KEY,
    ALGORITHM
)
from datetime import timedelta
import jwt

app = FastAPI(title="Barbería 4.0 IoT API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Perceptron Models ---
class Perceptron:
    def __init__(self, w1, w2, bias):
        self.w1 = w1
        self.w2 = w2
        self.bias = bias

    def predict(self, x1, x2):
        suma = (x1 * self.w1) + (x2 * self.w2) + self.bias
        return 1 if suma >= 0 else 0

# Pesos pre-entrenados hipotéticos
perceptron_clima = Perceptron(w1=0.6, w2=0.6, bias=-0.8)
perceptron_luz = Perceptron(w1=1.0, w2=1.0, bias=-1.5)

sensor_state = {
    "temperatura": 0.0,
    "humedad": 0.0,
    "luz_oscuridad": 0,
    "luz_porcentaje": 0.0,
    "presencia_camara": 0,
    "alarma_activa": False
}
actuator_state = {
    "extractor": 0,
    "luces": 0
}

import os
# --- Configuración MQTT ---
MQTT_BROKER = os.environ.get("MQTT_BROKER", "localhost")
MQTT_PORT = 1883

def on_connect(client, userdata, flags, rc):
    print(f"Conectado a MQTT con código {rc}")
    client.subscribe("barberia/sensores/#")

def on_message(client, userdata, msg):
    global sensor_state, actuator_state
    topic = msg.topic
    payload = msg.payload.decode("utf-8")
    
    try:
        if topic == "barberia/sensores/temp":
            sensor_state["temperatura"] = float(payload)
        elif topic == "barberia/sensores/hum":
            sensor_state["humedad"] = float(payload)
        elif topic == "barberia/sensores/luz":
            sensor_state["luz_oscuridad"] = int(payload)
        elif topic == "barberia/sensores/luz_raw":
            sensor_state["luz_porcentaje"] = float(payload)
            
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
            
    except Exception as e:
        print(f"Error procesando mensaje MQTT: {e}")

mqtt_client = mqtt.Client()
mqtt_client.on_connect = on_connect
mqtt_client.on_message = on_message

def start_mqtt():
    try:
        mqtt_client.connect(MQTT_BROKER, MQTT_PORT, 60)
        mqtt_client.loop_start()
    except Exception as e:
        print(f"No se pudo conectar al broker MQTT: {e}")

@app.on_event("startup")
def startup_event():
    start_mqtt()
    asyncio.create_task(zmq_listener())

@app.on_event("shutdown")
def shutdown_event():
    mqtt_client.loop_stop()
    mqtt_client.disconnect()

# --- Auth Endpoints ---
def authenticate_user(db, username: str, password: str):
    user = db.get(username)
    if not user:
        return False
    if not verify_password(password, user["hashed_password"]):
        return False
    return user

@app.post("/token", response_model=Token)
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
@app.get("/api/dashboard")
async def get_dashboard(current_user: dict = Depends(get_current_active_user)):
    return {
        "sensores": sensor_state,
        "actuadores": actuator_state
    }

@app.post("/api/seguridad/toggle")
async def toggle_security(current_user: dict = Depends(get_current_active_user)):
    sensor_state["alarma_activa"] = not sensor_state["alarma_activa"]
    mqtt_client.publish("barberia/control/camara", "1" if sensor_state["alarma_activa"] else "0")
    return {"alarma_activa": sensor_state["alarma_activa"]}

@app.post("/api/vision/presencia")
async def update_presence(presencia: int):
    # Endpoint interno sin JWT para simplificar la integración con el script de YOLO local
    sensor_state["presencia_camara"] = presencia
    nueva_luz = perceptron_luz.predict(sensor_state["presencia_camara"], sensor_state["luz_oscuridad"])
    if nueva_luz != actuator_state["luces"]:
        actuator_state["luces"] = nueva_luz
        mqtt_client.publish("barberia/control/luces", str(nueva_luz))
    return {"status": "ok"}

# --- Video Streaming ---
ctx = zmq.asyncio.Context()
zmq_sub = ctx.socket(zmq.SUB)
zmq_sub.setsockopt_string(zmq.SUBSCRIBE, "")
zmq_sub.bind("tcp://0.0.0.0:5555")

latest_frame = b''

async def zmq_listener():
    global latest_frame
    try:
        while True:
            latest_frame = await zmq_sub.recv()
    except asyncio.CancelledError:
        pass

async def video_frame_generator():
    try:
        while True:
            if latest_frame:
                yield (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n\r\n' + latest_frame + b'\r\n')
            await asyncio.sleep(0.05)
    except asyncio.CancelledError:
        pass

@app.get("/api/video/stream")
async def video_stream(token: str):
    try:
        jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid token for stream")
        
    return StreamingResponse(video_frame_generator(), media_type="multipart/x-mixed-replace; boundary=frame")

from fastapi.responses import Response

@app.get("/api/video/snapshot")
async def video_snapshot(token: str):
    try:
        jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid token")
        
    if not latest_frame:
        raise HTTPException(status_code=404, detail="No frame available")
        
    return Response(content=latest_frame, media_type="image/jpeg")
