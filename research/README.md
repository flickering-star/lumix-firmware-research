# Research source and evidence

| Area | Purpose |
| --- | --- |
| [Code](code/README.md) | Assembly patches, reconstructed native routines and model bindings |
| [Scripts](scripts/README.md) | Analysis, packaging, native-build and emulator tools |
| [Protocols](protocols/README.md) | Machine-readable USB/stabilization definitions |
| [Evidence](evidence/README.md) | Input hashes, observations and bounded execution receipts |

Each area is grouped by subject. Current procedures and supported behavior
belong in [docs](../docs/README.md), not in chronological experiment logs.
Retained research includes superseded/failed candidates; its presence does
not make a patch installable. Use the [known-issues guide](../docs/guides/known-issues.md)
and app catalogs to determine current scope.

Run scripts through `python3 tools/run.py TOOL ...` from the repository root.
Original path strings in source/receipts are supported by the [layout catalog](../tools/layout.json).
