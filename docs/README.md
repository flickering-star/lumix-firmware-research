# Documentation

Guides explain procedures; model pages define compatibility; references specify
fields and native interfaces. [Evidence](../research/evidence/README.md) is kept
separate from user instructions.

## Guides

- [Desktop updater](guides/desktop-app.md)
- [Backup and recovery](guides/backup-recovery.md)
- [BIN, UPD and AHX](guides/update-formats.md)
- [LUT processing and storage](guides/luts.md)
- [Known issues](guides/known-issues.md)
- [USB protocol and coverage](guides/usb-protocol.md)
- [Coordinated stabilization](guides/stabilization.md)

## Models

[GM1](models/gm1.md) · [GM1S](models/gm1s.md) · [GM5](models/gm5.md) ·
[GX9 / GX7MK3](models/gx9.md) · [GH2](models/gh2.md)

## Technical references

- USB: [command fields](reference/usb/commands.md), [opcode routes](reference/usb/opcodes.md), [internals](reference/usb/internals.md), [DIAS/TATSUJIN](reference/usb/service-software.md)
- Firmware: [AHX](reference/firmware/ahx.md), [GX9 authentication](reference/firmware/authentication.md), [version enforcement & bypass](reference/firmware/version-check.md), [EEPROM exports](reference/firmware/eeprom.md), [factory BIN investigation](reference/firmware/factory-files.md), [shutter counters](reference/firmware/shutter-counter.md)
- Stabilization: [descriptor, mailbox and routing ABI](reference/stabilization/abi.md)

## Development

[Setup/builds](development/setup.md) · [Layout](development/layout.md) ·
[Reproducibility](development/reproducibility.md) · [Emulation](development/emulation.md) ·
[Porting](development/porting.md)

Superseded candidates and chronological experiment notes remain in Git history.
They are not current installation instructions.
