/*
 * ESP32 + Grove DHT22 -> MQTT Broker di Agent K3s (Auto-Failover Pi A -> Pi B)
 *
 * Library yang dibutuhkan (install lewat Arduino IDE -> Library Manager):
 *   1. "DHT sensor library" oleh Adafruit (beserta Adafruit Unified Sensor)
 *   2. "PubSubClient" oleh Nick O'Leary
 *
 * Wiring Grove DHT22 ke ESP32:
 *   - Merah (VCC)  -> 3V3
 *   - Hitam (GND)  -> GND
 *   - Kuning (SIG) -> GPIO 26 (ubah DHT_PIN jika pakai pin lain)
 *   - Putih (NC)   -> tidak disambung
 *
 * Cara isi IP Agent:
 *   Cek IP WiFi di raspberrypi-a dan raspberrypi-b dengan: ip -4 addr show wlan0
 */

#include <WiFi.h>
#include <PubSubClient.h>
#include <DHT.h>

// ====== SESUAIKAN BAGIAN INI ======
const char* WIFI_SSID     = "NAMA_WIFI_KAMU";
const char* WIFI_PASSWORD = "PASSWORD_WIFI_KAMU";

// Daftar IP WiFi agent K3s (utama: raspberrypi-a, backup: raspberrypi-b)
const char* MQTT_AGENTS[] = {
  "192.168.1.XXX",  // ganti dengan IP wlan0 raspberrypi-a
  "192.168.1.YYY"   // ganti dengan IP wlan0 raspberrypi-b
};
const int   JUMLAH_AGENT  = sizeof(MQTT_AGENTS) / sizeof(MQTT_AGENTS[0]);
const int   MQTT_PORT     = 31883;             // NodePort mosquitto-external di K3s
const char* MQTT_TOPIC    = "edge/sensor/dht";
const char* DEVICE_NAME   = "esp32-dht22";

#define DHT_PIN   26
#define DHT_TYPE  DHT11
// ==================================

DHT dht(DHT_PIN, DHT_TYPE);
WiFiClient espClient;
PubSubClient mqtt(espClient);

int agentAktif = 0;
unsigned long lastPublishMs = 0;
unsigned long lastReconnectMs = 0;
const unsigned long PUBLISH_INTERVAL_MS = 2500;

void pastikanWiFi() {
  if (WiFi.status() == WL_CONNECTED) return;

  Serial.print("Menghubungkan ke WiFi ");
  Serial.println(WIFI_SSID);
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);

  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println();
  Serial.print("WiFi terhubung! IP ESP32: ");
  Serial.println(WiFi.localIP());
}

void pastikanMQTT() {
  if (mqtt.connected()) return;

  unsigned long now = millis();
  if (now - lastReconnectMs < 2000) return;
  lastReconnectMs = now;

  const char* targetIp = MQTT_AGENTS[agentAktif];
  mqtt.setServer(targetIp, MQTT_PORT);

  String clientId = String(DEVICE_NAME) + "-" + String((uint32_t)ESP.getEfuseMac(), HEX);
  Serial.print("Menghubungkan ke MQTT Agent ");
  Serial.print(targetIp);
  Serial.print(":");
  Serial.print(MQTT_PORT);
  Serial.print(" ... ");

  if (mqtt.connect(clientId.c_str())) {
    Serial.println("BERHASIL!");
  } else {
    Serial.print("gagal (rc=");
    Serial.print(mqtt.state());
    Serial.println("), pindah ke agent berikutnya...");
    agentAktif = (agentAktif + 1) % JUMLAH_AGENT;
  }
}

void setup() {
  Serial.begin(115200);
  dht.begin();
  pastikanWiFi();
}

void loop() {
  pastikanWiFi();
  pastikanMQTT();
  mqtt.loop();

  unsigned long now = millis();
  if (now - lastPublishMs < PUBLISH_INTERVAL_MS) return;
  lastPublishMs = now;

  float hum = dht.readHumidity();
  float temp = dht.readTemperature();

  if (isnan(hum) || isnan(temp)) {
    Serial.println("Gagal membaca DHT22 (cek kabel/pin DATA).");
    return;
  }

  char payload[128];
  snprintf(
    payload,
    sizeof(payload),
    "{\"device\":\"%s\",\"temp_c\":%.2f,\"humidity\":%.2f}",
    DEVICE_NAME,
    temp,
    hum
  );

  if (mqtt.connected() && mqtt.publish(MQTT_TOPIC, payload)) {
    Serial.print("Terkirim ke ");
    Serial.print(MQTT_AGENTS[agentAktif]);
    Serial.print(" -> ");
    Serial.println(payload);
  } else {
    Serial.print("Menunggu agent siap, bacaan lokal: ");
    Serial.println(payload);
  }
}
