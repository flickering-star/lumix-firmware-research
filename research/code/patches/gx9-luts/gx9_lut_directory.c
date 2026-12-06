/* Native GX9 1.5 directory client, using the working GM5 client as reference.
 * Native services prepare the drive, format records, register cursors and
 * perform filesystem synchronization. The caller owns the output records. Custom
 * code filters returned LUT names and controls their publication/lifetime.
 * Both deliveries link this component in existing resident code slack. Its
 * late Library worker calls it; startup/frame hooks never call it.
 */
#include "gx9_lut_directory.h"
#define INLINE static __attribute__((always_inline)) inline
typedef u32 (*drive_get_fn)(u32,u32 *);
typedef u32 (*query_fn)(u32,const struct gx9_native_directory_query *,u32 *,
    struct gx9_native_directory_record *,u32 *,void *,u32 *);
typedef u32 (*close_fn)(u32,u32);
typedef void *(*fill_fn)(void *,u32,u32);

/* The compatibility query filters names to8.3 before its callback/record
 * formatter. Native unfiltered iteration has its OWN validation and volume
 * semaphore wrapper03ff04f2. Use it after a completed/closed SDK query
 * failed or found no LUTs. Keep the working alias route first, and never call a raw
 * sector reader or manipulate native locks in this client.
 */
__attribute__((noinline)) int gx9_lut_directory_full(struct gx9_lut_directory *d) {
    u32 entry[0x240u/4u],cursor,result=0;
    cursor=((u32 (*)(const char *))0x040ebf15u)("A:\\");
    if (!cursor) return GX9_LUT_DIRECTORY_IO;
    d->count=d->native_count=0;
    ((fill_fn)0x04177185u)(d->records,0,sizeof(d->records));
    while (d->native_count<GX9_LUT_DIRECTORY_CAPACITY) {
        if (__atomic_load_n(&d->cancel,__ATOMIC_ACQUIRE)) {result=(u32)GX9_LUT_DIRECTORY_CANCELLED;break;}
        d->native_status=((u32 (*)(u32,void *))0x03ff04f3u)(cursor,entry);
        if (d->native_status) {
            if (d->native_status!=0xa508u) result=(u32)GX9_LUT_DIRECTORY_IO;
            break;
        }
        ((void (*)(struct gx9_native_directory_record *,const void *))0x03f9bf9du)(
            &d->records[d->native_count],entry);
        if (gx9_lut_directory_kind(&d->records[d->native_count]))
            d->indices[d->count++]=(u16)d->native_count;
        ++d->native_count;
    }
    d->at_capacity=d->native_count==GX9_LUT_DIRECTORY_CAPACITY;
    /* This CRT close consumes its native directory object once. It is NOT
     * the SDK query cursor and must not enter SDK close/retry bookkeeping.
     */
    d->close_status=((u32 (*)(u32))0x040ebfd1u)(cursor);
    return d->close_status?GX9_LUT_DIRECTORY_CLOSE:(int)result;
}

INLINE int valid(const struct gx9_lut_directory *d) {
    return d && !((u32)d&3u) && d->magic==GX9_LUT_DIRECTORY_MAGIC;
}
INLINE int take(struct gx9_lut_directory *d) {
    return !__atomic_exchange_n(&d->gate,1u,__ATOMIC_ACQUIRE);
}
INLINE int give(struct gx9_lut_directory *d,int result) {
    __atomic_store_n(&d->gate,0u,__ATOMIC_RELEASE);return result;
}

static int close_cursor(struct gx9_lut_directory *d) {
    if (!d->cursor) {d->close_status=0;return 0;}
    /* Native applications pass the query's returned handle and cursor. Neither
     * is replaced with a raw volume pointer or a guessed internal object.
     */
    d->close_status=((close_fn)0x0417984bu)(d->owner,d->cursor);
    if (d->close_status) {d->phase=GX9_LUT_DIRECTORY_CLEANUP;return GX9_LUT_DIRECTORY_CLOSE;}
    d->cursor=0;return 0;
}

