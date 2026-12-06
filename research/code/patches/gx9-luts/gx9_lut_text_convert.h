#ifndef GX9_LUT_TEXT_CONVERT_H
#define GX9_LUT_TEXT_CONVERT_H
#include "gx9_lut_text_parser.h"
#include "gx9_lut_core.h"
/* Import-time only. Same authored GM5 fixed-point sampling/output contract;
 * GX9's ORIGINAL signed-chroma converter supplies RGB input. Output is one
 * pointer-free2188-byte native payload in disjoint, unpublished staging.
 * Failure leaves partial staging to discard, never an installed LUT cell.
 */
int gx9_lut_text_convert(const struct gx9_lut_text_parser *parser,u8 *payload,
    u32 capacity,u32 explicit_standard);
#endif
