#include "gh_controller.h"
#include "main.h"
#include "dht11.h"
#include "uv_sensor.h"
#include "greenhouse_ai.h"
#include "wifi232.h"
#include "mqtt_packet.h"
#include <stdio.h>
#include <string.h>

#define GH_INTERVAL_MS      1000
#define MQTT_PUB_INTERVAL   5

static uint8_t  humidity       = 0;
static uint8_t  humidity_dec   = 0;
static uint8_t  temperature     = 0;
static uint8_t  temperature_dec = 0;
static float    uv_index        = 0.0f;
static float    uv_voltage      = 0.0f;

static float        temp_f    = 0.0f;
static float        humi_f    = 0.0f;
static float        vpd       = 0.0f;
static GH_AI_Result ai_result;
static GH_Actuator  act;
static int          sensor_ok = 0;

static uint32_t pub_skip = 0;

static char txt_buf[256];
static char json_buf[512];

static void gh_step(int inferred, int w_idx)
{
    int len;

    if (inferred) {
        vpd = ai_result.vpd;
        GH_GetActuators(&ai_result,
                        temp_f, humi_f, uv_index, vpd,
                        &act);

        int conf_int = (int)(ai_result.confidence * 1000.0f + 0.5f);
        int p0_int   = (int)(ai_result.prob[0]    * 1000.0f + 0.5f);
        int p1_int   = (int)(ai_result.prob[1]    * 1000.0f + 0.5f);
        int p2_int   = (int)(ai_result.prob[2]    * 1000.0f + 0.5f);

        len = snprintf(txt_buf, sizeof(txt_buf),
            "[INF#%lu] class=%d(%s) conf=%d.%03d "
            "P0=%d.%03d P1=%d.%03d P2=%d.%03d "
            "LED=%s FAN=%d SHADE=%d BUZZER=%d\r\n",
            ai_result.inference_count, ai_result.class_id,
            act.state,
            conf_int / 1000, conf_int % 1000,
            p0_int   / 1000, p0_int   % 1000,
            p1_int   / 1000, p1_int   % 1000,
            p2_int   / 1000, p2_int   % 1000,
            act.led, act.fan, act.shade, act.buzzer);
        HAL_UART_Transmit(&huart1, (uint8_t*)txt_buf, len, 100);

        if (HAL_GPIO_ReadPin(nLink_GPIO_Port, nLink_Pin) == GPIO_PIN_RESET) {
            if (pub_skip >= MQTT_PUB_INTERVAL) {
                pub_skip = 0;
                len = snprintf(json_buf, sizeof(json_buf),
                    "{"
                    "\"device_id\":\"%s\","
                    "\"T\":%.2f,"
                    "\"H\":%.2f,"
                    "\"UV\":%.2f,"
                    "\"VPD\":%.2f,"
                    "\"pred\":%d,"
                    "\"state\":\"%s\","
                    "\"p\":[%.4f,%.4f,%.4f],"
                    "\"p_max\":%.4f,"
                    "\"LED\":\"%s\","
                    "\"FAN\":%d,"
                    "\"SHADE\":%d,"
                    "\"BUZZER\":%d"
                    "}",
                    MQTT_CLIENT_ID,
                    temp_f, humi_f, uv_index, vpd,
                    act.pred, act.state,
                    act.p[0], act.p[1], act.p[2], act.p_max,
                    act.led, act.fan, act.shade, act.buzzer);
                wifi232_mqtt_publish_json(json_buf);
            } else {
                pub_skip++;
            }
        }
    }
}

void GH_Controller_Run(void)
{
    while (1) {
        int len;
        sensor_ok = 0;

        uv_index   = UV_GetIndex();
        uv_voltage = uv_index / 10.0f;

        if (DHT11_ReadData(&humidity, &humidity_dec,
                           &temperature, &temperature_dec) == 0) {
            temp_f = (float)temperature + (float)temperature_dec * 0.1f;
            humi_f = (float)humidity   + (float)humidity_dec   * 0.1f;
            sensor_ok = 1;
        }

        if (sensor_ok) {
            int inferred = GH_AI_ProcessSample(temp_f, humi_f, uv_index, &ai_result);
            uint16_t w_idx = GH_AI_GetWindowIndex();

            int idx_x10 = (int)(uv_index   * 10.0f + 0.5f);
            int v_x1000 = (int)(uv_voltage * 1000.0f + 0.5f);

            len = snprintf(txt_buf, sizeof(txt_buf),
                "[%4u/%u] T:%d.%d H:%d.%d UV:%d.%d (%d.%03dV)\r\n",
                w_idx, GH_WINDOW_SIZE,
                temperature, temperature_dec, humidity, humidity_dec,
                idx_x10 / 10, idx_x10 % 10,
                v_x1000 / 1000, v_x1000 % 1000);
            HAL_UART_Transmit(&huart2, (uint8_t*)txt_buf, len, 100);

            gh_step(inferred, w_idx);
        } else {
            int idx_x10 = (int)(uv_index   * 10.0f + 0.5f);
            int v_x1000 = (int)(uv_voltage * 1000.0f + 0.5f);
            len = snprintf(txt_buf, sizeof(txt_buf),
                "DHT11 fail UV:%d.%d (%d.%03dV)\r\n",
                idx_x10 / 10, idx_x10 % 10,
                v_x1000 / 1000, v_x1000 % 1000);
            HAL_UART_Transmit(&huart2, (uint8_t*)txt_buf, len, 100);
        }

        HAL_GPIO_TogglePin(LED1_GPIO_Port, LED1_Pin);
        HAL_Delay(GH_INTERVAL_MS);
    }
}
