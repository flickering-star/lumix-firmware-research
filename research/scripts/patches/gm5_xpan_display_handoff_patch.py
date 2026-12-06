#!/usr/bin/env python3
"""Revise the existing GM1/GM5 display modules after the stretching report."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct
import sys

from gh2_debug_verify import checked_disassembly
from gm5_emulator import sha
from gm5_lut_sd_native import assemble
from lumix_xpan_display_patch import PROFILES as DISPLAY, SOURCE as OLD_SOURCE
from lumix_xpan_magnifier_patch import verify as verify_parent

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from apps.lumix_updater.preservation import check_preserved

PRIVATE = Path("/Volumes/X9 Pro/lumix-firmware-research/private")
PARENT = PRIVATE / "gm5-xpan-magnifier-build-1/build.json"
SOURCE = Path("research/lumix_xpan_display_handoff.S")
CODE = DISPLAY["gm5"]["code"]
BYTES = 4096
STAGE = "xpan-native-display-handoff"
GM5_BINDINGS = dict(
    DISPLAY["gm5"]["bindings"],
    stock_dimension_tolerance=0x4025627A,
    preview_four_three=0x40165D9E,
    preview_compare_continue=0x40165D8A,
    preview_ratio_ready=0x40165DCD,
    hd_four_three=0x401DFC25,
    hd_compare_continue=0x401DFC11,
    hd_flag_store=0x401DFC55,
    playback_size_wide=0x4032392A,
    playback_size_next=0x4032391C,
    playback_size_height_store=0x4032397B,
    playback_size_width=0x702D958C,
)
GM5_HOOKS = (
    (0x40165D82, "a000c81afac80001", "xpan_preview_descriptor_ratio"),
    (0x401DFC09, "a000c81afac80001", "xpan_hd_descriptor_ratio"),
    (0x40323916, "fac80003c810", "xpan_playback_size_ratio"),
)
PROFILES = {
    "gm5": dict(parent=PARENT, bindings=GM5_BINDINGS, hooks=GM5_HOOKS,
                playback_call=0x40323909, preview_slots=(1164, 1168)),
    "gm1": dict(
        parent=PRIVATE / "gm1-xpan-magnifier-build-1/build.json",
        bindings=dict(
            DISPLAY["gm1"]["bindings"],
            stock_dimension_tolerance=0x4026CD4E,
            preview_four_three=0x40188A5E,
            preview_compare_continue=0x40188A4A,
            preview_ratio_ready=0x40188A8D,
            hd_four_three=0x401FDA43,
            hd_compare_continue=0x401FDA2F,
            hd_flag_store=0x401FDA73,
            playback_size_wide=0x40329E18,
            playback_size_next=0x40329E0A,
            playback_size_height_store=0x40329E69,
            playback_size_width=0x7022BF28,
        ),
        hooks=(
            (0x40188A42, "a000c81afac80001", "xpan_preview_descriptor_ratio"),
            (0x401FDA27, "a000c81afac80001", "xpan_hd_descriptor_ratio"),
            (0x40329E04, "fac80003c810", "xpan_playback_size_ratio"),
        ),
        playback_call=0x40329DF7, preview_slots=(1564, 1568),
    ),
}


def source(model="gm5"):
    original = OLD_SOURCE.read_text()
    replacement, extra = SOURCE.read_text().split("/* ADDITIONAL_SELECTORS */", 1)
    before = original.index("xpan_dimensions_ratio:")
    after = original.index("/* Pass the new enum", before)
    linked = original[:before] + replacement + original[after:] + extra
    for old, new in zip((1164, 1168), PROFILES[model]["preview_slots"]):
        linked = linked.replace(f"({old},sp)", f"({new},sp)")
    return linked


def jump(site, target, size):
    return b"\xdc" + struct.pack("<i", target - site) + b"\xcb" * (size - 5)


def edits_for(model, parent, module, symbols):
    profile = PROFILES[model]
    code = DISPLAY[model]["code"]
    main = Path(parent["main_path"]).read_bytes()
    at = code - 0x40000000
    if len(module) > BYTES:
        raise ValueError("Revised display module exceeds its existing envelope")
    edits = [dict(address=code, before=main[at:at + BYTES].hex(),
                  after=module.ljust(BYTES, b"\xff").hex())]
    for kind, site, original in DISPLAY[model]["hooks"]:
        length = len(bytes.fromhex(original))
        old_target = parent["symbols"]["xpan_" + kind + "_ratio"]
        if kind == "classify":
            old_target = parent["symbols"]["xpan_classify_ratio"]
        if kind == "dimensions":
            before = b"\xdd" + struct.pack("<i", old_target - site) + b"\xe0\x10"
            after = b"\xdd" + struct.pack("<i", symbols["xpan_dimensions_ratio"] - site) + b"\xe0\x10"
        else:
            symbol = "xpan_" + kind + "_ratio"
            before = jump(site, old_target, length)
            after = jump(site, symbols[symbol], length)
        if main[site - 0x40000000:site - 0x40000000 + length] != before:
            raise ValueError(f"Previous display binding differs at {site:#x}")
        if before != after:
            edits.append(dict(address=site, before=before.hex(), after=after.hex()))
    for site, preimage, symbol in profile["hooks"]:
        edits.append(dict(address=site, before=preimage,
                          after=jump(site, symbols[symbol], len(bytes.fromhex(preimage))).hex()))
    site = profile["playback_call"]
    classifier = DISPLAY[model]["bindings"]["stock_dimension_classifier"]
    edits.append(dict(
        address=site,
        before=(b"\xdd" + struct.pack("<i", classifier - site) + b"\xe0\x10").hex(),
        after=(b"\xdd" + struct.pack("<i", symbols["xpan_dimensions_ratio"] - site) + b"\xe0\x10").hex(),
    ))
    return edits


def reconstruct(parent, edits):
    data = bytearray(Path(parent["main_path"]).read_bytes())
    covered = []
    for edit in edits:
        at = edit["address"] - 0x40000000
        before, after = bytes.fromhex(edit["before"]), bytes.fromhex(edit["after"])
        end = at + len(before)
        if (len(before) != len(after) or data[at:end] != before
                or any(at < hi and lo < end for lo, hi in covered)):
            raise ValueError("Display preimage, length or edit overlap differs")
        data[at:end] = after
        covered.append((at, end))
    return bytes(data)


def verify(path):
    child = json.loads(Path(path).read_text())
    model = child["model"]
    parent_path = PROFILES[model]["parent"]
    parent = verify_parent(parent_path)
    module = Path(child["display_handoff_module"]).read_bytes()
    edits = edits_for(model, parent, module, child["display_handoff_symbols"])
    expected = reconstruct(parent, edits)
    if (child["stage"] != STAGE or child["display_handoff_parent"] != str(parent_path)
            or child["display_handoff_parent_sha256"] != sha(parent_path.read_bytes())
            or child["display_handoff_source_sha256"] != sha(source(model).encode())
            or child["display_handoff_module_sha256"] != sha(module)
            or child["display_handoff_edits"] != edits
            or child["main_sha256"] != sha(expected)
            or Path(child["main_path"]).read_bytes() != expected
            or any(child[key] != parent[key] for key in
                   ("secondary_path", "secondary_sha256", "gui_path", "gui_sha256"))):
        raise ValueError("Undeclared display-handoff change")
    check_preserved(expected, "program", "DMC-" + model.upper(), 0x0110 if model == "gm1" else 0x0111)
    return child


def build(output, model="gm5"):
    profile = PROFILES[model]
    parent_path = profile["parent"]
    parent = verify_parent(parent_path)
    code = DISPLAY[model]["code"]
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output / "builder-source.py").write_bytes(Path(__file__).read_bytes())
    binary, linked = assemble(output / "module", source(model), code,
                              "xpan_viewport_ratio", profile["bindings"])
    symbols = {k: v for k, v in linked.items() if k.startswith("xpan_")}
    module = binary.read_bytes()
    listing, count = checked_disassembly(
        binary, module, Path("work/toolchain/mn10300/mn103-dis"),
        code, code, symbols["xpan_display_handoff_end"],
    )
    (output / "module/code.asm").write_text(listing)
    edits = edits_for(model, parent, module, symbols)
    raw = reconstruct(parent, edits)
    path = output / "main.bin"
    path.write_bytes(raw)
    path.chmod(0o400)
    child = dict(
        parent, stage=STAGE, time_utc=datetime.now(timezone.utc).isoformat(),
        main_path=str(path), main_sha256=sha(raw),
        symbols=dict(parent["symbols"], **symbols),
        display_handoff_parent=str(parent_path), display_handoff_parent_sha256=sha(parent_path.read_bytes()),
        display_handoff_module=str(binary), display_handoff_module_sha256=sha(module),
        display_handoff_symbols=symbols, display_handoff_source_sha256=sha(source(model).encode()),
        display_handoff_edits=edits, display_handoff_instructions=count,
        ready_for_camera_test=False, native_validation_complete=False,
        physical_display_handoff_verified=False, update_package_produced=False,
    )
    receipt = output / "build.json"
    receipt.write_text(json.dumps(child, indent=2) + "\n")
    verify(receipt)
    return child


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--model", choices=PROFILES, default="gm5")
    args = parser.parse_args()
    result = build(args.out, args.model)
    print(json.dumps(dict(main_sha256=result["main_sha256"],
                          edits=len(result["display_handoff_edits"]))))
