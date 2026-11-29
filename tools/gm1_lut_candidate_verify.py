"""Dispatch strict component verification for private GM1 LUT prototypes.

These manifests describe bounded component layers, not a flashable update.
Every verifier reconstructs all bytes against its exact verified parent.
"""
import json


def verify(path):
    manifest=json.loads(path.read_text())
    if manifest.get('stage')=='gm1-lut-23-camera-candidate':
        from gm1_lut_23_candidate import verify as verify_23
        return verify_23(path)
    if manifest.get('native_23_backend_only') or manifest.get('firmware_package_allowed') is False:
        raise ValueError('Incomplete GM1 23-cell research component cannot be packaged')
    stage=manifest['stage']
    if stage=='xpan-native-size-matrix':
        if manifest.get('model')!='gm1':
            raise ValueError('GM1 packaging requires the GM1 size matrix')
        from lumix_xpan_size_matrix_patch import verify as verifier
    elif stage=='xpan-native-child-menu-options':
        if manifest.get('model')!='gm1':
            raise ValueError('GM1 packaging requires the GM1 aspect component')
        from lumix_xpan_child_menu_patch import verify as verifier
    elif stage=='xpan-native-parent-menu-options':
        if manifest.get('model')!='gm1':
            raise ValueError('GM1 packaging requires the GM1 aspect component')
        from lumix_xpan_parent_menu_patch import verify as verifier
    elif stage=='xpan-visible-label-variants':
        if manifest.get('model')!='gm1':
            raise ValueError('GM1 packaging requires the GM1 aspect component')
        from lumix_xpan_visible_labels_patch import verify as verifier
    elif stage=='xpan-complete-language-catalog':
        if manifest.get('model')!='gm1':
            raise ValueError('GM1 packaging requires the GM1 aspect component')
        from lumix_xpan_languages_patch import verify as verifier
    elif stage=='xpan-native-labels':
        if manifest.get('model')!='gm1':
            raise ValueError('GM1 packaging requires the GM1 aspect component')
        from lumix_xpan_labels_patch import verify as verifier
    elif stage=='xpan-magnifier-dimensions':
        if manifest.get('model')!='gm1':
            raise ValueError('GM1 packaging requires the GM1 aspect component')
        from lumix_xpan_magnifier_patch import verify as verifier
    elif stage=='xpan-current-package-manifest':
        if manifest.get('model')!='gm1':
            raise ValueError('GM1 packaging requires the GM1 aspect component')
        from lumix_xpan_current_package_manifest import verify as verifier
    elif stage=='gm1-xpan-current-full-strength-lut':
        from gm1_xpan_current_lut_patch import verify as verifier
    elif stage=='xpan-af-selection-limits':
        if manifest.get('model')!='gm1':
            raise ValueError('GM1 packaging requires the GM1 aspect component')
        from lumix_xpan_af_limits_patch import verify as verifier
    elif stage=='gm1-lut-no-opacity-diagnostic':
        from gm1_lut_no_opacity import verify as verifier
    elif stage=='xpan-package-manifest':
        if manifest.get('model')!='gm1':
            raise ValueError('GM1 packaging requires the GM1 aspect component')
        from lumix_xpan_package_manifest import verify as verifier
    elif stage=='xpan-playback-ratio-bounds':
        if manifest.get('model')!='gm1':
            raise ValueError('GM1 packaging requires the GM1 aspect component')
        from lumix_xpan_playback_bounds_patch import verify as verifier
    elif stage=='recording-format-duration-overlay':
        from lumix_recording_format_limit import verify as verifier
    elif stage=='recording-duration-overlay':
        from lumix_recording_limit import verify as verifier
    elif stage=='unbound-color-core':
        from gm1_lut_color_core import verify as verifier
    elif stage=='unbound-native-memory-core':
        from gm1_lut_memory_core import verify as verifier
    elif stage=='unbound-parser-memory-color-core':
        from gm1_lut_parser_core import verify as verifier
    elif stage=='native-owned-ui-table-prototype':
        from gm1_lut_ui_tables import verify as verifier
    elif stage=='native-style-values-prototype':
        from gm1_lut_ui_values import verify as verifier
    elif stage=='native-opacity-controls-prototype':
        from gm1_lut_opacity_native import verify as verifier
    elif stage=='native-opacity-position-prototype':
        from gm1_lut_opacity_position import verify as verifier
    elif stage=='native-gui-resource-prototype':
        from gm1_lut_gui_resources import verify as verifier
    elif stage=='native-opacity-render-prototype':
        from gm1_lut_opacity_render import verify as verifier
    elif stage=='native-opacity-caption-prototype':
        from gm1_lut_opacity_caption import verify as verifier
    elif stage=='unbound-owned-record-prototype':
        from gm1_lut_record_apply import verify as verifier
    elif stage=='unbound-native-job-snapshot-prototype':
        from gm1_lut_job_snapshot import verify as verifier
    elif stage=='native-owned-request-pool-prototype':
        from gm1_lut_request_pool import verify as verifier
    elif stage=='native-owned-cell-requests-prototype':
        from gm1_lut_cell_requests import verify as verifier
    elif stage=='native-producer-snapshot-hooks-prototype':
        from gm1_lut_producer_hooks import verify as verifier
    elif stage=='native-dispatch-constructor-hooks-prototype':
        from gm1_lut_dispatch_hooks import verify as verifier
    elif stage=='native-selected-style-guard-prototype':
        from gm1_lut_style_guard import verify as verifier
    elif stage=='unbound-native-sd-clients-prototype':
        from gm1_lut_sd_clients import verify as verifier
    elif stage=='unbound-native-directory-records-prototype':
        from gm1_lut_directory_records import verify as verifier
    elif stage=='unbound-native-card-guard-prototype':
        from gm1_lut_card_guard import verify as verifier
    elif stage=='unbound-native-selected-scan-prototype':
        from gm1_lut_selected_scan import verify as verifier
    elif stage=='unbound-native-selected-import-prototype':
        from gm1_lut_selected_import import verify as verifier
    elif stage=='unbound-native-load-dialog-prototype':
        from gm1_lut_load_dialog import verify as verifier
    elif stage=='unbound-native-library-owner-prototype':
        from gm1_lut_library_owner import verify as verifier
    elif stage=='native-library-layout-prototype':
        from gm1_lut_library_layout import verify as verifier
    elif stage=='native-library-menu-prototype':
        from gm1_lut_library_menu import verify as verifier
    elif stage=='native-library-touch-prototype':
        from gm1_lut_library_touch import verify as verifier
    elif stage=='unbound-gm1-bank-nor-prototype':
        from gm1_lut_nor_contract import verify as verifier
    elif stage=='unbound-gm1-storage-codec-prototype':
        from gm1_lut_storage_codec import verify as verifier
    elif stage=='unbound-gm1-live-store-export-prototype':
        from gm1_lut_store_export import verify as verifier
    elif stage=='unbound-gm1-store-commit-prototype':
        from gm1_lut_store_commit import verify as verifier
    elif stage=='unbound-gm1-store-restore-prototype':
        from gm1_lut_store_restore import verify as verifier
    elif stage=='native-durable-library-prototype':
        from gm1_lut_durable_library import verify as verifier
    elif stage=='gm1-lut-language-policy-overlay':
        from gm1_lut_release_overlay import verify as verifier
    elif stage=='gm1-lut-stock-transport-overlay':
        from gm1_lut_stock_transport import verify as verifier
    elif stage=='gm1-lut-async-library-overlay':
        from gm1_lut_async_library import verify as verifier
    elif stage=='gm1-lut-restore-session-overlay':
        from gm1_lut_restore_session import verify as verifier
    elif stage=='gm1-lut-startup-restore-overlay':
        from gm1_lut_startup_restore import verify as verifier
    elif stage=='gm1-lut-packed-frames-overlay':
        from gm1_lut_packed_frames import verify as verifier
    elif stage=='gm1-lut-restore-readiness-overlay':
        from gm1_lut_restore_readiness import verify as verifier
    elif stage=='gm1-lut-persistent-opacity-prototype':
        from gm1_lut_persistent_opacity import verify as verifier
    elif stage=='gm1-lut-parity-ui-overlay':
        from gm1_lut_parity_ui import verify as verifier
    elif stage=='gm1-lut-combined-core-overlay':
        from gm1_lut_combined_core import verify as verifier
    elif stage=='gm1-lut-transient-list-overlay':
        from gm1_lut_transient_lists import verify as verifier
    elif stage=='gm1-lut-quick-grid-parity-overlay':
        from gm1_lut_quick_grid_parity import verify as verifier
    elif stage=='gm1-lut-address-ranges-overlay':
        from gm1_lut_address_ranges import verify as verifier
    elif stage=='gm1-lut-stock-tracking-parity-overlay':
        from gm1_lut_stock_tracking_parity import verify as verifier
    elif stage=='gm1-lut-main-menu-values-overlay':
        from gm1_lut_main_menu_values import verify as verifier
    elif stage=='gm1-lut-native-parent-overlay':
        from gm1_lut_native_parent import verify as verifier
    elif stage=='gm1-lut-main-menu-icon-size-overlay':
        from gm1_lut_main_menu_icon_size import verify as verifier
    elif stage=='gm1-lut-guard-only-overlay':
        from gm1_lut_guard_only import verify as verifier
    elif stage=='gm1-lut-inactive-backing-prototype':
        from gm1_lut_inactive_backing import verify as verifier
    elif stage=='gm1-lut-producer-trace-prototype':
        from gm1_lut_producer_trace import verify as verifier
    elif stage=='gm1-lut-pool10-backing-prototype':
        from gm1_lut_pool10_backing import verify as verifier
    elif stage=='gm1-lut-pool10-menu-prototype':
        from gm1_lut_pool10_menu import verify as verifier
    elif stage=='gm1-lut-dispatch-stack-repair':
        from gm1_lut_dispatch_hooks import verify_relinked as verifier
    elif stage=='gm1-lut-full-strength-title-only':
        from gm1_lut_title_only import verify as verifier
    elif stage=='gm1-lut-producer-stack-repair':
        from gm1_lut_producer_stack import verify_stack as verifier
    elif stage=='gm1-lut-exfat-overlay':
        from gm1_lut_exfat import verify as verifier
    else:
        raise ValueError('Unknown GM1 component stage: '+stage)
    return verifier(path)
