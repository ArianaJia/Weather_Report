#ifndef __MQTT_PACKET_H
#define __MQTT_PACKET_H

#ifdef __cplusplus
extern "C" {
#endif

#include <stdint.h>

#define MQTT_BROKER_DOMAIN  "broker.emqx.io"
#define MQTT_BROKER_PORT    1883
#define MQTT_BROKER_PORT_STR "1883"
#define MQTT_TOPIC          "greenhouse/stm32/prediction"
#define MQTT_CLIENT_ID      "STM32_Greenhouse_001"
#define MQTT_KEEP_ALIVE     60

int mqtt_build_connect(uint8_t *buf, const char *client_id);

int mqtt_build_publish(uint8_t *buf, const char *topic,
                       const uint8_t *payload, uint16_t payload_len);

int mqtt_build_pingreq(uint8_t *buf);

#ifdef __cplusplus
}
#endif

#endif /* __MQTT_PACKET_H */
