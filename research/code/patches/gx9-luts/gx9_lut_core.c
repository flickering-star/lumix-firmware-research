/* GX9 1.5 LUT application through its ORIGINAL dynamic-table loader/stager.
 * Authored implementation. GM six-bit bank/opacity behavior is the reference;
 * all GX9 entries, layouts and independent caches come from original1.5.
 * This is a development component, not a complete on-camera Library UI.
 */
#include "gx9_lut_calls.h"
#define INLINE static __attribute__((always_inline)) inline

/* One common CRC update routine serves library, settings and immutable binding
 * metadata. The caller supplies/finishes the conventionalffffffff state.
 */
u32 gx9_lut_crc32_update(u32 value,const u8 *bytes,u32 count) {
    u32 bit;
    while (count--) {
        value^=*bytes++;
        for (bit=0;bit<8u;++bit) value=(value>>1)^(0xedb88320u&((u32)0-(value&1u)));
    }
    return value;
}

INLINE u32 count(u32 bank) {
    return ((bank&4u)?4u:5u)*((bank&2u)?4u:5u)*((bank&1u)?4u:5u);
}
INLINE u32 le16(const u8 *p) {return (u32)p[0]|((u32)p[1]<<8);}
INLINE u32 anchor(u32 n) {return n==8u?63u:n*8u;}
INLINE int valid(const u8 *p) {
    u32 bank,n,i,at=0;
    for (bank=0;bank<8u;++bank) {
        n=count(bank);
        for (i=0;i<n;++i) if (p[at+i]>63u) return 0;
        at+=n;
        if (at&1u) {if (p[at]) return 0;++at;}
        for (i=0;i<n;++i) if (le16(p+at+2u*i)>4095u) return 0;
        at+=2u*n;
    }
    return at==GX9_LUT_PAYLOAD;
}
INLINE u32 mix(u32 plain,u32 value,u32 strength) {
    return (plain*(100u-strength)+value*strength+50u)/100u;
}
INLINE void expand(u16 *out,const u8 *p,u32 strength) {
    u32 bank,order,boundary,c0,c1,c2,n,first,pairs,index,at=0;
    for (bank=0;bank<8u;++bank) {
        n=count(bank);first=at;at+=n;if (at&1u) ++at;pairs=at;at+=n*2u;index=0;
        for (order=0;order<8u;++order) {
            boundary=(0x73561240u>>(order*4u))&7u;
            if (boundary&bank) continue;
            for (c0=(boundary&4u)?8u:((bank>>2)&1u);c0<((boundary&4u)?9u:8u);c0+=2u)
                for (c2=(boundary&2u)?8u:((bank>>1)&1u);c2<((boundary&2u)?9u:8u);c2+=2u)
                    for (c1=(boundary&1u)?8u:(bank&1u);c1<((boundary&1u)?9u:8u);c1+=2u) {
                        u32 word=le16(p+pairs+2u*index);
                        *out++=(u16)mix(anchor(c0),p[first+index],strength);
                        *out++=(u16)(mix(anchor(c1),word&63u,strength)|
                                     (mix(anchor(c2),word>>6,strength)<<6));
                        ++index;
                    }
        }
    }
}

int gx9_lut_payload_valid(const u8 *p) {return p && valid(p);}
int gx9_lut_expand(u16 *out,const u8 *p,u32 strength) {
    if (!out || !p || strength>100u || !valid(p)) return 0;
    expand(out,p,strength);return 1;
}

