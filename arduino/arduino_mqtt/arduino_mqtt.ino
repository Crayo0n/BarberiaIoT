#include <SoftwareSerial.h>
#include <WiFiEsp.h>
#include <WiFiEspClient.h>
#include <PubSubClient.h>

//------------- Pines -----------------
SoftwareSerial esp8266(7, 6); // RX, TX para el módulo Wi-Fi

const byte pinTemp = A1;
const byte pinLDR = A0;

const byte ledBlanco = 5;
const byte rojo = 9;
const byte verde = 10;
const byte azul = 11;

//------------- Calibración LDR -----------------
const int ldrMin = 540;
const int ldrMax = 1018;

// Configuración Wi-Fi y MQTT
// Crea `secrets.h` a partir de `secrets.h.example` para tus credenciales reales (ignorado por Git).
#if defined(__has_include)
  #if __has_include("secrets.h")
    #include "secrets.h"
  #endif
#endif

#ifndef WIFI_SSID
  #define WIFI_SSID "TU_SSID_WIFI"
#endif
#ifndef WIFI_PASS
  #define WIFI_PASS "TU_PASSWORD_WIFI"
#endif
#ifndef MQTT_SERVER
  #define MQTT_SERVER "192.168.1.100"
#endif

char ssid[] = WIFI_SSID;
char pass[] = WIFI_PASS;
int status = WL_IDLE_STATUS;

// Configuración MQTT
char mqtt_server[] = MQTT_SERVER; // IP local de la PC donde corre el broker Mosquitto
WiFiEspClient espClient;
PubSubClient client(espClient);

unsigned long tiempoAnterior = 0;

void setup() {
  pinMode(rojo, OUTPUT);
  pinMode(verde, OUTPUT);
  pinMode(azul, OUTPUT);
  pinMode(ledBlanco, OUTPUT);

  // Apagar leds al inicio
  digitalWrite(ledBlanco, LOW);
  setColor(HIGH, LOW, LOW); // Rojo: desconectado

  Serial.begin(9600);
  
  // ¡EL TRUCO DEFINITIVO! Cambiamos la velocidad del ESP-01 a 9600 de forma permanente
  // para que SoftwareSerial no corrompa la contraseña del Wi-Fi.
  esp8266.begin(115200);
  delay(500);
  esp8266.println("AT+UART_DEF=9600,8,1,0,0"); // Guarda 9600 en la memoria flash del ESP
  delay(1000); // Dar tiempo a que guarde
  
  // Ahora sí, nos comunicamos a 9600 limpios
  esp8266.begin(9600);

  // Inicializar módulo Wi-Fi a velocidad estable
  WiFi.init(&esp8266);
  if (WiFi.status() == WL_NO_SHIELD) {
    Serial.println("[ERROR] No se detecta módulo Wi-Fi ESP8266");
    while (true); // Detener
  }

  // Conectar a Wi-Fi
  while (status != WL_CONNECTED) {
    Serial.print("Conectando a WPA SSID: ");
    Serial.println(ssid);
    status = WiFi.begin(ssid, pass);
  }

  Serial.println("[INFO] Conectado a Wi-Fi");
  setColor(LOW, LOW, HIGH); // Azul: conectado a Wi-Fi

  // Configurar MQTT
  client.setServer(mqtt_server, 1883);
  client.setCallback(callback);
}

// Función auxiliar para el RGB
void setColor(bool r, bool g, bool b) {
  digitalWrite(rojo, r);
  digitalWrite(verde, g);
  digitalWrite(azul, b);
}

// Callback para recibir mensajes del backend
void callback(char* topic, byte* payload, unsigned int length) {
  String msg = "";
  for (int i = 0; i < length; i++) {
    msg += (char)payload[i];
  }
  
  if (String(topic) == "barberia/control/luces") {
    // El backend decide prender o apagar las luces
    if (msg == "1") {
      analogWrite(ledBlanco, 255);
    } else {
      analogWrite(ledBlanco, 0);
    }
  }
}

void reconnect() {
  while (!client.connected()) {
    Serial.print("Intentando conexión MQTT...");
    if (client.connect("ArduinoClient")) {
      Serial.println("Conectado a MQTT");
      client.subscribe("barberia/control/luces");
      client.subscribe("barberia/control/extractor"); // Por si en el futuro agregas el extractor
      setColor(LOW, HIGH, LOW); // Verde: conectado al Backend (MQTT)
    } else {
      Serial.print("falló, rc=");
      Serial.print(client.state());
      Serial.println(" intentando de nuevo en 5 segundos");
      
      // Fail-Safe local: si se pierde conexión, apagar luces por seguridad
      analogWrite(ledBlanco, 0);
      setColor(HIGH, LOW, LOW); // Rojo: desconectado
      
      delay(5000);
    }
  }
}

void loop() {
  if (!client.connected()) {
    reconnect();
  }
  client.loop();

  // Enviar datos cada 2 segundos
  if (millis() - tiempoAnterior >= 2000) {
    tiempoAnterior = millis();

    //---------------- TEMPERATURA (LM35) ----------------
    long sumaTemp = 0;
    for (int i = 0; i < 20; i++) {
      sumaTemp += analogRead(pinTemp);
      delay(2);
    }
    float adcTemp = sumaTemp / 20.0;
    float voltaje = adcTemp * 5.0 / 1023.0;
    float temperatura = voltaje * 100.0;

    //---------------- LUZ (LDR) ----------------
    long sumaLDR = 0;
    for (int i = 0; i < 20; i++) {
      sumaLDR += analogRead(pinLDR);
      delay(2);
    }
    float lecturaLDR = sumaLDR / 20.0;
    
    // Calcular porcentaje de luz (0% a 100%)
    float porcentajeLuz = map(lecturaLDR, ldrMin, ldrMax, 0, 100);
    if (porcentajeLuz < 0) porcentajeLuz = 0;
    if (porcentajeLuz > 100) porcentajeLuz = 100;

    // Determinar si está oscuro (1) o iluminado (0) para el Perceptrón del Backend
    // Basado en tu mapeo, si es cercano a ldrMin (540) es más intensidad (oscuro).
    int es_oscuro = (lecturaLDR < 750) ? 1 : 0; 

    //---------------- PUBLICAR A MQTT ----------------
    client.publish("barberia/sensores/temp", String(temperatura).c_str());
    client.publish("barberia/sensores/luz", String(es_oscuro).c_str());
    client.publish("barberia/sensores/luz_raw", String(porcentajeLuz).c_str());
    
    // Como el LM35 no mide humedad, mandamos 0 para no romper el Perceptrón de humedad
    client.publish("barberia/sensores/hum", "0.0");

    // Imprimir para debug
    Serial.print("Temperatura: ");
    Serial.print(temperatura);
    Serial.print(" C | LDR: ");
    Serial.print(lecturaLDR);
    Serial.print(" | Oscuro?: ");
    Serial.println(es_oscuro);
  }
}
