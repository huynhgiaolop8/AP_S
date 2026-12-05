/**
 * @file main.c
 * @brief Skeleton firmware for ESP32-S3 ISAC Receive-Only Node (2027 IEEE AP-S).
 *
 * Strictly Receive-Only RF architecture:
 * - Captures passive Wi-Fi CSI via promiscuous mode + esp_wifi_set_csi()
 * - Sweeps 3-element horizontal polarization/beam antenna via GPIO
 * - Computes lightweight Edge DSP motion_score via esp-dsp
 * - Outputs compact status JSON over UART/USB to Gateway (no RF uplink on test antenna)
 */

#include <stdio.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_log.h"
#include "esp_wifi.h"
#include "driver/gpio.h"
#include "app_config.h"

static const char *TAG = "ISAC_RX";

static void antenna_gpio_init(void)
{
    gpio_config_t io_conf = {
        .pin_bit_mask = (1ULL << ANT_CTRL_GPIO_0) |
                        (1ULL << ANT_CTRL_GPIO_1) |
                        (1ULL << ANT_CTRL_GPIO_2),
        .mode = GPIO_MODE_OUTPUT,
        .pull_up_en = GPIO_PULLDOWN_DISABLE,
        .pull_down_en = GPIO_PULLDOWN_DISABLE,
        .intr_type = GPIO_INTR_DISABLE,
    };
    gpio_config(&io_conf);
}

static void wifi_csi_rx_cb(void *ctx, wifi_csi_info_t *info)
{
    if (!info || !info->buf) {
        return;
    }
    // TODO:
    // 1. Filter source MAC (Tx1 for Sensing vs Tx2 for Communication)
    // 2. Push raw I/Q subcarriers + current antenna state into FreeRTOS ringbuffer
}

static void wifi_passive_csi_init(void)
{
    // TODO:
    // 1. Initialize NVS, netif, and esp_wifi_init()
    // 2. Start Wi-Fi in STA mode WITHOUT connecting (receive-only)
    // 3. Call esp_wifi_set_promiscuous(true) and set channel to WIFI_CHANNEL_SENSING
    // 4. Configure wifi_csi_config_t -> esp_wifi_set_csi_config()
    // 5. Register esp_wifi_set_csi_rx_cb(wifi_csi_rx_cb, NULL)
    // 6. Enable esp_wifi_set_csi(true)
    ESP_LOGI(TAG, "Passive CSI receiver initialized (stub) for Node %d", RX_NODE_ID);
}

static void dsp_and_antenna_task(void *arg)
{
    while (1) {
        // TODO:
        // - Step through antenna states (beam/polarization) in Sensing Mode
        //   or lock Main Beam -> Tx2 & Pattern Null -> Tx1 in Communication Mode
        // - Run esp-dsp bandpass + variance against baseline -> motion_score
        // - Print compact JSON packet to UART/USB:
        //   {"rx_id":1,"mode":"sensing","occupied":0,"motion_score":0.12,"best_state":2}
        vTaskDelay(pdMS_TO_TICKS(500));
    }
}

void app_main(void)
{
    ESP_LOGI(TAG, "Starting 2027 IEEE AP-S ISAC Rx Node %d", RX_NODE_ID);
    antenna_gpio_init();
    wifi_passive_csi_init();
    xTaskCreate(dsp_and_antenna_task, "dsp_ant_task", 4096, NULL, 5, NULL);
}
