/**
 * @file main.c
 * @brief ESP32-S3-WROOM-1U-N16R8 Dual-Mode ISAC Receive-Only Firmware (Supports 4 Rx Nodes).
 *
 * Strictly Receive-Only:
 * - Uses esp_wifi_set_promiscuous(true) + esp_wifi_set_csi(true) without esp_wifi_connect().
 * - Alternates rapidly ("Luan phien cuc nhanh") between Sensing Slot and Communication Slot.
 * - Supports both initial single-antenna bench test (MONITOR_DEBUG_LOG = 1, RECONFIG_ANTENNA_INSTALLED = 0)
 *   and 4-node Cat6 RS485 deployment with reconfigurable array sweeping (= 1).
 */

#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "driver/gpio.h"
#include "esp_event.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_wifi.h"
#include "nvs_flash.h"

#include "app_config.h"
#include "csi_dsp.h"
#include "rs485_bus.h"

static const char *TAG = "ISAC_RX";

typedef enum {
    ISAC_MODE_SENSING = 0,
    ISAC_MODE_COMM = 1,
} isac_mode_t;

typedef struct {
    isac_mode_t mode;
    uint8_t ant_state;
    int8_t rssi;
    int8_t noise_floor;
    bool first_word_invalid;
    uint8_t src_mac[6];
    uint16_t len;
    int8_t buf[CSI_MAX_SUBCARRIERS * 2];
} csi_queue_item_t;

static QueueHandle_t s_csi_queue = NULL;
static volatile isac_mode_t s_current_mode = ISAC_MODE_SENSING;
static volatile uint8_t s_current_ant_state = 0;

static void antenna_gpio_init(void)
{
#if RECONFIG_ANTENNA_INSTALLED
    gpio_config_t io_conf = {
        .pin_bit_mask = (1ULL << ANT_CTRL_GPIO_0) |
                        (1ULL << ANT_CTRL_GPIO_1) |
                        (1ULL << ANT_CTRL_GPIO_2),
        .mode = GPIO_MODE_OUTPUT,
        .pull_up_en = GPIO_PULLUP_DISABLE,
        .pull_down_en = GPIO_PULLDOWN_DISABLE,
        .intr_type = GPIO_INTR_DISABLE,
    };
    ESP_ERROR_CHECK(gpio_config(&io_conf));
#else
    ESP_LOGI(TAG, "Built-in/single antenna mode active (GPIO sweep disabled)");
#endif
}

static void antenna_set_state(uint8_t state_id)
{
    s_current_ant_state = state_id % ANT_NUM_STATES;
#if RECONFIG_ANTENNA_INSTALLED
    gpio_set_level(ANT_CTRL_GPIO_0, (s_current_ant_state >> 0) & 0x01);
    gpio_set_level(ANT_CTRL_GPIO_1, (s_current_ant_state >> 1) & 0x01);
    gpio_set_level(ANT_CTRL_GPIO_2, (s_current_ant_state >> 2) & 0x01);
#endif
}

static void wifi_csi_rx_cb(void *ctx, wifi_csi_info_t *info)
{
    (void)ctx;
    if (!info || !info->buf || !s_csi_queue) {
        return;
    }

#if FILTER_BY_TX_MAC
    static const uint8_t target_mac[6] = TX_MAIN_MAC_BYTES;
    if (memcmp(info->mac, target_mac, 6) != 0) {
        return;
    }
#endif

    csi_queue_item_t item;
    item.mode = s_current_mode;
    item.ant_state = s_current_ant_state;
    item.rssi = info->rx_ctrl.rssi;
    item.noise_floor = info->rx_ctrl.noise_floor;
    item.first_word_invalid = info->first_word_invalid;
    memcpy(item.src_mac, info->mac, 6);

    uint16_t copy_len = info->len;
    if (copy_len > sizeof(item.buf)) {
        copy_len = sizeof(item.buf);
    }
    item.len = copy_len;
    memcpy(item.buf, info->buf, copy_len);

    if (xPortInIsrContext()) {
        BaseType_t woken = pdFALSE;
        xQueueSendFromISR(s_csi_queue, &item, &woken);
        if (woken == pdTRUE) {
            portYIELD_FROM_ISR();
        }
    } else {
        xQueueSend(s_csi_queue, &item, 0);
    }
}

