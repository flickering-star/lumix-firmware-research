#!/usr/bin/env python3
"""Find and run research tools from the organized source tree.

Legacy scripts retain their original bytes and relative-path assumptions.
Execution happens in an ignored compatibility workspace; canonical sources
and summarized evidence stay organized by subject in the Git tree.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
LAYOUT = ROOT / 'tools/layout.json'
VIEW = ROOT / 'work/legacy-layout'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read_layout():
    value = json.loads(LAYOUT.read_text(encoding='utf-8'))
    if value.get('schema') != 1:
        raise ValueError('Unsupported research layout catalog')
    return value


def commands(layout):
    result = {}
    for item in layout['files']:
        old = Path(item['legacy'])
        if old.parts[0] != 'tools' or old.suffix not in ('.py', '.sh'):
            continue
        if old.name == '__init__.py':
            continue
        name = old.relative_to('tools').with_suffix('').as_posix()
        category = Path(item['path']).parts[2]
        result[name] = dict(item, category=category)
    return result


def directory_link(link, target):
    target.mkdir(parents=True, exist_ok=True)
    if link.exists() or link.is_symlink():
        if link.resolve() != target.resolve():
            raise ValueError('Compatibility input directory differs: ' + str(link))
        return
    try:
        link.symlink_to(target, target_is_directory=True)
    except OSError:
        if os.name != 'nt':
            raise
        # NTFS junctions do not require the administrator rights of symlinks.
        done = subprocess.run(['cmd', '/d', '/c', 'mklink', '/J', str(link), str(target)],
                              capture_output=True, text=True)
        if done.returncode:
            raise ValueError('Could not link the compatibility input directory: ' + str(link))


def historical_documents(layout):
    records = layout['historical_docs']
    done = subprocess.run(['git', 'cat-file', '--batch'], cwd=ROOT,
                          input=''.join(x['blob'] + '\n' for x in records).encode(),
                          capture_output=True, check=True)
    output = done.stdout
    position = 0
    result = {}
    for item in records:
        end = output.index(b'\n', position)
        header = output[position:end].decode().split()
        if len(header) != 3 or header[:2] != [item['blob'], 'blob']:
            raise ValueError('Historical documentation is absent from this clone. '
                             'Fetch repository history before using --historical-docs.')
        size = int(header[2])
        raw = output[end+1:end+1+size]
        if len(raw) != size or output[end+1+size:end+2+size] != b'\n':
            raise ValueError('Incomplete historical Git blob')
        result[item['legacy']] = raw
        position = end + size + 2
    return result


def prepare(layout, *, history=False, refresh=False):
    VIEW.mkdir(parents=True, exist_ok=True)
    state_file = VIEW / '.layout-state.json'
    previous = json.loads(state_file.read_text()) if state_file.exists() else {}
    current = {}

    def copy(relative, raw, mode=0o644):
        path = VIEW / relative
        wanted = digest(raw)
        if path.exists():
            present = digest(path.read_bytes())
            if present != wanted and not refresh and previous.get(relative) != present:
                raise ValueError('A generated workspace source was edited: ' + str(path) +
                                 '. Preserve the edit or use --refresh to replace it.')
            if present == wanted:
                current[relative] = wanted
                return
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
        path.chmod(mode)
        current[relative] = wanted

    for item in layout['files']:
        source = ROOT / item['path']
        copy(item['legacy'], source.read_bytes(), int(item['mode'], 8) & 0o777)
    for name in ('apps', 'tests', 'recipes', 'research/protocols'):
        for source in sorted((ROOT / name).rglob('*')):
            if source.is_file() and '__pycache__' not in source.parts and source.suffix != '.pyc':
                copy(source.relative_to(ROOT).as_posix(), source.read_bytes(),
                     source.stat().st_mode & 0o777)
    for name in ('README.md', 'CREDITS.md', 'CONTRIBUTING.md'):
        copy(name, (ROOT / name).read_bytes())
    if history:
        for name, raw in historical_documents(layout).items():
            copy(name, raw)
    for name in ('work', 'captures', 'firmware'):
        directory_link(VIEW / name, ROOT / name)
    state_file.write_text(json.dumps(dict(previous, **current), indent=2) + '\n')
    return VIEW


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--list', action='store_true', help='List tools without importing or running them')
    parser.add_argument('--category', help='Filter --list by category')
    parser.add_argument('--prepare', action='store_true', help='Prepare the compatibility workspace only')
    parser.add_argument('--historical-docs', action='store_true', help='Restore old documentation inside the workspace for historical source pins')
    parser.add_argument('--refresh', action='store_true', help='Replace edits to generated workspace sources')
    parser.add_argument('--module', help='Run a Python module, for example unittest')
    parser.add_argument('command', nargs='?')
    parser.add_argument('arguments', nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    layout = read_layout()
    catalog = commands(layout)
    if args.list or not (args.command or args.module or args.prepare):
        if args.category and args.category not in layout['script_categories']:
            parser.error('Unknown category; choose ' + ', '.join(layout['script_categories']))
        for name, item in sorted(catalog.items(), key=lambda x: (x[1]['category'], x[0])):
            if not args.category or item['category'] == args.category:
                print(item['category'].ljust(14), name)
        return 0
    selected = None
    if args.command and not args.module:
        name = args.command.removeprefix('tools/').removesuffix('.py').removesuffix('.sh')
        selected = catalog.get(name)
        if selected is None:
            parser.error('Unknown tool; use --list to see the catalog')
    view = prepare(layout, history=args.historical_docs, refresh=args.refresh)
    if args.prepare and not (args.command or args.module):
        print(view)
        return 0
    if args.module:
        command = [sys.executable, '-m', args.module]
        if args.command:
            command.append(args.command)
    else:
        script = view / selected['legacy']
        interpreter = sys.executable if script.suffix == '.py' else shutil.which('bash')
        if not interpreter:
            parser.error('This shell tool requires Bash')
        command = [interpreter, str(script)]
    command += args.arguments
    environment = dict(os.environ)
    environment['PYTHONPATH'] = os.pathsep.join(filter(None, (
        str(view), str(view / 'tools'), environment.get('PYTHONPATH'))))
    return subprocess.run(command, cwd=view, env=environment).returncode


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (OSError, ValueError) as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1)
