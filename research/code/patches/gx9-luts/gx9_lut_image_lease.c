/* GX9 1.5 native image-memory client, following GM5's owned lease pattern.
 * Public native allocate04230f2f gets/AddRefs a pool, constructs a child, then
 * drops the lookup reference. Child construction AddRefs the parent; child
 * destruction returns its descriptor but DOES NOT drop that parent reference.
 * Balance precisely that one reference on final exclusive close.
 * No allocator, pool initializer, alias arithmetic or page mapper is replaced.
 */
#include "gx9_lut_image_lease.h"
#define POOL 0x062ec8ccu
#define POOL_VTABLE 0x0467f6b0u
#define CHILD_VTABLE 0x0467f700u
#define OWNED 1u
#define FAILED 2u
#define BAD 0x20005u
#define BUSY 0x20006u
#define NO_MEMORY 0x20007u

struct image_pool {u32 vtable,references,kind,bus,capacity;};
struct image_child {u32 vtable,references;u8 retired,padding[3];u32 kind,bus,capacity,parent;};
struct image_span {u32 kind,bus,capacity;};
typedef char image_child_parent_offset[__builtin_offsetof(struct image_child,parent)==24u?1:-1];

static int context(void) {return !((u32 (*)(void))0x040e8619u)();}
static int valid(const struct gx9_lut_image_lease *lease) {
    const struct image_child *child=(const void *)lease->child;
    return lease->state==OWNED && lease->pool==POOL && child &&
        child->vtable==CHILD_VTABLE && child->parent==POOL &&
        ((const struct image_pool *)POOL)->vtable==POOL_VTABLE;
}
int gx9_lut_image_lease_close(struct gx9_lut_image_lease *lease) {
    u32 count;
    if (!lease || !context()) return BAD;
    if (!lease->child && !lease->pool) return 0;
    if (!valid(lease)) return BAD;
    if (((const struct image_child *)lease->child)->references!=1u) return BUSY;
    /* The private descriptor is never exposed to another native owner. Save
     * the parent before release: native free can immediately recycle child.
     * Calling Release twice after any result would drop an unowned reference.
     */
    count=((u32 (*)(void *))0x04230b03u)((void *)lease->child);
    lease->child=0;lease->cpu=0;lease->capacity=0;
    if (count) {lease->state=FAILED;lease->status=BUSY;return BUSY;}
    count=((u32 (*)(void *))0x042304c5u)((void *)lease->pool);
    lease->pool=0;lease->state=0;lease->status=(int)count<0?BAD:0;
    return (int)lease->status;
}
int gx9_lut_image_lease_open(struct gx9_lut_image_lease *lease,u32 bytes) {
    const struct image_pool *pool=(const void *)POOL;
    struct image_span span;
    u32 child,cpu,error=BAD;
    if (!lease || !bytes || bytes>0x100000u || !context()) return BAD;
    if (lease->child || lease->pool) return BUSY;
    /* This is a late client of an already initialized native pool. Never
     * recreate the pool or reserve its registered backing for the patch.
     */
    if (pool->vtable!=POOL_VTABLE || !pool->references || pool->kind!=1u ||
        pool->bus!=0x80400000u || pool->capacity!=0x07c00000u) return BAD;
    child=(u32)((void *(*)(u32,u32))0x04230f2fu)(1u,bytes);
    if (!child) return NO_MEMORY;
    lease->child=child;lease->pool=POOL;lease->requested=bytes;
    lease->cpu=lease->capacity=0;lease->state=OWNED;
    if (!valid(lease)) {lease->state=FAILED;lease->status=BAD;return BAD;}
    if (((u32 (*)(void *,struct image_span *))0x04230e3bu)((void *)child,&span) ||
        span.kind!=1u || span.capacity<bytes || span.bus<pool->bus ||
        span.capacity>pool->capacity || span.bus-pool->bus>pool->capacity-span.capacity)
        goto failed;
    /* Original application041e910c uses this native child mapping operation
     * before CPU access. Original filesystem clients use0410b128 to obtain
     * the CPU view; neither a bus address nor an authored alias formula is used.
     */
    if (((u32 (*)(void *))0x0423052bu)((void *)child)) goto failed;
    cpu=((u32 (*)(u32))0x0410b129u)(span.bus);
    if (!cpu || (cpu&3u) || cpu>0xffffffffu-span.capacity) goto failed;
    lease->bus=span.bus;lease->cpu=cpu;lease->capacity=span.capacity;
    lease->status=0;return 0;
failed:
    /* A failed map/query never exposes a CPU view. Keep ownership if the
     * native descriptor can no longer be released exclusively.
     */
    if (gx9_lut_image_lease_close(lease)) error=BUSY;
    lease->status=error;return (int)error;
}
