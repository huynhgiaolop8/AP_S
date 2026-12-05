#pragma once

/**
 * @file app_config.h
 * @brief Central configuration parameters for each ESP32 Rx node.
 *
 * Architecture:
 * - 1 COTS Wi-Fi Router (Tx) shared for Sensing & Communication via Fast Time-Multiplexing
 * - Strictly Receive-Only Wi-Fi Promiscuous CSI capture
 * - RS485 Half-Duplex Bus over Cat6 twisted-pair cable (Master-Slave Polling)
 */

#include <stdint.h>

/* --- 1. Node Identity (Flash 1, 2, or 3 for the 3 corner Rx nodes) --- */
// 1: Top-Right, 2: Bottom-Right, 3: Bottom-Left
#define RX_NODE_ID                  1

/* --- 2. COTS Transmitter Configuration (Single Primary Tx) --- */
#define WIFI_CHANNEL_MAIN           1

// Set to 1 to accept CSI frames ONLY from TX_MAIN_MAC_ADDR;
// Set to 0 during initial bench test to inspect packets from all nearby APs.
#define FILTER_BY_TX_MAC            0
#define TX_MAIN_MAC_BYTES           {0x00, 0x00, 0x00, 0x00, 0x00, 0x01}

/* --- 3. Fast Time-Multiplexing Dual-Mode Timing ("Luan phien cuc nhanh") --- */
#define SENSING_SLOT_MS             800     // Passive CSI sweep across antenna states
#define COMM_SLOT_MS                200     // Locked beam / nulling link-quality slot
#define ANT_SWEEP_DWELL_MS          100     // Dwell time per antenna state in Sensing slot
#define COMM_LOCK_STATE             0       // Default beam/polarization state for Comm slot
#define COMM_EXPECTED_PKT_PER_SEC   50.0f   // Expected Tx beacon/UDP rate for PRR calc

/* --- 4. Reconfigurable 3-Element Antenna Control GPIOs --- */
// NOTE:
// - Safe on ESP32-S3: GPIO 4, 5, 6
// - Safe on ESP32-WROOM-32U: GPIO 16, 17, 21 (avoid GPIO 6-11 and input-only 34-39)
#define ANT_CTRL_GPIO_0             4
#define ANT_CTRL_GPIO_1             5
#define ANT_CTRL_GPIO_2             6
#define ANT_NUM_STATES              6       // e.g., 3 azimuth beams x 2 polarizations (H/V)

/* --- 5. RS485 Half-Duplex Bus over Cat6 Cable (UART2) --- */
#define RS485_UART_NUM              2       // UART_NUM_2
#define RS485_BAUDRATE              115200  // Reliable over 10-50m Cat6 cable
#define RS485_TX_PIN                17
#define RS485_RX_PIN                18
// Set RS485_AUTO_DIRECTION = 1 if using an auto-direction TTL-RS485 board (no DE/RE pin);
// Set RS485_AUTO_DIRECTION = 0 and wire RS485_RTS_PIN to DE+~RE for MAX485 hardware control.
#define RS485_AUTO_DIRECTION        1
#define RS485_RTS_PIN               19

/* --- 6. Edge CSI DSP & Occupancy Tuning --- */
#define CSI_MAX_SUBCARRIERS         64
#define CSI_BASELINE_ALPHA          0.008f  // Slow adaptive baseline update rate
#define CSI_FAST_ALPHA              0.35f   // Fast low-pass smoothing (suppresses >5 Hz jitter)
#define MOTION_SCORE_THRESHOLD      0.35f
