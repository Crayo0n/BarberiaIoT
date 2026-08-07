import cv2
import serial
import time
from ultralytics import YOLO

#Configuración del Puerto Serie (Ajusta 'COM3' o '/dev/ttyUSB0' según tu sistema)
PUERTO_SERIE = '/dev/ttyUSB0'  # En Linux/Mac suele ser '/dev/ttyACM0' o '/dev/ttyUSB0'
BAUDIOS = 9600

try:
    arduino = serial.Serial(PUERTO_SERIE, BAUDIOS, timeout=0.1)
    time.sleep(2)  # Esperar a que se establezca la conexión serie
    print(f"[INFO] Conectado exitosamente al puerto {PUERTO_SERIE}")
except Exception as e:
    print(f"[ERROR] No se pudo conectar al puerto serie: {e}")
    arduino = None

#Cargar modelo YOLOv8 Nano
model = YOLO("yolov8n.pt")

#Inicializar la cámara USB
cap = cv2.VideoCapture(0)

# Estado inicial de la seguridad
alarma_activada = False

print("[INFO] Sistema listo. Esperando comandos por el puerto serie...")

while cap.isOpened():
    ret, frame = cap.read()
    if not ret:
        print("[ERROR] No se pudo acceder a la cámara USB.")
        break

    #Lectura no bloqueante del Puerto Serie
    if arduino and arduino.in_waiting > 0:
        # Leer línea enviada por el microcontrolador
        dato = arduino.readline().decode('utf-8').strip()
        
        if dato == "S":  # 'S' = Seguridad / Alarma Activada
            alarma_activada = True
            print("[ESTADO] Alarma ACTIVADA por el usuario.")
        elif dato == "D": # 'D' = Desactivada / Operación Normal
            alarma_activada = False
            print("[ESTADO] Alarma DESACTIVADA por el usuario.")

    # Lógica de Detección con YOLO
    if alarma_activada:
        # Ejecutar YOLO solo si la alarma está encendida (clase 0 = person)
        results = model(frame, classes=[0], conf=0.7, verbose=False)
        persona_detectada = False

        for r in results:
            for box in r.boxes:
                persona_detectada = True
                x1, y1, x2, y2 = map(int, box.xyxy[0])
                confianza = float(box.conf[0])

                # Dibujar recuadro de intruso (Rojo)
                cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 0, 255), 2)
                cv2.putText(
                    frame,
                    f"INTRUSO ({confianza*100:.1f}%)",
                    (x1, y1 - 10),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    (0, 0, 255),
                    2
                )

        # Mostrar encabezado de ALERTA
        cv2.putText(frame, "MODO: SEGURIDAD ACTIVADA (VIGILANDO)", (20, 40),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)

        if persona_detectada:
            cv2.putText(frame, "¡INTRUSO DETECTADO!", (20, 80),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
            
            # Opcional: Notificar de vuelta al microcontrolador para que encienda un LED
            if arduino:
                arduino.write(b"ALERTA\n")

    else:
        # Modo Desactivado: Solo muestra el video continuo sin procesamiento pesado
        cv2.putText(frame, "MODO: SEGURIDAD DESACTIVADA", (20, 40),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)

    # Desplegar ventana de video
    cv2.imshow("Sistema Domotico Barberia/Bar", frame)

    # Salir con la tecla 'q'
    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

# Limpieza
if arduino:
    arduino.close()
cap.release()
cv2.destroyAllWindows()