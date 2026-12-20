#include "csi_dsp.h"

#include <math.h>
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/portmacro.h"
#include "app_config.h"

static portMUX_TYPE s_dsp_mux = portMUX_INITIALIZER_UNLOCKED;

/* Adaptive baseline & fast EMA envelope per subcarrier per antenna state */
static float s_baseline_amp[ANT_NUM_STATES][CSI_MAX_SUBCARRIERS];
static float s_fast_amp[ANT_NUM_STATES][CSI_MAX_SUBCARRIERS];
static uint16_t s_expected_pairs[ANT_NUM_STATES];
static bool s_state_primed[ANT_NUM_STATES];

/* Accumulators within the active Sensing slot */
static float s_state_energy_acc[ANT_NUM_STATES];
static int32_t s_state_rssi_acc[ANT_NUM_STATES];
static int32_t s_state_snr_acc[ANT_NUM_STATES];
static uint32_t s_state_pkt_count[ANT_NUM_STATES];
static uint8_t s_latest_src_mac[6];

/* Accumulators within the active Communication slot */
static int32_t s_comm_rssi_acc = 0;
static int32_t s_comm_snr_acc = 0;
static uint32_t s_comm_pkt_count = 0;

static uint8_t s_adaptive_comm_state = 0;
static isac_telemetry_t s_snapshot;

static int32_t compute_safe_snr(int8_t rssi, int8_t noise_floor)
{
    int8_t safe_nf = (noise_floor < -20) ? noise_floor : -95;
    return (int32_t)rssi - (int32_t)safe_nf;
}

void csi_dsp_init(void)
{
    memset(s_baseline_amp, 0, sizeof(s_baseline_amp));
    memset(s_fast_amp, 0, sizeof(s_fast_amp));
    memset(s_expected_pairs, 0, sizeof(s_expected_pairs));
    memset(s_state_primed, 0, sizeof(s_state_primed));
    memset(s_state_energy_acc, 0, sizeof(s_state_energy_acc));
    memset(s_state_rssi_acc, 0, sizeof(s_state_rssi_acc));
    memset(s_state_snr_acc, 0, sizeof(s_state_snr_acc));
    memset(s_state_pkt_count, 0, sizeof(s_state_pkt_count));
    memset(s_latest_src_mac, 0, sizeof(s_latest_src_mac));

    s_adaptive_comm_state = 0;

    memset(&s_snapshot, 0, sizeof(s_snapshot));
    s_snapshot.rx_id = RX_NODE_ID;
    s_snapshot.avg_rssi = -90;
}

void csi_dsp_process_sensing_frame(
    const int8_t *iq_buf,
    uint16_t len_bytes,
    bool first_word_invalid,
    uint8_t ant_state,
    int8_t rssi,
    int8_t noise_floor,
    const uint8_t src_mac[6]
)
{
    if (!iq_buf || ant_state >= ANT_NUM_STATES) {
        return;
    }

    if (src_mac) {
        memcpy(s_latest_src_mac, src_mac, 6);
    }

    uint16_t offset = first_word_invalid ? 4 : 0;
    if (len_bytes <= offset + 2) {
        return;
    }

    uint16_t num_pairs = (len_bytes - offset) / 2;
    if (num_pairs > CSI_MAX_SUBCARRIERS) {
        num_pairs = CSI_MAX_SUBCARRIERS;
    }

    /* Guard against mixing Legacy vs HT frame subcarrier layouts into one baseline */
    if (!s_state_primed[ant_state]) {
        s_expected_pairs[ant_state] = num_pairs;
    } else if (num_pairs != s_expected_pairs[ant_state]) {
        return;
    }

    float frame_diff_acc = 0.0f;
    uint16_t valid_sc = 0;
    bool primed = s_state_primed[ant_state];

    for (uint16_t k = 0; k < num_pairs; k++) {
        // Skip first and last 2 edge guard subcarriers if enough subcarriers exist
        if (num_pairs > 12 && (k < 2 || k >= num_pairs - 2)) {
            continue;
        }
        float imag = (float)iq_buf[offset + 2 * k];
        float real = (float)iq_buf[offset + 2 * k + 1];
        float amp = sqrtf(real * real + imag * imag);

        if (!primed) {
            s_baseline_amp[ant_state][k] = amp;
            s_fast_amp[ant_state][k] = amp;
        } else {
            s_fast_amp[ant_state][k] =
                (1.0f - CSI_FAST_ALPHA) * s_fast_amp[ant_state][k] + CSI_FAST_ALPHA * amp;
            s_baseline_amp[ant_state][k] =
                (1.0f - CSI_BASELINE_ALPHA) * s_baseline_amp[ant_state][k] + CSI_BASELINE_ALPHA * amp;

            float denom = s_baseline_amp[ant_state][k] > 1.0f ? s_baseline_amp[ant_state][k] : 1.0f;
            float rel_delta = fabsf(s_fast_amp[ant_state][k] - s_baseline_amp[ant_state][k]) / denom;
            frame_diff_acc += rel_delta;
        }
        valid_sc++;
    }

    if (!primed && valid_sc > 0) {
        s_state_primed[ant_state] = true;
    } else if (valid_sc > 0) {
        s_state_energy_acc[ant_state] += frame_diff_acc / (float)valid_sc;
        s_state_rssi_acc[ant_state] += (int32_t)rssi;
        s_state_snr_acc[ant_state] += compute_safe_snr(rssi, noise_floor);
        s_state_pkt_count[ant_state]++;
    }
}

