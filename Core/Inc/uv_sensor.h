#ifndef __UV_SENSOR_H
#define __UV_SENSOR_H

#include "main.h"

//
// 硬件映射（引脚定义见 main.h）:
//   UV sensor AO → LUX_Pin (PA0 / GPIO_PIN_0)
//   ADC1_IN0    → ADC_CHANNEL_0
//   参考例程     → PA1 / ADC_CHANNEL_1
//

#define UV_ADC_CHANNEL    ADC_CHANNEL_0
#define UV_ADC_PORT       LUX_GPIO_Port
#define UV_ADC_PIN        LUX_Pin
#define UV_ADC_SAMPLES    20

float UV_GetVoltage(void);
float UV_GetIndex(void);
uint32_t UV_GetRawADC(void);

#endif
