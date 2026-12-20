idf_component_register(SRCS "monitor.c" INCLUDE_DIRS "."
                       PRIV_REQUIRES esp_wifi esp_event esp_netif esp_driver_uart nvs_flash)
