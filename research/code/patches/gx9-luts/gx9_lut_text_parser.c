/* C port of the working GM5 stream/header/UTF8 modules, not a new grammar:
 * gm5_lut_vlt_native.S, gm5_lut_cube_text_native.S and cube_utf8_native.S.
 * Same128-byte header,1024-byte line, VLT16-bit rows@1152 and CubeQ16@4096.
 * No allocator, low-level filesystem, startup hook or live-cell mutation.
 */
#include "gx9_lut_text_parser.h"

static int space(char c) {return c==' ' || c=='\t';}
static int exact(const char *a,const char *b) {
    while (*a && *a==*b) {++a;++b;}
    return *a==*b;
}
static const char *keyword(const char *line,const char *name) {
    while (*name && *line==*name) {++line;++name;}
    if (*name || (*line && !space(*line))) return (void *)0;
    while (space(*line)) ++line;
    return line;
}
static int fail(struct gx9_lut_text_parser *p,int error) {
    p->error=(u32)error;p->state=3u;return error;
}
static struct gx9_lut_text_metadata *metadata(struct gx9_lut_text_parser *p,u32 index) {
    return (void *)((u8 *)p+1152u+index*96u);
}
static int triple(const char *line,int out[3],u32 integer) {
    const char *start;u32 i,length,value;
    for (i=0;i<3u;++i) {
        start=line;while (*line && !space(*line)) ++line;length=(u32)(line-start);
        if (!length) return -6;
        if (integer) {
            value=0;
            while (start!=line) {
                if (*start<'0' || *start>'9') return -6;
                value=value*10u+(u32)(*start++-'0');
                if (value>4095u) return -6;
            }
            out[i]=(int)value;
        } else if (gx9_lut_decimal_q16(start,length,&out[i])) return -6;
        while (space(*line)) ++line;
    }
    return *line?-6:0;
}
static int quoted(const char *line) {
    if (*line++!='"') return 0;
    while (*line && *line!='"') ++line;
    return *line=='"' && !line[1];
}

