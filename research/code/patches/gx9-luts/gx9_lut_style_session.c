/* Native GX9 Photo Style snapshot/cancel/close remain the UI authority.
 * Their17x8B tuning copy cannot include custom LUT settings. Working GM5's
 * parent-backup/cancel pattern is the reference for this small RAM extension.
 * Custom native-shadow writes are deferred until native close, so Cancel
 * never needs a second copy or speculative overwrite of the USER tail.
 */
#include "gx9_lut_calls.h"
#include "gx9_lut_style_session.h"
#include "gx9_lut_persistence.h"
#define CONTEXT ((const struct gx9_lut_context *)GX9_LUT_CONTEXT_ADDRESS)
#define UI ((const struct gx9_lut_ui_state *)GX9_LUT_UI_ADDRESS)

int gx9_lut_style_session_active(void) {
    return __atomic_load_n(&GX9_LUT_STYLE_SESSION->valid,__ATOMIC_ACQUIRE)==1u;
}

void gx9_lut_style_session_discard(void) {
    __atomic_store_n(&GX9_LUT_STYLE_SESSION->valid,0u,__ATOMIC_RELEASE);
}

void gx9_lut_style_session_begin(void) {
    __atomic_store_n(&GX9_LUT_STYLE_SESSION->valid,0u,__ATOMIC_RELAXED);
    if (!UI->native_bindings_published || !gx9_lut_ready()) return;
    gx9_lut_settings_capture(&GX9_LUT_STYLE_SESSION->saved);
    gx9_lut_tuning_snapshot(0u);
    __atomic_store_n(&GX9_LUT_STYLE_SESSION->valid,1u,__ATOMIC_RELEASE);
}

void gx9_lut_style_session_cancel(void) {
    const struct gx9_lut_settings_record *saved=&GX9_LUT_STYLE_SESSION->saved;
    if (!gx9_lut_style_session_active()) return;
    if (saved->generation==CONTEXT->generation && saved->library_crc==CONTEXT->library_crc) {
        (void)gx9_lut_settings_restore_record(saved,1u);
        gx9_lut_tuning_snapshot(1u);gx9_lut_tuning_apply();
    } else
        /* An import completing after dismissal may replace the library.
         * Never restore selection/opacities belonging to an older identity.
         */
        (void)gx9_lut_select(0);
    gx9_lut_style_session_discard();
}

void gx9_lut_style_session_finish(void) {
    if (!gx9_lut_style_session_active()) return;
    gx9_lut_style_session_discard();
    gx9_lut_settings_save();
}
