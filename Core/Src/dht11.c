#include "dht11.h"
#include "main.h"

void DHT11_Init(void)
{
    GPIO_InitTypeDef GPIO_InitStruct;
    RCC_APB2PeriphClockCmd(DHT11_RCC, ENABLE);
	
    // 推挽输出
    GPIO_InitStruct.GPIO_Pin = DHT11_PIN;
    GPIO_InitStruct.GPIO_Mode = GPIO_Mode_Out_PP;
    GPIO_InitStruct.GPIO_Speed = GPIO_Speed_50MHz;
    GPIO_Init(DHT11_PORT, &GPIO_InitStruct);
	
   // 初始化空闲高电平（直接HAL原生实现，无包装函数）
    HAL_GPIO_WritePin(DHT11_GPIO_Port, DHT11_Pin, GPIO_PIN_SET);
}

// 微秒级延时（HAL 通用）
void delay_us(uint32_t us)
{
    uint32_t ticks = us * (SystemCoreClock / 1000000);
    while(ticks--)
    {
        __NOP();
    }
}

// 引脚输出模式
static void DHT11_OUTPUT(void)
{
    GPIO_InitTypeDef GPIO_InitStruct = {0};

    GPIO_InitStruct.Pin = DHT11_Pin;
    GPIO_InitStruct.Mode = GPIO_MODE_OUTPUT_PP;
    GPIO_InitStruct.Pull = GPIO_NOPULL;
    GPIO_InitStruct.Speed = GPIO_SPEED_FREQ_HIGH;
    HAL_GPIO_Init(DHT11_GPIO_Port, &GPIO_InitStruct);
}

// 引脚输入模式
static void DHT11_INPUT(void)
{
    GPIO_InitTypeDef GPIO_InitStruct = {0};

    GPIO_InitStruct.Pin = DHT11_Pin;
    GPIO_InitStruct.Mode = GPIO_MODE_INPUT;
    GPIO_InitStruct.Pull = GPIO_NOPULL;
    HAL_GPIO_Init(DHT11_GPIO_Port, &GPIO_InitStruct);
}

// 起始信号 + 应答检测
static uint8_t DHT11_Check(void)
{
    uint8_t retry = 0;

    DHT11_OUTPUT();
    HAL_GPIO_WritePin(DHT11_GPIO_Port, DHT11_Pin, GPIO_PIN_RESET);
    HAL_Delay(20);       // 拉低 18~20ms

    HAL_GPIO_WritePin(DHT11_GPIO_Port, DHT11_Pin, GPIO_PIN_SET);
    delay_us(30);        // 拉高 20~40us

    DHT11_INPUT();

    // 等待 DHT11 拉低应答
    while(HAL_GPIO_ReadPin(DHT11_GPIO_Port, DHT11_Pin) && retry < 100)
    {
        retry++;
        delay_us(1);
    }
    if(retry >= 100) return 1;

    retry = 0;
    // 等待 DHT11 拉高
    while(!HAL_GPIO_ReadPin(DHT11_GPIO_Port, DHT11_Pin) && retry < 100)
    {
        retry++;
        delay_us(1);
    }
    if(retry >= 100) return 1;

    return 0;
}

// 读一个字节
static uint8_t DHT11_ReadByte(void)
{
    uint8_t i, dat = 0;

    for(i=0; i<8; i++)
    {
        while(HAL_GPIO_ReadPin(DHT11_GPIO_Port, DHT11_Pin)); // 等待低电平
        delay_us(40);                                        // 40us 后判断
        dat <<= 1;
        if(HAL_GPIO_ReadPin(DHT11_GPIO_Port, DHT11_Pin))
        {
            dat++;
        }
        while(!HAL_GPIO_ReadPin(DHT11_GPIO_Port, DHT11_Pin));// 等待高电平
    }
    return dat;
}

// ==================== 对外接口：读取温湿度 ====================
// 返回值：0=成功  1=失败
// humi：湿度整数   temp：温度整数
uint8_t DHT11_ReadData(uint8_t *humi, uint8_t *temp)
{
    uint8_t buf[5];

    DHT11_OUTPUT();
    HAL_GPIO_WritePin(DHT11_GPIO_Port, DHT11_Pin, GPIO_PIN_SET);

    if(DHT11_Check()) return 1;

    buf[0] = DHT11_ReadByte();
    buf[1] = DHT11_ReadByte();
    buf[2] = DHT11_ReadByte();
    buf[3] = DHT11_ReadByte();
    buf[4] = DHT11_ReadByte();

    // 校验
    if((buf[0] + buf[1] + buf[2] + buf[3]) == buf[4])
    {
        *humi = buf[0];
        *temp = buf[2];
        return 0;
    }
    return 1;
}