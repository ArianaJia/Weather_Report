#ifndef __GREENHOUSE_AI_H
#define __GREENHOUSE_AI_H

#include "main.h"
#include <stdint.h>

#define GH_WINDOW_SIZE  300

#define P_ALARM      0.80f
#define VPD_LOW_KPA  0.40f

typedef struct {
    int      class_id;
    float    confidence;
    float    prob[3];
    float    vpd;
    uint32_t inference_count;
} GH_AI_Result;

typedef struct {
    int         pred;
    const char *state;
    float       p_max;
    float       p[3];
    const char *led;
    int         fan;
    int         shade;
    int         buzzer;
} GH_Actuator;

void     GH_AI_Init(void);
int      GH_AI_ProcessSample(float temp_c, float humidity_pct, float uv_idx,
                             GH_AI_Result *out);
uint16_t GH_AI_GetWindowIndex(void);
uint8_t  GH_AI_IsWindowFull(void);

void GH_GetActuators(const GH_AI_Result *ai,
                     float t, float h, float uv, float vpd,
                     GH_Actuator *act);

#endif
