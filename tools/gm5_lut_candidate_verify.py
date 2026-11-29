"""Choose the complete verifier for a layered private LUT candidate."""
import json
from pathlib import Path


def verify(path):
    path=Path(path)
    native=json.loads(path.read_text())
    if native.get('stage')=='gm5-lut-23-camera-candidate':
        from gm5_lut_23_candidate import verify as expanded_verify
        return expanded_verify(path)
    if native.get('native_23_backend_only') or native.get('firmware_package_allowed') is False:
        raise ValueError('This23-cell research layer has not completed final package review; packaging is disabled')
    if native.get('stage') in ('gm5-xpan-native-ratios-and-camera-source', 'gm5-xpan-released-language-root'):
        from gm5_xpan_display_package_review import verify as display_package_verify
        return display_package_verify(path)
    if native.get('stage')=='gm5-xpan-live-source-aspect':
        from gm5_xpan_live_source_patch import verify as live_verify
        return live_verify(path)
    if native.get('stage')=='gm5-xpan-display-width':
        from gm5_xpan_display_width_patch import verify as width_verify
        return width_verify(path)
    if native.get('stage')=='gm5-xpan-playback-fit':
        from gm5_xpan_playback_fit_patch import verify as fit_verify
        return fit_verify(path)
    if native.get('stage')=='gm5-xpan-geometry-consumers':
        from gm5_xpan_geometry_consumers_patch import verify as geometry_verify
        return geometry_verify(path)
    if native.get('stage')=='xpan-native-size-matrix':
        if native.get('model')!='gm5':
            raise ValueError('GM5 packaging requires the GM5 size matrix')
        from lumix_xpan_size_matrix_patch import verify as matrix_verify
        return matrix_verify(path)
    if native.get('stage')=='xpan-native-child-menu-options':
        if native.get('model')!='gm5':
            raise ValueError('GM5 packaging requires the GM5 aspect component')
        from lumix_xpan_child_menu_patch import verify as child_menu_verify
        return child_menu_verify(path)
    if native.get('stage')=='xpan-native-parent-menu-options':
        if native.get('model')!='gm5':
            raise ValueError('GM5 packaging requires the GM5 aspect component')
        from lumix_xpan_parent_menu_patch import verify as parent_menu_verify
        return parent_menu_verify(path)
    if native.get('stage')=='xpan-visible-label-variants':
        if native.get('model')!='gm5':
            raise ValueError('GM5 packaging requires the GM5 aspect component')
        from lumix_xpan_visible_labels_patch import verify as label_verify
        return label_verify(path)
    if native.get('stage')=='xpan-complete-language-catalog':
        if native.get('model')!='gm5':
            raise ValueError('GM5 packaging requires the GM5 aspect component')
        from lumix_xpan_languages_patch import verify as language_verify
        return language_verify(path)
    if native.get('stage')=='xpan-native-labels':
        if native.get('model')!='gm5':
            raise ValueError('GM5 packaging requires the GM5 aspect component')
        from lumix_xpan_labels_patch import verify as label_verify
        return label_verify(path)
    if native.get('stage')=='xpan-magnifier-dimensions':
        if native.get('model')!='gm5':
            raise ValueError('GM5 packaging requires the GM5 aspect component')
        from lumix_xpan_magnifier_patch import verify as magnifier_verify
        return magnifier_verify(path)
    if native.get('stage')=='xpan-current-package-manifest':
        if native.get('model')!='gm5':
            raise ValueError('GM5 packaging requires the GM5 aspect component')
        from lumix_xpan_current_package_manifest import verify as package_verify
        return package_verify(path)
    if native.get('stage')=='xpan-af-selection-limits':
        if native.get('model')!='gm5':
            raise ValueError('GM5 packaging requires the GM5 aspect component')
        from lumix_xpan_af_limits_patch import verify as aspect_verify
        return aspect_verify(path)
    if native.get('stage')=='xpan-package-manifest':
        if native.get('model')!='gm5':
            raise ValueError('GM5 packaging requires the GM5 aspect component')
        from lumix_xpan_package_manifest import verify as package_verify
        return package_verify(path)
    if native.get('stage')=='xpan-playback-ratio-bounds':
        if native.get('model')!='gm5':
            raise ValueError('GM5 packaging requires the GM5 aspect component')
        from lumix_xpan_playback_bounds_patch import verify as aspect_verify
        aspect_verify(path)
        return dict(passed=True,all_edits_reconstructed=True,
            working_lut_parent_preserved_outside_declared_aspect_changes=True,
            physical_aspect_or_full_camera_boot_verified=False)
    if native.get('stage')=='recording-format-duration-overlay':
        from lumix_recording_format_limit import verify as recording_verify
        return recording_verify(path)
    if native.get('stage')=='recording-duration-overlay':
        from lumix_recording_limit import verify as recording_verify
        return recording_verify(path)
    selected=native.get('candidate_layer')
    if selected=='notification-contract':
        from gm5_lut_notification_contract import verify as notification_verify
        return notification_verify(path)
    if selected in ('exfat-rpc-prototype', 'exfat-dialog'):
        import importlib
        return importlib.import_module({'exfat-rpc-prototype':'gm5_lut_exfat_rpc',
                                        'exfat-dialog':'gm5_lut_exfat_dialog'}[selected]).verify(path)
    if selected=='aspect-65':
        from gm5_aspect_geometry_patch import verify as aspect_verify
        aspect_verify(path)
        return dict(passed=True,all_edits_reconstructed=True,
                    working_lut_parent_preserved_outside_declared_aspect_changes=True,
                    physical_aspect_or_full_camera_boot_verified=False)
    if selected in ('touch-rows','pool-lifecycle','native-region','adjacent-manager'):
        import importlib
        return importlib.import_module({'touch-rows':'gm5_lut_touch_rows_native',
            'pool-lifecycle':'gm5_lut_pool_lifecycle_native',
            'native-region':'gm5_lut_native_region_native',
            'adjacent-manager':'gm5_lut_adjacent_manager_native'}[selected]).verify(path)
    for field,module in (
        ('touch_rows_parent','gm5_lut_touch_rows_native'),
        ('main_menu_values_parent','gm5_lut_main_menu_values_native'),
        ('library_touch_parent','gm5_lut_library_touch_native'),
        ('pool_lifecycle_parent','gm5_lut_pool_lifecycle_native'),
        ('presentation_parent','gm5_lut_presentation_native'),
        ('video_ram_parent','gm5_lut_video_ram_native'),
        ('startup_icon_parent','gm5_lut_startup_icon_native'),
        ('persistence_compat_parent','gm5_lut_persistence_compat_native'),
        ('menu_restore_parent','gm5_lut_menu_restore_native'),
        ('persistent_library_parent','gm5_lut_persistent_library_native'),
        ('quick_grid_parent','gm5_lut_quick_grid_native'),
        ('icon_resources_parent','gm5_lut_icon_resources_native'),
        ('library_interaction_parent','gm5_lut_library_interaction_native'),
        ('quick_labels_parent','gm5_lut_quick_labels_native'),
        ('feedback_parent','gm5_lut_feedback_native'),
        ('chroma_parent','gm5_lut_chroma_native'),
        ('quick_layout_parent','gm5_lut_quick_layout_native'),
        ('import_standard_parent','gm5_lut_import_standard_native'),
        ('native_ui_parent','gm5_lut_native_ui'),
        ('color_binding_parent','gm5_lut_color_binding_native'),
        ('import_debug_points','gm5_lut_import_debug_native')):
        if native.get(field):
            import importlib
            return importlib.import_module(module).verify(path)
    from gm5_lut_selected_import_native import verify as original_verify
    return original_verify(path)
