# Developer setup and desktop builds

Clone the repository with history when reproducing older pinned inputs. Use
Python 3.11 or newer in an isolated environment; the Windows workflow pins
3.12.3. A C compiler is needed for native codecs and CPU harnesses. Camera
firmware, backups and captures are private inputs, not Git dependencies.

```sh
python3 -m venv work/venv
work/venv/bin/python -m pip install -r apps/requirements-updater.txt
work/venv/bin/python tools/run.py --list
```

On Windows use `work\venv\Scripts\python.exe` instead of the Unix interpreter
path. All launcher options go before the tool name; following arguments belong
to that tool. Start with `--help`. The catalog includes physical USB and memory
write tools as well as offline analysis: listing them does not run them.

## Build the public desktop app

Build on the target OS with its native Python/Tk and compiler. On macOS install
the Xcode command-line tools; on Windows use an x64 Visual Studio Native Tools
prompt. Resolve input/output paths before launching because the builder runs
inside a generated compatibility workspace.

macOS Apple Silicon example, from the repository root:

```sh
project_root="$PWD"
work/venv/bin/python tools/run.py lumix_updater_bundle \
  --assets "$project_root/apps/lumix_updater/patches" \
  --out "$project_root/work/desktop-build" --arch arm64
```

Windows PowerShell example, from an x64 build environment:

```powershell
$projectRoot = (Get-Location).Path
& work\venv\Scripts\python.exe tools/run.py lumix_updater_bundle `
  --assets "$projectRoot\apps\lumix_updater\patches" `
  --out "$projectRoot\work\desktop-build" --arch x86_64 --cc cl
```

Choose a new output directory. The builder produces the app, ZIP, checksums,
build log and a `bundle.json` receipt. Native USB can be selected explicitly
with `--usb-library ABSOLUTE_PATH`. Otherwise the installed libusb package is
used. The manual [Windows workflow](../../.github/workflows/build-windows-updater.yml)
retains its tested DLL hash check and creates an artifact, not a release.

The builder normally runs its frozen-app checks. `--skip-checks` is available
for an explicitly requested packaging-only build. Neither choice establishes
that a camera update works. Updater 0.2.19 includes the owner-confirmed GM5 65:24 recipe and working GX9
baked/plugin LUT delivery. Its checkbox dependency audit checks complete
recipes; new firmware payloads still require camera testing.

## Existing checks

Run the needed checks through the launcher so imports and native include paths
resolve in the compatibility workspace:

```sh
work/venv/bin/python tools/run.py --module unittest \
  tests.test_lumix_backup tests.test_lumix_updater tests.test_lumix_updater_release
```

These selected host checks do not contact a camera. Other research probes can
require exact private images, GNU tools or native fixtures; read their help and
[reproducibility rules](reproducibility.md) before running them.
