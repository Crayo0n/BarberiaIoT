# Barbería 4.0 - Domótica IoT

Este proyecto integra un backend (FastAPI + MQTT), visión artificial con YOLOv8, un microcontrolador (Arduino) y una aplicación móvil (React Native / Expo) para la gestión inteligente y seguridad de una barbería.

## Requisitos Previos

Asegúrate de tener instalado en tu computadora:
- [Git](https://git-scm.com/)
- [Python 3.9+](https://www.python.org/)
- [Node.js (v18 o superior)](https://nodejs.org/)
- [Docker y Docker Compose](https://www.docker.com/)
- Aplicación **Expo Go** instalada en tu teléfono celular.

---

## 🚀 Pasos de Instalación

### 1. Clonar el repositorio
Para comenzar, clona este repositorio en tu entorno local:
```bash
git clone https://github.com/Crayo0n/BarberiaIoT
cd BarberiaIoT
```

### 2. Levantar la Infraestructura (Backend y MQTT)
El proyecto usa Docker para levantar el broker de Mosquitto (MQTT) y la API del backend de forma automática.
```bash
docker-compose up --build -d
```
> Esto iniciará el servidor backend en el puerto `8010` y el broker MQTT en `1883`.

### 3. Configurar el Entorno de Visión Artificial (Python)
Para correr el script de la cámara y YOLOv8, es necesario crear un entorno virtual e instalar las librerías:

```bash
# Crear entorno virtual
python -m venv venv

# Activar el entorno (Linux/Mac)
source venv/bin/activate
# Activar el entorno (Windows)
# venv\Scripts\activate

# Instalar dependencias (YOLO, OpenCV, PySerial)
pip install ultralytics opencv-python pyserial
```

Para correr el detector de seguridad:
```bash
# Asegúrate de revisar que el PUERTO_SERIE en el script apunte al puerto correcto (COM3, /dev/ttyUSB0, etc.)
python deteccion_de_personas_domotica.py
```

### 4. Ejecutar la Aplicación Móvil
Para abrir la aplicación móvil de control, ve a la carpeta `mobile_app` e instala las dependencias de Node:

```bash
cd mobile_app
npm install --legacy-peer-deps
npx expo install --fix --legacy-peer-deps
```

Finalmente, levanta el proyecto:
```bash
npm start
```
Escanea el código QR desde la app **Expo Go** (asegúrate de que tu celular y la PC estén en la misma red WiFi).

---

## 🛠️ Notas Adicionales
- **Arduino**: El código en `arduino/arduino_mqtt/arduino_mqtt.ino` debe subirse a la placa usando el IDE de Arduino.
- **Red Local**: Para probar la aplicación desde un dispositivo móvil físico, asegúrate de que la variable `API_URL` en `mobile_app/src/app/index.tsx` apunte a la dirección IP local de la computadora donde se está ejecutando el backend (ej. `http://192.168.1.50:8010`). De lo contrario, la app móvil no podrá comunicarse con la API.
