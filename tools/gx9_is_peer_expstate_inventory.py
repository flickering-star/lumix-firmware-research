#!/usr/bin/env python3
"""Follow original GX9 peer code with independently verified EXPSTATE encodings.

Static only. The unchanged GNU decoder remains primary; an unchanged QEMU
generated table supplies only EXPSTATE-family encodings GNU rejects. Both
decoders require exact re-encoding. This does not identify a physical core,
execute firmware, model user-register side effects or satisfy a ready wait.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from gx9_is_negotiation_probe import sha, require
from gx9_is_peer_inventory import PEER_HASHES
from gx9_is_peer_startup_audit import component_bytes, gnu_decode, pin, unwind
from gx9_is_peer_control_inventory import graph, constants
from gx9_xtensa_expstate_decoder_build import MODULE_SHA, MODULE_BLOB, COMMIT

EXPSTATE = {"wur.expstate", "rur.expstate", "setb_expstate", "clrb_expstate", "wrmsk_expstate"}


def operand_signature(row):
    return (row["length"], row["opcode"],
            [(o["value"], o["register"], o["PC_relative"], o["inout"]) for o in row["operands"]])


def decoder(path, optional=False):
    manifest = json.loads(path.read_text())
    require(manifest["all_compiled_GNU_dependencies_match_original_archive"]
            and manifest["exact_encoding_roundtrip_required"], "Need strict original-source decoder")
    for item in manifest["dependencies"] + manifest["source_pins"]:
        pin(Path(item["path"]), item["sha256"])
    if optional:
        require(not manifest["QEMU_table_modified"] and not manifest["GNU_sources_modified"]
                and manifest["QEMU_module_sha256"] == MODULE_SHA
                and manifest["QEMU_module_blob"] == MODULE_BLOB
                and manifest["QEMU_commit"] == COMMIT, "Optional table provenance differs")
    else:
        require(not manifest["original_GNU_decoder_sources_modified"], "Primary GNU sources changed")
    return pin(Path(manifest["binary"]), manifest["binary_sha256"])


def inventory(out, primary_manifest, optional_manifest):
    require(not out.exists(), "Preserve older reports; use a fresh output")
    primary = decoder(primary_manifest)
    optional = decoder(optional_manifest, True)
    components = {}
    for version in ("14", "15"):
        root = Path("work/gx9-components-v" + version + "-decoded")
        components[version] = {name: (root / (name + ".plaintext.bin")).read_bytes() for name in PEER_HASHES}
        require(all(sha(raw) == PEER_HASHES[name] for name, raw in components[version].items()),
                "Original complete peer component differs")
    require(components["14"] == components["15"], "Peer releases differ")
    boot, inst = components["15"]["apu_boot"], components["15"]["apu_inst"]
    frames = unwind(boot, inst)
    requests = {}
    for frame in frames:
        start = int(frame["entry"], 0)
        end = start + frame["bytes"]
        for pc in range(start, end):
            requests[pc] = component_bytes(boot, inst, pc, min(24, end-pc))
    first = gnu_decode(primary, list(requests.items()))
    second = gnu_decode(optional, list(requests.items()))
    original, other, selected = {}, {}, {}
    for a, b in zip(first, second):
        pc = a["address"]
        require(b["address"] == pc, "Decoder request order differs")
        original[pc], other[pc] = a, b
        choice = b if a.get("decode_error") and not b.get("decode_error") and b["opcode"] in EXPSTATE else a
        selected[pc] = dict(choice, decoder_provider="QEMU_EXPSTATE_table" if choice is b else "GNU_2_42")

    functions, supplemental, common, disagreements = [], [], 0, []
    seen_global = set()
    for frame in frames:
        seen, edges, outside, loops = graph(frame, selected)
        refs, calls, updates = constants(frame, seen, edges, boot, inst)
        instructions = []
        for pc, row in sorted(seen.items()):
            if pc not in seen_global:
                if row["decoder_provider"] == "QEMU_EXPSTATE_table":
                    supplemental.append(dict(pc=hex(pc), instruction=row,
                                             original_bytes=requests[pc][:row["length"]].hex()))
                a, b = original[pc], other[pc]
                if not a.get("decode_error") and not b.get("decode_error"):
                    if operand_signature(a) == operand_signature(b):
                        common += 1
                    else:
                        disagreements.append(dict(pc=hex(pc), GNU=a, QEMU=b))
                seen_global.add(pc)
            instructions.append(dict(row, original_bytes=requests[pc][:row.get("length", 3)].hex()))
        functions.append(dict(frame=frame, decoded_nodes=len(seen), dataflow_updates=updates,
                              decoder_boundaries=[r for r in seen.values() if r.get("decode_error")],
                              external_control_edges=outside,
                              hardware_loops=[dict(begin=hex(a), end=hex(b)) for a, b in loops],
                              constant_address_references=refs, calls=calls, instructions=instructions,
                              control_edges={hex(pc): [hex(v) for v in targets] for pc, targets in edges.items()}))
    # Supplementation does not excuse conflicting independently decoded instructions.
    require(not disagreements, "Common original instructions disagree between decoder configurations")
    require(any(r["pc"] == "0x13e22eee" and r["instruction"]["opcode"] == "wur.expstate"
                for r in supplemental), "Expected original startup user-register write not reached")
    require(any(r["pc"] == "0xffe1a9a" and r["instruction"]["opcode"] == "clrb_expstate"
                for r in supplemental), "Expected sample-handler EXPSTATE clear not reached")
    handler = next(f for f in functions if f["frame"]["entry"] == "0xffe1a94")
    require(not handler["decoder_boundaries"] and not handler["external_control_edges"],
            "Sample handler still has an undecoded/control-flow boundary")
    out.mkdir(parents=True, mode=0o700)
    sources = [Path(__file__), Path("tools/gx9_is_peer_control_inventory.py"),
               Path("tools/gx9_is_peer_startup_audit.py"), Path("tools/gx9_xtensa_expstate_decoder_build.py")]
    for path in sources:
        dest = out / "sources" / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(path.read_bytes())
    (out / "functions.json").write_text(json.dumps(functions, indent=2) + "\n")
    (out / "sample-handler.json").write_text(json.dumps(handler, indent=2) + "\n")
    sample_callers = [dict(function=f["frame"]["entry"], **c) for f in functions
                      for c in f["calls"] if c["target"] == "0xffe1a94"]
    literal_refs = []
    for name, raw, base in (("apu_boot", boot, 0x13E20400), ("apu_inst", inst, 0x0FFE0000)):
        pattern = struct.pack("<I", 0x0FFE1A94)
        at = 0
        while (at := raw.find(pattern, at)) >= 0:
            literal_refs.append(dict(component=name, address=hex(base+at)))
            at += 1
    report = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(), scope=__doc__,
                  original_peer_components=PEER_HASHES, functions=len(functions),
                  decoded_control_flow_nodes=sum(f["decoded_nodes"] for f in functions),
                  combined_decoder_boundaries_in_FDEs=sum(len(f["decoder_boundaries"]) for f in functions),
                  independently_agreeing_common_instructions=common,
                  supplemental_EXPSTATE_instructions=supplemental,
                  functions_sha256=sha((out / "functions.json").read_bytes()),
                  sample_handler_sha256=sha((out / "sample-handler.json").read_bytes()),
                  sample_handler_direct_callers=sample_callers,
                  sample_handler_pointer_literals=literal_refs,
                  sample_handler_constant_references=handler["constant_address_references"],
                  source_pins=[dict(path=str(p), sha256=sha(p.read_bytes())) for p in sources],
                  decoder_manifests=[dict(path=str(p), sha256=sha(p.read_bytes()))
                                     for p in (primary_manifest, optional_manifest)],
                  original_GNU_rejections_not_relabelled=True, primary_GNU_decoder_unchanged=True,
                  core_configuration_or_user_register_hardware_proven=False,
                  target_execution_or_ready_success_supplied=False,
                  camera_contacted=False)
    (out / "summary.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: report[k] for k in ("functions", "decoded_control_flow_nodes",
                                           "combined_decoder_boundaries_in_FDEs",
                                           "independently_agreeing_common_instructions")}), flush=True)
    print(json.dumps(dict(supplemental=[dict(pc=r["pc"], opcode=r["instruction"]["opcode"])
                                       for r in supplemental], sample_handler_calls=handler["calls"],
                          sample_handler_references=handler["constant_address_references"])), flush=True)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--primary-manifest", type=Path, default=Path("work/toolchain/xtensa-gnu-decoder-3/build.json"))
    parser.add_argument("--optional-manifest", type=Path, default=Path("work/toolchain/xtensa-qemu-controller-decoder-4/build.json"))
    args = parser.parse_args()
    inventory(args.out, args.primary_manifest, args.optional_manifest)