static void wifi_passive_csi_init(void)
{
    esp_err_t ret = nvs_flash_init();
    if (ret == ESP_ERR_NVS_NO_FREE_PAGES || ret == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        ret = nvs_flash_init();
    }
    ESP_ERROR_CHECK(ret);

    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());

    wifi_init_config_t cfg = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&cfg));
    ESP_ERROR_CHECK(esp_wifi_set_storage(WIFI_STORAGE_RAM));
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_start());
    ESP_ERROR_CHECK(esp_wifi_set_ps(WIFI_PS_NONE));
    ESP_ERROR_CHECK(esp_wifi_set_bandwidth(WIFI_IF_STA, WIFI_BW20));

    // Strictly Receive-Only: promiscuous sniffing without connecting or transmitting
    wifi_promiscuous_filter_t filter = {
        .filter_mask = WIFI_PROMIS_FILTER_MASK_MGMT | WIFI_PROMIS_FILTER_MASK_DATA,
    };
    ESP_ERROR_CHECK(esp_wifi_set_promiscuous_filter(&filter));
    ESP_ERROR_CHECK(esp_wifi_set_promiscuous(true));
    ESP_ERROR_CHECK(esp_wifi_set_channel(WIFI_CHANNEL_MAIN, WIFI_SECOND_CHAN_NONE));

    // Capture consistent LLTF subcarriers (avoids mixing HT vs Legacy buffer lengths)
    wifi_csi_config_t csi_config = {
        .lltf_en = true,
        .htltf_en = false,
        .stbc_htltf2_en = false,
        .ltf_merge_en = false,
        .channel_filter_en = true,
        .manu_scale = false,
        .shift = 0,
        .dump_ack_en = false,
    };
    ESP_ERROR_CHECK(esp_wifi_set_csi_config(&csi_config));
    ESP_ERROR_CHECK(esp_wifi_set_csi_rx_cb(wifi_csi_rx_cb, NULL));
    ESP_ERROR_CHECK(esp_wifi_set_csi(true));

    ESP_LOGI(TAG, "Receive-Only Passive CSI active on Channel %d (Node %d)",
             WIFI_CHANNEL_MAIN, RX_NODE_ID);
}

static void csi_worker_task(void *arg)
{
    (void)arg;
    csi_queue_item_t item;
    while (1) {
        if (xQueueReceive(s_csi_queue, &item, portMAX_DELAY) == pdTRUE) {
            if (item.mode == ISAC_MODE_SENSING) {
                csi_dsp_process_sensing_frame(
                    item.buf,
                    item.len,
                    item.first_word_invalid,
                    item.ant_state,
                    item.rssi,
                    item.noise_floor,
                    item.src_mac
                );
            } else {
                csi_dsp_process_comm_frame(item.rssi, item.noise_floor);
            }
        }
    }
}

static void isac_time_multiplex_task(void *arg)
{
    (void)arg;
    uint8_t state_idx = 0;

    while (1) {
        /* --- Phase 1: Sensing Slot --- */
        s_current_mode = ISAC_MODE_SENSING;
        uint32_t elapsed_ms = 0;
        while (elapsed_ms < SENSING_SLOT_MS) {
            antenna_set_state(state_idx);
            state_idx = (uint8_t)((state_idx + 1) % ANT_NUM_STATES);
            vTaskDelay(pdMS_TO_TICKS(ANT_SWEEP_DWELL_MS));
            elapsed_ms += ANT_SWEEP_DWELL_MS;
        }
        csi_dsp_finish_sensing_slot();

        /* --- Phase 2: Communication Slot (Adaptive lock to best SNR state) --- */
        s_current_mode = ISAC_MODE_COMM;
        antenna_set_state(csi_dsp_get_best_comm_state());
        vTaskDelay(pdMS_TO_TICKS(COMM_SLOT_MS));
        csi_dsp_finish_comm_slot(COMM_SLOT_MS);

#if MONITOR_DEBUG_LOG
        isac_telemetry_t snap;
        csi_dsp_get_snapshot(&snap);
        ESP_LOGI(
            TAG,
            "[Rx%d] OCC=%d score=%.3f | pkt_s=%lu pkt_c=%lu | RSSI=%d SNR=%.1fdB PRR=%.0f%% | MAC=%02x:%02x:%02x:%02x:%02x:%02x",
            snap.rx_id,
            snap.occupied ? 1 : 0,
            snap.motion_score,
            (unsigned long)snap.sensing_pkts,
            (unsigned long)snap.comm_pkts,
            snap.avg_rssi,
            snap.avg_snr_db,
            snap.prr * 100.0f,
            snap.last_mac[0], snap.last_mac[1], snap.last_mac[2],
            snap.last_mac[3], snap.last_mac[4], snap.last_mac[5]
        );
#endif
    }
}

static void rs485_slave_task(void *arg)
{
    (void)arg;
    while (1) {
        rs485_poll_service_step();
    }
}

void app_main(void)
{
    ESP_LOGI(TAG, "Starting Dual-Mode ISAC Rx Node %d (ESP32-S3-N16R8, 4-Rx Cat6 RS485)", RX_NODE_ID);

    s_csi_queue = xQueueCreate(32, sizeof(csi_queue_item_t));
    configASSERT(s_csi_queue != NULL);

    csi_dsp_init();
    antenna_gpio_init();
    rs485_bus_init();
    wifi_passive_csi_init();

    xTaskCreate(csi_worker_task, "csi_worker", 4096, NULL, 6, NULL);
    xTaskCreate(isac_time_multiplex_task, "isac_mux", 3072, NULL, 5, NULL);
    xTaskCreate(rs485_slave_task, "rs485_slave", 4096, NULL, 5, NULL);
}
