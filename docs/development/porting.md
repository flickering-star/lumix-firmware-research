# Porting to another model or build

Reuse native functionality first, then an established implementation on a
related camera. A matching UI, displayed version or USB PID is not evidence
that addresses, layouts or core ownership match.

## Establish the target

Obtain an exact official input or complete verified same-body backup. Identify
component geometry, CPU mappings, internal revisions, settings/fixed banks,
policy semantics and native update ranges. Preserve identity/calibration and
retain a stock restore tied to the starting profile. For GM1S there is no
reviewed official update source; use its own verified backup.

Locate required services in the target image and verify original bytes,
calling conventions, ownership and lifetimes. Add a separate profile with
complete fingerprints rather than a revision bypass. The [model index](../models/README.md)
records known layout differences.

## Patch boundaries

Keep changes within reviewed component/code/storage extents. Do not relocate
settings records or edit shared native methods to force a UI layout. A cold
startup or recording transition can reuse RAM that appeared free during a
single menu test. GM1, GM1S and GM5 need their own backing/pool ownership maps.

For LUTs, prefer native directory iteration and file services with FAT32/exFAT
support already present on the camera. Preserve native color encoding and
recording/startup transitions. Shared algorithms can be reused; function
addresses, task/core assumptions, pools and saved-record capacity cannot.

The [stabilization ABI](../reference/stabilization/abi.md) separates descriptor,
mailbox, body/lens and sensor-routing findings from the unvalidated physical
Dual I.S. 2 upgrade. Do not turn protocol similarity into a hardware claim.

## Validation boundaries

Check source/image hashes and exact patch ranges first. Use relevant bounded
native controls to explain the changed path; physical menu, recording and
power-cycle tests still need the exact camera/package. An emulator's board
abstractions do not establish full cold-start safety. Keep untested candidates
out of public app releases and describe known failures in the [issue guide](../guides/known-issues.md).
