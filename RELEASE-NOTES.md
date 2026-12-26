Lumix Firmware Updater 0.2.20 ships the owner-confirmed v3 patches for GM1, GM1S and GM5 (21 LUTs, per-cell calibration, FAT32/exFAT direct import and 65:24 across all three GM models), plus an optional **Experimental Dual I.S. 2** checkbox for GX9 / Japanese GX7MK3 firmware 1.5, alongside completed static USB protocol and Rev 4 Dual I.S. documentation.

### GM1, GM1S and GM5 (owner-confirmed on hardware)
- **21-cell LUT library & per-cell calibration:** 21 LUT slots arranged in a 7-column Preset Quick Menu, per-cell Contrast, Sharpness, NR, Saturation, Filter Effect (Grain/Mist) and Opacity (0–10), direct FAT32 and exFAT root `.VLT`/`.CUBE` import, and `DISP.` Clear.
- **65:24 aspect ratio on GM1, GM1S and GM5:** includes live view, guidelines (including the GM1 Auto Review post-shot guidelines fix), 23-area AF bounds, playback labels, 16:9 movie isolation, and the shared GM1/GM1S/GM5 MF Assist / Pinpoint magnifier edge-sticking fix.
- **Native preservation & backup compatibility:** original startup, kernel, SD drivers, recording limits, saved LUT banks and body calibration are preserved. Existing 0.2.19 and v3 backups are recognized for upgrades and stock restore. (Note: the 21-cell LUT bank layout differs from 0.2.19's 10-cell bank; back up your `.VLT`/`.CUBE` files before upgrading.)

### GX9 / Japanese GX7MK3 (firmware 1.5)
- **Dual I.S. 2 (Experimental):** new opt-in checkbox (marked **Experimental**) applying the 1-byte `body_mode_getter` patch (`0x041c415a`: `MOVS R0, #1` → `MOVS R0, #2`) on top of either stock Policy 1, baked 10-cell LUTs, or the recommended SD plugin loader (`GX9V15.PLG`).
- Enables native gyro/accelerometer Dual I.S. 2 lens negotiation (`0xe0fd`/`0x81ee`) and dynamic `0..200` lens/body weight sharing with Dual I.S. 2 lenses, without G9's image-sensor motion estimation. Dual I.S. 1-only lenses automatically fall back to Dual I.S. 1.
- Power off and reinsert the battery once after installation; revert to stock Dual I.S. 1 at any time by flashing a non-Dual-I.S.-2 recipe.

### Documentation & Research Updates in This Release
- **USB service protocol mapping:** all static firmware USB software mapping frontiers across GM1, GM5, GM1S and GX9 are complete — 481 active command/model entries, 757 reviewed model/function C views (2,185 combined unique functions, 0 unresolved `bad_stack_base`), 10 readable refactored C modules under `research/code/usb/readable/`, full Pass 1–12 docs (including DIAS/TATSUJIN cross-reference, Pool-4 sizing & SCSI `E2` timeout root cause), and 553,752 native CPU vs `-O0`/`-O2` compiled-C whole-page RAM equivalence runs (~5.81 GiB).
- **Coordinated stabilization (Dual I.S. / Dual I.S. 2, Rev 4):** complete mount-time and runtime MFT lens-command suite (`0x81ed`, `0x81e9`, `0xe0fd`, `0x81e8`, `0x81eb`, `0x81ea`, `0x81ec`, `0xe0fe`/`0xe0ff`, `0x81ee`, `0x81ef`, `0x6010`/`0x6011`), resolved µm stroke-split units and `1/sqrt(2)` formula, matching GX9 1.5 / G9 2.7 bindings, and external `em1-mft-dual-is` protocol audit.

### Desktop Builds & Verification
- **macOS Apple Silicon (`Lumix-Firmware-Updater-darwin-arm64.zip`):** natively built with CPython 3.12.3 / PyInstaller 6.16.0, ad-hoc signed (`codesign --verify --deep --strict` passed), verified with clean-environment frozen `--self-test-report`, frozen `--gui-smoke-report` (Tk 8.6.13), and interactive multi-model Tk checks across all 5 camera models.
- **Windows x64 (`Lumix-Firmware-Updater-win32-x86_64.zip`):** assembled with matching CPython 3.12.3 bytecode over the owner-tested Windows native runtime and independently audited (23 app modules, 134 stdlib modules, 1,007 runtime members, identical 49-delta patch catalog). Live Windows execution was not run in this macOS build environment.

All original project code is chatbot-written AI slop. Keep a complete same-body backup before firmware changes; recovery depends on surviving native startup/update code. Credits are included and available through `? Help`.
