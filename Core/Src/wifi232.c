#include "wifi232.h"
#include "usart.h"
#include "mqtt_packet.h"
#include <string.h>
#include <stdio.h>

HAL_StatusTypeDef wifi232_send(const uint8_t *data, uint16_t len)
{
    return HAL_UART_Transmit(&huart1, data, len, 5000);
}

HAL_StatusTypeDef wifi232_send_str(const char *str)
{
    return wifi232_send((const uint8_t *)str, (uint16_t)strlen(str));
}

void wifi232_at_cmd(const char *cmd)
{
    wifi232_send_str(cmd);
    wifi232_send_str("\r\n");
}

static int wifi232_recv_byte(uint8_t *byte, uint32_t timeout_ms)
{
    HAL_StatusTypeDef status = HAL_UART_Receive(&huart1, byte, 1, timeout_ms);
    return (status == HAL_OK) ? 1 : 0;
}

static void wifi232_flush_rx(void)
{
    uint8_t dummy;
    while (wifi232_recv_byte(&dummy, 10)) {}
}

static int wifi232_expect(const char *str, uint32_t timeout_per_char_ms)
{
    while (*str) {
        uint8_t ch;
        if (!wifi232_recv_byte(&ch, timeout_per_char_ms))
            return 0;
        if (ch != (uint8_t)*str)
            return 0;
        str++;
    }
    return 1;
}

int wifi232_enter_at_mode(void)
{
    wifi232_flush_rx();

    HAL_Delay(600);

    wifi232_send((const uint8_t *)"+++", 3);

    {
        uint8_t ack;
        if (!wifi232_recv_byte(&ack, 1000))
            return -1;
        if (ack != 'a')
            return -1;
    }

    wifi232_send((const uint8_t *)"a", 1);

    if (!wifi232_expect("+ok", 500))
        return -2;

    return 0;
}

void wifi232_init(void)
{
    if (wifi232_enter_at_mode() != 0) {
        return;
    }
    HAL_Delay(300);

    wifi232_at_cmd("AT+WMODE=AP");
    HAL_Delay(500);
    wifi232_at_cmd("AT+WAP=11BGN," WIFI232_AP_SSID ",Auto");
    HAL_Delay(500);
    wifi232_at_cmd("AT+WAKEY=OPEN,NONE");
    HAL_Delay(500);
    wifi232_at_cmd("AT+Z");
    HAL_Delay(3000);

    if (wifi232_enter_at_mode() != 0) {
        return;
    }
    HAL_Delay(300);

    wifi232_at_cmd("AT+NETP=TCP,Client,"
                   MQTT_BROKER_PORT_STR ","
                   WIFI232_BROKER_IP);
    HAL_Delay(1000);

    wifi232_at_cmd("AT+ENTM");
    HAL_Delay(500);
}

HAL_StatusTypeDef wifi232_mqtt_connect(void)
{
    uint8_t pkt[128];
    int len = mqtt_build_connect(pkt, MQTT_CLIENT_ID);
    return wifi232_send(pkt, (uint16_t)len);
}

HAL_StatusTypeDef wifi232_mqtt_publish_json(const char *json_str)
{
    uint8_t pkt[600];
    uint16_t payload_len = (uint16_t)strlen(json_str);
    int len = mqtt_build_publish(pkt, MQTT_TOPIC,
                                 (const uint8_t *)json_str, payload_len);
    return wifi232_send(pkt, (uint16_t)len);
}
