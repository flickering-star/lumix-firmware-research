# GM backup and LUT desktop apps — 0.2.15

The owner tested the GM1S ten-cell patch and confirmed successful macOS AHX,
Windows UPD and WinUSB setup on November 29. See the
[owner receipt](../evidence/owner-feedback-2026-11-29.json). The Help dialog is
new in the release and was added after that report. Automated runtime, GUI,
unit and emulator tests remain skipped at the owner's request.

The GM1S correction uses a real 128 KiB child from its native pool10, replacing
the general-manager backing overwritten after recording. It also includes the
card-state, Library painter and text-style fixes. See the
[diagnosis](gm1s-lut-recording-overwrite.md). GM1 and GM5 keep their 0.2.14 LUT
targets, including ShawnMayer's GM1 opacity cache. GM1S has ten cells with
independent opacity and receives no language unlock.

The apps support reviewed GM1 0110/0111, GM5 0110/0111 and GM1S 0106 layouts.
GM1S firmware is reconstructed from a full same-body backup; this workflow
uses no official GM1S update download. A completed backup is verified locally
and against the connected camera, including all 48 KiB of fixed calibration
and available USB identity, before reuse. Cloned calibration cannot establish
that two bodies are different. A mismatch does not overwrite the backup.

Before copying, set Setup → Economy → Sleep Mode → OFF and reconnect service
USB. The 32 MiB backup resumes in the same folder after interruption and keeps
verified disk checkpoints. The app waits 25 ms after each 1 KiB read request;
that delay alone totals 13 minutes 39.2 seconds, with USB/disk overhead added.

| Output | Entry route | Unsigned-update policy | Contents |
| --- | --- | --- | --- |
| `MODEL.AHX` | Startup full-image updater | No policy change | Entire same-body 32 MiB, including unchanged boot/calibration |
| Normal `MODEL__Vxx.bin` | Playback firmware-update confirmation | Policy 0; temporary USB enable if needed | Declared program, graphics and secondary components |
| `MODEL.upd` | Startup route after AHX | Stored policy 0 | Same ordinary container/components as BIN |

Hold Playback + Q.Menu/Delete/Return + UP while powering on for the startup
route. Remove other AHX files before UPD: AHX runs first. A temporary RAM policy
change is lost on power cycling, so UPD requires stored policy 0. The app
provides route-specific instructions and a separate stock restore. Full AHX
includes this body's boot/calibration; it must not be shared with another body.
BIN/UPD omit the calibration tail. The app does not write SD cards or start
flashing automatically. Keep a complete backup before modification.

Windows has an Install WinUSB button with a separate elevated helper; the
main app stays unelevated. See [driver setup](windows-winusb.md). Touchpad and
mouse-wheel scrolling is handled over child controls as well as scrollbars.
The ? Help button opens the repository and bundled credits, including the GM1
opacity-cache, GX8 renderer and LumiMod references.

Owner acceptance is not an exhaustive recording-mode, endurance or stock-restore
result. Normal Playback BIN recognition on GM1S was not explicitly reported.
The Windows EXE is rebuilt with current app bytecode/assets and a pinned,
previously tested native Windows runtime; native DLLs and its standard library
are preserved. macOS is packaged with PyInstaller for Apple Silicon.
