# Barbería 4.0 — Domótica IoT, Perceptrones IA y Visión Artificial (YOLOv8)

![CI](https://github.com/Crayo0n/BarberiaIoT/actions/workflows/ci.yml/badge.svg)
![FastAPI](https://img.shields.io/badge/FastAPI-0.110+-009688?logo=fastapi&logoColor=white)
![MQTT](https://img.shields.io/badge/MQTT-Eclipse_Mosquitto-3C5280?logo=eclipsemosquitto&logoColor=white)
![ZeroMQ](https://img.shields.io/badge/ZeroMQ-Video_Streaming-DF0000?logo=zeromq&logoColor=white)
![YOLOv8](https://img.shields.io/badge/YOLOv8-Ultralytics_CV-111F68)
![Arduino](https://img.shields.io/badge/Arduino-UNO_%2B_ESP8266-00878F?logo=arduino&logoColor=white)
![React Native](https://img.shields.io/badge/React_Native-Expo_54_%2B_TS-61DAFB?logo=react&logoColor=black)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green)

**Barbería 4.0** es una plataforma integral de **domótica IoT y seguridad inteligente** que combina **hardware embebido (Arduino UNO + ESP-01)**, mensajería ligera **MQTT (Eclipse Mosquitto)**, **visión artificial en tiempo real con YOLOv8**, **streaming de baja latencia vía ZeroMQ**, **modelos de decisión basados en Perceptrones** en un backend **FastAPI**, y una **aplicación móvil/web en React Native (Expo SDK 54 + TypeScript)**.

Además del despliegue con sensores físicos y cámara USB, incluye un **simulador completo de hardware y visión (`scripts/simulate_iot_demo.py`)** que permite a cualquier desarrollador o entrevistador ejecutar y probar todo el ecosistema en vivo en menos de 2 minutos sin requerir placa Arduino ni webcam.

---

## Capturas del Sistema en Ejecución

| Autenticación OAuth2 / JWT | Operación Normal (Telemetría MQTT en Vivo) |
| :---: | :---: |
| ![Pantalla de Login](docs/screenshots/01-login-app.png) | ![Panel en Operación Normal](docs/screenshots/02-dashboard-normal.png) |
| *Inicio de sesión conectado al endpoint `/token` de FastAPI* | *Sensores ambientales en rango (`24.4°C`, `78% OK`) y cámara apagada por privacidad* |

| Modo Vigilancia Activo (YOLOv8 + ZeroMQ + Perceptrón IA) | Documentación Interactiva OpenAPI 3.1 (Swagger UI) |
| :---: | :---: |
| ![Alerta YOLOv8 y Perceptrón Activo](docs/screenshots/03-dashboard-alerta-yolo.png) | ![FastAPI Swagger UI](docs/screenshots/04-fastapi-swagger.png) |
| *Detección de intruso en oscuridad (`12% OSCURO`) activando automáticamente el **Foco de Emergencia (IA)*** | *Contratos REST autenticados para telemetría, control y streaming MJPEG/Snapshot* |

---

## Arquitectura del Sistema

```mermaid
flowchart TB
    subgraph Edge["Capa Física y Visión en el Borde"]
        Arduino["Arduino UNO + ESP-01 — Sensores LM35 / LDR y Actuadores LED"]
        Vision["Microservicio Visión — OpenCV + YOLOv8n"]
        Simulator["Simulador Demo (Opcional) — scripts/simulate_iot_demo.py"]
    end

    subgraph Core["Infraestructura Docker Compose"]
        MQTT["Eclipse Mosquitto — Broker MQTT :1883"]
        API["FastAPI Backend — Perceptrones IA + OAuth2 JWT :8010 / ZMQ :5555"]
    end

    subgraph Client["Capa de Usuario"]
        App["App Móvil / Web — React Native + Expo Router + TypeScript"]
    end

    Arduino -->|"PUB barberia/sensores/*"| MQTT
    MQTT -->|"SUB barberia/control/luces, extractor"| Arduino

    MQTT <-->|"Telemetría y Comandos"| API
    MQTT -->|"SUB barberia/control/camara"| Vision
    Vision -->|"Frames JPEG vía ZeroMQ PUB/SUB :5555"| API
    Vision -->|"POST /api/vision/presencia"| API

    Simulator -.->|"Emula Sensores MQTT y Frames ZMQ"| MQTT
    Simulator -.->|"PUB Frames Anotados :5555"| API

    App -->|"OAuth2 /token + Bearer JWT /api/dashboard"| API
    App -->|"POST /api/seguridad/toggle"| API
    API -->|"Snapshot / Stream MJPEG autenticado"| App
```

---

## Modelos de Decisión con Perceptrones

El backend evalúa dos **perceptrones lineales** cada vez que ingresa telemetría por MQTT o un evento de presencia desde YOLOv8, publicando comandos solo cuando cambia el estado del actuador (evitando tráfico redundante en el broker):

$$y = \begin{cases} 1 & \text{si } w_1 x_1 + w_2 x_2 + b \ge 0 \\ 0 & \text{en otro caso} \end{cases}$$

1. **Perceptrón de Iluminación de Emergencia (`perceptron_luz`)** — $w_1 = 1.0,\; w_2 = 1.0,\; b = -1.5$
   - Entradas: $x_1 \in \{0, 1\}$ (`presencia_camara` vía YOLOv8) y $x_2 \in \{0, 1\}$ (`luz_oscuridad` vía LDR).
   - Actúa como una **compuerta lógica AND neuronal**: solo enciende `barberia/control/luces = 1` cuando simultáneamente hay oscuridad en el local **y** visión artificial detecta presencia humana ($1.0 + 1.0 - 1.5 = +0.5 \ge 0$).
2. **Perceptrón de Climatización (`perceptron_clima`)** — $w_1 = 0.6,\; w_2 = 0.6,\; b = -0.8$
   - Entradas normalizadas: $x_1 = \text{clamp}(T / 50, 0, 1)$ y $x_2 = \text{clamp}(H / 100, 0, 1)$.
   - Activa automáticamente el extractor (`barberia/control/extractor = 1`) cuando la combinación térmica y de humedad supera el umbral de confort.

---

## Mapa de Tópicos MQTT y Endpoints REST

### Tópicos MQTT (`barberia/#`)

| Tópico | Dirección | Payload | Descripción |
| :--- | :---: | :---: | :--- |
| `barberia/sensores/temp` | Nodo → Backend | `float` (`°C`) | Temperatura medida por el sensor analógico LM35 (promediado de 20 muestras). |
| `barberia/sensores/hum` | Nodo → Backend | `float` (`%`) | Humedad relativa del local (`0–100`). |
| `barberia/sensores/luz_raw` | Nodo → Backend | `float` (`0–100`) | Porcentaje de iluminación ambiental mapeado desde el LDR. |
| `barberia/sensores/luz` | Nodo → Backend | `0` \| `1` | Indicador binario de oscuridad (`1 = oscuro`, `0 = iluminado`). |
| `barberia/sensores/presencia` | Simulador → Backend | `0` \| `1` | Señal binaria de presencia en cámara para pruebas/simulación. |
| `barberia/control/camara` | Backend → Visión | `0` \| `1` | Activa (`1`) o desactiva (`0`) la inferencia de detección de intrusos con YOLOv8. |
| `barberia/control/luces` | Backend → Arduino | `0` \| `1` | Enciende (`1`) o apaga (`0`) el foco de emergencia controlado por `perceptron_luz`. |
| `barberia/control/extractor` | Backend → Arduino | `0` \| `1` | Enciende (`1`) o apaga (`0`) el extractor controlado por `perceptron_clima`. |

### Endpoints principales de FastAPI (`:8010`)

| Método | Ruta | Autenticación | Descripción |
| :---: | :--- | :---: | :--- |
| `GET` | `/health` | Pública | Healthcheck de disponibilidad de la API y configuración MQTT. |
| `POST` | `/token` | OAuth2 Form | Emite JWT Bearer (`HS256`) para el cliente móvil/web. |
| `GET` | `/api/dashboard` | Bearer JWT | Estado consolidado de `sensores` y `actuadores`. |
| `POST` | `/api/seguridad/toggle` | Bearer JWT | Alterna el modo vigilancia y publica en `barberia/control/camara`. |
| `POST` | `/api/vision/presencia` | Token opcional (`X-Vision-Token`) | Recibe detección `{0, 1}` desde YOLOv8 y re-evalúa `perceptron_luz`. |
| `GET` | `/api/video/snapshot` | Query JWT (`?token=`) | Devuelve el último frame JPEG recibido por ZeroMQ. |
| `GET` | `/api/video/stream` | Query JWT (`?token=`) | Stream continuo `multipart/x-mixed-replace` (MJPEG). |

---

## Inicio Rápido

### Opción A — Modo Demo Completo (Sin Arduino ni Cámara Física)

Ideal para evaluar toda la arquitectura en cualquier computadora con Docker, Python y Node.js:

```bash
# 1. Clonar el repositorio
git clone https://github.com/Crayo0n/BarberiaIoT.git
cd BarberiaIoT

# 2. Levantar Broker MQTT (Mosquitto) y Backend FastAPI con healthchecks
docker compose up --build -d

# 3. En otra terminal, iniciar el simulador de sensores MQTT + cámara YOLOv8 (ZeroMQ)
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt pillow
python scripts/simulate_iot_demo.py
```

 En una tercera terminal, inicia la aplicación **React Native / Expo** (en navegador web o en tu celular con Expo Go):

```bash
cd mobile_app
cp .env.example .env
npm install --legacy-peer-deps
npm run web    # o `npm start` para abrir con Expo Go
```

- **Credenciales por defecto:** usuario `admin` / contraseña `admin123` (configurables mediante `.env`, ver [.env.example](.env.example)).
- **Documentación Swagger:** `http://localhost:8010/docs`

---

### Opción B — Despliegue con Hardware Físico (Arduino + Cámara USB + YOLOv8)

1. **Infraestructura Docker:** ejecuta `docker compose up --build -d`.
2. **Placa Arduino UNO + ESP-01:**
   - Copia `arduino/arduino_mqtt/secrets.h.example` a `arduino/arduino_mqtt/secrets.h` (ignorado por Git) y configura `WIFI_SSID`, `WIFI_PASS` y `MQTT_SERVER` con la IP LAN de tu PC.
   - Carga `arduino/arduino_mqtt/arduino_mqtt.ino` desde Arduino IDE (incluye rutina fail-safe local que apaga actuadores e indica desconexión por LED RGB si cae el broker).
3. **Microservicio de Visión Artificial (YOLOv8 + ZeroMQ):**
   ```bash
   python3 -m venv vision/venv
   source vision/venv/bin/activate
   pip install -r vision/requirements.txt
   python vision/video_service.py
   ```
   *(También se incluye `deteccion_de_personas_domotica.py` para pruebas directas por puerto serie USB `/dev/ttyUSB0` sin broker MQTT).*
4. **App Móvil en dispositivo físico:** en `mobile_app/.env`, define `EXPO_PUBLIC_API_URL=http://<IP_LAN_DE_TU_PC>:8010` y ejecuta `npm start`.

---

## Pruebas Automatizadas, Linting y CI

El repositorio cuenta con validación continua en **GitHub Actions** (`.github/workflows/ci.yml`) que verifica backend, simulador, servicio de visión, tipado TypeScript de Expo y `docker-compose.yml`:

```bash
# Backend + Simulador + Visión (Ruff & Pytest)
pip install -r backend/requirements.txt -r backend/requirements-dev.txt
ruff check --config backend/pyproject.toml backend scripts vision/video_service.py
cd backend && pytest -v

# Tipado estático TypeScript en la app móvil
cd ../mobile_app && npm ci --legacy-peer-deps && npx tsc --noEmit
```

---

## Estructura del Repositorio

```text
BarberiaIoT/
├── .github/workflows/ci.yml          # Pipeline CI: Ruff, Pytest, TypeScript y Docker Compose
├── arduino/arduino_mqtt/
│   ├── arduino_mqtt.ino              # Firmware Arduino UNO + ESP-01 (LM35, LDR, MQTT, Fail-Safe RGB)
│   └── secrets.h.example             # Plantilla de credenciales Wi-Fi / IP broker (secrets.h ignorado)
├── backend/
│   ├── main.py                       # FastAPI + cliente MQTT + receptor ZeroMQ + Perceptrones IA
│   ├── security.py                   # Autenticación OAuth2 + JWT (HS256) y hashing bcrypt
│   ├── tests/                        # Suite Pytest (API, JWT, Perceptrones, MQTT y frames JPEG)
│   ├── Dockerfile                    # Imagen Python 3.11-slim para API y puerto ZMQ 5555
│   ├── pyproject.toml                # Configuración de Pytest y Ruff
│   ├── requirements.txt              # Dependencias de producción
│   └── requirements-dev.txt          # Dependencias de testing y linting
├── docs/screenshots/                 # Capturas reales del sistema ejecutándose en vivo
├── mobile_app/                       # App multiplataforma React Native + Expo SDK 54 + TypeScript
│   ├── src/app/index.tsx             # Login JWT, dashboard en tiempo real y visor de cámara YOLO
│   └── .env.example                  # Configuración de EXPO_PUBLIC_API_URL
├── mosquitto/mosquitto.conf          # Configuración del broker Eclipse Mosquitto (:1883)
├── scripts/simulate_iot_demo.py      # Emulador de telemetría MQTT + frames CCTV YOLOv8 por ZeroMQ
├── vision/
│   ├── video_service.py              # Microservicio OpenCV + YOLOv8n conectado por MQTT y ZeroMQ
│   └── requirements.txt              # Dependencias de visión artificial
├── deteccion_de_personas_domotica.py # Variante standalone de YOLOv8 con comunicación Serial directa
├── docker-compose.yml                # Orquestación Mosquitto + FastAPI con healthchecks
├── .env.example                      # Variables de entorno opcionales para el backend
└── LICENSE                           # Licencia MIT
```

---

## Licencia

Distribuido bajo la licencia **MIT**. Consulta el archivo [LICENSE](LICENSE) para más información.

Desarrollado por **Mauricio Rodriguez Molina** ([@Crayo0n](https://github.com/Crayo0n)).
