/* Single-node bench receiver. All commands and measurements travel over UART0. */
#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "driver/uart.h"
#include "esp_event.h"
#include "esp_mac.h"
#include "esp_netif.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "nvs_flash.h"

enum { MAX_IQ = 128, MAX_AP = 32 };
typedef struct {
    uint8_t iq[MAX_IQ];
    size_t len;
    int rssi;
    bool invalid_word;
    TickType_t received;
} sample_t;

static portMUX_TYPE lock = portMUX_INITIALIZER_UNLOCKED;
static uint8_t target[6];
static int channel;
static char session[9];
static sample_t latest;
static bool listening;
/* Target transmitter only. Keep counts and signal strength, never packet contents. */
static uint32_t mgmt_frames, data_frames;
static int frame_rssi;
static TickType_t frame_tick;

static void receive_frame(void *buf, wifi_promiscuous_pkt_type_t type)
{
    if (!buf || (type != WIFI_PKT_MGMT && type != WIFI_PKT_DATA)) return;
    const wifi_promiscuous_pkt_t *pkt = buf;
    if (pkt->rx_ctrl.sig_len < 24 || pkt->rx_ctrl.rx_state != 0) return;
    portENTER_CRITICAL(&lock);
    /* Address 2 is the over-the-air transmitter in management and data headers. */
    if (channel && pkt->rx_ctrl.channel == channel && !memcmp(target, pkt->payload + 10, 6)) {
        if (type == WIFI_PKT_MGMT) ++mgmt_frames;
        else ++data_frames;
        frame_rssi = pkt->rx_ctrl.rssi;
        frame_tick = xTaskGetTickCount();
    }
    portEXIT_CRITICAL(&lock);
}

static void receive_csi(void *ctx, wifi_csi_info_t *info)
{
    (void)ctx;
    if (!info || !info->buf || !info->len || info->len % 2 ||
        (info->first_word_invalid && info->len <= 4)) {
        return;
    }
    portENTER_CRITICAL(&lock);
    if (channel == info->rx_ctrl.channel && channel && !memcmp(target, info->mac, 6)) {
        latest.len = info->len < MAX_IQ ? info->len : MAX_IQ;
        memcpy(latest.iq, info->buf, latest.len);
        latest.rssi = info->rx_ctrl.rssi;
        latest.invalid_word = info->first_word_invalid;
        latest.received = xTaskGetTickCount();
    }
    portEXIT_CRITICAL(&lock);
}

static void hex_encode(const uint8_t *src, size_t len, char *dst)
{
    static const char digits[] = "0123456789abcdef";
    for (size_t i = 0; i < len; ++i) {
        *dst++ = digits[src[i] >> 4];
        *dst++ = digits[src[i] & 15];
    }
    *dst = 0;
}

static void stop_session(void)
{
    portENTER_CRITICAL(&lock);
    channel = 0;
    latest.len = 0;
    portEXIT_CRITICAL(&lock);
    session[0] = 0;
}

static esp_err_t set_listening(bool enable)
{
    if (!enable) {
        if (listening) {
            esp_err_t err = esp_wifi_set_csi(false);
            if (err != ESP_OK) return err;
            listening = false;
        }
        return esp_wifi_set_promiscuous(false);
    }
    if (listening) return ESP_OK;
    esp_err_t err = esp_wifi_set_promiscuous(true);
    if (err != ESP_OK) return err;
    wifi_csi_config_t csi = {.lltf_en = true, .channel_filter_en = true};
    err = esp_wifi_set_csi_config(&csi);
    if (err == ESP_OK) err = esp_wifi_set_csi_rx_cb(receive_csi, NULL);
    if (err == ESP_OK) err = esp_wifi_set_csi(true);
    if (err == ESP_OK) listening = true;
    else esp_wifi_set_promiscuous(false);
    return err;
}

static esp_err_t scan(const char *id)
{
    esp_err_t err = set_listening(false);
    if (err != ESP_OK) return err;
    wifi_scan_config_t cfg = {
        .scan_type = WIFI_SCAN_TYPE_PASSIVE,
        .scan_time.passive = 180,
        .show_hidden = true,
    };
    err = esp_wifi_scan_start(&cfg, true);
    if (err != ESP_OK) return err;
    static wifi_ap_record_t records[MAX_AP];
    uint16_t count = MAX_AP;
    err = esp_wifi_scan_get_ap_records(&count, records);
    if (err != ESP_OK) {
        esp_wifi_clear_ap_list();
        return err;
    }
    for (uint16_t i = 0; i < count; i++) {
        wifi_ap_record_t *ap = &records[i];
        char ssid[65];
        hex_encode(ap->ssid, strnlen((char *)ap->ssid, 32), ssid);
        printf("AP %s " MACSTR " %u %d %s\n", id, MAC2STR(ap->bssid),
               ap->primary, ap->rssi, ssid[0] ? ssid : "-");
    }
    printf("END %s\n", id);
    return ESP_OK;
}

static bool parse_mac(const char *s, uint8_t mac[6])
{
    if (strlen(s) != 17) return false;
    for (int i = 0; i < 6; ++i) {
        const char *p = s + i * 3;
        if (!isxdigit((unsigned char)p[0]) || !isxdigit((unsigned char)p[1]) ||
            (i < 5 && p[2] != ':')) return false;
        char byte[] = {p[0], p[1], 0};
        mac[i] = (uint8_t)strtoul(byte, NULL, 16);
    }
    const uint8_t zero[6] = {0};
    return !(mac[0] & 1) && memcmp(mac, zero, 6) != 0;
}

