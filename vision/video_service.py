import os

import cv2
import paho.mqtt.client as mqtt
import requests
import zmq
from ultralytics import YOLO

# --- Configuración (con valores por defecto idénticos para desarrollo local) ---
MQTT_BROKER = os.environ.get("MQTT_BROKER", "localhost")
MQTT_PORT = int(os.environ.get("MQTT_PORT", "1883"))
ZMQ_PUB_ADDR = os.environ.get("ZMQ_PUB_ADDR", "tcp://127.0.0.1:5555")
API_PRESENCIA_URL = os.environ.get("API_PRESENCIA_URL", "http://127.0.0.1:8010/api/vision/presencia")
VISION_API_TOKEN = os.environ.get("VISION_API_TOKEN", "").strip()
CAMERA_INDEX = int(os.environ.get("CAMERA_INDEX", "0"))
HEADLESS = os.environ.get("HEADLESS", "false").lower() == "true"

# --- ZeroMQ Setup ---
ctx = zmq.Context()
zmq_pub = ctx.socket(zmq.PUB)
zmq_pub.connect(ZMQ_PUB_ADDR)

# --- Estado Local ---
alarma_activada = False
presencia_actual = 0


def _notify_presence(valor: int) -> None:
    headers = {"X-Vision-Token": VISION_API_TOKEN} if VISION_API_TOKEN else {}
    try:
        requests.post(f"{API_PRESENCIA_URL}?presencia={valor}", headers=headers, timeout=1)
    except requests.RequestException:
        pass


# --- MQTT Setup ---
def on_connect(client, userdata, flags, rc):
    print("YOLO Service conectado a MQTT")
    client.subscribe("barberia/control/camara")


def on_message(client, userdata, msg):
    global alarma_activada
    topic = msg.topic
    payload = msg.payload.decode("utf-8")
    if topic == "barberia/control/camara":
        alarma_activada = payload == "1"
        print(f"Alarma actualizada a: {alarma_activada}")


mqtt_client = (
    mqtt.Client(mqtt.CallbackAPIVersion.VERSION1)
    if hasattr(mqtt, "CallbackAPIVersion")
    else mqtt.Client()
)
mqtt_client.on_connect = on_connect
mqtt_client.on_message = on_message
try:
    mqtt_client.connect(MQTT_BROKER, MQTT_PORT, 60)
    mqtt_client.loop_start()
except Exception as e:
    print(f"Error conectando a MQTT desde YOLO: {e}")

# --- YOLO Setup ---
model = YOLO("yolov8n.pt")
cap = cv2.VideoCapture(CAMERA_INDEX)

print("[INFO] Microservicio de Visión iniciado.")

while cap.isOpened():
    ret, frame = cap.read()
    if not ret:
        print("[ERROR] No se pudo leer el frame de la cámara")
        break

    if alarma_activada:
        results = model(frame, classes=[0], conf=0.7, verbose=False)
        persona_detectada = False

        for r in results:
            for box in r.boxes:
                persona_detectada = True
                x1, y1, x2, y2 = map(int, box.xyxy[0])
                confianza = float(box.conf[0])

                # Dibujar recuadro
                cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 0, 255), 2)
                cv2.putText(
                    frame,
                    f"INTRUSO ({confianza * 100:.1f}%)",
                    (x1, y1 - 10),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    (0, 0, 255),
                    2,
                )

        cv2.putText(
            frame,
            "MODO: SEGURIDAD ACTIVADA (VIGILANDO)",
            (20, 40),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (0, 0, 255),
            2,
        )

        if persona_detectada:
            cv2.putText(
                frame,
                "¡INTRUSO DETECTADO!",
                (20, 80),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (0, 0, 255),
                2,
            )
            if presencia_actual == 0:
                presencia_actual = 1
                _notify_presence(1)
        else:
            if presencia_actual == 1:
                presencia_actual = 0
                _notify_presence(0)
    else:
        # Enviar video limpio con banner
        cv2.putText(
            frame,
            "MODO: SEGURIDAD DESACTIVADA",
            (20, 40),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (0, 255, 0),
            2,
        )
        if presencia_actual == 1:
            presencia_actual = 0
            _notify_presence(0)

    if not HEADLESS:
        # Mostrar ventana en la computadora para poder hacer la prueba visual
        cv2.imshow("Camara de Seguridad - Barberia IoT", frame)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

    # Codificar y enviar por ZMQ (MJPEG compatible)
    _, buffer = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 60])
    zmq_pub.send(buffer.tobytes())

if not HEADLESS:
    cv2.destroyAllWindows()
cap.release()
mqtt_client.loop_stop()
