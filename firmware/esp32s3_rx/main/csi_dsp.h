#pragma once

#include <stdbool.h>
#include <stdint.h>

typedef struct {
    int rx_id;
    bool occupied;
    float motion_score;
    uint8_t best_state;
    uint8_t comm_state;
    int8_t avg_rssi;
    float avg_snr_db;
    float prr;
    uint32_t sensing_pkts;
    uint32_t comm_pkts;
    uint8_t last_mac[6];
} isac_telemetry_t;

void csi_dsp_init(void);

/**
 * @brief Process one passive CSI frame during the Sensing slot (accumulates motion & per-state SNR).
 */
void csi_dsp_process_sensing_frame(
    const int8_t *iq_buf,
    uint16_t len_bytes,
    bool first_word_invalid,
    uint8_t ant_state,
    int8_t rssi,
    int8_t noise_floor,
    const uint8_t src_mac[6]
);

/**
 * @brief Accumulate RF link quality metrics during the Communication slot.
 */
void csi_dsp_process_comm_frame(int8_t rssi, int8_t noise_floor);

/**
 * @brief Finalize current Sensing slot, update motion_score and adaptive best_comm_state.
 */
void csi_dsp_finish_sensing_slot(void);

/**
 * @brief Finalize current Communication slot and compute average RSSI, SNR, and PRR.
 */
void csi_dsp_finish_comm_slot(uint32_t slot_ms);

/**
 * @brief Return the best antenna state selected from the latest Sensing sweep (or 0 if single-antenna).
 */
uint8_t csi_dsp_get_best_comm_state(void);

/**
 * @brief Thread-safe copy of latest Sensing + Communication metrics for RS485 reply / monitor log.
 */
void csi_dsp_get_snapshot(isac_telemetry_t *out);