u32 gx9_lut_native_hook(void *request) {
    struct gx9_lut_context *c=(void *)GX9_LUT_CONTEXT_ADDRESS;
    struct gx9_lut_snapshot_state *state=(void *)GX9_LUT_SNAPSHOT_ADDRESS;
    struct gx9_lut_snapshot_lease lease;
    u8 *r=request;
    u32 index,channel,percent,key,old_id,old_flags,result,i;
    u8 old_stamp[8];
    const volatile u32 *cached_id=(void *)0x05ece76cu;
    const volatile u8 *cached_stamp=(void *)0x06359738u;
    /* This native ABI already loads/stores request words directly. Its
     * request and per-channel stamp are word aligned; bytewise decoding is
     * needed for file payloads, not these original native fields.
     */
    channel=*(const u32 *)r==1u?1u:0u;
    old_id=*(const u32 *)(r+8);
    if (c->magic!=GX9_LUT_MAGIC || c->profile!=GX9_SD_PLUGIN_PROFILE_15 ||
        __atomic_load_n(&c->suspended,__ATOMIC_RELAXED) ||
        ((const struct gx9_lut_ui_state *)GX9_LUT_UI_ADDRESS)->prepared!=1u ||
        (old_id!=1u && (old_id || ((r[4]&1u) && cached_id[channel]!=1u &&
            (cached_id[channel]!=7u || !c->channel_epoch[channel]))))) goto original;
    if (!((int (*)(struct gx9_lut_snapshot_state *,struct gx9_lut_snapshot_lease *))
            GX9_LUT_SNAPSHOT_ACQUIRE_ENTRY)(state,&lease)) goto original;
    index=lease.cell;percent=lease.opacity;
    if (!index || index>GX9_LUT_CELLS || !lease.generation || percent>100u || !percent) {
        ((void (*)(struct gx9_lut_snapshot_state *,u32))GX9_LUT_SNAPSHOT_RELEASE_ENTRY)(state,lease.index);
        goto original;
    }
    /* Native producer041c7e80 can leave ID0 AND flags0 for an ordinary
     * request: the stage is disabled, regardless of its cached table ID.
     * Adapt the complete request BEFORE0403e990 configures the native block.
     * Dynamic row7 specifies flags5/format0. The old late loader-only hook
     * could stage our banks after the block had already been disabled.
     * Enabled ID0 requests still require cached Standard/OUR dynamic table.
     * Explicit other styles and another owner's dynamic table pass through.
     * The epoch changes on every publication,
     * including reloading a file with an unchanged on-disk generation. Each
     * channel keeps its own native stamp; no menu/SD work runs on this path.
     */
    key=0x4c000000u|(percent<<16)|(index-1u);
    cached_stamp+=channel*8u;
    for (i=0;i<8u;++i) old_stamp[i]=r[0xb70u+i];
    if (c->channel_epoch[channel]!=lease.control || cached_id[channel]!=7u || cached_stamp[0]!=(u8)key ||
        cached_stamp[1]!=(u8)(key>>8) || cached_stamp[2]!=(u8)(key>>16) ||
        *(const volatile u32 *)(cached_stamp+4)!=(lease.control>>2)) {
        expand((u16 *)(r+12),c->payload[lease.index],percent);++c->cache_builds;
        /* The publication epoch is already part of the native compared stamp.
         * Its original loader detects that change and reloads the banks. Do
         * not reset the shared native cache to its empty sentinel before the
         * original control/staging transaction has even started.
         */
    } else ++c->cache_hits;
    ((void (*)(struct gx9_lut_snapshot_state *,u32))GX9_LUT_SNAPSHOT_RELEASE_ENTRY)(state,lease.index);
    old_flags=*(const u32 *)(r+4);
    *(u32 *)(r+4)=5u;*(u32 *)(r+8)=7u;
    *(u32 *)(r+0xb70)=key;*(u32 *)(r+0xb74)=lease.control>>2;
    result=((u32 (*)(void *))0x0403e991u)(r);
    c->channel_epoch[channel]=lease.control;
    *(u32 *)(r+4)=old_flags;*(u32 *)(r+8)=old_id;
    for (i=0;i<8u;++i) r[0xb70u+i]=old_stamp[i];
    return result;
original:
    /* Passing through a native table invalidates OUR ownership too. A native
     * dynamic stamp is opaque and may equal our bytes; equality alone must not
     * suppress a required reload when this channel returns to a custom LUT.
     */
    if (c->magic==GX9_LUT_MAGIC && c->profile==GX9_SD_PLUGIN_PROFILE_15) {
        u32 retained=old_id==0u && cached_id[channel]==7u && c->channel_epoch[channel];
        c->channel_epoch[channel]=0;
        /* ID0 would also retain OUR last dynamic table after deselection,
         * zero opacity or suspension. Ask the original loader for Standard
         * once in that owned case, then restore the caller's request word.
         * Another native/dynamic owner's cache is never rewritten here.
         */
        if (retained) {
            *(u32 *)(r+8)=1u;
            result=((u32 (*)(void *))0x0403e991u)(r);
            *(u32 *)(r+8)=old_id;
            return result;
        }
    }
    return ((u32 (*)(void *))0x0403e991u)(r);
}
