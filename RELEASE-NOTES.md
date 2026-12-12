Lumix Firmware Updater 0.2.19 adds the confirmed GM5 65:24 build and patch checkboxes.

- GM5: includes the confirmed crop, fast playback, labels, Quick Menu, AF movement and inset focus-magnifier work. The existing recording-stop repair and saved LUT banks are preserved.
- Patch checkboxes automatically include requirements. 65:24 requires LUT support and custom-update access. Unchecking a requirement removes dependent patches; no checked boxes selects stock restore.
- Each selection uses a complete hash-pinned recipe. All 24 checkbox combinations were checked; existing LUT-only, stock-restore and GX9 baked/plugin targets remain unchanged. Backup recognition includes the new GM5 build.
- GX9/GX7MK3 firmware 1.5 includes both working LUT deliveries. SD plugin is recommended. Switching profiles can briefly pause live view and is slightly slower than native styles.
- GM exFAT LUT import remains unavailable. The freezing experimental importer is excluded. GM1/GM1S 65:24 remains experimental and is not exposed in the app.

macOS Apple Silicon and Windows x64 packages include the same application source and patch catalog. Host assembly, catalog/delta checks and archive verification were performed. New desktop runtime tests and Windows execution were skipped; the Windows native runtime is the previously tested one.

All original project code is chatbot-written AI slop. Keep a complete same-body backup before firmware changes; recovery depends on surviving native startup/update code. Credits are included and available through ? Help.
