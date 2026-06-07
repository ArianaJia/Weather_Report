#include "uv_sensor.h"
#include "adc.h"
#include "main.h"

typedef char uv_pin_check[UV_ADC_PIN == GPIO_PIN_0 ? 1 : -1];
typedef char uv_port_check[UV_ADC_PORT == GPIOA ? 1 : -1];

extern ADC_HandleTypeDef hadc1;

static float    g_uv_voltage = 0.0f;
static uint32_t g_uv_raw     = 0;

float UV_GetVoltage(void)
{
    uint32_t sum = 0;
    uint8_t valid = 0;

    for (uint8_t i = 0; i < UV_ADC_SAMPLES; i++)
    {
        if (HAL_ADC_Start(&hadc1) != HAL_OK) continue;
        if (HAL_ADC_PollForConversion(&hadc1, 100) != HAL_OK) continue;
        sum += HAL_ADC_GetValue(&hadc1);
        valid++;
    }

    if (valid == 0) return 0.0f;

    g_uv_raw     = sum / valid;
    g_uv_voltage = (float)g_uv_raw * 3.3f / 4096.0f;
    return g_uv_voltage;
}

float UV_GetIndex(void)
{
    HAL_GPIO_TogglePin(LED2_GPIO_Port, LED2_Pin);
    return UV_GetVoltage() * 10.0f;
}

uint32_t UV_GetRawADC(void)
{
    return g_uv_raw;
}
