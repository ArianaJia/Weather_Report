#ifndef __WIFI232_H
#define __WIFI232_H

#ifdef __cplusplus
extern "C" {
#endif

#include "main.h"

#define WIFI232_STA_SSID     "AbaAba"
#define WIFI232_STA_PASSWORD "6X07U72r"
#define WIFI232_BROKER_IP    "broker.emqx.io"
#define WIFI232_BROKER_PORT  "1883"

HAL_StatusTypeDef wifi232_send(const uint8_t *data, uint16_t len);

HAL_StatusTypeDef wifi232_send_str(const char *str);

int  wifi232_at_cmd(const char *cmd);

int wifi232_enter_at_mode(void);

void wifi232_init(void);

HAL_StatusTypeDef wifi232_mqtt_connect(void);

HAL_StatusTypeDef wifi232_mqtt_publish_json(const char *json_str);

#ifdef __cplusplus
}
#endif

#endif /* __WIFI232_H */
