/* Library row/caption adapters for the ORIGINAL GX9 list renderer.
 * GM5's working Library controller supplies the row/state/lifetime pattern.
 * Native GX9 converts filenames; no custom font painter, navigation loop,
 * character conversion, SD traversal, allocator or startup hook is added.
 */
#include "gx9_lut_library.h"
#include "gx9_lut_render.h"
#include "gx9_lut_library_controller.h"
typedef void *(*fill_fn)(void *,u32,u32);
typedef u32 (*wide_fn)(const char *,u16 *,u32,u16 *);

#define CELL(n) {n,4,1,0}
const struct gx9_lut_option gx9_lut_library_cells[GX9_LUT_CELLS+1u]={
    CELL(0),CELL(1),CELL(2),CELL(3),CELL(4),CELL(5),CELL(6),CELL(7),CELL(8),CELL(9),
    {0xffffu,0,0,0}
};
#undef CELL
int gx9_lut_library_files_prepare(const struct gx9_lut_directory *d,struct gx9_lut_library_files *files) {
    const struct gx9_native_directory_record *record;
    const char *name;
    u32 i,count,status=0;
    u16 written;
    if (!d || !files || ((u32)files&3u) || d->magic!=GX9_LUT_DIRECTORY_MAGIC ||
        __atomic_load_n(&d->phase,__ATOMIC_ACQUIRE)!=GX9_LUT_DIRECTORY_READY ||
        /* READY is published only after a successful scan AND close. The
         * full-name iterator retains A508 at its normal end even when it
         * returned files. Rejecting that nonempty result hid exFAT's list.
         * An SDK nonempty A508 never reaches READY without the full scan.
         */
        d->cursor || (d->native_status && d->native_status!=0xa508u) ||
        d->close_status || d->count>GX9_LUT_DIRECTORY_CAPACITY)
        return GX9_LUT_DIRECTORY_BAD;
    count=d->count;
    ((fill_fn)0x04177185u)(files,0,sizeof(*files));
    files->rows[0].identifier=0xffffu;
    for (i=0;i<count;++i) {
        record=gx9_lut_directory_record(d,i);name=gx9_lut_directory_name(record);
        if (!name) {status=0xa401u;break;}
        written=0xffffu;
        /* Original03ff37c0 takes a CHARACTER limit, not destination bytes.
         * It writes an additional UTF16 zero at that limit. Native filtered
         * names have at most62 ASCII characters;64 units cover data+zero.
         */
        status=((wide_fn)0x03ff37c1u)(name,files->names[i],GX9_LUT_LIBRARY_NAME_UNITS-1u,&written);
        if (status) break;
        if (!written || written>=GX9_LUT_LIBRARY_NAME_UNITS-1u || files->names[i][written]) {
            status=0xa409u;break;
        }
        files->rows[i].identifier=(u16)i;files->rows[i].state=4;files->rows[i].flags=1;
        files->captions[i].value=(u16)i;
        files->captions[i].resource=(u16)(GX9_LUT_LIBRARY_FILE_RESOURCE_FIRST+i);
        files->captions[i].native_flags=4;
        files->captions[i].native_auxiliary=0x049fc1a0u;
    }
    files->native_status=status;
    if (status) {files->rows[0].identifier=0xffffu;return GX9_LUT_DIRECTORY_IO;}
    files->rows[count].identifier=files->captions[count].value=0xffffu;
    __atomic_store_n(&files->count,count,__ATOMIC_RELEASE);
    return 0;
}

const u16 *gx9_lut_library_file_text(const struct gx9_lut_library_files *files,u32 resource) {
    u32 count,index=resource-GX9_LUT_LIBRARY_FILE_RESOURCE_FIRST;
    if (!files || index>=GX9_LUT_DIRECTORY_CAPACITY || files->native_status) return (void *)0;
    count=__atomic_load_n(&files->count,__ATOMIC_ACQUIRE);
    if (count>GX9_LUT_DIRECTORY_CAPACITY || index>=count || files->rows[count].identifier!=0xffffu)
        return (void *)0;
    return files->names[index];
}
