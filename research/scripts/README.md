# Research tools

| Subject | Examples and purpose |
| --- | --- |
| [Firmware](firmware) | Container decode, signatures, AHX/startup routes, settings and backup analysis |
| [USB](usb) | Service/SCSI mapping, DIAS/TATSUJIN workflows, reviewed-source inventory |
| [Emulation](emulation) | CPU adapters, task/IPC/graphics controls and bounded execution |
| [Stabilization](stabilization) | Body/lens reference, routing, controller and peer interfaces |
| [Patches](patches) | LUT, language, UI and experimental 65:24 builders/probes |
| [Development](development) | Desktop packaging, release/catalog and publication audits |

Use the catalog from the repository root:

```sh
python3 tools/run.py --list --category usb
python3 tools/run.py panasonic_upd --help
```

Start with help. Some tools access USB or write memory; their behavior is not
changed by grouping them. Older tools retain fixed relative paths and source
pins. The [launcher](../../docs/development/layout.md) resolves those in an
ignored workspace without rewriting the original analysis code.
