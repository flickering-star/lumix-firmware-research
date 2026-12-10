# LUT processing and storage

The public GM app provides ten imported LUT cells through Photo Style and
Quick Menu. GM1S has its own model-specific port. See the [app guide](desktop-app.md)
for build compatibility.

## Processing

Imported LUTs are reduced to compact native hardware tables. The GM release
uses a 9×9×9 grid with 6-bit output values. Native loaders and processing code
handle the camera pipeline; source is under [research/code/patches](../../research/code/patches).

GM1 uses the opacity blend cache credited to
[ShawnMayer](https://github.com/ShawnMayer/gm1-lut-opacity-cache). The failed GM5
cache experiment is excluded. Memory ownership is model-specific: a GM5 buffer
is not automatically valid on GM1/GM1S, especially across recording transitions.

## Persistence and import

GM release updates preserve the saved LUT-bank layout and stop the LUT program
prefix before those banks. No 23-cell relocation is included. Full AHX instead
rewrites those areas from its raw image.

The public GM app documents FAT32 import. Native camera exFAT recording does
not establish custom-importer support: the latter has its own callback and
request path. Experimental exFAT changes are not a confirmed repair.

GX9 baked/plugin implementations share LUT logic. The SD plugin is recommended;
baked stores tables/tuning internally, while the plugin uses SD. There is no
automatic migration between those stores. Baked Quick Menu flicker and
intermittent power-cycle activation remain unresolved. GM5 in updater 0.2.17
uses a native pool10 child for retained LUT data. The owner confirmed the
recording-stop fix; saved LUT-bank and settings layouts remain unchanged.

Live view, recording, post-shot preview, playback and menu previews may use
different paths. Validate them separately; see [known issues](known-issues.md).