static int vlt_line(struct gx9_lut_text_parser *p,char *line) {
    static const char source[]="# source vlt file \"";
    u32 i;int values[3];u16 *row;
    if (p->size<4u) {
        if (p->size==0u && !exact(line,"# panasonic vlt file version 1.0")) return -4;
        if (p->size==1u) {
            for (i=0;source[i];++i) if (!line[i] || source[i]!=line[i]) return -4;
            /* The prefix includes the opening quote; scan the matching end. */
            while (line[i] && line[i]!='"') ++i;
            if (line[i]!='"' || line[i+1u]) return -4;
        }
        if (p->size==2u && !exact(line,"LUT_3D_SIZE 17")) return -4;
        if (p->size==3u && *line) return -4;
        ++p->size;return 0;
    }
    if (!*line) return 0;
    if (p->rows>=4913u) return -5;
    if (triple(line,values,1)) return -6;
    row=(void *)((u8 *)p+1152u+p->rows*6u);
    for (i=0;i<3u;++i) row[i]=(u16)values[i];
    ++p->rows;return 0;
}
static int cube_line(struct gx9_lut_text_parser *p,char *line,char *end) {
    static const char * const tags[5]={"#LUMIXPHOTOSTYLE","#GRAINEFFECT","#COLORNOISE","#SHARPNESS","#NOISEREDUCTION"};
    const char *value,*tag;int values[3];u32 i,j,size=0,which;int *row;
    if (!*line) return 0;
    if (*line=='#') {
        for (i=0;i<5u;++i) if ((value=keyword(line,tags[i]))) {
            tag=tags[i];j=0;while (tag[j]) ++j;
            /* Preserve GM5's canonical metadata: raw column0, no trailing
             * whitespace, exactly one separator, TITLE first, unique tag.
             */
            if (line!=p->line || end!=p->line+p->length || line[j]!=' ' || value!=line+j+1u ||
                p->rows || (p->metadata&(1u<<i))) return -10;
            j=0;
            while (value[j]) {
                if ((u8)value[j]<33u || (u8)value[j]>126u || j>=63u) return -10;
                metadata(p,i)->value[j]=value[j];++j;
            }
            if (!j) return -10;
            metadata(p,i)->value[j]=0;metadata(p,i)->length=j;p->metadata|=1u<<i;
            if (!i) p->style=exact(value,"STD")?1u:2u;
            return 0;
        }
        return 0;
    }
    if ((value=keyword(line,"TITLE"))) {
        if (p->rows || p->title || !quoted(value)) return -4;
        p->title=1;return 0;
    }
    if ((value=keyword(line,"LUT_3D_SIZE"))) {
        if (p->size || !*value) return -4;
        while (*value) {
            if (*value<'0' || *value>'9') return -4;
            size=size*10u+(u32)(*value++-'0');if (size>33u) return -4;
        }
        if (size<2u) return -4;
        p->size=size;p->expected=size*size*size;return 0;
    }
    value=keyword(line,"DOMAIN_MIN");which=1;
    if (!value) {value=keyword(line,"DOMAIN_MAX");which=2;}
    if (value) {
        if (p->rows || (p->domains&which)) return -4;
        if (triple(value,values,0)) return -6;
        for (i=0;i<3u;++i) (which==1u?p->minimum:p->maximum)[i]=values[i];
        p->domains|=which;return 0;
    }
    if (!p->size) return -4;
    if (p->rows>=p->expected) return -5;
    if (triple(line,values,0)) return -6;
    row=(void *)((u8 *)p+4096u+p->rows*12u);
    for (i=0;i<3u;++i) row[i]=values[i];
    ++p->rows;return 0;
}
static int line(struct gx9_lut_text_parser *p) {
    char *first=p->line,*end=first+p->length;
    ++p->line_number;
    while (first!=end && space(*first)) ++first;
    while (end!=first && space(end[-1])) --end;
    *end=0;
    return p->magic==GX9_LUT_TEXT_VLT?vlt_line(p,first):cube_line(p,first,end);
}

/* Same split-BOM and Unicode scalar checks as the GM5 UTF8 helper. Return1
 * skips BOM bytes; UTF8 in comments/titles remains raw bytes in the line.
 */
