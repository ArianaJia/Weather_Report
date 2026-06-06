
#include "dht11.h"

void delay_us(uint32_t us)
{
    uint32_t ticks = us * (SystemCoreClock / 1000000);
    uint32_t start = SysTick->VAL;
    while (1)
    {
        uint32_t current = SysTick->VAL;
        uint32_t elapsed;
        if (start >= current)
            elapsed = start - current;
        else
            elapsed = start + (SysTick->LOAD + 1) - current;
        if (elapsed >= ticks)
            break;
    }
}

void DHT11_OUTPUT(void)
{
    GPIO_InitTypeDef GPIO_InitStruct = {0};
    GPIO_InitStruct.Pin = DHT11_Pin;
    GPIO_InitStruct.Mode = GPIO_MODE_OUTPUT_PP;
    GPIO_InitStruct.Pull = GPIO_PULLUP;
    GPIO_InitStruct.Speed = GPIO_SPEED_FREQ_HIGH;
    HAL_GPIO_Init(DHT11_GPIO_Port, &GPIO_InitStruct);
}

void DHT11_INPUT(void)
{
    GPIO_InitTypeDef GPIO_InitStruct = {0};
    GPIO_InitStruct.Pin = DHT11_Pin;
    GPIO_InitStruct.Mode = GPIO_MODE_INPUT;
    GPIO_InitStruct.Pull = GPIO_PULLUP;
    HAL_GPIO_Init(DHT11_GPIO_Port, &GPIO_InitStruct);
}

void DHT11_Init(void)
{
    GPIO_InitTypeDef GPIO_InitStruct = {0};

    __HAL_RCC_GPIOD_CLK_ENABLE();

    GPIO_InitStruct.Pin = DHT11_Pin;
    GPIO_InitStruct.Mode = GPIO_MODE_OUTPUT_PP;
    GPIO_InitStruct.Pull = GPIO_PULLUP;
    GPIO_InitStruct.Speed = GPIO_SPEED_FREQ_HIGH;
    HAL_GPIO_Init(DHT11_GPIO_Port, &GPIO_InitStruct);

    HAL_GPIO_WritePin(DHT11_GPIO_Port, DHT11_Pin, GPIO_PIN_SET);
}

static uint8_t DHT11_ReadBit(void)
{
    uint16_t retry = 0;

    while (HAL_GPIO_ReadPin(DHT11_GPIO_Port, DHT11_Pin) && retry < 200)
    {
        retry++;
        delay_us(1);
    }
    if (retry >= 200) return 0;

    retry = 0;
    while (!HAL_GPIO_ReadPin(DHT11_GPIO_Port, DHT11_Pin) && retry < 200)
    {
        retry++;
        delay_us(1);
    }
    if (retry >= 200) return 0;

    delay_us(40);

    return HAL_GPIO_ReadPin(DHT11_GPIO_Port, DHT11_Pin) ? 1 : 0;
}

uint8_t DHT11_Check(void)
{
    uint8_t retry = 0;

    DHT11_OUTPUT();
    HAL_GPIO_WritePin(DHT11_GPIO_Port, DHT11_Pin, GPIO_PIN_RESET);
    HAL_Delay(20);

    HAL_GPIO_WritePin(DHT11_GPIO_Port, DHT11_Pin, GPIO_PIN_SET);
    delay_us(30);

    DHT11_INPUT();

    while (HAL_GPIO_ReadPin(DHT11_GPIO_Port, DHT11_Pin) && retry < 100)
    {
        retry++;
        delay_us(1);
    }
    if (retry >= 100) return 1;

    retry = 0;
    while (!HAL_GPIO_ReadPin(DHT11_GPIO_Port, DHT11_Pin) && retry < 100)
    {
        retry++;
        delay_us(1);
    }
    if (retry >= 100) return 1;

    return 0;
}

uint8_t DHT11_ReadByte(void)
{
    uint8_t i, dat = 0;
    for (i = 0; i < 8; i++)
    {
        dat <<= 1;
        dat |= DHT11_ReadBit();
    }
    return dat;
}

uint8_t DHT11_ReadData(uint8_t *humi, uint8_t *hum_dec, uint8_t *temp, uint8_t *tem_dec)
{
    uint8_t buf[5];

    if (DHT11_Check()) return 1;

    buf[0] = DHT11_ReadByte();
    buf[1] = DHT11_ReadByte();
    buf[2] = DHT11_ReadByte();
    buf[3] = DHT11_ReadByte();
    buf[4] = DHT11_ReadByte();

    if (buf[0] == 0 && buf[1] == 0 && buf[2] == 0 && buf[3] == 0 && buf[4] == 0)
        return 1;

    if ((buf[0] + buf[1] + buf[2] + buf[3]) == buf[4])
    {
        *humi = buf[0];
        *hum_dec = buf[1];
        *temp = buf[2];
        *tem_dec = buf[3];
        return 0;
    }
    return 1;
}
