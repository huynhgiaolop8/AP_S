#pragma once

#include "csi_dsp.h"

/**
 * @brief Initialize UART2 for RS485 half-duplex bus over Cat6 cable.
 */
void rs485_bus_init(void);

/**
 * @brief Wait briefly for a Master poll command (@POLL,<id>*CS) and reply if addressed to RX_NODE_ID.
 */
void rs485_poll_service_step(void);
