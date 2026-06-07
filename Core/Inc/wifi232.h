#ifndef __WIFI232_H
#define __WIFI232_H

#ifdef __cplusplus
extern "C" {
#endif

#include "main.h"

#define WIFI232_AP_SSID      "GreenhouseAP"
#define WIFI232_AP_PASSWORD  "12345678"
#define WIFI232_BROKER_IP    "10.10.100.100"

HAL_StatusTypeDef wifi232_send(const uint8_t *data, uint16_t len);

HAL_StatusTypeDef wifi232_send_str(const char *str);

void wifi232_at_cmd(const char *cmd);

int wifi232_enter_at_mode(void);

void wifi232_init(void);

HAL_StatusTypeDef wifi232_mqtt_connect(void);

HAL_StatusTypeDef wifi232_mqtt_publish_json(const char *json_str);

#ifdef __cplusplus
}
#endif

#endif /* __WIFI232_H */
