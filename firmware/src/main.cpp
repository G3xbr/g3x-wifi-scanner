#include <Arduino.h>
#include <WiFi.h>
#include <WiFiClient.h>
#include <WiFiManager.h>
#include <esp_wifi.h>
#include <cstring>

#if __has_include("wifi_secrets.h")
#include "wifi_secrets.h"
#endif

namespace {

constexpr uint32_t kSerialBaud = 115200;
constexpr uint32_t kPublishIntervalMs = 100;
constexpr uint32_t kTrafficIntervalMs = 750;
constexpr size_t kBins = 16;

portMUX_TYPE g_mux = portMUX_INITIALIZER_UNLOCKED;
volatile uint32_t g_frames = 0;
volatile int32_t g_rssi_sum = 0;
volatile int32_t g_noise_sum = 0;
volatile uint32_t g_bin_sums[kBins] = {};
volatile uint32_t g_bin_counts[kBins] = {};
uint32_t g_sequence = 0;
uint32_t g_last_publish = 0;
uint32_t g_last_traffic = 0;
WiFiManager g_wifi_manager;
uint8_t g_ap_bssid[6] = {};
volatile bool g_ap_bssid_ready = false;

void IRAM_ATTR on_csi(void *, wifi_csi_info_t *info) {
  if (info == nullptr || info->buf == nullptr || info->len < kBins) {
    return;
  }
  // Promiscuous mode hears every transmitter on the channel. Mixing neighbors,
  // clients and the AP makes the empty-room baseline multimodal and unstable.
  // Keep only frames transmitted by the associated Ligga access point.
  if (!g_ap_bssid_ready || memcmp(info->mac, g_ap_bssid, sizeof(g_ap_bssid)) != 0) {
    return;
  }

  portENTER_CRITICAL_ISR(&g_mux);
  g_frames++;
  g_rssi_sum += info->rx_ctrl.rssi;
  g_noise_sum += info->rx_ctrl.noise_floor;

  const size_t samples_per_bin = max<size_t>(1, info->len / kBins);
  for (size_t bin = 0; bin < kBins; ++bin) {
    const size_t start = bin * samples_per_bin;
    const size_t end = min<size_t>(info->len, start + samples_per_bin);
    for (size_t index = start; index < end; ++index) {
      const int value = static_cast<int8_t>(info->buf[index]);
      g_bin_sums[bin] += abs(value);
      g_bin_counts[bin]++;
    }
  }
  portEXIT_CRITICAL_ISR(&g_mux);
}

bool enable_csi() {
  wifi_csi_config_t config = {};
  config.lltf_en = true;
  config.htltf_en = true;
  config.stbc_htltf2_en = true;
  config.ltf_merge_en = true;
  config.channel_filter_en = false;
  config.manu_scale = false;
  config.shift = 0;

  esp_err_t error = esp_wifi_set_csi_config(&config);
  if (error != ESP_OK) {
    Serial.printf("{\"type\":\"error\",\"where\":\"csi_config\",\"code\":%d}\n", error);
    return false;
  }
  error = esp_wifi_set_csi_rx_cb(on_csi, nullptr);
  if (error != ESP_OK) {
    Serial.printf("{\"type\":\"error\",\"where\":\"csi_callback\",\"code\":%d}\n", error);
    return false;
  }
  error = esp_wifi_set_promiscuous(true);
  if (error != ESP_OK) {
    Serial.printf("{\"type\":\"error\",\"where\":\"promiscuous\",\"code\":%d}\n", error);
    return false;
  }
  error = esp_wifi_set_csi(true);
  if (error != ESP_OK) {
    Serial.printf("{\"type\":\"error\",\"where\":\"csi_enable\",\"code\":%d}\n", error);
    return false;
  }
  return true;
}

void publish_frame() {
  uint32_t frames = 0;
  int32_t rssi_sum = 0;
  int32_t noise_sum = 0;
  uint32_t bin_sums[kBins] = {};
  uint32_t bin_counts[kBins] = {};

  portENTER_CRITICAL(&g_mux);
  frames = g_frames;
  rssi_sum = g_rssi_sum;
  noise_sum = g_noise_sum;
  g_frames = 0;
  g_rssi_sum = 0;
  g_noise_sum = 0;
  for (size_t index = 0; index < kBins; ++index) {
    bin_sums[index] = g_bin_sums[index];
    bin_counts[index] = g_bin_counts[index];
    g_bin_sums[index] = 0;
    g_bin_counts[index] = 0;
  }
  portEXIT_CRITICAL(&g_mux);

  if (frames == 0) {
    return;
  }

  Serial.print("CSI:{\"type\":\"csi\",\"seq\":");
  Serial.print(++g_sequence);
  Serial.print(",\"timestamp\":");
  Serial.print(millis() / 1000.0, 3);
  Serial.print(",\"rssi\":");
  Serial.print(static_cast<float>(rssi_sum) / frames, 1);
  Serial.print(",\"noise_floor\":");
  Serial.print(static_cast<float>(noise_sum) / frames, 1);
  Serial.print(",\"channel\":");
  Serial.print(WiFi.channel());
  Serial.print(",\"packets\":");
  Serial.print(frames);
  Serial.print(",\"amplitude\":[");
  for (size_t index = 0; index < kBins; ++index) {
    if (index > 0) {
      Serial.print(',');
    }
    const float value =
        bin_counts[index] > 0 ? static_cast<float>(bin_sums[index]) / bin_counts[index] : 0.0f;
    Serial.print(value, 2);
  }
  Serial.println("]}");
}

void stimulate_gateway() {
  if (WiFi.status() != WL_CONNECTED) {
    return;
  }
  WiFiClient client;
  client.setTimeout(80);
  if (client.connect(WiFi.gatewayIP(), 80, 100)) {
    client.print("HEAD / HTTP/1.0\r\nHost: gateway\r\nConnection: close\r\n\r\n");
    const uint32_t deadline = millis() + 80;
    while (client.connected() && millis() < deadline) {
      while (client.available()) {
        client.read();
      }
      delay(1);
    }
    client.stop();
  }
}

void publish_status() {
  const String bssid = WiFi.BSSIDstr();
  Serial.printf(
      "{\"type\":\"status\",\"firmware\":\"%s\",\"ip\":\"%s\",\"ssid\":\"%s\","
      "\"bssid\":\"%s\",\"channel\":%d,\"rssi\":%d,\"heap\":%u}\n",
      G3X_FIRMWARE_VERSION,
      WiFi.localIP().toString().c_str(),
      WiFi.SSID().c_str(),
      bssid.c_str(),
      WiFi.channel(),
      WiFi.RSSI(),
      ESP.getFreeHeap());
}

void handle_serial_command() {
  if (!Serial.available()) {
    return;
  }
  String command = Serial.readStringUntil('\n');
  command.trim();
  command.toUpperCase();
  if (command == "STATUS") {
    publish_status();
  } else if (command == "RESET_WIFI") {
    Serial.println("{\"type\":\"status\",\"message\":\"resetting_wifi\"}");
    g_wifi_manager.resetSettings();
    delay(250);
    ESP.restart();
  } else if (command == "REBOOT") {
    ESP.restart();
  }
}

bool connect_wifi() {
#if defined(G3X_WIFI_SSID) && defined(G3X_WIFI_PASS)
  Serial.printf(
      "{\"type\":\"wifi\",\"state\":\"connecting\",\"ssid\":\"%s\"}\n",
      G3X_WIFI_SSID);
  WiFi.begin(G3X_WIFI_SSID, G3X_WIFI_PASS);
  const uint32_t deadline = millis() + 30000;
  while (WiFi.status() != WL_CONNECTED && millis() < deadline) {
    delay(250);
    Serial.print('.');
  }
  Serial.println();
  if (WiFi.status() == WL_CONNECTED) {
    return true;
  }
  Serial.println(
      "{\"type\":\"wifi\",\"state\":\"fallback_portal\",\"reason\":\"sta_timeout\"}");
#endif
  g_wifi_manager.setConfigPortalTimeout(240);
  g_wifi_manager.setConnectTimeout(20);
  return g_wifi_manager.autoConnect("G3X-Sense-Setup");
}

}  // namespace