static esp_err_t watch(const char *id, const char *addr, const char *ch)
{
    uint8_t mac[6];
    if (!parse_mac(addr, mac) || strlen(ch) > 2 || strspn(ch, "0123456789") != strlen(ch))
        return ESP_ERR_INVALID_ARG;
    int primary = atoi(ch);
    if (primary < 1 || primary > 13) return ESP_ERR_INVALID_ARG;
    esp_err_t err = set_listening(true);
    if (err != ESP_OK) return err;
    err = esp_wifi_set_channel(primary, WIFI_SECOND_CHAN_NONE);
    if (err != ESP_OK) return err;
    uint8_t actual;
    wifi_second_chan_t secondary;
    err = esp_wifi_get_channel(&actual, &secondary);
    if (err != ESP_OK) return err;
    if (actual != primary) return ESP_ERR_INVALID_STATE;
    portENTER_CRITICAL(&lock);
    mgmt_frames = data_frames = 0;
    memcpy(target, mac, 6);
    channel = primary;
    portEXIT_CRITICAL(&lock);
    strcpy(session, id); /* caller requires exactly eight hex digits */
    printf("OK %s " MACSTR " %d\n", id, MAC2STR(mac), primary);
    return ESP_OK;
}

static void read_sample(const char *id)
{
    sample_t sample;
    portENTER_CRITICAL(&lock);
    sample = latest;
    latest.len = 0;
    uint32_t mgmt = mgmt_frames, data = data_frames;
    int rssi = frame_rssi;
    TickType_t received = frame_tick;
    portEXIT_CRITICAL(&lock);
    TickType_t now = xTaskGetTickCount();
    if (mgmt || data) {
        printf("RF %s %lu %lu %d %lu\n", id, (unsigned long)mgmt, (unsigned long)data,
               rssi, (unsigned long)pdTICKS_TO_MS(now - received));
    }
    if (!sample.len || now - sample.received > pdMS_TO_TICKS(2000)) {
        printf("WAIT %s\n", id);
        return;
    }
    char iq[2 * MAX_IQ + 1];
    hex_encode(sample.iq, sample.len, iq);
    printf("CSI %s " MACSTR " %d %d %d %u %s\n", id, MAC2STR(target), channel,
           sample.rssi, sample.invalid_word, (unsigned)sample.len, iq);
}

static void command(char *line)
{
    if (!strcmp(line, "STOP")) {
        stop_session();
        set_listening(false);
        return;
    }
    if (!strcmp(line, "HELLO")) {
        printf("CSI_MONITOR 1\n");
        return;
    }
    char *save = NULL;
    char *op = strtok_r(line, " ", &save);
    char *id = strtok_r(NULL, " ", &save);
    if (!id || strlen(id) != 8 || strspn(id, "0123456789abcdef") != 8) return;
    char *addr = strtok_r(NULL, " ", &save);
    char *ch = strtok_r(NULL, " ", &save);
    esp_err_t err = ESP_ERR_INVALID_ARG;
    if (!strcmp(op, "SCAN") && !addr) {
        stop_session();
        err = scan(id);
    } else if (!strcmp(op, "WATCH") && addr && ch && !strtok_r(NULL, " ", &save)) {
        stop_session();
        err = watch(id, addr, ch);
    } else if (!strcmp(op, "READ") && !addr && !strcmp(id, session)) {
        read_sample(id);
        return;
    }
    if (err != ESP_OK) printf("ERR %s %s\n", id, esp_err_to_name(err));
}

void app_main(void)
{
    /* PHY may reuse calibration data; the target and session stay in RAM. */
    ESP_ERROR_CHECK_WITHOUT_ABORT(nvs_flash_init());
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    wifi_init_config_t init = WIFI_INIT_CONFIG_DEFAULT();
    init.nvs_enable = false;
    ESP_ERROR_CHECK(esp_wifi_init(&init));
    ESP_ERROR_CHECK(esp_wifi_set_storage(WIFI_STORAGE_RAM));
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_start());
    ESP_ERROR_CHECK(esp_wifi_set_ps(WIFI_PS_NONE));
    ESP_ERROR_CHECK(esp_wifi_set_bandwidth(WIFI_IF_STA, WIFI_BW20));
    wifi_promiscuous_filter_t filter = {
        .filter_mask = WIFI_PROMIS_FILTER_MASK_MGMT | WIFI_PROMIS_FILTER_MASK_DATA,
    };
    ESP_ERROR_CHECK(esp_wifi_set_promiscuous_filter(&filter));
    ESP_ERROR_CHECK(esp_wifi_set_promiscuous_rx_cb(receive_frame));
    ESP_ERROR_CHECK(uart_driver_install(UART_NUM_0, 1024, 0, 0, NULL, 0));
    uart_config_t uart = {
        .baud_rate = 115200,
        .data_bits = UART_DATA_8_BITS,
        .parity = UART_PARITY_DISABLE,
        .stop_bits = UART_STOP_BITS_1,
        .flow_ctrl = UART_HW_FLOWCTRL_DISABLE,
        .source_clk = UART_SCLK_DEFAULT,
    };
    ESP_ERROR_CHECK(uart_param_config(UART_NUM_0, &uart));
    char line[80];
    size_t used = 0;
    bool discard = false;
    for (;;) {
        uint8_t data[64];
        int n = uart_read_bytes(UART_NUM_0, data, sizeof(data), pdMS_TO_TICKS(20));
        for (int i = 0; i < n; ++i) {
            uint8_t c = data[i];
            if (c == '\n') {
                line[used] = 0;
                if (!discard) command(line);
                fflush(stdout);
                discard = false;
                used = 0;
            } else if (c != '\r') {
                if (used < sizeof(line) - 1 && c >= 32 && c <= 126) line[used++] = c;
                else discard = true;
            }
        }
    }
}
