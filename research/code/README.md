# Patch and reconstructed code

| Subject | Contents |
| --- | --- |
| [Firmware](firmware) | Native file/directory and supporting firmware routines |
| [USB](usb) | Service dispatch and reviewed native C bindings |
| [Emulation](emulation) | Native task, kernel and execution controls |
| [Stabilization](stabilization) | Descriptor, controller and mailbox routines |
| [Patches](patches) | LUT, language, UI and experimental aspect-ratio code |

Automatic pseudocode and reviewed C are partial views, not a buildable
replacement firmware. Model/function counts in the [USB guide](../../docs/guides/usb-protocol.md)
are an inventory, not whole-firmware completion. Read the model-specific ABI
bindings before sharing logic across cameras.

Some patch sources are superseded or failed experiments. Public released
payloads are selected by [app catalogs](../../apps/lumix_updater/patches), not
by taking every file in this tree. Existing source bytes and native include
relationships are retained through the [compatibility launcher](../../docs/development/layout.md).
