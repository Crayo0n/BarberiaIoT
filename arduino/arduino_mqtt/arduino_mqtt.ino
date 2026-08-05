#include <SoftwareSerial.h>
#include <WiFiEsp.h>
#include <WiFiEspClient.h>
#include <PubSubClient.h>
#include <DHT.h>

// Definición de pines y sensores
#define DHTPIN 2
#define DHTTYPE DHT22
DHT dht(DHTPIN, DHTTYPE);

#define LDR_PIN A0
#define EXTRACTOR_PIN 7
#define LUCES_PIN 8

// Configuración Wi-Fi (ESP8266 vía SoftwareSerial)
SoftwareSerial esp8266(10, 11); // RX, TX
char ssid[] = "TU_WIFI";
char pass[] = "TU_PASSWORD";
int status = WL_IDLE_STATUS;

// Configuración MQTT
char mqtt_server[] = "192.168.1.100"; // Cambiar por la IP de la PC
WiFiEspClient espClient;
PubSubClient client(espClient);

unsigned long lastSend;

void setup() {
  Serial.begin(9600);
  esp8266.begin(9600);
  
  pinMode(EXTRACTOR_PIN, OUTPUT);
  pinMode(LUCES_PIN, OUTPUT);
  digitalWrite(EXTRACTOR_PIN, LOW); // Fail-safe
  digitalWrite(LUCES_PIN, LOW);     // Fail-safe

  dht.begin();
  
  WiFi.init(&esp8266);
  if (WiFi.status() == WL_NO_SHIELD) {
    Serial.println("[ERROR] No se detecta módulo Wi-Fi ESP8266");
    while (true); // Detener
  }
  
  while (status != WL_CONNECTED) {
    Serial.print("Conectando a WPA SSID: ");
    Serial.println(ssid);
    status = WiFi.begin(ssid, pass);
  }
  
  Serial.println("[INFO] Conectado a Wi-Fi");
  client.setServer(mqtt_server, 1883);
  client.setCallback(callback);
}

void callback(char* topic, byte* payload, unsigned int length) {
  String msg = "";
  for (int i = 0; i < length; i++) {
    msg += (char)payload[i];
  }
  
  if (String(topic) == "barberia/control/extractor") {
    digitalWrite(EXTRACTOR_PIN, msg == "1" ? HIGH : LOW);
  }
  else if (String(topic) == "barberia/control/luces") {
    digitalWrite(LUCES_PIN, msg == "1" ? HIGH : LOW);
  }
}

void reconnect() {
  while (!client.connected()) {
    Serial.print("Intentando conexión MQTT...");
    if (client.connect("ArduinoClient")) {
      Serial.println("Conectado");
      client.subscribe("barberia/control/extractor");
      client.subscribe("barberia/control/luces");
    } else {
      Serial.print("falló, rc=");
      Serial.print(client.state());
      Serial.println(" intentando de nuevo en 5 segundos");
      
      // Implementación del Fail-Safe según Criterio de Robustez
      digitalWrite(EXTRACTOR_PIN, LOW);
      digitalWrite(LUCES_PIN, LOW);
      
      delay(5000);
    }
  }
}

void loop() {
  if (!client.connected()) {
    reconnect();
  }
  client.loop();

  if (millis() - lastSend > 2000) { 
    float t = dht.readTemperature();
    float h = dht.readHumidity();
    int ldr_value = analogRead(LDR_PIN);
    
    // Mapear oscuridad (0-1023). Suponemos < 500 = oscuro = 1
    int es_oscuro = ldr_value < 500 ? 1 : 0; 
    
    if (!isnan(t) && !isnan(h)) {
      client.publish("barberia/sensores/temp", String(t).c_str());
      client.publish("barberia/sensores/hum", String(h).c_str());
    }
    client.publish("barberia/sensores/luz", String(es_oscuro).c_str());
    
    lastSend = millis();
  }
}