void setup() {
  Serial.begin(kSerialBaud);
  Serial.setTimeout(50);
  delay(500);
  Serial.println();
  Serial.printf(
      "{\"type\":\"boot\",\"name\":\"G3x Wifi Scanner\",\"firmware\":\"%s\","
      "\"chip\":\"%s\"}\n",
      G3X_FIRMWARE_VERSION,
      ESP.getChipModel());

  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);
  if (!connect_wifi()) {
    Serial.println(
        "{\"type\":\"error\",\"where\":\"wifi\",\"message\":\"portal_timeout\"}");
    delay(1000);
    ESP.restart();
  }

  Serial.printf(
      "{\"type\":\"wifi\",\"state\":\"connected\",\"ssid\":\"%s\","
      "\"ip\":\"%s\",\"bssid\":\"%s\",\"channel\":%d}\n",
      WiFi.SSID().c_str(),
      WiFi.localIP().toString().c_str(),
      WiFi.BSSIDstr().c_str(),
      WiFi.channel());

  const uint8_t *associated_bssid = WiFi.BSSID();
  if (associated_bssid != nullptr) {
    memcpy(g_ap_bssid, associated_bssid, sizeof(g_ap_bssid));
    g_ap_bssid_ready = true;
  }

  if (enable_csi()) {
    Serial.println("{\"type\":\"status\",\"csi\":\"enabled\"}");
  }
  publish_status();
}

void loop() {
  handle_serial_command();
  if (WiFi.status() != WL_CONNECTED) {
    WiFi.reconnect();
    delay(100);
    return;
  }

  const uint32_t now = millis();
  if (now - g_last_publish >= kPublishIntervalMs) {
    g_last_publish = now;
    publish_frame();
  }
  if (now - g_last_traffic >= kTrafficIntervalMs) {
    g_last_traffic = now;
    stimulate_gateway();
  }
  delay(2);
}
