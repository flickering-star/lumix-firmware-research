/* Manual behavioral transcription of original GM1/GM5 duration helpers.
 * Model-specific addresses and image hashes are pinned by the native probe.
 * This is analysis/reference code, not injected code or a video-device model.
 * Names describe observed arithmetic; format labels/physical units require
 * separate camera evidence. All multiplications in the firmware are uint32.
 */
#include <stdint.h>

static int special_cadence(uint32_t model, uint32_t format)
{
    if (model == 1) {
        switch (format) {
        case 18: case 26: case 103: case 104: case 113: case 49: case 42: return 1;
        default: return 0;
        }
    }
    switch (format) {
    case 18: case 26: case 388: case 389: case 398: case 117: case 110: return 1;
    default: return 0;
    }
}

uint32_t recording_rate(uint32_t model, uint32_t rate, uint32_t format, uint32_t variant)
{
    static const uint32_t ordinary[8] = {60,50,30,24,15,12,8,24};
    if (rate < 8) return ordinary[rate];
    if (rate != 8) return 24;
    return format == (model == 1 ? 53u : 126u) ? (variant ? 100u : 120u) : (variant ? 200u : 240u);
}

uint32_t recording_scale(uint32_t model, uint32_t rate, uint32_t format, uint32_t variant)
{
    static const uint32_t ordinary[7] = {225000,187687,112500,90000,56250,45000,30000};
    if (rate < 7) return ordinary[rate];
    if (rate == 7) return special_cadence(model,format) || variant ? 11250u : 9000u;
    if (rate == 8) return format == (model == 1 ? 53u : 126u) ? 360000u : 720000u;
    return 90000;
}

uint32_t recording_offset(uint32_t model, uint32_t rate, uint32_t format)
{
    static const uint32_t ordinary[8] = {139500,111600,70000,72000,40000,30000,20000,5000};
    if (rate < 8) return ordinary[rate];
    if (rate == 8) return format == (model == 1 ? 53u : 126u) ? 216000u : 432000u;
    return 72000;
}

uint32_t recording_duration(uint32_t model, uint32_t rate, uint32_t format,
                            uint32_t variant, uint32_t extended)
{
    uint32_t low = model == 1 ? 40u : 107u;
    uint32_t high = model == 1 ? 80u : 359u;
    uint32_t duration = !extended && (int32_t)format >= (int32_t)low && (int32_t)format <= (int32_t)high ? 1799u : 47000u;
    if (rate == 3) return duration;
    if (rate == 7) return duration * (special_cadence(model,format) || variant ? 8u : 10u);
    uint32_t fps = recording_rate(model,rate,format,variant);
    if (rate == 8) return duration * (variant ? 25u : 30u) / fps;
    if (rate == 1) return duration * 23976u / (fps * 1000u);
    return duration * 24u / fps;
}

uint32_t recording_encoded_duration(uint32_t model, uint32_t rate, uint32_t format,
                                    uint32_t variant, uint32_t duration)
{
    return recording_scale(model,rate,format,variant) * duration + recording_offset(model,rate,format);
}

uint64_t recording_encoded_duration_wide(uint32_t model, uint32_t rate, uint32_t format,
                                         uint32_t variant, uint32_t duration)
{
    return (uint64_t)recording_scale(model,rate,format,variant) * duration + recording_offset(model,rate,format);
}