static int utf8(struct gx9_lut_text_parser *p,u32 byte) {
    if (p->bytes==1u && byte==0xefu) {p->bom=1;return 1;}
    if (p->bom) {
        if ((p->bom==1u && byte!=0xbbu) || (p->bom==2u && byte!=0xbfu)) return -3;
        p->bom=p->bom==1u?2u:0u;return 1;
    }
    if (p->continuations) {
        if (byte<p->next_min || byte>p->next_max) return -3;
        --p->continuations;p->next_min=0x80u;p->next_max=0xbfu;return 0;
    }
    if (byte<0x80u) return 0;
    if (byte<0xc2u || byte>0xf4u) return -3;
    p->next_min=0x80u;p->next_max=0xbfu;
    p->continuations=byte<=0xdfu?1u:byte<=0xefu?2u:3u;
    if (byte==0xe0u) p->next_min=0xa0u;
    if (byte==0xedu) p->next_max=0x9fu;
    if (byte==0xf0u) p->next_min=0x90u;
    if (byte==0xf4u) p->next_max=0x8fu;
    return 0;
}
static int valid(const struct gx9_lut_text_parser *p) {
    return p && !((u32)p&3u) && (p->magic==GX9_LUT_TEXT_VLT || p->magic==GX9_LUT_TEXT_CUBE);
}
int gx9_lut_text_init(struct gx9_lut_text_parser *p,u32 capacity,u32 format) {
    u32 bytes,i;
    if (!p || ((u32)p&3u) || (format!=GX9_LUT_TEXT_VLT && format!=GX9_LUT_TEXT_CUBE)) return -1;
    bytes=format==GX9_LUT_TEXT_VLT?GX9_LUT_TEXT_VLT_BYTES:GX9_LUT_TEXT_CUBE_BYTES;
    if (capacity<bytes) return -1;
    ((void *(*)(void *,u32,u32))0x04177185u)(p,0,bytes);
    p->magic=format;p->state=1;
    if (format==GX9_LUT_TEXT_CUBE) for (i=0;i<3u;++i) p->maximum[i]=65536;
    return 0;
}
int gx9_lut_text_feed(struct gx9_lut_text_parser *p,const u8 *bytes,u32 count) {
    u32 i,byte;int error;
    if (!valid(p) || count>4096u || (count && !bytes)) return -1;
    if (p->state!=1u) return p->state==3u?(int)p->error:-2;
    if (p->bytes>0x800000u-count) return fail(p,-7);
    for (i=0;i<count;++i) {
        if (__atomic_load_n(&p->cancel,__ATOMIC_RELAXED)) return fail(p,-12);
        byte=bytes[i];++p->bytes;
        if (p->magic==GX9_LUT_TEXT_CUBE) {
            error=utf8(p,byte);if (error<0) return fail(p,error);if (error) continue;
        }
        if (p->skip_lf) {p->skip_lf=0;if (byte==10u) continue;}
        if (byte==13u || byte==10u) {
            if (byte==13u) p->skip_lf=1;
            if ((error=line(p))) return fail(p,error);
            p->length=0;continue;
        }
        if ((byte<32u && byte!=9u) || (p->magic==GX9_LUT_TEXT_VLT && byte>126u)) return fail(p,-3);
        if (p->length>=1023u) return fail(p,-8);
        p->line[p->length++]=(char)byte;
    }
    return 0;
}
int gx9_lut_text_finish(struct gx9_lut_text_parser *p) {
    u32 i;int error;
    if (!valid(p)) return -1;
    if (p->state==3u) return (int)p->error;
    if (p->state==2u) return 0;
    if (p->state!=1u) return -1;
    if (__atomic_load_n(&p->cancel,__ATOMIC_RELAXED)) return fail(p,-12);
    if (p->length && (error=line(p))) return fail(p,error);
    p->length=0;
    if (p->magic==GX9_LUT_TEXT_VLT) {
        if (p->size!=4u || p->rows!=4913u) return fail(p,-5);
    } else {
        if (p->continuations || p->bom) return fail(p,-3);
        if (p->size<2u || p->size>33u || p->rows!=p->expected) return fail(p,-5);
        for (i=0;i<3u;++i) if (p->minimum[i]>=p->maximum[i]) return fail(p,-11);
    }
    p->state=2;return 0;
}
int gx9_lut_text_standard_policy(const struct gx9_lut_text_parser *p,u32 explicit_standard) {
    const struct gx9_lut_text_metadata *record;u32 i;
    if (!valid(p) || p->state!=2u || explicit_standard>1u) return -1;
    if (p->magic==GX9_LUT_TEXT_VLT) return explicit_standard?0:-4;
    if (p->metadata&~31u) return -5;
    if (p->metadata&1u) {
        if (p->style!=1u) return -4;
        record=(const void *)((const u8 *)p+1152u);
        if (!record->length || record->length>63u || record->value[record->length] || !exact(record->value,"STD")) return -5;
    } else if (p->style || !explicit_standard) return p->style?-5:-4;
    for (i=1;i<5u;++i) if (p->metadata&(1u<<i)) {
        record=(const void *)((const u8 *)p+1152u+i*96u);
        if (!record->length || record->length>63u || record->value[record->length]) return -5;
        if (i<=2u && exact(record->value,"OFF")) continue;
        if (i==1u && exact(record->value,"L0")) continue;
        if (i>=3u && (exact(record->value,"0") || exact(record->value,"L50"))) continue;
        return -5;
    }
    return 0;
}
