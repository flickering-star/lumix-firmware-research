# Repository layout and tool execution

| Directory | Contents |
| --- | --- |
| `apps/` | Desktop app source, catalogs and released patch deltas |
| `docs/guides/` | Current user procedures and research summaries |
| `docs/models/` | Model/build compatibility boundaries |
| `docs/reference/` | Command fields, native interfaces and update contracts |
| `research/code/` | Assembly patches and reconstructed native C |
| `research/scripts/` | Analysis, package and emulator tools |
| `research/protocols/` | Machine-readable service/stabilization maps |
| `research/evidence/` | Summarized input, execution and result receipts |
| `recipes/` | Hash-pinned patch transformations |
| `tests/` | Existing host checks and native fixtures |
| `tools/` | Catalog and compatibility launcher |
| `work/`, `captures/`, `firmware/` | Ignored local outputs and private inputs |

Code, scripts and evidence use the same subject folders: `firmware`, `usb`,
`emulation`, `stabilization`, `patches` and, where applicable, `development`.
The model is retained in each filename. A subject folder contains research,
including failed or superseded experiments; it is not a list of installable
patches. Published patch catalogs and the known-issues guide define that scope.

## Why use the launcher?

Older scripts import sibling tools, open `research/...` files, compile native
includes and pin source hashes against the original flat tree. Moving files
without preserving those assumptions breaks reproduction. `tools/layout.json`
records original and current paths plus source hashes; `tools/run.py` creates a
copied, ignored view at `work/legacy-layout` with the original hierarchy.

```sh
python3 tools/run.py --list --category usb
python3 tools/run.py lumix_usb_source_atlas --help
python3 tools/run.py --prepare
```

The catalog is listed without importing tools or opening devices. Execution
copies source and receipts, adds the app/tests/protocol maps, and links the
private input/output directories. On Windows the launcher can use NTFS
junctions when ordinary directory symlinks are unavailable. Canonical source
files are not hardlinked into the generated view.

Run commands from the real repository root. Use absolute paths for outputs
outside `work/` and for external inputs. Relative `work/`, `captures/` and
`firmware/` paths resolve to the corresponding root folders. The invoked tool
keeps its own USB/write behavior; the launcher does not sandbox that behavior.

Edit canonical source, not its generated copy. The next preparation updates
unchanged generated files, but refuses to overwrite manual edits there.
Preserve those edits first; `--refresh` explicitly replaces generated copies.
Keep any experiment outputs you need before deleting the generated workspace.

## Historical paths

Receipts and pinned recipes retain the path strings from their original run.
Interpret them in the compatibility view or translate them through
`tools/layout.json`; do not edit a receipt to make old results appear new.

Earlier narrative notes remain in
[Git history at the layout baseline](https://github.com/flickering-star/lumix-firmware-research/tree/1c1298f8a4be67dc3778a74c9ce57bfc3150b48c/docs). Some historical probes pin those
documents as inputs. For that specific use:

```sh
python3 tools/run.py --historical-docs --prepare
```

This restores old documents only inside the ignored view using their Git blob
IDs. A shallow clone may need history fetched first. Their instructions can
be obsolete; use current guides for installation decisions.
