# GX9 service USB and firmware-installation investigation

This page records the early connection work. The
[current memory-read report](gx9-memory-reads.md) documents working buffer reads,
the firmware download and subsequent command checks.

The owner paused GM5 work to test whether a connected GX9 exposes a comparable
service protocol and update-signature policy. The Mac did not enumerate a
Panasonic camera. Windows now identifies **DC-GX7MK3**, vendor/product
`04da:2370`, with compatible interface class/subclass/protocol `ff/a0/b0`.
Windows reports problem code **28** and no bound function driver. No GX9 service
request, memory write or firmware installation has occurred. Full endpoint/
configuration verification, memory reads, updater mapping, decoding key and
signature policy remain unverified.

## Entry and primary references

Panasonic service manual DSC1803005CE, section 6.1 (page33), describes temporary
service entry with the camera set to P, a charged battery and a card inserted:
hold Playback, AF/AE LOCK and Right while switching it on. MENU/SET, AF/AE LOCK
and Left cycles diagnostics. Power-off exits the temporary state.
[Manufacturer manual, hosted copy](https://www.scribd.com/document/609396269/panasonic-service-manual-gx9).

The separate region/Initial Settings procedure has not been requested or run.
The manual's overall diagram calls IP6001 a 1G-bit NOR device, but its detailed
video/audio diagram calls it NAND. Both labels imply 128 MiB capacity; the
contradiction does not establish a GX9 CPU address map. See the current report
for the page references and limits of that hardware inference.

The [official firmware page](https://av.jpn.support.panasonic.com/support/global/cs/dsc/download/fts/dl/gx9.html)
lists GX9__V15.zip (100,196,752bytes), extracting GX9__V15.bin, dated July21,2020.
The page and [linked license](https://av.jpn.support.panasonic.com/support/global/cs/dsc/download/license.html)
were inspected. The firmware archive has not been downloaded or its license
accepted in this task. No GX9 firmware file was found in the project inventory.

## Bounded reader prepared

`tools/gx9_usb_probe_macos.c` and `tools/run_gx9_usb_probe.sh` provide:

- `inspect`: registry enumeration only, with zero camera requests.
- `access`: exact interface/pipe validation followed by close, without requests.
- `settings`:16 fixed-area word reads in the candidate inherited framing.
- `prefix`: repeat and match a prior32byte GX9 fixed-area sample, then read and
  reverse-order re-read32 program-relative words.

The candidate descriptor profile is vendor04da/product2370, exact DC-GX9 or
DC-GX7MK3 name, vendor interfaceff/a0/b0, configuration1/interface0/alternate0,
bulkOUT1/bulkIN2/interruptIN3. It is a strict profile derived from earlier models,
**not an observed GX9 descriptor**. A mismatch stops access and is recorded.

Only known word-read request constructors exist. There is no arbitrary address
or opcode, absolute block read, RAM/settings/NOR write, reset, seize, detach,
configuration change or retry. Packet corruption, truncation, error replies and
out-of-profile operations are checked offline before each run. Complete source,
binary hashes and transfer transcripts are retained privately with each capture.

The current registry captures are:

- `captures/gx9-usb-inspect-CvFEIClZ/`: no Panasonic interface; zero USB requests.
- `captures/gx9-usb-inspect-7y2Il5yj/`: no Panasonic interface; zero USB requests.

Next: detect the connected camera, validate its own framing/read data, and trace
its updater before selecting any signature-policy address. GM5 RAM/ROM offsets
must not be used as GX9 write targets.


## Windows service identity

Read-only PnP inspection over a host-key-verified SSH connection found product
name `DC-GX7MK3`, VID/PID `04da:2370` and compatible ID
`USB\Class_FF&SubClass_A0&Prot_B0`. The device has problem code 28, no service
and no driver INF. This establishes service-mode USB identity on Windows; it
does not establish that inherited maintenance commands work. The raw Windows
instance identifiers and connection credentials remain private.

An official libusb library was copied only into a private temporary directory
for descriptor inspection; no driver was installed. The first descriptor query
was interrupted by lost SSH connectivity before it ran. The next step is to
restore that connection and establish driver access before any memory command.
