# GM5 LUT subsystem review sources

These are the chatbot-written native assembly sources for key LUT subsystems:
owned image-memory allocation and leases, table sampling/conversion, independent
processing frames, the queue adapter, saved-bank storage/restoration, sliders
and native list/touch handling. Firmware source and manufacturer bitmap/font
assets are not included.

The exact release is reproduced by `recipes/gm5-v11-luts.json` and
`python3 tools/run.py gm5_lut_package` from the repository root. The source files expose build-time branches and
symbolic bindings; they are review material, not a complete firmware build
system or a claim that compiling each file alone produces the installed
bytes. Some final integration choices, fixed addresses, trampolines and
resource changes are expressed by the guarded byte recipe. Preserve its
input/output hashes when reproducing the owner-tested package.

Updater 0.2.17 uses `gm5_lut_pool10_backing.S`: a 128 KiB child of the
original GM5 pool10 allocator, outside the ordinary movie pool. The previous
general image-manager backing was overwritten after recording. The owner
confirmed the replacement on the December 6 candidate. Model bindings,
parent/child validation and cleanup follow the working GM1/GM1S ownership
implementation; native allocator functions and settings layout are unchanged.

The recipe writes a 3072-byte session rather than the earlier 2560-byte
session; its tail owns the touch backup. Exported entry points retain
trampolines where needed. Earlier speculative pool/lifecycle/activation code
is excluded from this source selection and removed from the release image.

See [LUT behavior](../../../../docs/guides/luts.md),
[known issues](../../../../docs/guides/known-issues.md) and
[backup/recovery](../../../../docs/guides/backup-recovery.md).
