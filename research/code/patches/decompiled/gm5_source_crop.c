#include "gm5_source_crop.h"

static int exceptional_source(uint32_t kind)
{
    return kind!=3 && kind!=6 && kind!=7;
}

void gm5_source_dimensions(unsigned aspect,uint32_t mode,
    struct gm5_source_context *c,struct gm5_picture_dimensions *out)
{
    static const uint32_t full[4][2] = {
        {4592,3448},{4592,3064},{4592,2584},{3424,3424}};
    static const uint32_t small[4][2] = {
        {1824,1368},{1824,1216},{1824,1024},{1712,1712}};
    uint32_t kind=c->mode_kind;
    if (c->video_selector==2 && kind==11 && exceptional_source(c->source_kind)) {
        out->width=4096;out->height=2160;return;
    }
    /* Original 7bd72f1e: three other predicates are literal-zero functions
     * in this build. A set latch produces one wide result and is cleared;
     * the mode/picture special case sets it again. */
    int special=(kind==1 || kind==4 || kind==7 || kind==16 || kind==19 || kind==22)
        && c->picture_id==0x0310;
    int wide=special || c->wide_latch!=0;
    c->wide_latch=(uint8_t)special;
    if (wide) {out->width=4480;out->height=2520;return;}
    if (c->video_selector==2 && (kind==9 || kind==10)
        && exceptional_source(c->source_kind)) {
        out->width=3840;out->height=2160;return;
    }
    if (c->full_source==1) {
        if (kind==5 || kind==6 || kind==7 || kind==8 || kind==12 || kind==13
            || kind==20 || kind==21 || kind==23 || kind==24 || kind==25) {
            out->width=1920;out->height=1080;
        } else {
            out->width=(kind==2 || kind==3 || kind==4 || kind==17 || kind==18)?1280:960;
            out->height=720;
        }
        return;
    }
    if (mode==13) {out->width=4592;out->height=2584;return;}
    if (aspect>3) aspect=0;
    const uint32_t *row=(mode==14?small:full)[aspect];
    out->width=row[0];out->height=row[1];
}

void gm5_source_rectangle(uint32_t picture_id,uint32_t geometry_mode,
    const struct gm5_source_context *c,struct gm5_source_rectangle *out)
{
    static const uint32_t dimensions[5][4][2] = {
        {{4592,3448},{4592,3064},{4592,2584},{3424,3424}},
        {{4592,3448},{4592,3448},{4592,3448},{4592,3448}},
        {{1824,1368},{1824,1216},{1824,1024},{1712,1712}},
        {{4096,2160},{4096,2160},{4096,2160},{4096,2160}},
        {{3840,2160},{3840,2160},{3840,2160},{3840,2160}}};
    unsigned mode=(uint16_t)geometry_mode,group;
    if (mode==5) {
        /* 7bd6f076(0) -> descriptor0 at7be2f71c, offsets46/48.
         * This branch skips the optional-extra block. */
        out->width=4644;out->height=3506;
    } else {
        if (mode==7) group=1;
        else if (mode==8) group=2;
        else group=(c->mode_kind==9 || c->mode_kind==10)
            && (c->submode==2 || c->guard!=0)?4:0;
        unsigned aspect=gm5_picture_aspect_index(picture_id);
        out->width=dimensions[group][aspect][0];
        out->height=dimensions[group][aspect][1];
        if (c->extra_enabled!=0) {
            out->width+=2u*c->extra_x;out->height+=2u*c->extra_y;
        }
    }
    /* All four words are initially copied, but the function then discards
     * table origin values. Treating the literal table as its output is wrong. */
    out->x=out->y=0;
}

static uint32_t even_round(uint32_t value)
{
    return (value+1u)&~UINT32_C(1);
}

static void crop(const struct gm5_crop_input *in,uint32_t base_w,uint32_t base_h,
    uint32_t w,uint32_t h,struct gm5_source_rectangle *out)
{
    /* The clamp branches reload the ORIGINAL width/height from the input,
     * even when the fixed variant has already scaled/rounded its working
     * pair. Using that rounded pair here produces a real two-pixel mismatch. */
    if (in->bound_width<w) {
        h=(in->bound_width*in->height)/in->width;w=in->bound_width;
    } else if (in->bound_height<h) {
        w=(in->bound_height*in->width)/in->height;h=in->bound_height;
    }
    out->x=even_round((base_w-w)/(2u*in->step_x));
    out->y=even_round((base_h-h)/(2u*in->step_y));
    out->width=even_round(w/in->step_x);
    out->height=even_round(h/in->step_y);
}

void gm5_crop_fixed(uint32_t mode,const struct gm5_crop_input *in,
    struct gm5_source_rectangle *out)
{
    uint32_t base_w=4592,base_h=3448,w=in->width,h=in->height;
    if (mode==5 || mode==6 || mode==7) {
        w=even_round((w*10u)/30u);h=even_round((h*10u)/30u);
        base_w=1530;base_h=1150;
    }
    crop(in,base_w,base_h,w,h,out);
}

void gm5_crop_local(const struct gm5_crop_input *in,struct gm5_source_rectangle *out)
{
    crop(in,in->bound_width,in->bound_height,in->width,in->height,out);
}
