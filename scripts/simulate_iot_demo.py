#!/usr/bin/env python3
"""
Simulador IoT & Visión Artificial para Barbería 4.0 (Modo Demo sin Hardware Físico).

Emula en tiempo real:
1. Microcontrolador Arduino UNO + ESP-01 publicando telemetría de sensores (LM35 / LDR) por MQTT.
2. Microservicio de visión YOLOv8 enviando detección de presencia y frames JPEG anotados por ZeroMQ (:5555).
3. Suscripción a los tópicos de control (`barberia/control/camara`, `luces`, `extractor`) para cerrar
   el lazo completo con los perceptrones del backend y la app móvil/web en Expo.
"""

import io
import math
import os
import signal
import sys
import time
from datetime import datetime

import paho.mqtt.client as mqtt
import zmq
from PIL import Image, ImageDraw, ImageFont

MQTT_BROKER = os.environ.get("MQTT_BROKER", "localhost")
MQTT_PORT = int(os.environ.get("MQTT_PORT", "1883"))
ZMQ_PUB_ADDR = os.environ.get("ZMQ_PUB_ADDR", "tcp://127.0.0.1:5555")

state = {
    "alarma_activa": False,
    "luces_ia": False,
    "extractor_ia": False,
    "running": True,
}


def _load_font(size: int) -> ImageFont.ImageFont:
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


FONT_SM = _load_font(13)
FONT_MD = _load_font(16)
FONT_LG = _load_font(20)


def render_surveillance_frame(alarma_activa: bool, luces_ia: bool, tick: int) -> bytes:
    """Genera un frame CCTV 640x480 simulando el interior de la barbería y la inferencia YOLOv8."""
    width, height = 640, 480
    bg_color = (26, 24, 34) if luces_ia else ((14, 16, 22) if alarma_activa else (32, 35, 44))
    img = Image.new("RGB", (width, height), bg_color)
    draw = ImageDraw.Draw(img)

    # Pared de fondo, espejo de estación de barbería y piso
    draw.rectangle([0, 330, width, height], fill=(22, 24, 30))
    for gx in range(0, width, 64):
        draw.line([(gx, 330), (gx - 40, height)], fill=(38, 41, 52), width=1)

    # Espejos iluminados de barbería
    mirror_glow = (95, 88, 125) if luces_ia else (42, 48, 60)
    for mx in (70, 250, 430):
        draw.rounded_rectangle([mx, 95, mx + 130, 255], radius=10, outline=(90, 95, 115), fill=mirror_glow, width=2)
        draw.rectangle([mx - 8, 258, mx + 138, 272], fill=(58, 46, 38))

    # Lámpara de emergencia IA en techo
    lamp_fill = (255, 230, 120) if luces_ia else (55, 58, 66)
    draw.ellipse([295, 48, 345, 72], fill=lamp_fill, outline=(130, 130, 145))

    # Barra superior tipo HUD CCTV
    draw.rectangle([0, 0, width, 38], fill=(8, 8, 12))
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    draw.text((14, 10), "CAM-01 | BARBERIA 4.0 | YOLOv8n", fill=(215, 220, 235), font=FONT_SM)
    draw.text((445, 10), now_str, fill=(170, 178, 195), font=FONT_SM)
    if tick % 2 == 0:
        draw.ellipse([422, 13, 434, 25], fill=(235, 55, 55))

    if alarma_activa:
        # Silueta estilizada de persona detectada (ligero movimiento horizontal)
        offset_x = int(8 * math.sin(tick * 0.35))
        px = 295 + offset_x
        # Cabeza, torso y piernas
        draw.ellipse([px + 24, 152, px + 62, 192], fill=(125, 132, 150))
        draw.rounded_rectangle([px + 10, 196, px + 76, 315], radius=14, fill=(92, 100, 120))
        draw.rectangle([px + 16, 315, px + 38, 412], fill=(72, 78, 96))
        draw.rectangle([px + 48, 315, px + 70, 412], fill=(72, 78, 96))

        # Bounding box estilo YOLOv8 (clase 0: person / INTRUSO)
        x1, y1, x2, y2 = px - 8, 140, px + 92, 424
        box_color = (255, 56, 56)
        draw.rectangle([x1, y1, x2, y2], outline=box_color, width=3)
        draw.rectangle([x1, y1 - 24, x1 + 178, y1], fill=box_color)
        draw.text((x1 + 6, y1 - 21), "INTRUSO (94.8%)", fill=(255, 255, 255), font=FONT_SM)

        # Banners de estado idénticos al servicio de visión real
        draw.rectangle([14, 48, 455, 114], fill=(20, 10, 14))
        draw.text((22, 54), "MODO: SEGURIDAD ACTIVADA (VIGILANDO)", fill=(255, 72, 72), font=FONT_MD)
        draw.text((22, 84), "ALERTA: INTRUSO DETECTADO - PERCEPTRON ACTIVO", fill=(255, 195, 75), font=FONT_SM)
    else:
        draw.rectangle([14, 48, 360, 84], fill=(10, 24, 16))
        draw.text((22, 57), "MODO: SEGURIDAD DESACTIVADA", fill=(72, 235, 128), font=FONT_MD)

    # Indicador inferior de telemetría
    draw.rectangle([0, height - 32, width, height], fill=(8, 8, 12))
    foco_txt = "ENCENDIDO" if luces_ia else "APAGADO"
    foco_col = (186, 135, 255) if luces_ia else (140, 145, 160)
    draw.text((14, height - 23), f"FOCO EMERGENCIA (IA): {foco_txt}", fill=foco_col, font=FONT_SM)
    osc_txt = "OSCURO (12%)" if alarma_activa else "ILUMINADO (78%)"
    draw.text((390, height - 23), f"LDR: {osc_txt}", fill=(195, 200, 215), font=FONT_SM)

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=82)
    return buf.getvalue()


