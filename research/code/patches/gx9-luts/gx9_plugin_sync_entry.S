/* Adapt the plugin API's(cookie,address,bytes) call to the resident two-
 * argument cache callback. Explicit builder address; no camera default.
 */
#ifndef GX9_PLUGIN_CODE_SYNC_ENTRY
#error GX9_PLUGIN_CODE_SYNC_ENTRY must be supplied by the resident builder
#endif
.syntax unified
.arch armv7-a
.thumb
.text
.global gx9_plugin_sync_entry
.type gx9_plugin_sync_entry,%function
.thumb_func
gx9_plugin_sync_entry:
    mov r0,r1
    mov r1,r2
    ldr.w pc,.Lsync
    .balign 4
.Lsync: .word GX9_PLUGIN_CODE_SYNC_ENTRY
.size gx9_plugin_sync_entry,.-gx9_plugin_sync_entry
