#pragma once

/**
 * @file app_config.h
 * @brief Central configuration parameters for each ESP32-S3 Rx node.
 *
 * Keep all per-node, RF channel, GPIO antenna control, and DSP tuning
 * parameters here for rapid field calibration without touching core logic.
 */

/* --- Node Identity & Zone Mapping --- */
// 1: Top-Right, 2: Bottom-Right, 3: Bottom-Left (Main Room)
#define RX_NODE_ID                  1

/* --- COTS Transmitter Filtering (MAC & Channel) --- */
// Tx1: Sensing Modem (Ambient Illuminator), Tx2: Communication Modem (Target Data Link)
#define WIFI_CHANNEL_SENSING        1
#define WIFI_CHANNEL_COMM           11

// TODO: Fill in actual BSSID MAC addresses of Tx1 and Tx2
#define TX1_SENSING_MAC_STR         "00:00:00:00:00:01"
#define TX2_COMM_MAC_STR            "00:00:00:00:00:02"

/* --- Reconfigurable 3-Element Antenna Control GPIOs --- */
// Adjust pins to match ESP32-S3-DevKitC-1 PCB wiring (RF Switch / PIN Diode bias)
#define ANT_CTRL_GPIO_0             4
#define ANT_CTRL_GPIO_1             5
#define ANT_CTRL_GPIO_2             6
#define ANT_NUM_STATES              6   // e.g., 3 azimuth beams x 2 polarizations (H/V)
#define ANT_SWEEP_DWELL_MS          50  // Time spent per antenna state during Sensing

/* --- Edge DSP & Occupancy Detection Tuning --- */
#define CSI_BANDPASS_LOW_HZ         0.2f
#define CSI_BANDPASS_HIGH_HZ        5.0f
#define MOTION_SCORE_THRESHOLD      0.35f
#define PERSISTENCE_WINDOW_MS       2000
