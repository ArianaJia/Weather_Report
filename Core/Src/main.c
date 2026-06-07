/* USER CODE BEGIN Header */
/**
  ******************************************************************************
  * @file           : main.c
  * @brief          : Main program body
  ******************************************************************************
  * @attention
  *
  * Copyright (c) 2026 STMicroelectronics.
  * All rights reserved.
  *
  * This software is licensed under terms that can be found in the LICENSE file
  * in the root directory of this software component.
  * If no LICENSE file comes with this software, it is provided AS-IS.
  *
  ******************************************************************************
  */
/* USER CODE END Header */
/* Includes ------------------------------------------------------------------*/
#include "main.h"
#include "adc.h"
#include "usart.h"
#include "gpio.h"

/* Private includes ----------------------------------------------------------*/
/* USER CODE BEGIN Includes */
#include "dht11.h"
#include "uv_sensor.h"
#include "greenhouse_ai.h"
#include <stdio.h>
#include <string.h>
/* USER CODE END Includes */

/* Private typedef -----------------------------------------------------------*/
/* USER CODE BEGIN PTD */

/* USER CODE END PTD */

/* Private define ------------------------------------------------------------*/
/* USER CODE BEGIN PD */
#define GH_INTERVAL_MS    1000
/* USER CODE END PD */

/* Private macro -------------------------------------------------------------*/
/* USER CODE BEGIN PM */

/* USER CODE END PM */

/* Private variables ---------------------------------------------------------*/

/* USER CODE BEGIN PV */
uint8_t humidity = 0;
uint8_t humidity_dec = 0;
uint8_t temperature = 0;
uint8_t temperature_dec = 0;
float uv_index = 0.0f;
float uv_voltage = 0.0f;
/* USER CODE END PV */

/* Private function prototypes -----------------------------------------------*/
void SystemClock_Config(void);
/* USER CODE BEGIN PFP */

/* USER CODE END PFP */

/* Private user code ---------------------------------------------------------*/
/* USER CODE BEGIN 0 */

/* USER CODE END 0 */

/**
  * @brief  The application entry point.
  * @retval int
  */
int main(void)
{

  /* USER CODE BEGIN 1 */

  /* USER CODE END 1 */

  /* MCU Configuration--------------------------------------------------------*/

  /* Reset of all peripherals, Initializes the Flash interface and the Systick. */
  HAL_Init();

  /* USER CODE BEGIN Init */

  /* USER CODE END Init */

  /* Configure the system clock */
  SystemClock_Config();

  /* USER CODE BEGIN SysInit */

  /* USER CODE END SysInit */

  /* Initialize all configured peripherals */
  MX_GPIO_Init();
  MX_ADC1_Init();
  MX_USART1_UART_Init();
  MX_USART2_UART_Init();
  /* USER CODE BEGIN 2 */
  DHT11_Init();
  HAL_GPIO_WritePin(LED1_GPIO_Port, LED1_Pin, GPIO_PIN_SET);
  HAL_GPIO_WritePin(LED2_GPIO_Port, LED2_Pin, GPIO_PIN_SET);

  HAL_UART_Transmit(&huart2, (uint8_t*)"System Started\r\n", 16, 100);
  GH_AI_Init();
  HAL_UART_Transmit(&huart2, (uint8_t*)"AI Ready\r\n", 10, 100);
  HAL_UART_Transmit(&huart1, (uint8_t*)"AI Ready\r\n", 10, 100);
  /* USER CODE END 2 */

  /* Infinite loop */
  /* USER CODE BEGIN WHILE */
  while (1)
  {
    char buf[256];
    float temp_f = 0.0f;
    float humi_f = 0.0f;
    int sensor_ok = 0;

    uv_index   = UV_GetIndex();
    uv_voltage = uv_index / 10.0f;

    if (DHT11_ReadData(&humidity, &humidity_dec, &temperature, &temperature_dec) == 0) {
        temp_f = (float)temperature + (float)temperature_dec * 0.1f;
        humi_f = (float)humidity + (float)humidity_dec * 0.1f;
        sensor_ok = 1;
    }

    if (sensor_ok) {
        GH_AI_Result result;
        int inferred = GH_AI_ProcessSample(temp_f, humi_f, uv_index, &result);
        uint16_t w_idx = GH_AI_GetWindowIndex();

        int idx_x10 = (int)(uv_index   * 10.0f + 0.5f);
        int v_x1000 = (int)(uv_voltage * 1000.0f + 0.5f);

        int len = snprintf(buf, sizeof(buf),
            "[%4u/%u] T:%d.%d H:%d.%d UV:%d.%d (%d.%03dV)\r\n",
            w_idx, GH_WINDOW_SIZE,
            temperature, temperature_dec, humidity, humidity_dec,
            idx_x10 / 10, idx_x10 % 10,
            v_x1000 / 1000, v_x1000 % 1000);
        HAL_UART_Transmit(&huart2, (uint8_t*)buf, len, 100);

        if (inferred) {
            const char *class_names[] = {"Optimal", "HumidRisk", "DryHeatRisk"};
            char out_buf[200];

            int conf_int = (int)(result.confidence * 1000.0f + 0.5f);
            int p0_int   = (int)(result.prob[0]    * 1000.0f + 0.5f);
            int p1_int   = (int)(result.prob[1]    * 1000.0f + 0.5f);
            int p2_int   = (int)(result.prob[2]    * 1000.0f + 0.5f);

            len = snprintf(out_buf, sizeof(out_buf),
                "[INF#%lu] class=%d(%s) conf=%d.%03d "
                "P0=%d.%03d P1=%d.%03d P2=%d.%03d\r\n",
                result.inference_count, result.class_id,
                class_names[result.class_id],
                conf_int / 1000, conf_int % 1000,
                p0_int   / 1000, p0_int   % 1000,
                p1_int   / 1000, p1_int   % 1000,
                p2_int   / 1000, p2_int   % 1000);
            HAL_UART_Transmit(&huart1, (uint8_t*)out_buf, len, 100);
        }
    } else {
        int idx_x10 = (int)(uv_index   * 10.0f + 0.5f);
        int v_x1000 = (int)(uv_voltage * 1000.0f + 0.5f);
        snprintf(buf, sizeof(buf),
            "DHT11 fail UV:%d.%d (%d.%03dV)\r\n",
            idx_x10 / 10, idx_x10 % 10,
            v_x1000 / 1000, v_x1000 % 1000);
        HAL_UART_Transmit(&huart2, (uint8_t*)buf, strlen(buf), 100);
    }

    HAL_GPIO_TogglePin(LED1_GPIO_Port, LED1_Pin);
    HAL_Delay(GH_INTERVAL_MS);
    /* USER CODE END WHILE */

    /* USER CODE BEGIN 3 */
  }
  /* USER CODE END 3 */
}

