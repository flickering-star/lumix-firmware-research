# GX9 / GX7MK3 1.5 LUT sources

Authored LUT implementation and native-file plugin-loader sources used by the
baked19/plugin6 targets in updater 0.2.16. Baked and plugin deliveries share
LUT logic and differ in startup/storage policy. Prefer the plugin; read the
[current limits](../../../../docs/guides/known-issues.md) before installation.

The app is built directly with the hash-pinned deltas and matching PLG in
[its catalog](../../../../apps/lumix_updater/patches/gx9/catalog.json). These
sources and the [build/profile scripts](../../../scripts/patches) expose the
implementation and model bindings. Building native patches additionally needs
exact private original components, native toolchains and the pinned profile
inputs recorded by those scripts; this is not a complete Panasonic source tree.

No manufacturer firmware, camera key or full body backup is included.
[LumiMod references and other credits](../../../../CREDITS.md) retain their
scope and upstream terms. Native Reset and the tested target bytes are not
changed by this publication.
