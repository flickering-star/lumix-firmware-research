#!/usr/bin/env python3
"""Compare the retained partial GM1S read with decoded official GM1 1.1.

Offline only: validate every saved response against the dump, pin all source
hashes, and check native layout references. This never opens a USB device or
creates a flash image. Native interpretation is static, not target execution.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

from gh2_debug_verify import checked_disassembly
from panasonic_upd import parse

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from apps.lumix_updater.protocol import read_reply

BASE = 0x40000000
CAPTURE_BYTES = 30944256
CAPTURE_SHA = "21020554919ed257e7791a8719fca574987f2bc449025f25129f0c48732f8ca7"
READER_SHA = "ae9f275510a56740852c1862b4d8855b08ed4b47dce511d7f0fe6788e7b61b25"
OFFICIAL_SHA = "3e8b4aab23f79db160cd016af0e466011f047add07bb7441c642f6b70df30d90"
# The GM1 map is from its official component directory and decoded payloads.
# GM1S main/gui boundaries are observed native resource-base references;
# secondary bounds are independently present in its original copy loop.
COMPONENTS = (
    ("program", "00_program.decoded.bin", 0, 0x900000, 0, 0x800000,
     "a96fb6da618b33207db0d357ac5e2513583aaa71dd01df44bed498e63992fabe"),
    ("guires", "01_guires.decoded.bin", 0x900000, 0x1400000, 0x800000, 0x1400000,
     "e8e364a8d6593d60941df82ebe7552b6eb4a200ccd115c8b92d081341a6fc48d"),
    ("program2", "02_program2.decoded.bin", 0x1400000, 0x1760000, 0x1400000, 0x1760000,
     "7e8c7d96a95a505d5500fafbd076a56e95f27267708c1f02deb2606fcd304968"),
    ("armcode", "03_armcode.decoded.bin", 0x1760000, 0x1AA0000, 0x1760000, 0x1AA0000,
     "f9918698295c495373a41dcc8689c4faa05ac9aee8965ee2118ba29a3b1b1124"),
    ("other", "04_other.decoded.bin", 0x1B40000, 0x1EC0000, 0x1B40000, 0x1EC0000,
     "a2368124c44360d805968200249bd0f20172748a4b410ab6c2ae7454b2b07454"),
    ("eep", "05_eep.decoded.bin", 0x1FA0000, 0x2000000, 0x1FA0000, 0x2000000,
     "9e7f1ea599b8ef41559a5911b6933d5c9ca2a5ee8c7199c2bd5ee3a36d2c5b5e"),
)
REGIONS = (
    ("gm1", "reset", 0x40000000, 0x40000038),
    ("gm1s", "reset", 0x40000000, 0x40000038),
    ("gm1", "initialized_data_copy", 0x4000018F, 0x400001AF),
    ("gm1s", "initialized_data_copy", 0x4000018F, 0x400001AF),
    ("gm1", "secondary_copy", 0x400510DD, 0x4005121D),
    ("gm1s", "secondary_copy", 0x4001E7CD, 0x4001E90D),
    ("gm1", "font_resource_base", 0x402504D6, 0x402504E2),
    ("gm1s", "font_resource_base", 0x40238927, 0x40238933),
    ("gm1s", "ahx_file_selection", 0x401330F7, 0x4013319D),
    ("gm1s", "ahx_reader", 0x40237952, 0x40237A39),
    ("gm1s", "ahx_parser", 0x40237B77, 0x40237C5D),
    ("gm1s", "ahx_extent", 0x40133266, 0x40133294),
)


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def compare(capture: Path, decoded: Path, official: Path, decoder: Path, out: Path) -> dict:
    dump_path = capture / "nor-window.bin"
    dump = dump_path.read_bytes()
    require(len(dump) == CAPTURE_BYTES and sha(dump) == CAPTURE_SHA,
            "Expected the pinned partial GM1S capture")
    terminal = json.loads((capture / "report.json").read_text())
    manifest = json.loads((capture / "manifest.json").read_text())
    require(terminal["verified_bytes"] == len(dump)
            and terminal["nor_window_sha256"] == sha(dump)
            and terminal["complete"] is False
            and terminal["target_bytes"] == 0x2000000
            and terminal["model"] == "DMC-GM1S"
            and int(terminal["base"], 16) == BASE
            and terminal["camera_ram_or_flash_writes"] == 0,
            "GM1S terminal report differs")
    require(manifest["reader_sha256"] == READER_SHA
            and sha((capture / "reader-source.py").read_bytes()) == READER_SHA
            and manifest["base"] == BASE and manifest["block_bytes"] == 1024,
            "GM1S capture reader or mapping differs")
    frames = 0
    with (capture / "frames.jsonl").open() as events:
        for line in events:
            event = json.loads(line)
            payload = read_reply(bytes.fromhex(event["response_hex"]))
            offset = frames * 1024
            require(event["address"] == BASE + offset and len(payload) == 1024
                    and dump[offset:offset + 1024] == payload,
                    f"Saved response/address differs at block {frames}")
            frames += 1
    require(frames * 1024 == len(dump), "Dump has bytes without verified responses")
    official_bytes = official.read_bytes()
    require(sha(official_bytes) == OFFICIAL_SHA, "Official GM1 package differs")
    directory = {entry["name"]: entry for entry in parse(official_bytes, expected_model="GM1")}

    components = []
    originals = {}
    for name, filename, start, end, s_start, s_end, digest in COMPONENTS:
        original = (decoded / filename).read_bytes()
        require(len(original) == end - start and sha(original) == digest,
                f"Decoded GM1 {name} differs")
        entry = directory[name]
        require(entry["size"] == end-start and entry["destination_offset_candidate"] == start
                and entry["field32_hex"] == digest, f"Official GM1 {name} directory differs")
        originals[name] = original
        available = max(0, min(s_end, len(dump)) - s_start)
        observed = dump[s_start:s_start + available]
        same_size = end - start == s_end - s_start
        item = dict(name=name, gm1_start=hex(BASE + start), gm1_end_exclusive=hex(BASE + end),
                    gm1_bytes=len(original), gm1_sha256=digest,
                    gm1s_start=hex(BASE + s_start), gm1s_end_exclusive=hex(BASE + s_end),
                    gm1s_window_bytes=s_end - s_start, gm1s_captured_bytes=available,
                    gm1s_window_complete=available == s_end - s_start,
                    gm1s_captured_sha256=sha(observed) if available else None,
                    compared_bytes=min(available, len(original)),
                    compared_prefix_equal=observed[:min(available, len(original))]
                    == original[:min(available, len(original))] if available else None,
                    complete_compared_windows_identical=(same_size and observed == original)
                    if available == s_end - s_start else None)
        if name in ("armcode", "other", "eep"):
            item["gm1s_end_basis"] = "GM1 comparison window only; GM1S full extent not established"
        components.append(item)
    require(all(c["complete_compared_windows_identical"] is False for c in components[:4]),
            "Expected four distinct complete native/resource windows")
    require(components[4]["compared_prefix_equal"] is True
            and components[4]["gm1s_window_complete"] is False
            and components[5]["gm1s_captured_bytes"] == 0,
            "Observed matching-prefix/unread-tail facts differ")

    data = {"gm1": originals["program"], "gm1s": dump}
    paths = {"gm1": decoded / "00_program.decoded.bin", "gm1s": dump_path}
    regions = []
    for model, name, start, end in REGIONS:
        listing, count = checked_disassembly(paths[model], data[model], decoder, BASE, start, end)
        (out / f"{model}-{name}.asm").write_text(listing)
        regions.append(dict(model=model, name=name, start=hex(start), end_exclusive=hex(end),
                            instruction_count=count, native_sha256=sha(data[model][start-BASE:end-BASE]),
                            raw_annotations_match_source=True))

    native_checks = []
    for model, raw, source_start, source_end, font_pc, font_base, copy_at in (
        ("gm1", data["gm1"], 0x405A3884, 0x405AB54C, 0x402504D6, 0x40900000, 0x400511D6),
        ("gm1s", dump, 0x40629E74, 0x406318B0, 0x40238927, 0x40800000, 0x4001E8C6),
    ):
        for pc, opcode, value in ((0x4000018F, b"\xfc\xdc", source_start),
                                  (0x40000195, b"\xfc\xcd", source_end),
                                  (0x4000019F, b"\xfc\xdd", 0x70000000),
                                  (font_pc, b"\xfc\xcc", font_base),
                                  (copy_at, b"\xfc\xdd", 0x41400000),
                                  (copy_at + 6, b"\xfc\xcd", 0x7BC00000),
                                  (copy_at + 40, b"\xfc\xd9", 0x41760000)):
            require(raw[pc-BASE:pc-BASE+6] == opcode + struct.pack("<I", value),
                    f"Native {model} immediate differs at {pc:#x}")
        font = (originals["guires"] if model == "gm1" else dump[font_base-BASE:])
        require(font.startswith(b"FDL Font"), "Font header does not match native resource base")
        native_checks.append(dict(model=model, initialized_data_source_start=hex(source_start),
                                  initialized_data_source_end_exclusive=hex(source_end),
                                  initialized_data_bytes=source_end-source_start,
                                  initialized_data_destination="0x70000000",
                                  initialized_data_ram_end_exclusive=hex(0x70000000+source_end-source_start),
                                  font_base_reference=hex(font_pc), font_base=hex(font_base),
                                  secondary_copy=hex(copy_at), secondary_source="0x41400000",
                                  secondary_source_end_exclusive="0x41760000",
                                  secondary_runtime_destination="0x7bc00000"))
    require(data["gm1"][:0x38] == dump[:0x38], "Reset prefix differs")
    require(data["gm1"][0x511D6:0x5121D] == dump[0x1E8C6:0x1E90D],
            "Original secondary copy tails differ")

    strings = []
    for pc, address, text in ((0x401330FE, 0x40396D68, b"A:\\GM1S.AHX\0"),
                              (0x40133125, 0x40396D74, b"A:\\GM1SE.AHX\0")):
        require(dump[address-BASE:address-BASE+len(text)] == text
                and dump[pc-BASE:pc-BASE+6] == b"\xfc\xdc" + struct.pack("<I", address),
                "GM1S AHX filename or native reference differs")
        strings.append(dict(reference=hex(pc), address=hex(address), filename=text[:-1].decode()))
    calls = []
    for pc, target in ((0x40133111, 0x40237952), (0x40133138, 0x40237952),
                       (0x4013314A, 0x40133266), (0x402379D3, 0x40237B77),
                       (0x40133194, 0x7BD23603)):
        offset = pc - BASE
        opcode = dump[offset]
        require(opcode in (0xCD, 0xDD), f"Expected relative call at {pc:#x}")
        actual = (pc + struct.unpack_from("<h" if opcode == 0xCD else "<i", dump, offset+1)[0]) & 0xFFFFFFFF
        require(actual == target, f"GM1S call target differs at {pc:#x}")
        calls.append(dict(address=hex(pc), target=hex(target)))
    for pc in (0x40133105, 0x4013312C):
        require(dump[pc-BASE:pc-BASE+6] == b"\xfc\xdd\0\0\x20\xb3",
                "GM1S AHX staging base differs")

    return dict(schema=1, scope="Static offline GM1S partial capture versus official GM1 1.1",
                verifier_sha256=sha(Path(__file__).read_bytes()),
                protocol_verifier_sha256=sha((REPO / "apps/lumix_updater/protocol.py").read_bytes()),
                decoder_sha256=sha(decoder.read_bytes()),
                gm1_official_package_sha256=OFFICIAL_SHA,
                gm1s_capture=dict(bytes=len(dump), sha256=sha(dump), base=hex(BASE),
                                  end_exclusive=hex(BASE+len(dump)), target_bytes=0x2000000,
                                  complete=False, verified_saved_responses=frames,
                                  terminal_error=terminal["error"], reader_sha256=READER_SHA),
                components=components, instruction_regions=regions, native_layout=native_checks,
                identical_reset_prefix_bytes=0x38, identical_secondary_copy_tail_bytes=0x47,
                gm1s_ahx=dict(filenames=strings, calls=calls, staging_base="0xb3200000",
                              reader="0x40237952", parser="0x40237b77",
                              interpretation="S3 sequential-image-offset reader; static native review only"),
                limits=dict(camera_contacted=False, firmware_or_settings_written=False,
                            gm1s_official_container_available=False, gm1s_complete_backup=False,
                            gm1s_other_complete=False, gm1s_eep_read=False,
                            complete_ram_map_verified=False, physical_ahx_entry_verified=False,
                            cross_model_install_compatibility=False))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("--gm1-decoded", type=Path, default=Path("work/gm1-v11-decoded"))
    parser.add_argument("--gm1-official", type=Path, default=Path("firmware/official-gm1-v11/GM1__V11.bin"))
    parser.add_argument("--decoder", type=Path, default=Path("work/toolchain/mn10300/mn103-dis"))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "verifier-source.py").write_bytes(Path(__file__).read_bytes())
    result = compare(args.capture, args.gm1_decoded, args.gm1_official, args.decoder, args.out)
    (args.out / "report.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(dict(saved_responses=result["gm1s_capture"]["verified_saved_responses"],
                          native_regions=len(result["instruction_regions"]),
                          compared_components=len(result["components"]),
                          report=str(args.out / "report.json"))))


if __name__ == "__main__":
    main()