/**
  * @brief System Clock Configuration
  * @retval None
  */
void SystemClock_Config(void)
{
  RCC_OscInitTypeDef RCC_OscInitStruct = {0};
  RCC_ClkInitTypeDef RCC_ClkInitStruct = {0};

  /** Configure the main internal regulator output voltage
  */
  __HAL_RCC_PWR_CLK_ENABLE();
  __HAL_PWR_VOLTAGESCALING_CONFIG(PWR_REGULATOR_VOLTAGE_SCALE1);

  /** Initializes the RCC Oscillators according to the specified parameters
  * in the RCC_OscInitTypeDef structure.
  */
  RCC_OscInitStruct.OscillatorType = RCC_OSCILLATORTYPE_HSE;
  RCC_OscInitStruct.HSEState = RCC_HSE_ON;
  RCC_OscInitStruct.PLL.PLLState = RCC_PLL_ON;
  RCC_OscInitStruct.PLL.PLLSource = RCC_PLLSOURCE_HSE;
  RCC_OscInitStruct.PLL.PLLM = 4;
  RCC_OscInitStruct.PLL.PLLN = 168;
  RCC_OscInitStruct.PLL.PLLP = RCC_PLLP_DIV2;
  RCC_OscInitStruct.PLL.PLLQ = 4;
  if (HAL_RCC_OscConfig(&RCC_OscInitStruct) != HAL_OK)
  {
    Error_Handler();
  }

  /** Initializes the CPU, AHB and APB buses clocks
  */
  RCC_ClkInitStruct.ClockType = RCC_CLOCKTYPE_HCLK|RCC_CLOCKTYPE_SYSCLK
                              |RCC_CLOCKTYPE_PCLK1|RCC_CLOCKTYPE_PCLK2;
  RCC_ClkInitStruct.SYSCLKSource = RCC_SYSCLKSOURCE_PLLCLK;
  RCC_ClkInitStruct.AHBCLKDivider = RCC_SYSCLK_DIV1;
  RCC_ClkInitStruct.APB1CLKDivider = RCC_HCLK_DIV4;
  RCC_ClkInitStruct.APB2CLKDivider = RCC_HCLK_DIV2;

  if (HAL_RCC_ClockConfig(&RCC_ClkInitStruct, FLASH_LATENCY_5) != HAL_OK)
  {
    Error_Handler();
  }
}

/* USER CODE BEGIN 4 */

/* USER CODE END 4 */

/**
  * @brief  This function is executed in case of error occurrence.
  * @retval None
  */
void Error_Handler(void)
{
  /* USER CODE BEGIN Error_Handler_Debug */
  /* User can add his own implementation to report the HAL error return state */
  __disable_irq();
  while (1)
  {
  }
  /* USER CODE END Error_Handler_Debug */
}
#ifdef USE_FULL_ASSERT
/**
  * @brief  Reports the name of the source file and the source line number
  *         where the assert_param error has occurred.
  * @param  file: pointer to the source file name
  * @param  line: assert_param error line source number
  * @retval None
  */
void assert_failed(uint8_t *file, uint32_t line)
{
  /* USER CODE BEGIN 6 */
  /* User can add his own implementation to report the file name and line number,
     ex: printf("Wrong parameters value: file %s on line %d\r\n", file, line) */
  /* USER CODE END 6 */
}
#endif /* USE_FULL_ASSERT */