int gx9_lut_directory_init(struct gx9_lut_directory *d,u32 bytes) {
    if (!d || ((u32)d&3u) || bytes<sizeof(*d)) return GX9_LUT_DIRECTORY_BAD;
    if (d->magic==GX9_LUT_DIRECTORY_MAGIC &&
        (d->cursor || d->phase==GX9_LUT_DIRECTORY_QUERYING ||
         __atomic_load_n(&d->gate,__ATOMIC_ACQUIRE))) return GX9_LUT_DIRECTORY_BUSY;
    ((fill_fn)0x04177185u)(d,0,sizeof(*d));
    d->magic=GX9_LUT_DIRECTORY_MAGIC;return 0;
}

/* Native records already contain both an alias and a path. Prefer a complete
 * native root path, or the GM5-compatible short alias when no path was returned. This adds no lookup,
 * traversal or filename conversion: only a bounded candidate-name filter.
 * Native path[63] is an imposed terminator, so a full63-byte path is ambiguous
 * with truncation and cannot be used as an exact long filename.
 */
static const char *native_name(const struct gx9_native_directory_record *r,u32 *kind) {
    u32 source,i,n,c,capacity;
    const char *s,*end;
    *kind=0;
    if (!r || !r->size_low || r->size_high ||
        r->size_low>GX9_LUT_DIRECTORY_MAX_FILE || (r->attributes&0x18u)) return (void *)0;
    for (source=0;source<2u;++source) {
        /* A rejected/truncated path must not turn its twelve-byte display
         * prefix into a different filename. Fall back only if path is absent.
         */
        if (source && r->path[0]) break;
        s=source?r->alias:r->path;capacity=source?13u:64u;
        for (n=0;n<capacity && s[n];++n) {}
        if (!n || n==capacity || (!source && n==63u)) continue;
        /* The original CRT accepts A:\\ roots as well as the SDK's relative
         * root names. Keep an exact native root name; do not reject it merely
         * for retaining that drive prefix or fall back to a display alias.
         * Other drives/subdirectories still fail the root-only filter.
         */
        if (n>=3u && ((u8)s[0]|32u)=='a' && s[1]==':' && s[2]=='\\') {s+=2;n-=2u;}
        if (*s=='\\') {++s;--n;}
        if (!n || *s=='.' || s[n-1u]=='.' || s[n-1u]==' ') continue;
        for (i=0;i<n;++i) {
            c=(u8)s[i];
            if (c<32u || c>126u || c=='/' || c=='\\' || c==':' || c=='*' ||
                c=='?' || c=='"' || c=='<' || c=='>' || c=='|') break;
        }
        if (i!=n) continue;
        end=s+n;
        if (n>4u && end[-4]=='.') {
            if (((u8)end[-3]|32u)=='v' && ((u8)end[-2]|32u)=='l' && ((u8)end[-1]|32u)=='t') *kind=1;
            if (((u8)end[-3]|32u)=='c' && ((u8)end[-2]|32u)=='u' && ((u8)end[-1]|32u)=='b') *kind=2;
        }
        if (n>5u && end[-5]=='.' && ((u8)end[-4]|32u)=='c' &&
            ((u8)end[-3]|32u)=='u' && ((u8)end[-2]|32u)=='b' && ((u8)end[-1]|32u)=='e') *kind=2;
        if (*kind) return s;
    }
    return (void *)0;
}

u32 gx9_lut_directory_kind(const struct gx9_native_directory_record *r) {
    u32 kind;
    native_name(r,&kind);return kind;
}

const char *gx9_lut_directory_name(const struct gx9_native_directory_record *r) {
    u32 kind;
    return native_name(r,&kind);
}

