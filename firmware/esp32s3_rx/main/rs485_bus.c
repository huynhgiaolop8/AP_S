#include "rs485_bus.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "driver/uart.h"
#include "esp_log.h"
#include "app_config.h"

static const char *TAG = "RS485_BUS";

static uint8_t compute_xor_checksum(const char *s, size_t len)
{
    uint8_t cs = 0;
    for (size_t i = 0; i < len; i++) {
        cs ^= (uint8_t)s[i];
    }
    return cs;
}

static bool parse_poll_target_id(const char *line, int *target_id_out)
{
    // Accepts either "@POLL,1*3A" (strict with XOR checksum) or "@POLL,1" (manual test)
    if (strncmp(line, "@POLL,", 6) != 0) {
        return false;
    }

    const char *star = strchr(line + 1, '*');
    if (star) {
        size_t payload_len = (size_t)(star - (line + 1)); // Exclude leading '@'
        uint8_t expected = compute_xor_checksum(line + 1, payload_len);
        char *endptr = NULL;
        unsigned long parsed_cs = strtoul(star + 1, &endptr, 16);
        if (endptr == star + 1 || *endptr != '\0' || (uint8_t)parsed_cs != expected) {
            ESP_LOGW(TAG, "Dropped noisy RS485 poll frame (checksum mismatch)");
            return false;
        }
    }

    *target_id_out = atoi(line + 6);
    return true;
}

void rs485_bus_init(void)
{
    uart_config_t uart_config = {
        .baud_rate = RS485_BAUDRATE,
        .data_bits = UART_DATA_8_BITS,
        .parity = UART_PARITY_DISABLE,
        .stop_bits = UART_STOP_BITS_1,
        .flow_ctrl = UART_HW_FLOWCTRL_DISABLE,
        .source_clk = UART_SCLK_DEFAULT,
    };

    ESP_ERROR_CHECK(uart_driver_install(RS485_UART_NUM, 512, 512, 0, NULL, 0));
    ESP_ERROR_CHECK(uart_param_config(RS485_UART_NUM, &uart_config));

#if RS485_AUTO_DIRECTION
    ESP_ERROR_CHECK(uart_set_pin(
        RS485_UART_NUM, RS485_TX_PIN, RS485_RX_PIN, UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE
    ));
#else
    ESP_ERROR_CHECK(uart_set_pin(
        RS485_UART_NUM, RS485_TX_PIN, RS485_RX_PIN, RS485_RTS_PIN, UART_PIN_NO_CHANGE
    ));
    ESP_ERROR_CHECK(uart_set_mode(RS485_UART_NUM, UART_MODE_RS485_HALF_DUPLEX));
#endif

    ESP_LOGI(TAG, "RS485 bus ready on UART%d (%d bps), Node ID=%d",
             RS485_UART_NUM, RS485_BAUDRATE, RX_NODE_ID);
}

void rs485_poll_service_step(void)
{
    static char line_buf[128];
    static size_t line_idx = 0;

    uint8_t ch = 0;
    int len = uart_read_bytes(RS485_UART_NUM, &ch, 1, pdMS_TO_TICKS(20));
    if (len <= 0) {
        return;
    }

    if (ch == '\r') {
        return;
    }
    if (ch != '\n') {
        if (line_idx < sizeof(line_buf) - 1) {
            line_buf[line_idx++] = (char)ch;
        } else {
            line_idx = 0; // Reset on overflow
        }
        return;
    }

    line_buf[line_idx] = '\0';
    line_idx = 0;

    int target_id = -1;
    if (!parse_poll_target_id(line_buf, &target_id) || target_id != RX_NODE_ID) {
        return;
    }

    isac_telemetry_t snap;
    csi_dsp_get_snapshot(&snap);

    char payload[224];
    int p_len = snprintf(
        payload,
        sizeof(payload),
        "DATA,{\"rx_id\":%d,\"mode\":\"dual\",\"occupied\":%d,\"motion_score\":%.4f,"
        "\"best_state\":%u,\"comm_state\":%u,\"rssi\":%d,\"snr_db\":%.2f,"
        "\"prr\":%.3f,\"pkt_s\":%lu,\"pkt_c\":%lu}",
        snap.rx_id,
        snap.occupied ? 1 : 0,
        snap.motion_score,
        snap.best_state,
        snap.comm_state,
        snap.avg_rssi,
        snap.avg_snr_db,
        snap.prr,
        (unsigned long)snap.sensing_pkts,
        (unsigned long)snap.comm_pkts
    );
    if (p_len <= 0 || (size_t)p_len >= sizeof(payload)) {
        return;
    }

    uint8_t cs = compute_xor_checksum(payload, (size_t)p_len);
    char frame[248];
    int f_len = snprintf(frame, sizeof(frame), "$%s*%02X\n", payload, cs);
    if (f_len > 0 && (size_t)f_len < sizeof(frame)) {
        uart_write_bytes(RS485_UART_NUM, frame, (size_t)f_len);
        uart_wait_tx_done(RS485_UART_NUM, pdMS_TO_TICKS(50));
    }
}