void csi_dsp_process_comm_frame(int8_t rssi, int8_t noise_floor)
{
    s_comm_rssi_acc += (int32_t)rssi;
    s_comm_snr_acc += compute_safe_snr(rssi, noise_floor);
    s_comm_pkt_count++;
}

void csi_dsp_finish_sensing_slot(void)
{
    float best_score = 0.0f;
    uint8_t best_motion_state = 0;
    float best_snr = -1000.0f;
    uint8_t best_snr_state = s_adaptive_comm_state;
    uint32_t total_pkts = 0;
    int32_t total_rssi = 0;

    for (uint8_t st = 0; st < ANT_NUM_STATES; st++) {
        uint32_t cnt = s_state_pkt_count[st];
        total_pkts += cnt;
        total_rssi += s_state_rssi_acc[st];
        if (cnt > 0) {
            float score = s_state_energy_acc[st] / (float)cnt;
            if (score > best_score) {
                best_score = score;
                best_motion_state = st;
            }
            float mean_snr = (float)s_state_snr_acc[st] / (float)cnt;
            if (mean_snr > best_snr) {
                best_snr = mean_snr;
                best_snr_state = st;
            }
        }
        s_state_energy_acc[st] = 0.0f;
        s_state_rssi_acc[st] = 0;
        s_state_snr_acc[st] = 0;
        s_state_pkt_count[st] = 0;
    }

#if RECONFIG_ANTENNA_INSTALLED
    s_adaptive_comm_state = best_snr_state;
#else
    (void)best_snr_state;
    s_adaptive_comm_state = 0;
#endif

    portENTER_CRITICAL(&s_dsp_mux);
    s_snapshot.motion_score = best_score;
    s_snapshot.best_state = best_motion_state;
    s_snapshot.occupied = (best_score >= MOTION_SCORE_THRESHOLD);
    s_snapshot.sensing_pkts = total_pkts;
    if (total_pkts > 0) {
        s_snapshot.avg_rssi = (int8_t)lroundf((float)total_rssi / (float)total_pkts);
    }
    memcpy(s_snapshot.last_mac, s_latest_src_mac, 6);
    portEXIT_CRITICAL(&s_dsp_mux);
}

void csi_dsp_finish_comm_slot(uint32_t slot_ms)
{
    float avg_rssi = s_snapshot.avg_rssi;
    float avg_snr = 0.0f;
    float prr = 0.0f;

    if (s_comm_pkt_count > 0) {
        avg_rssi = (float)s_comm_rssi_acc / (float)s_comm_pkt_count;
        avg_snr = (float)s_comm_snr_acc / (float)s_comm_pkt_count;
        float expected = COMM_EXPECTED_PKT_PER_SEC * ((float)slot_ms / 1000.0f);
        if (expected > 0.0f) {
            prr = (float)s_comm_pkt_count / expected;
            if (prr > 1.0f) {
                prr = 1.0f;
            }
        }
    }

    uint32_t pkts = s_comm_pkt_count;
    s_comm_rssi_acc = 0;
    s_comm_snr_acc = 0;
    s_comm_pkt_count = 0;

    portENTER_CRITICAL(&s_dsp_mux);
    if (pkts > 0) {
        s_snapshot.avg_rssi = (int8_t)lroundf(avg_rssi);
    }
    s_snapshot.avg_snr_db = avg_snr;
    s_snapshot.prr = prr;
    s_snapshot.comm_pkts = pkts;
    s_snapshot.comm_state = s_adaptive_comm_state;
    portEXIT_CRITICAL(&s_dsp_mux);
}

uint8_t csi_dsp_get_best_comm_state(void)
{
    return s_adaptive_comm_state;
}

void csi_dsp_get_snapshot(isac_telemetry_t *out)
{
    if (!out) {
        return;
    }
    portENTER_CRITICAL(&s_dsp_mux);
    *out = s_snapshot;
    portEXIT_CRITICAL(&s_dsp_mux);
}
