#pragma once

/**
 * @file app_config.h
 * @brief Hardware & algorithm configuration for ESP32-S3-WROOM-1U-N16R8.
 *
 * Pinout safety for N16R8:
 * - AVOID GPIO 26-32 (SPI Flash) and GPIO 33-37 (Octal SPI PSRAM).
 * - AVOID GPIO 19, 20 (Native USB_D-/D+) and GPIO 43, 44 (UART0 console).
 * - AVOID strapping pins GPIO 0, 3, 45, 46 for output control.
 */

#include <stdint.h>

/* --- 1. Node Identity (Flash 1, 2, or 3 for the 3 corner Rx nodes) --- */
// 1: Top-Right, 2: Bottom-Right, 3: Bottom-Left
#define RX_NODE_ID                  1

/* --- 2. COTS Transmitter Configuration (Single Primary Tx) --- */
#define WIFI_CHANNEL_MAIN           1

// Set to 1 to filter CSI strictly by TX_MAIN_MAC_BYTES;
// Set to 0 during initial bench test to verify packets from nearby APs.
#define FILTER_BY_TX_MAC            0
#define TX_MAIN_MAC_BYTES           {0x00, 0x00, 0x00, 0x00, 0x00, 0x01}

/* --- 3. Antenna Availability & Fast Time-Multiplexing ("Luan phien cuc nhanh") --- */
// 0 = Stock single U.FL antenna only (no GPIO sweep, 100% packets train state 0)
// 1 = Reconfigurable 3-element array connected (sweeps ANT_NUM_STATES + adaptive Comm)
#define RECONFIG_ANTENNA_INSTALLED  0

#if RECONFIG_ANTENNA_INSTALLED
  #define ANT_NUM_STATES            6       // e.g., 3 azimuth beams x 2 polarizations (H/V)
  #define ANT_SWEEP_DWELL_MS        150     // Equal dwell per state
  #define SENSING_SLOT_MS           (ANT_NUM_STATES * ANT_SWEEP_DWELL_MS) // 900 ms
  #define COMM_SLOT_MS              200     // Adaptive lock to highest-SNR state
#else
  #define ANT_NUM_STATES            1
  #define ANT_SWEEP_DWELL_MS        800
  #define SENSING_SLOT_MS           800
  #define COMM_SLOT_MS              200
#endif

#define COMM_EXPECTED_PKT_PER_SEC   50.0f   // Expected Tx packet rate for PRR calc

/* --- 4. Reconfigurable Antenna Control GPIOs (Safe on N16R8) --- */
#define ANT_CTRL_GPIO_0             4
#define ANT_CTRL_GPIO_1             5
#define ANT_CTRL_GPIO_2             6

/* --- 5. RS485 Half-Duplex Bus over Cat6 Cable (UART2, Safe on N16R8) --- */
#define RS485_UART_NUM              2       // UART_NUM_2
#define RS485_BAUDRATE              115200  // Reliable over 10-50m Cat6 cable
#define RS485_TX_PIN                17
#define RS485_RX_PIN                18
// Set RS485_AUTO_DIRECTION = 1 for auto-direction TTL-RS485 modules (no DE/RE pin);
// Set RS485_AUTO_DIRECTION = 0 and wire RS485_RTS_PIN (GPIO 8) to DE+~RE for MAX485.
#define RS485_AUTO_DIRECTION        1
#define RS485_RTS_PIN               8       // Safe GPIO (avoids USB D- on GPIO 19)

/* --- 6. Edge CSI DSP & Occupancy Tuning --- */
#define CSI_MAX_SUBCARRIERS         64
#define CSI_BASELINE_ALPHA          0.008f  // Slow adaptive empty-room baseline rate
#define CSI_FAST_ALPHA              0.35f   // Fast low-pass smoothing (rejects high-freq jitter)
#define MOTION_SCORE_THRESHOLD      0.35f
