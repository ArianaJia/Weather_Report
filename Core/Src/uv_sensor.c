#include "uv_sensor.h"
#include "adc.h"
#include "main.h"

// 编译期验证：确保引脚定义未被改动
typedef char uv_pin_check[UV_ADC_PIN == GPIO_PIN_0 ? 1 : -1];
typedef char uv_port_check[UV_ADC_PORT == GPIOA ? 1 : -1];

extern ADC_HandleTypeDef hadc1;

float UV_GetVoltage(void)
{
    uint32_t sum = 0;
    for (uint8_t i = 0; i < UV_ADC_SAMPLES; i++)
    {
        HAL_ADC_Stop(&hadc1);
        if (HAL_ADC_Start(&hadc1) != HAL_OK) break;
        if (HAL_ADC_PollForConversion(&hadc1, 100) != HAL_OK) break;
        sum += HAL_ADC_GetValue(&hadc1);
    }
    return (float)(sum / UV_ADC_SAMPLES) * 3.3f / 4096.0f;
}

float UV_GetIndex(void)
{
    HAL_GPIO_TogglePin(LED2_GPIO_Port, LED2_Pin);
    return UV_GetVoltage() * 10.0f;
}
