#ifndef __DHT11_H
#define __DHT11_H

#include "dht11.h"
#include "main.h"

uint8_t DHT11_ReadData(uint8_t *humi, uint8_t *temp);
void delay_us(uint32_t us);
static void DHT11_OUTPUT(void);
static void DHT11_INPUT(void);
static uint8_t DHT11_Check(void);
static uint8_t DHT11_ReadByte(void);
void DHT11_Init(void);



#endif