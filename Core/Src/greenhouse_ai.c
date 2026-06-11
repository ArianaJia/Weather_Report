#include "greenhouse_ai.h"
#include "green_house.h"
#include "green_house_data.h"
#include "scaler_params.h"
#include <string.h>
#include <math.h>

static ai_handle gh_network = AI_HANDLE_NULL;
AI_ALIGNED(32) static uint8_t  gh_activations[AI_GREEN_HOUSE_DATA_ACTIVATIONS_SIZE];
static float   gh_window[GH_WINDOW_SIZE][4];
static uint16_t gh_window_idx  = 0;
static uint8_t  gh_window_full = 0;
static uint32_t gh_inference_count = 0;

static float GH_CalcVPD(float temp_c, float humidity_pct)
{
    if (humidity_pct < 0.0f) humidity_pct = 0.0f;
    if (humidity_pct > 100.0f) humidity_pct = 100.0f;

    float svp = 0.6108f * expf(17.27f * temp_c / (temp_c + 237.3f));
    float avp = svp * (humidity_pct / 100.0f);
    float vpd = svp - avp;
    if (vpd < 0.0f) vpd = 0.0f;
    return vpd;
}

static void GH_Softmax(float *logits, float *probs, int n)
{
    float max_val = logits[0];
    float sum = 0.0f;
    int i;
    for (i = 1; i < n; i++) {
        if (logits[i] > max_val) max_val = logits[i];
    }
    for (i = 0; i < n; i++) {
        probs[i] = expf(logits[i] - max_val);
        sum += probs[i];
    }
    for (i = 0; i < n; i++) {
        probs[i] /= sum;
    }
}

static int GH_RunInference(GH_AI_Result *out)
{
    float ai_input[GH_INPUT_CHANNELS * GH_LOOKBACK_STEPS];
    float window_ordered[GH_WINDOW_SIZE][4];
    uint16_t i;

    for (i = 0; i < GH_WINDOW_SIZE; i++) {
        uint16_t src = (gh_window_idx + i) % GH_WINDOW_SIZE;
        window_ordered[i][0] = gh_window[src][0];
        window_ordered[i][1] = gh_window[src][1];
        window_ordered[i][2] = gh_window[src][2];
        window_ordered[i][3] = gh_window[src][3];
    }

    for (i = 0; i < GH_WINDOW_SIZE; i++) {
        float x[4] = {
            window_ordered[i][0],
            window_ordered[i][1],
            window_ordered[i][2],
            window_ordered[i][3]
        };
        gh_standardize_4(x);
        ai_input[0 * GH_LOOKBACK_STEPS + i] = x[0];
        ai_input[1 * GH_LOOKBACK_STEPS + i] = x[1];
        ai_input[2 * GH_LOOKBACK_STEPS + i] = x[2];
        ai_input[3 * GH_LOOKBACK_STEPS + i] = x[3];
    }

    ai_buffer *ai_in  = ai_green_house_inputs_get(gh_network, NULL);
    ai_buffer *ai_out = ai_green_house_outputs_get(gh_network, NULL);

    if (!ai_in || !ai_out) return 0;

    memcpy(ai_in->data, ai_input, AI_GREEN_HOUSE_IN_1_SIZE_BYTES);

    ai_i32 batch = ai_green_house_run(gh_network, ai_in, ai_out);
    if (batch <= 0) return 0;

    float logits[3];
    float probs[3];
    memcpy(logits, ai_out->data, sizeof(logits));
    GH_Softmax(logits, probs, 3);

    int pred_class = 0;
    float max_prob = probs[0];
    if (probs[1] > max_prob) { pred_class = 1; max_prob = probs[1]; }
    if (probs[2] > max_prob) { pred_class = 2; max_prob = probs[2]; }

    gh_inference_count++;

    out->class_id   = pred_class;
    out->confidence = max_prob;
    out->prob[0]    = probs[0];
    out->prob[1]    = probs[1];
    out->prob[2]    = probs[2];
    out->inference_count = gh_inference_count;

    return 1;
}

void GH_AI_Init(void)
{
    ai_error err;
    const ai_handle act_bufs[] = { gh_activations };

    err = ai_green_house_create_and_init(&gh_network, act_bufs, NULL);
    if (err.type != AI_ERROR_NONE) {
        Error_Handler();
    }
}

int GH_AI_ProcessSample(float temp_c, float humidity_pct, float uv_idx,
                        GH_AI_Result *out)
{
    float vpd = GH_CalcVPD(temp_c, humidity_pct);

    if (out) out->vpd = vpd;

    gh_window[gh_window_idx][0] = temp_c;
    gh_window[gh_window_idx][1] = humidity_pct;
    gh_window[gh_window_idx][2] = uv_idx;
    gh_window[gh_window_idx][3] = vpd;

    gh_window_idx++;
    if (gh_window_idx >= GH_WINDOW_SIZE) {
        gh_window_idx = 0;
        gh_window_full = 1;
    }

    if (gh_window_full && out) {
        return GH_RunInference(out);
    }
    return 0;
}

uint16_t GH_AI_GetWindowIndex(void)
{
    return gh_window_idx;
}

uint8_t GH_AI_IsWindowFull(void)
{
    return gh_window_full;
}

static const char *GH_CLASS_NAMES[] = {"Optimal", "HumidRisk", "DryHeatRisk"};

void GH_GetActuators(const GH_AI_Result *ai,
                     float t, float h, float uv, float vpd,
                     GH_Actuator *act)
{
    act->pred  = ai->class_id;
    act->state = GH_CLASS_NAMES[ai->class_id];
    act->p_max = ai->confidence;
    act->p[0]  = ai->prob[0];
    act->p[1]  = ai->prob[1];
    act->p[2]  = ai->prob[2];

    switch (ai->class_id) {
        case 0: act->led = "GREEN";  act->fan = 0; act->shade = 0; break;
        case 1: act->led = "YELLOW"; act->fan = 1; act->shade = 0; break;
        case 2: act->led = "RED";    act->fan = 1; act->shade = 1; break;
        default: act->led = "GREEN"; act->fan = 0; act->shade = 0; break;
    }

    if (h >= 88.0f || vpd <= VPD_LOW_KPA) {
        act->fan = 1;
    }
    if (t >= 34.0f || uv >= 10.0f || vpd >= 2.0f) {
        act->fan   = 1;
        act->shade = 1;
    }

    act->buzzer = (ai->class_id != 0 && ai->confidence >= P_ALARM) ? 1 : 0;
}
