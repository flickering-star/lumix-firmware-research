/* Port the WORKING GM5 sampler/converter contract; retain GX9 native color
 * conversion04239899. No new matrix replaces that original operation.
 * Reference: gm5_lut_sample_math_native.S, sample_rgb_native.S, convert_native.S
 * and gx9_lut_pack.py. This is import-time authored math, not an ISP parity
 * claim or new per-frame path. No allocation, I/O, hooks or cell publication.
 */
#include "gx9_lut_text_convert.h"
typedef unsigned long long u64;
typedef long long s64;

struct axis {u32 lower,weight;};
static u32 divide_ratio(u64 numerator,u32 denominator) {
    /* GM5 uses its native64/32 divide instruction. This ARM port needs only
     * the bounded0..32*65536 quotient;22 binary digits retain exact rounding
     * without a floating runtime or an unqualified external division ABI.
     */
    u32 quotient=0,mask;u64 term=(u64)denominator<<21;
    for (mask=1u<<21;mask;mask>>=1) {
        if (numerator>=term) {numerator-=term;quotient|=mask;}
        term>>=1;
    }
    return quotient;
}
static struct axis coordinate(const struct gx9_lut_text_parser *p,u32 channel,u32 byte) {
    struct axis result;u32 code,maximum,span,offset;
    if (p->magic==GX9_LUT_TEXT_VLT) {
        code=(byte*4095u+127u)/255u;
        result.lower=code>=3840u?15u:code/256u;
        result.weight=code>=3840u?((code-3840u)*65536u+127u)/255u:(code&255u)*256u;
        return result;
    }
    maximum=p->size-1u;code=(byte*65536u+127u)/255u;
    if ((int)code<=p->minimum[channel]) return (struct axis){0,0};
    if ((int)code>=p->maximum[channel]) return (struct axis){maximum-1u,65536u};
    span=(u32)p->maximum[channel]-(u32)p->minimum[channel];
    offset=code-(u32)p->minimum[channel];
    code=divide_ratio((u64)offset*(maximum<<16)+(span>>1),span);
    result.lower=code>>16;result.weight=code&65535u;
    return result.lower>=maximum?(struct axis){maximum-1u,65536u}:result;
}
static int interpolate(int a,int b,u32 weight) {
    s64 value=(s64)a*(65536u-weight)+(s64)b*weight;
    return value<0?-(int)((-value+32768)>>16):(int)((value+32768)>>16);
}
static int sample(const struct gx9_lut_text_parser *p,const u8 input[3],u8 output[3]) {
    struct axis axes[3];int values[8][3];u32 i,corner,component,size,at,axis;
    for (i=0;i<3u;++i) axes[i]=coordinate(p,i,input[i]);
    size=p->magic==GX9_LUT_TEXT_VLT?17u:p->size;
    for (corner=0;corner<8u;++corner) {
        at=((axes[2].lower+((corner>>2)&1u))*size+axes[1].lower+((corner>>1)&1u))*size+
            axes[0].lower+(corner&1u);
        for (component=0;component<3u;++component) {
            if (p->magic==GX9_LUT_TEXT_VLT) {
                u32 v=((const u16 *)((const u8 *)p+1152u))[at*3u+component];
                if (v>4095u) return -3;
                values[corner][component]=(int)((v*65536u+2047u)/4095u);
            } else values[corner][component]=((const int *)((const u8 *)p+4096u))[at*3u+component];
        }
    }
    for (axis=0;axis<3u;++axis)
        for (i=0;i<(4u>>axis);++i)
            for (component=0;component<3u;++component)
                values[i][component]=interpolate(values[i*2u][component],values[i*2u+1u][component],axes[axis].weight);
    for (component=0;component<3u;++component) {
        int v=values[0][component];
        output[component]=v<=0?0u:v>=65536?255u:(u8)(((u32)v*255u+32768u)>>16);
    }
    return 0;
}
static u32 clip(int value) {return value<0?0u:value>255?255u:(u32)value;}
static u8 anchor(u32 index) {return index==8u?255u:(u8)(index*32u);}
int gx9_lut_text_convert(const struct gx9_lut_text_parser *p,u8 *payload,u32 capacity,u32 explicit_standard) {
    static const u16 counts[8]={125,100,100,80,100,80,80,64};
    static const u8 boundaries[8]={0,4,2,1,6,5,3,7};
    u32 span,source,out,bank,first=0,packed,entry,boundary,c0,c1,c2,lo[3],hi[3],i,n;
    u8 input[3],rgb[3],converted[3];int error;
    if (!p || !payload || ((u32)p&3u) || ((u32)payload&1u) || capacity<GX9_LUT_PAYLOAD ||
        p->state!=2u || (p->magic!=GX9_LUT_TEXT_VLT && p->magic!=GX9_LUT_TEXT_CUBE)) return -1;
    span=p->magic==GX9_LUT_TEXT_VLT?GX9_LUT_TEXT_VLT_BYTES:GX9_LUT_TEXT_CUBE_BYTES;
    source=(u32)p;out=(u32)payload;
    if (source>0xffffffffu-span || out>0xffffffffu-GX9_LUT_PAYLOAD ||
        (source<out+GX9_LUT_PAYLOAD && out<source+span)) return -1;
    if (p->magic==GX9_LUT_TEXT_VLT) {if (p->size!=4u || p->rows!=4913u) return -2;}
    else {
        if (p->size<2u || p->size>33u || p->rows!=p->size*p->size*p->size || p->rows!=p->expected) return -2;
        for (i=0;i<3u;++i) if (p->minimum[i]>=p->maximum[i]) return -2;
    }
    error=gx9_lut_text_standard_policy(p,explicit_standard);if (error) return error;
    for (bank=0;bank<8u;++bank) {
        packed=(first+counts[bank]+1u)&~1u;
        if ((first+counts[bank])&1u) payload[first+counts[bank]]=0;
        entry=0;
        for (n=0;n<8u;++n) {
            boundary=boundaries[n];if (boundary&bank) continue;
            for (i=0;i<3u;++i) {
                /* bank_grid() in the working GM5 implementation iterates
                 * c0,c2,c1 but returns c0,c1,c2. Consequently the bank bits
                 * for the returned axes are4,1,2, NOT4,2,1.
                 */
                u32 bit=i?i:4u;
                lo[i]=(boundary&bit)?8u:((bank&bit)?1u:0u);
                hi[i]=(boundary&bit)?9u:8u;
            }
            /* Native GM5/GX9 banks: c1 fastest, then c2, then c0; endpoint
             * planes follow the original separate boundary ordering.
             */
            for (c0=lo[0];c0<hi[0];c0+=2u)
                for (c2=lo[2];c2<hi[2];c2+=2u)
                    for (c1=lo[1];c1<hi[1];c1+=2u) {
                        if (__atomic_load_n(&p->cancel,__ATOMIC_RELAXED)) return -12;
                        /* Hardware axes are Y,Cr,Cb, as in the corrected
                         * GM5 converter. The original software helper takes
                         * Y,Cb,Cr; exchange axes at that boundary only.
                         */
                        input[0]=anchor(c0);input[1]=(u8)(anchor(c2)-128u);input[2]=(u8)(anchor(c1)-128u);
                        ((void (*)(const u8 *,u8 *))0x04239899u)(input,rgb);
                        if (sample(p,rgb,converted)) return -3;
                        i=clip((306*converted[0]+601*converted[1]+117*converted[2]+512)>>10)>>2;
                        if (entry>=counts[bank]) return -2;
                        payload[first+entry]=(u8)i;
                        /* Native packed low6=Cr, high6=Cb. Matching both
                         * axes and output order avoids the cyan/yellow bug.
                         */
                        i=clip((512*converted[0]-429*converted[1]-83*converted[2]+131584)>>10)>>2;
                        i|=(clip((-173*converted[0]-339*converted[1]+512*converted[2]+131584)>>10)>>2)<<6;
                        payload[packed+entry*2u]=(u8)i;payload[packed+entry*2u+1u]=(u8)(i>>8);++entry;
                    }
        }
        if (entry!=counts[bank]) return -2;
        first=packed+counts[bank]*2u;
    }
    return first==GX9_LUT_PAYLOAD?0:-2;
}