def on_connect(client, userdata, flags, rc):
    print(f"[SIM] Conectado a MQTT ({MQTT_BROKER}:{MQTT_PORT}) rc={rc}")
    client.subscribe("barberia/control/#")


def on_message(client, userdata, msg):
    payload = msg.payload.decode("utf-8").strip()
    if msg.topic == "barberia/control/camara":
        state["alarma_activa"] = payload == "1"
        print(f"[SIM] Estado cámara YOLO -> {state['alarma_activa']}")
    elif msg.topic == "barberia/control/luces":
        state["luces_ia"] = payload == "1"
        print(f"[SIM] Foco de Emergencia IA -> {state['luces_ia']}")
    elif msg.topic == "barberia/control/extractor":
        state["extractor_ia"] = payload == "1"


def _stop_handler(signum, frame):
    state["running"] = False


def main() -> int:
    signal.signal(signal.SIGINT, _stop_handler)
    signal.signal(signal.SIGTERM, _stop_handler)

    zmq_ctx = zmq.Context()
    zmq_pub = zmq_ctx.socket(zmq.PUB)
    zmq_pub.connect(ZMQ_PUB_ADDR)

    mqtt_client = (
        mqtt.Client(mqtt.CallbackAPIVersion.VERSION1)
        if hasattr(mqtt, "CallbackAPIVersion")
        else mqtt.Client()
    )
    mqtt_client.on_connect = on_connect
    mqtt_client.on_message = on_message
    mqtt_client.connect(MQTT_BROKER, MQTT_PORT, 60)
    mqtt_client.loop_start()

    print(f"[SIM] Publicando telemetría MQTT y stream ZeroMQ ({ZMQ_PUB_ADDR})...")
    tick = 0
    last_telemetry = 0.0

    try:
        while state["running"]:
            now = time.monotonic()
            if now - last_telemetry >= 1.0:
                last_telemetry = now
                if state["alarma_activa"]:
                    # Escenario nocturno con intruso -> activa Perceptrón de Luz de Emergencia
                    temp = round(26.4 + 0.3 * math.sin(tick * 0.2), 1)
                    hum = 52.0
                    luz_pct = 12.0
                    es_oscuro = 1
                    presencia = 1
                else:
                    # Operación diurna normal de la barbería
                    temp = round(24.6 + 0.2 * math.sin(tick * 0.2), 1)
                    hum = 45.0
                    luz_pct = 78.0
                    es_oscuro = 0
                    presencia = 0

                mqtt_client.publish("barberia/sensores/temp", str(temp))
                mqtt_client.publish("barberia/sensores/hum", str(hum))
                mqtt_client.publish("barberia/sensores/luz_raw", str(luz_pct))
                mqtt_client.publish("barberia/sensores/luz", str(es_oscuro))
                mqtt_client.publish("barberia/sensores/presencia", str(presencia))

            frame_bytes = render_surveillance_frame(
                alarma_activa=state["alarma_activa"],
                luces_ia=state["luces_ia"],
                tick=tick,
            )
            zmq_pub.send(frame_bytes)
            tick += 1
            time.sleep(0.4)
    finally:
        mqtt_client.loop_stop()
        mqtt_client.disconnect()
        zmq_pub.close(linger=0)
        zmq_ctx.term()
        print("[SIM] Simulador detenido limpiamente.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
