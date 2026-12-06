/* Port of research/gm5_lut_decimal_native.S's bounded decimal contract.
 * Signed Q16.16, nearest with halves away from zero, output untouched on
 * failure. Seventeen decimal places exactly contain every Q16 half threshold.
 * Seventeen binary digit steps avoid a soft64-bit divide or floating runtime.
 * Syntax is validated fully even when a large exponent will round to zero.
 */
#include "gx9_lut_text_parser.h"
typedef unsigned long long u64;

static int digit(char value) {return value>='0' && value<='9';}
int gx9_lut_decimal_q16(const char *token,u32 length,int *result) {
    const char *p=token,*end,*mantissa,*mantissa_end;
    u32 negative=0,dot=0,digits=0,before=0,nonzero=0xffffffffu;
    u32 whole=0,bits=0,value,i;
    int exponent=0,exponent_negative=0,position,index;
    u64 fraction=0,magnitude;
    if (!token || !result || ((u32)result&3u) || !length || length>1023u) return -1;
    end=token+length;
    if (*p=='+' || *p=='-') {negative=*p=='-';++p;}
    mantissa=p;
    while (p!=end && *p!='e' && *p!='E') {
        if (*p=='.') {if (dot) return -2;dot=1;before=digits;}
        else {
            if (!digit(*p)) return -2;
            if (*p!='0' && nonzero==0xffffffffu) nonzero=digits;
            ++digits;
        }
        ++p;
    }
    if (!digits) return -2;
    if (!dot) before=digits;
    mantissa_end=p;
    if (p!=end) {
        if (++p==end) return -2;
        if (*p=='+' || *p=='-') {exponent_negative=*p=='-';++p;}
        if (p==end) return -2;
        while (p!=end) {
            if (!digit(*p)) return -2;
            exponent=exponent*10+(*p++-'0');
            if (exponent>10000) exponent=10000;
        }
        if (exponent_negative) exponent=-exponent;
    }
    if (nonzero==0xffffffffu) {*result=0;return 0;}
    position=(int)before+exponent;
    if (position-(int)nonzero>5) return -3;
    /* Walk original immutable digits once. Positions before the decimal point
     * form at most five significant whole digits; the first17 after it suffice
     * for exact half-away Q16 rounding. Missing positions are decimal zeroes.
     */
    p=mantissa;index=0;
    for (i=0;i<(u32)(position>0?position:0);++i) {
        while (p!=mantissa_end && *p=='.') ++p;
        value=p!=mantissa_end?(u32)(*p++-'0'):0u;
        whole=whole*10u+value;++index;
        if (whole>32768u) return -3;
    }
    for (i=0;i<17u;++i) {
        int wanted=position+(int)i;
        value=0;
        if (wanted>=0 && wanted<(int)digits) {
            /* Integer digits, if any, have already advanced the cursor. */
            while (index<wanted) {if (*p++!='.') ++index;}
            while (p!=mantissa_end && *p=='.') ++p;
            value=(u32)(*p++-'0');++index;
        }
        fraction=fraction*10u+value;
    }
    for (i=0;i<17u;++i) {
        fraction<<=1;bits<<=1;
        if (fraction>=100000000000000000ull) {fraction-=100000000000000000ull;bits|=1u;}
    }
    magnitude=((u64)whole<<16)+((bits+1u)>>1);
    if (magnitude>(negative?0x80000000ull:0x7fffffffull)) return -3;
    *result=(int)(negative?0u-(u32)magnitude:(u32)magnitude);return 0;
}
