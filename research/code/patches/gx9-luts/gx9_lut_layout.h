#ifndef GX9_LUT_LAYOUT_H
#define GX9_LUT_LAYOUT_H
/* Unreleased authored reservation only. Original settings, calibration and
 * startup records keep their original addresses and sizes. The builder reads
 * these same literal constants when linking and constructing both deliveries.
 * Code and owned state are packed within the same original reservation. The
 * I/O buffer keeps2048 DMA bytes plus192 separately bounded metadata bytes.
 * One UTF16 name backing replaces the redundant ASCII context copy. Repacking
 * only these authored states leaves the original reservation extent intact.
 */
#ifndef GX9_LUT_IMAGE_ADDRESS
#define GX9_LUT_IMAGE_ADDRESS 0x04768900u
#endif
#define GX9_LUT_MENU_TOTAL 21u
#define GX9_LUT_MENU_COLUMNS 7u
#define GX9_LUT_MENU_ROWS 3u
#define GX9_LUT_STOCK_STYLES 11u
#define GX9_LUT_NATIVE_STYLE_ROWS 12u
#define GX9_LUT_CELLS 10u
/* Existing20KiB plugin load reservation. The LUT installer streams/copies
 * itself into the canonical sections and returns before normal UI startup;
 * no retained callback points into its retired load image. Baked delivery
 * does not invoke an SD installer. Reuse that SAME owned reservation for
 * the late directory/view workspace instead of mapping a live image pool.
 */
#define GX9_LUT_LIBRARY_WORKSPACE_ADDRESS 0x04773000u
#define GX9_LUT_LIBRARY_WORKSPACE_CAPACITY 0x5000u
#define GX9_LUT_CODE_BYTES 0x2600u
/* Late directory client uses previously unused space in the EXISTING resident
 * code page0475a000..0475b000. Its native loader/cache code and state stay put.
 * Both deliveries carry this same extra ELF section; no new RAM reservation.
 */
#define GX9_LUT_DIRECTORY_CODE_ADDRESS 0x0475a800u
#define GX9_LUT_DIRECTORY_CODE_BYTES 0x800u
/* Separately checked original-FF code window. Keep the earlier main/directory
 * bounds unchanged and exclude the intervening native pointer candidates.
 * Controller state uses unused space INSIDE the existing resident RW page.
 */
#define GX9_LUT_LIBRARY_CODE_ADDRESS 0x0476d800u
#define GX9_LUT_LIBRARY_CODE_BYTES 0x1800u
/* Independent original-FF code window for the GM5 parser/converter ARM port.
 * Static pointer/scatter/slice guards are separate from the existing sections.
 * No native code, settings or prior authored state is moved.
 */
#define GX9_LUT_IMPORT_CODE_ADDRESS 0x0475c000u
#define GX9_LUT_IMPORT_CODE_BYTES 0x2000u
/* Readonly vector assets/constants, followed by authored persistence code,
 * in original program padding after the existing installer workspace. Native
 * code and mutable state do not move. The builder checks the entire8KiB
 * extent against original pointers and the native storage/scatter inventory.
 */
#define GX9_LUT_ASSETS_ADDRESS 0x0477c000u
#define GX9_LUT_ASSETS_BYTES 0x2000u
#define GX9_LUT_LIBRARY_STATE_ADDRESS 0x0475ba00u
#define GX9_LUT_LIBRARY_STATE_BYTES 256u
#define GX9_LUT_SETUP_ROWS_ADDRESS 0x0475bb00u
#define GX9_LUT_SETUP_ROWS_BYTES 272u
#define GX9_LUT_LIBRARY_WORKER_OFFSET 144u
#define GX9_LUT_LIBRARY_WORKER_BYTES 112u
#define GX9_LUT_CONTEXT_OFFSET 0x2600u
#define GX9_LUT_UI_OFFSET 0x3fe0u
#define GX9_LUT_SNAPSHOT_OFFSET 0x4230u
#define GX9_LUT_RENDER_OFFSET 0x4268u
/* A32-byte Photo Style rollback snapshot fits the existing40-byte gap after
 * render state. No native or earlier authored state is relocated or enlarged.
 */
#define GX9_LUT_STYLE_SESSION_OFFSET 0x4318u
#define GX9_LUT_STYLE_SESSION_BYTES 32u
#define GX9_LUT_IO_OFFSET 0x4340u
#define GX9_LUT_IMAGE_BYTES 0x4c00u
#define GX9_LUT_IO_BYTES 2240u
#define GX9_LUT_CONTEXT_ADDRESS (GX9_LUT_IMAGE_ADDRESS+GX9_LUT_CONTEXT_OFFSET)
#define GX9_LUT_IO_ADDRESS (GX9_LUT_IMAGE_ADDRESS+GX9_LUT_IO_OFFSET)
#define GX9_LUT_UI_ADDRESS (GX9_LUT_IMAGE_ADDRESS+GX9_LUT_UI_OFFSET)
#define GX9_LUT_SNAPSHOT_ADDRESS (GX9_LUT_IMAGE_ADDRESS+GX9_LUT_SNAPSHOT_OFFSET)
#define GX9_LUT_RENDER_ADDRESS (GX9_LUT_IMAGE_ADDRESS+GX9_LUT_RENDER_OFFSET)
#define GX9_LUT_STYLE_SESSION_ADDRESS (GX9_LUT_IMAGE_ADDRESS+GX9_LUT_STYLE_SESSION_OFFSET)
#endif
