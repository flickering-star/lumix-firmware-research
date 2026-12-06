#ifndef GX9_LUT_TEXT_PARSER_H
#define GX9_LUT_TEXT_PARSER_H
#include "gx9_sd_boot_router.h"

/* ARM C port of the working GM5 VLT/CUBE stream parsers. Keep the same
 * header, row offsets and limits so conversion can use their format contract.
 * This is authored format handling; no qualified original GX9 CUBE/VLT parser
 * was found. I/O, allocation, native menu state and persistent writes are
 * deliberately supplied by the caller, never performed by this module.
 */
#define GX9_LUT_TEXT_VLT 0x31544c56u
#define GX9_LUT_TEXT_CUBE 0x31425543u
#define GX9_LUT_TEXT_VLT_BYTES 32768u
#define GX9_LUT_TEXT_CUBE_BYTES 524288u
#define GX9_LUT_TEXT_VLT_ROWS_OFFSET 1152u
#define GX9_LUT_TEXT_CUBE_ROWS_OFFSET 4096u

struct gx9_lut_text_parser {
    u32 magic,state,bytes,length,size,rows,expected,error,skip_lf,line_number;
    u32 cancel,close_status,reserved48,domains,reserved56,reserved60;
    int minimum[3],maximum[3];
    u32 metadata,style,reserved96,title,reserved104,continuations,bom,next_min,next_max,reserved124;
    char line[1024];
};
struct gx9_lut_text_metadata {u32 length;char value[64];u32 reserved[7];};
typedef char text_parser_line_offset[__builtin_offsetof(struct gx9_lut_text_parser,line)==128u?1:-1];
typedef char text_parser_common_bytes[sizeof(struct gx9_lut_text_parser)==1152u?1:-1];
typedef char text_parser_metadata_bytes[sizeof(struct gx9_lut_text_metadata)==96u?1:-1];

int gx9_lut_decimal_q16(const char *token,u32 length,int *result);
int gx9_lut_text_init(struct gx9_lut_text_parser *parser,u32 capacity,u32 format);
int gx9_lut_text_feed(struct gx9_lut_text_parser *parser,const u8 *bytes,u32 count);
int gx9_lut_text_finish(struct gx9_lut_text_parser *parser);
/* Same neutral Standard-only policy as GM5 conversion. Plain files require
 * explicit caller confirmation of Standard. No other tagged style is coerced.
 */
int gx9_lut_text_standard_policy(const struct gx9_lut_text_parser *parser,u32 explicit_standard);
#endif
