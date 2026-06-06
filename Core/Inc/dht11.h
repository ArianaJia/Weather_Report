#ifndef __DHT11_H
#define __DHT11_H

#include "main.h"

uint8_t DHT11_ReadData(uint8_t *humi, uint8_t *hum_dec, uint8_t *temp, uint8_t *tem_dec);
void delay_us(uint32_t us);
void DHT11_OUTPUT(void);
void DHT11_INPUT(void);
uint8_t DHT11_Check(void);
uint8_t DHT11_ReadByte(void);
void DHT11_Init(void);



#endif