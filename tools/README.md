# Tool entry point

The research tools are grouped in [research/scripts](../research/scripts/README.md).
Use this launcher from the repository root:

```sh
python3 tools/run.py --list
python3 tools/run.py --list --category firmware
python3 tools/run.py panasonic_upd --help
```

`layout.json` maps each original path to its current source path and hash.
`run.py` creates a copied compatibility workspace so fixed imports, native
includes and historical evidence paths continue to resolve. It lists commands
without importing them. Read the [layout guide](../docs/development/layout.md)
for inputs, output paths, edited-workspace protection and historical documents.
