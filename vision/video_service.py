import cv2
import zmq
import paho.mqtt.client as mqtt
import requests
from ultralytics import YOLO

# --- ZeroMQ Setup ---
ctx = zmq.Context()
zmq_pub = ctx.socket(zmq.PUB)
zmq_pub.connect("tcp://127.0.0.1:5555")

# --- Estado Local ---
alarma_activada = False
presencia_actual = 0
API_PRESENCIA_URL = "http://127.0.0.1:8010/api/vision/presencia"

# --- MQTT Setup ---
def on_connect(client, userdata, flags, rc):
    print("YOLO Service conectado a MQTT")
    client.subscribe("barberia/control/camara")

def on_message(client, userdata, msg):
    global alarma_activada
    topic = msg.topic
    payload = msg.payload.decode("utf-8")
    if topic == "barberia/control/camara":
        alarma_activada = (payload == "1")
        print(f"Alarma actualizada a: {alarma_activada}")

mqtt_client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION1)
mqtt_client.on_connect = on_connect
mqtt_client.on_message = on_message
try:
    mqtt_client.connect("localhost", 1883, 60)
    mqtt_client.loop_start()
except Exception as e:
    print(f"Error conectando a MQTT desde YOLO: {e}")

# --- YOLO Setup ---
model = YOLO("yolov8n.pt")
cap = cv2.VideoCapture(0)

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
                cv2.putText(frame, f"INTRUSO ({confianza*100:.1f}%)", (x1, y1 - 10),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)

        cv2.putText(frame, "MODO: SEGURIDAD ACTIVADA (VIGILANDO)", (20, 40),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)

        if persona_detectada:
            cv2.putText(frame, "¡INTRUSO DETECTADO!", (20, 80),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
            if presencia_actual == 0:
                presencia_actual = 1
                try:
                    requests.post(f"{API_PRESENCIA_URL}?presencia=1", timeout=1)
                except:
                    pass
        else:
            if presencia_actual == 1:
                presencia_actual = 0
                try:
                    requests.post(f"{API_PRESENCIA_URL}?presencia=0", timeout=1)
                except:
                    pass
    else:
        # Enviar video limpio con banner
        cv2.putText(frame, "MODO: SEGURIDAD DESACTIVADA", (20, 40),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
        if presencia_actual == 1:
            presencia_actual = 0
            try:
                requests.post(f"{API_PRESENCIA_URL}?presencia=0", timeout=1)
            except:
                pass

    # Mostrar ventana en la computadora para poder hacer la prueba visual
    cv2.imshow("Camara de Seguridad - Barberia IoT", frame)
    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

    # Codificar y enviar por ZMQ (MJPEG compatible)
    _, buffer = cv2.imencode('.jpg', frame, [int(cv2.IMWRITE_JPEG_QUALITY), 60])
    zmq_pub.send(buffer.tobytes())

cv2.destroyAllWindows()
cap.release()
mqtt_client.loop_stop()
