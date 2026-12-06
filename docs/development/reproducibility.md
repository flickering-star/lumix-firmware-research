# Reproducing research

A result is tied to an exact input, tool source, parameters and observation.
Model names and the camera's displayed version alone are insufficient.

## Inputs and receipts

Keep manufacturer images, same-body flash backups and captures outside Git in
`firmware/`, `captures/` or an external private directory. Verify their hashes
against the selected tool's expected input before running it. Do not substitute
an official component package for a complete raw NOR image.

The [evidence tree](../../research/evidence/README.md) records input hashes,
source hashes, coordinates, controls and limits. Its original path strings
refer to the [compatibility layout](layout.md). Old absolute paths identify
the originating run; they are not portable defaults. Read a tool's help for
its input/output arguments, and write a new receipt for a new execution.

```sh
python3 tools/run.py --list --category firmware
python3 tools/run.py panasonic_upd --help
```

A source file or receipt can exist without a successful camera test. Distinguish:

| Evidence | What it establishes |
| --- | --- |
| Static decode or disassembly | Input bytes, routes and decoded fields |
| Host/native control | Behavior reached with the stated harness and assumptions |
| Camera readback | Values observed on that body in that state |
| Physical installation | That exact package/route was installed on the tested body |

A parser accepting an image, an ACK returning zero or an emulator completing a
writer does not establish a physically successful flash. Report missing board,
queue, cache and hardware models with their effect on the result.

## Source and decompilation

[Reconstructed C](../../research/code/README.md) includes automatic pseudocode
and reviewed views. Reviewed functions retain model bindings and original-code
controls; templates shared across models do not remove address/ABI differences.
The [USB guide](../guides/usb-protocol.md) defines current inventory counts.
There is no rebuilt full-camera C source tree or meaningful whole-firmware
completion percentage.

## Publishing

Publish source, patch deltas and summarized receipts with enough hashes to
identify inputs. Do not publish complete manufacturer images, device backups,
keys or private captures. Keep failed candidates identifiable as failed, retain
upstream credits/terms, and require testing before releasing a new desktop app.
