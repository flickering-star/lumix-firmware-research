#!/usr/bin/env python3
"""Build an additional strict decoder from an unchanged QEMU Xtensa table.

Only a generated instruction table is used, not a QEMU CPU/device model. The
sample_controller configuration is an encoding reference, not an identified
GX9 physical core. The original GNU decoder and its exact re-encoding guard
remain unchanged. All GNU compilation dependencies are archive-checked.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import tarfile

COMMIT = "ae35f033b874c627d81d51070187fbf55f0bf1a7"
MODULE_PATH = "target/xtensa/core-sample_controller/xtensa-modules.c.inc"
MODULE_BLOB = "7e87d216bd1b0882b810eaadfd3eaa44156482b8"
MODULE_SHA = "544ca90594df18e0341646aed783df6137dfd411b39eb2b9be79d0016bf60885"
ARCHIVE_SHA = "f6e4d41fd5fc778b06b7891457b3620da5ecea1006c6a4a41ae998109f85a800"
SHIM = """/* Host-only generated-table compatibility header; no target behavior. */
#include <stdint.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>
#include <assert.h>
#include "ansidecl.h"
"""


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def build(module, out):
    if out.exists():
        raise ValueError("Preserve prior builds; choose a fresh output")
    raw = module.read_bytes()
    blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
    if sha(raw) != MODULE_SHA or blob != MODULE_BLOB:
        raise ValueError("Original commit-pinned QEMU generated table differs")
    source = Path("work/toolchain/binutils-2.42").resolve()
    configured = Path("work/toolchain/binutils-mn10300-build").resolve()
    archive = source.parent / "binutils-2.42.tar.xz"
    if sha(archive.read_bytes()) != ARCHIVE_SHA:
        raise ValueError("Original GNU source archive differs")
    out.mkdir(parents=True, mode=0o700)
    out = out.resolve()
    shim = out / "shim/qemu/osdep.h"
    shim.parent.mkdir(parents=True)
    shim.write_text(SHIM)
    includes = ["-I" + str(out / "shim"), "-I" + str(configured / "bfd"),
                "-I" + str(source / "bfd"), "-I" + str(source / "include")]
    inputs = [source / "bfd/xtensa-isa.c", source / "bfd/xtensa-dynconfig.c",
              Path("research/gx9_xtensa_decode.c").resolve(), module.resolve()]
    libraries = [configured / p for p in ("bfd/.libs/libbfd.a", "libiberty/libiberty.a",
                                         "libsframe/.libs/libsframe.a", "zlib/libz.a")]
    commands, objects, dependencies = [], [], set()
    # Existing configured support archives are x86_64; do not mix host slices.
    with (out / "build.log").open("w") as log:
        for index, path in enumerate(inputs):
            obj, dep = out / f"input-{index}.o", out / f"input-{index}.d"
            objects.append(obj)
            cmd = ["clang", "-arch", "x86_64", "-O2", "-g0", *includes,
                   "-MMD", "-MF", str(dep), "-x", "c", "-c", str(path), "-o", str(obj)]
            commands.append(cmd)
            subprocess.run(cmd, check=True, stdout=log, stderr=subprocess.STDOUT)
            dependencies.update(Path(p).resolve() for p in
                                shlex.split(dep.read_text().replace("\\\n", " ").split(":", 1)[1]))
        cmd = ["clang", "-arch", "x86_64", *map(str, objects), *map(str, libraries),
               "-o", str(out / "xtensa-decode")]
        commands.append(cmd)
        subprocess.run(cmd, check=True, stdout=log, stderr=subprocess.STDOUT)
    with tarfile.open(archive) as tar:
        for path in dependencies:
            if path.is_relative_to(source):
                expected = tar.extractfile("binutils-2.42/" + str(path.relative_to(source))).read()
                if expected != path.read_bytes():
                    raise ValueError("GNU compilation input differs: " + str(path))
    sources = [Path(__file__), Path("research/gx9_xtensa_decode.c")]
    for path in sources:
        target = out / "sources" / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(path.read_bytes())
    binary = out / "xtensa-decode"
    probe_input = "13e22eee 50e6f3\n0ffe1a9a 00120e\n13e22ed8 364100\n"
    probe = subprocess.run([str(binary)], input=probe_input, text=True,
                           capture_output=True, check=True)
    rows = [json.loads(line) for line in probe.stdout.splitlines()]
    if probe.stderr or [r.get("opcode") for r in rows] != ["wur.expstate", "clrb_expstate", "entry"]:
        raise ValueError("Original generated-table encoding controls differ")
    report = dict(schema=1, scope=__doc__, binary=str(binary), binary_sha256=sha(binary.read_bytes()),
                  QEMU_repository="https://github.com/qemu/qemu", QEMU_commit=COMMIT,
                  QEMU_module_path=MODULE_PATH, QEMU_module_blob=MODULE_BLOB,
                  QEMU_module_sha256=MODULE_SHA, QEMU_table_modified=False,
                  GNU_archive_sha256=ARCHIVE_SHA, GNU_sources_modified=False,
                  all_compiled_GNU_dependencies_match_original_archive=True,
                  exact_encoding_roundtrip_required=True, commands=commands,
                  source_pins=[dict(path=str(p), sha256=sha(p.read_bytes())) for p in sources],
                  dependencies=[dict(path=str(p), sha256=sha(p.read_bytes()))
                                for p in sorted(dependencies | set(libraries))],
                  decode_controls=rows, target_code_executed=False,
                  physical_core_configuration_identified=False,
                  QEMU_CPU_or_device_model_used=False)
    (out / "build.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(dict(binary=str(binary), sha256=report["binary_sha256"],
                          controls=[r["opcode"] for r in rows])), flush=True)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--module", type=Path, default=Path("work/toolchain/qemu-xtensa-v9.2.0") / MODULE_PATH)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    build(args.module, args.out)
