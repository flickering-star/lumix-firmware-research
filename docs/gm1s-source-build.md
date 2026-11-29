# GM1S ten-cell source inputs

The released app implementation is in `apps/lumix_updater/`, including its
codec bridge, model profiles, AHX/BIN/UPD packagers, backup verification,
WinUSB helper and patch deltas. `CREDITS.md` is the single source of the in-app
Help credits. Build with `tools/lumix_updater_bundle.py` on the target platform;
`--skip-checks` packages without executing runtime or GUI checks.

GM1S authoring starts with `tools/gm1s_lut10_profile.py` and the adjacent
`gm1s_lut10_*` binding, component, table, hook-plan and image builders. The
final corrections are `gm1s_lut10_library_fix.py` and
`gm1s_lut_pool10_backing.py`; `lumix_updater_gm1s_*_assets.py` creates the app
deltas. The supporting Python and assembly sources are included with these
builders. Some shared research helpers retain historical GM1/GM5 approaches;
they are dependencies, not additional released firmware choices. Only the app
catalog selects release targets. No 23-cell or new GM5 cache target is offered.

Reproducing authoring requires private original firmware, prior build reports,
and diagnostic captures at the builder's declared paths. Those inputs are not
published. The desktop workflow itself reconstructs firmware from the user's
verified same-body backup (GM1S) or approved official/backup input (GM1/GM5).
No GM1S official update download is used. The released GM1S main component is
`b3fccad779a98fcee66f73e75d30ab2ad1157f126f8313d2a29ef6b13bb6991a`.