int gx9_lut_directory_scan(struct gx9_lut_directory *d) {
    u32 i,status;
    int result;
    if (!valid(d)) return GX9_LUT_DIRECTORY_BAD;
    if (!take(d)) return GX9_LUT_DIRECTORY_BUSY;
    if (d->phase!=GX9_LUT_DIRECTORY_IDLE || d->cursor) return give(d,GX9_LUT_DIRECTORY_BUSY);
    if (__atomic_load_n(&d->cancel,__ATOMIC_ACQUIRE)) return give(d,GX9_LUT_DIRECTORY_CANCELLED);
    d->phase=GX9_LUT_DIRECTORY_QUERYING;d->count=0;d->native_count=0;d->at_capacity=0;
    d->native_status=d->close_status=d->owner=d->drive=0;
    d->native_status=((drive_get_fn)0x04179b29u)(0,&d->drive);
    if (!d->native_status && d->drive) {
        ((fill_fn)0x04177185u)(d->records,0,sizeof(d->records));
        d->query.path="\\*.*";d->query.flags=3;d->query.limit=GX9_LUT_DIRECTORY_CAPACITY;
        d->query.reserved=0;d->query.callback=0;d->query.userdata=0;
        d->native_status=((query_fn)0x041796d1u)(d->drive,&d->query,&d->owner,
            d->records,&d->native_count,0,&d->cursor);
    } else if (!d->native_status) d->native_status=0xa401u;
    status=d->native_status;
    result=close_cursor(d);
    if (result) return give(d,result);
    /* Original application04275062..5074 accepts A508 as an empty search.
     * Backend8 explicitly clears its returned count for that status. Retain
     * the raw status and accept only ZERO entries after successful close;
     * a nonempty A508 result remains an error rather than a partial list.
     */
    if ((status && !(status==0xa508u && !d->native_count)) ||
        d->native_count>GX9_LUT_DIRECTORY_CAPACITY) goto full;
    if (__atomic_load_n(&d->cancel,__ATOMIC_ACQUIRE)) {
        d->phase=GX9_LUT_DIRECTORY_ERROR;return give(d,GX9_LUT_DIRECTORY_CANCELLED);
    }
    /* A full native batch is not a claim that the whole directory was read. */
    d->at_capacity=d->native_count==GX9_LUT_DIRECTORY_CAPACITY;
    for (i=0;i<d->native_count;++i)
        if (gx9_lut_directory_kind(&d->records[i])) d->indices[d->count++]=(u16)i;
    if (!d->count) {
full:
        /* The SDK's filtered query may reject this filesystem/search. Its
         * cursor has already closed above. Discard partial records and use
         * the original unfiltered client, with its own validation/locking.
         * A close failure never reaches here and retains cleanup ownership.
         */
        result=gx9_lut_directory_full(d);
        if (result) {d->phase=GX9_LUT_DIRECTORY_ERROR;return give(d,result);}
    }
    __atomic_store_n(&d->phase,GX9_LUT_DIRECTORY_READY,__ATOMIC_RELEASE);
    return give(d,0);
}

int gx9_lut_directory_close(struct gx9_lut_directory *d) {
    int result;
    if (!valid(d)) return GX9_LUT_DIRECTORY_BAD;
    if (!take(d)) return GX9_LUT_DIRECTORY_BUSY;
    result=close_cursor(d);
    if (!result) {
        d->phase=GX9_LUT_DIRECTORY_IDLE;d->count=d->native_count=0;
        __atomic_store_n(&d->cancel,0u,__ATOMIC_RELEASE);
    }
    return give(d,result);
}

void gx9_lut_directory_request_cancel(struct gx9_lut_directory *d) {
    if (valid(d)) __atomic_store_n(&d->cancel,1u,__ATOMIC_RELEASE);
}

const struct gx9_native_directory_record *gx9_lut_directory_record(const struct gx9_lut_directory *d,u32 index) {
    if (!valid(d) || __atomic_load_n(&d->phase,__ATOMIC_ACQUIRE)!=GX9_LUT_DIRECTORY_READY ||
        d->cursor || d->native_count>GX9_LUT_DIRECTORY_CAPACITY ||
        d->count>d->native_count || index>=d->count || d->indices[index]>=d->native_count) return (void *)0;
    return &d->records[d->indices[index]];
}

int gx9_lut_directory_path(const struct gx9_lut_directory *d,u32 index,char *out,u32 bytes) {
    const struct gx9_native_directory_record *record=gx9_lut_directory_record(d,index);
    const char *name;
    u32 i,n,kind;
    if (!out || !bytes) return GX9_LUT_DIRECTORY_BAD;
    out[0]=0;name=native_name(record,&kind);
    if (!name) return GX9_LUT_DIRECTORY_BAD;
    for (n=0;name[n];++n) {}
    if (bytes<n+4u) return GX9_LUT_DIRECTORY_BAD;
    out[0]='A';out[1]=':';out[2]='\\';
    for (i=0;i<=n;++i) out[3u+i]=name[i];
    return 0;
}
