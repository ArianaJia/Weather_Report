#ifndef __GREENHOUSE_AI_H
#define __GREENHOUSE_AI_H

#include "main.h"
#include <stdint.h>

#define GH_WINDOW_SIZE  300

typedef struct {
    int      class_id;
    float    confidence;
    float    prob[3];
    uint32_t inference_count;
} GH_AI_Result;

void     GH_AI_Init(void);
int      GH_AI_ProcessSample(float temp_c, float humidity_pct, float uv_idx,
                             GH_AI_Result *out);
uint16_t GH_AI_GetWindowIndex(void);
uint8_t  GH_AI_IsWindowFull(void);

#endif
