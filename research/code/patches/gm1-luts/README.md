# GM1 LUT review sources

These chatbot-written assembly sources show native pool10 ownership,
independent processing jobs, queue/producer wrappers, persistence and
list/touch handling. They are authored patch code, not Panasonic source or a
decompilation of the entire firmware.

The current [component recipe](../../../../recipes/gm1-v11-luts.json) and
[app catalog](../../../../apps/lumix_updater/patches/gm1/catalog.json) identify
the released target. It includes Opacity and the
[ShawnMayer blend cache](opacity-cache/README.md). Older full-strength-only
routines in this source selection describe an earlier implementation; they
do not replace the current recipe/catalog.

The final producer wrapper is `gm1_lut_producer_stack.S`. Its metadata remains
inside its allocated stack frame through native Post and interrupt handling.
The dispatcher uses the same principle. Retained LUT data is a native pool10
child; original video-buffer sizes and allocator instructions are unchanged.
The released selection contains no exFAT overlay or new SD scan at startup.

These are selected subsystem sources, not a standalone firmware build system.
Integration choices, guarded bytes, resource edits and shared conversion/store
code are also expressed by recipes and deltas. Compiling every assembly file
individually does not reproduce the installed image.

See [LUT behavior](../../../../docs/guides/luts.md),
[known issues](../../../../docs/guides/known-issues.md) and
[backup/recovery](../../../../docs/guides/backup-recovery.md).
