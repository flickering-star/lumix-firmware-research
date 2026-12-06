/* Shared GX9 LUT publication primitive. An asynchronous import/selection must
 * not rewrite a table while either native channel reads it. Source metadata
 * and payload remain immutable for the lease. A reader verifies the epoch
 * after acquiring its reference; a writer never claims a current buffer.
 * The shared frame adapter uses this state. Menu publication is still gated.
 */
#include "gx9_lut_snapshot.h"

int gx9_lut_snapshot_acquire(struct gx9_lut_snapshot_state *s,struct gx9_lut_snapshot_lease *out) {
    u32 attempt,control,index,refs;
    if (!s || !out) return 0;
    for (attempt=0;attempt<8u;++attempt) {
        control=__atomic_load_n(&s->control,__ATOMIC_ACQUIRE);index=control&3u;
        if (index==GX9_LUT_SNAPSHOT_NONE) return 0;
        refs=__atomic_load_n(&s->leases[index],__ATOMIC_RELAXED);
        if (refs>=0x7ffffffeu) continue;
        if (!__atomic_compare_exchange_n(&s->leases[index],&refs,refs+1u,0,__ATOMIC_ACQUIRE,__ATOMIC_RELAXED)) continue;
        if (__atomic_load_n(&s->control,__ATOMIC_ACQUIRE)==control) {
            out->control=control;out->index=index;out->generation=s->generation[index];
            out->cell=s->cell[index];out->opacity=s->opacity[index];return 1;
        }
        __atomic_fetch_sub(&s->leases[index],1u,__ATOMIC_RELEASE);
    }
    return 0;
}

void gx9_lut_snapshot_release(struct gx9_lut_snapshot_state *s,u32 index) {
    if (s && index<3u) __atomic_fetch_sub(&s->leases[index],1u,__ATOMIC_RELEASE);
}

int gx9_lut_snapshot_begin(struct gx9_lut_snapshot_state *s,u32 *index) {
    u32 zero=0,i,current;
    if (!s || !index || !__atomic_compare_exchange_n(&s->writer_gate,&zero,1u,0,__ATOMIC_ACQUIRE,__ATOMIC_RELAXED)) return 0;
    current=__atomic_load_n(&s->control,__ATOMIC_ACQUIRE)&3u;
    for (i=0;i<3u;++i) {
        if (i==current) continue;
        zero=0;
        if (__atomic_compare_exchange_n(&s->leases[i],&zero,GX9_LUT_SNAPSHOT_WRITER,0,__ATOMIC_ACQUIRE,__ATOMIC_RELAXED)) {
            *index=i;return 1;
        }
    }
    __atomic_store_n(&s->writer_gate,0,__ATOMIC_RELEASE);return 0;
}

int gx9_lut_snapshot_commit(struct gx9_lut_snapshot_state *s,u32 index,u32 generation,u32 cell,u32 opacity) {
    u32 before;
    if (!s || index>=3u || !generation || cell>GX9_LUT_CELLS || opacity>100u || (!cell && opacity) ||
        __atomic_load_n(&s->writer_gate,__ATOMIC_RELAXED)!=1u ||
        __atomic_load_n(&s->leases[index],__ATOMIC_RELAXED)!=GX9_LUT_SNAPSHOT_WRITER) return 0;
    before=__atomic_load_n(&s->control,__ATOMIC_RELAXED);
    if ((before&3u)==index || (before>>2)==0x3fffffffu) return 0;
    s->generation[index]=generation;s->cell[index]=cell;s->opacity[index]=opacity;
    __atomic_store_n(&s->leases[index],0,__ATOMIC_RELEASE);
    __atomic_store_n(&s->control,(((before>>2)+1u)<<2)|index,__ATOMIC_RELEASE);
    /* Keep the writer gate until the caller finishes live context/menu
     * metadata. Readers can already lease the new immutable payload; another
     * writer must not reuse the shared I/O staging during that commit.
     */
    return 1;
}

void gx9_lut_snapshot_abort(struct gx9_lut_snapshot_state *s,u32 index) {
    if (!s || index>=3u || __atomic_load_n(&s->writer_gate,__ATOMIC_RELAXED)!=1u ||
        __atomic_load_n(&s->leases[index],__ATOMIC_RELAXED)!=GX9_LUT_SNAPSHOT_WRITER) return;
    __atomic_store_n(&s->leases[index],0,__ATOMIC_RELEASE);
    __atomic_store_n(&s->writer_gate,0,__ATOMIC_RELEASE);
}
