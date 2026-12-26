# Firmware version enforcement and policy-patch bypass

Panasonic Lumix cameras enforce firmware version monotonicity in **two separate
native stages** during SD updates. Neither the SD filename scanner nor the
Playback confirmation UI dialog compares versions; all rejection logic lives
in Stage 1 (Playback preflight) and Stage 2 (installation header validator).

Starting in **Lumix Firmware Updater 0.2.21**, the persistent policy patch
(`stable` and every recipe requiring `stable`) disables only the version and
build-ID rejection in both stages across **DMC-GM1**, **DMC-GM1S**,
**DMC-GM5**, and **DC-GX9 / DC-GX7MK3**. Once a camera is running a 0.2.21
patched firmware, an **unmodified official Panasonic stock `.bin`** of equal
or older version (original `flags = 4`, identical build ID, intact official
ECDSA signature) can be flashed directly without altering a single byte of the
stock binary.

## Design boundaries

- **Persistent policy patch only:** the first-flash USB RAM unlock
  (`apps/lumix_updater/camera.py` and `gx9.py`) is **unchanged** and stays
  policy-only.
- **Stock restore untouched:** the `restore` choice (and GM profile-specific
  restore tables) restores unmodified stock firmware, including original stock
  version enforcement.
- **Preserved security & integrity checks:**
  - Camera model-name comparison (`strcmp` against `GM1`, `GM1S`, `GM5`, or
    `MC282`)
  - Container magic (`UPD\0`), header sizes, digest/cipher selectors (`0x2c`/`0x34`)
  - Zero-version guard (`incoming_ver == 0x0000` still rejected as `0xe0`)
  - Outer CRC32 and ECDSA/unsigned policy gates (official signed stock `.bin`
    packages verify cleanly)
  - GX9 type-4 `eep_fix` owner-identity preservation (`header[0x20] & 0xf == 4`)
  - All native startup, kernel, SD driver, LUT-bank, calibration, and
    recording-limit preservation boundaries

## Verified two-stage patch sites

### MN10300 (AM33-2): GM1, GM1S, GM5

Each GM firmware enforces Stage 1 in `program` (returning `0x10` when the
incoming version/build matches and `0x33` when accepted) and Stage 2 in
`program2` (`job_header_policy`, returning `0x80000064` when `incoming_ver <=
min_ver` or `mode == 3`). Replacing the single conditional branch (`bne`, `0xc9`)
with an unconditional branch (`bra`, `0xca`) at each site skips only the
version/build-ID rejection while leaving model `strcmp`, zero-version rejection,
and digest checks intact.

| Profile | Component | File offset | Virtual address | Before | After | Role |
| --- | --- | --- | --- | --- | --- | --- |
| `gm1-official-0110` | `program` | `0x251c7a` | `0x40251c7a` | `c9 17` (`bne +0x17`) | `ca 17` (`bra +0x17`) | Stage 1 preflight -> `0x33` |
| `gm1-official-0110` | `program2` | `0x14a122` | `0x7bd4a122` | `c9 21` (`bne +0x21`) | `ca 21` (`bra +0x21`) | Stage 2 install header policy |
| `gm1-factory-0111` *(ref)* | `program` | `0x251c7a` | `0x40251c7a` | `c9 17` | `ca 17` | Stage 1 preflight |
| `gm1-factory-0111` *(ref)* | `program2` | `0x14a154` | `0x7bd4a154` | `c9 21` | `ca 21` | Stage 2 install header policy |
| `gm1s-factory-0100` *(ref)* | `program` | `0x2396ae` | `0x402396ae` | `c9 17` | `ca 17` | Stage 1 preflight (stock base transitions to `0106`) |
| `gm1s-factory-0100` *(ref)* | `program2` | `0x14e59f` | `0x7bd4e59f` | `c9 21` | `ca 21` | Stage 2 install header policy (stock base transitions to `0106`) |
| `gm1s-factory-0106` | `program` | `0x23986c` | `0x4023986c` | `c9 17` | `ca 17` | Stage 1 preflight |
| `gm1s-factory-0106` | `program2` | `0x14e639` | `0x7bd4e639` | `c9 21` | `ca 21` | Stage 2 install header policy |
| `gm5-official-0110` *(ref)* | `program` | `0x23c10d` | `0x4023c10d` | `c9 17` | `ca 17` | Stage 1 preflight |
| `gm5-official-0110` *(ref)* | `program2` | `0x14fa5d` | `0x7bd4fa5d` | `c9 21` | `ca 21` | Stage 2 install header policy |
| `gm5-factory-0111` | `program` | `0x23c10d` | `0x4023c10d` | `c9 17` | `ca 17` | Stage 1 preflight |
| `gm5-factory-0111` | `program2` | `0x14fa61` | `0x7bd4fa61` | `c9 21` | `ca 21` | Stage 2 install header policy |

Note on GM1S USB inspection: `GM1S_GUARDS` hashes the 1 KiB flash page at
`0x4154e400` (`program2` `0x14e400..0x14e7ff`), which contains the Stage 2 byte
at page offset `0x239`. In updater 0.2.21, `camera.inspect_service()` accepts
either stock `c9 21` or the reviewed `ca 21` at `0x4154e400 + 0x239` before
verifying the full 1,024-byte page SHA-256, while continuing to refuse any other
byte change on that page.

### ARM Cortex-A7 (Thumb-2): GX9 / GX7MK3 1.5 (and G9 2.7 reference)

GX9 1.5 enforces both stages inside `program` (`0x03f6d950` for Stage 1
preflight and `0x04015762` for Stage 2 installation header validation). Neither
site overlaps GX9 USB inspection guard pages (`0x84027800`, `0x84200400`) or
`eep_fix`.

| Profile | Component | File offset | Virtual address | Before | After | Role |
| --- | --- | --- | --- | --- | --- | --- |
| `gx9-v15` | `program` | `0x0ed9de` | `0x03f6d9de` | `00 d1` (`bne #0x3f6d9e2`) | `00 bf` (`nop`) | Stage 1 preflight -> fall through to `movs r0, #0x33` |
| `gx9-v15` | `program` | `0x1957a2` | `0x040157a2` | `3e b9` (`cbnz r6, #0x40157b4`) | `07 e0` (`b #0x40157b4`) | Stage 2 install header policy (after model `strcmp`) |
| `g9-v27` *(reference only)* | `program` | `0x0efb98` | — | `00 d1` | `00 bf` | Matching Stage 1 branch (not packaged) |
| `g9-v27` *(reference only)* | `program` | `0x18d46c` | — | `3e b9` | `07 e0` | Matching Stage 2 branch (not packaged) |

## Native CPU verification

Both stock-vs-patched unit controls (74 test vectors across all 6 profiles) and
every assembled 0.2.21 non-restore target binary (8 GM recipes in the GNU AM33-2
MN10300 simulator; all 6 unique GX9/GX7MK3 recipes in Unicorn Cortex-A7) were
executed natively against real unmodified official Panasonic stock `.bin`
headers, older-version headers, zero-version headers (`0xe0` refused), wrong
model names (`0x80` / `0x80000064` refused), and bad digest selectors
(`0x80000006` refused).

See the sanitized verification receipt in
[version-check-verification-0.2.21.json](../../../research/evidence/firmware/version-check-verification-0.2.21.json).
Physical camera testing of flashing an unmodified stock `.bin` over a 0.2.21
patched camera remains required before public release.
