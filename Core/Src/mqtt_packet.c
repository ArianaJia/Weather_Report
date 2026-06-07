#include "mqtt_packet.h"
#include <string.h>

static int mqtt_vlq_encode(uint32_t len, uint8_t *out)
{
    int i = 0;
    do {
        uint8_t d = (uint8_t)(len % 128);
        len /= 128;
        if (len > 0) d |= 0x80;
        out[i++] = d;
    } while (len > 0 && i < 4);
    return i;
}

static void mqtt_write_u16(uint8_t *buf, uint16_t val)
{
    buf[0] = (uint8_t)(val >> 8);
    buf[1] = (uint8_t)(val & 0xFF);
}

int mqtt_build_connect(uint8_t *buf, const char *client_id)
{
    uint16_t id_len = (uint16_t)strlen(client_id);

    uint8_t var_hdr[] = {
        0x00, 0x04, 'M', 'Q', 'T', 'T',
        0x04,
        0x02,
        (uint8_t)(MQTT_KEEP_ALIVE >> 8),
        (uint8_t)(MQTT_KEEP_ALIVE & 0xFF),
    };

    uint8_t payload[128];
    int plen = 0;
    mqtt_write_u16(payload + plen, id_len);  plen += 2;
    memcpy(payload + plen, client_id, id_len); plen += id_len;

    uint32_t remaining = sizeof(var_hdr) + (uint32_t)plen;

    int idx = 0;
    buf[idx++] = 0x10;
    idx += mqtt_vlq_encode(remaining, buf + idx);
    memcpy(buf + idx, var_hdr, sizeof(var_hdr));  idx += sizeof(var_hdr);
    memcpy(buf + idx, payload, (size_t)plen);     idx += plen;

    return idx;
}

int mqtt_build_publish(uint8_t *buf, const char *topic,
                       const uint8_t *payload, uint16_t payload_len)
{
    uint16_t topic_len = (uint16_t)strlen(topic);
    uint32_t remaining = 2 + (uint32_t)topic_len + (uint32_t)payload_len;

    int idx = 0;
    buf[idx++] = 0x30;
    idx += mqtt_vlq_encode(remaining, buf + idx);

    mqtt_write_u16(buf + idx, topic_len);  idx += 2;
    memcpy(buf + idx, topic, topic_len);   idx += topic_len;
    memcpy(buf + idx, payload, payload_len); idx += payload_len;

    return idx;
}

int mqtt_build_pingreq(uint8_t *buf)
{
    buf[0] = 0xC0;
    buf[1] = 0x00;
    return 2;
}
