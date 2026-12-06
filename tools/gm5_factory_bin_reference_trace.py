#!/usr/bin/env python3
"""Bounded offline GM5 FIRMWARE.BIN reference audit; no CPU or device access."""
import argparse
import array
import hashlib
import json
from pathlib import Path
import sys

from gh2_debug_verify import checked_disassembly


ROOT = Path(__file__).resolve().parents[1]
INPUTS = (
    ("program", "00_program.decoded.bin", 0x40000000,
     "e6ce3a0764fd56e0f255d4412d30b1f9f73b5282b333c0fe80f16dc11833078c"),
    ("program2", "02_program2.decoded.bin", 0x7bc00000,
     "90dd3e4a19c6008571f1623e4d849f245b279473f43e3b13f8b763e6c94a53a5"),
)
REGIONS = (
    ("program", "four-byte-config-copy-and-calls", 0x40190c20, 0x40190c63),
    ("program", "second-four-byte-config-copy-prefix", 0x40190c63, 0x40190c76),
    ("program2", "unpack-42-byte-numeric-table", 0x7bdaf26c, 0x7bdaf2d8),
    ("program2", "numeric-table-40450f70-wrapper", 0x7bdaf2d8, 0x7bdaf2e6),
    ("program2", "numeric-table-40450f9a-caller", 0x7bdaa53e, 0x7bdaa58a),
    ("program2", "numeric-table-selector", 0x7bdba90d, 0x7bdba989),
    ("program2", "numeric-table-transform", 0x7bdba798, 0x7bdba90d),
    ("program2", "numeric-table-40450fc4-getter", 0x7bd0960f, 0x7bd09618),
    ("program2", "numeric-table-copy-suffix", 0x7bdab2e4, 0x7bdab31a),
)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def hits(raw, needle):
    start = 0
    while True:
        at = raw.find(needle, start)
        if at < 0:
            return
        yield at
        start = at + 1


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    if args.out.exists():
        raise ValueError("Refusing existing output")
    if sys.byteorder != "little":
        raise ValueError("The word scan requires a little-endian host")
    images = {}
    for name, filename, base, digest in INPUTS:
        path = ROOT / "work/gm5-v11-decoded-verified" / filename
        raw = path.read_bytes()
        if sha(raw) != digest:
            raise ValueError("Pinned component differs: " + name)
        images[name] = (path, raw, base)

    filename = 0x40450f4a
    lower, upper = (filename & 0xffffff) - 512, (filename & 0xffffff) + 256
    candidates, chunks = [], []
    for name, (_, raw, base) in images.items():
        for alignment in range(4):
            stop = alignment + ((len(raw) - alignment) // 4) * 4
            words = array.array("I")
            words.frombytes(raw[alignment:stop])
            for i, value in enumerate(words):
                if lower <= value & 0xffffff < upper:
                    candidates.append(dict(image=name, at=hex(base + alignment + 4*i),
                                           value=hex(value)))
        for term in (b"FIRM", b"WARE", b"ROMD", b"ATA.", b".BIN"):
            offsets = list(hits(raw, term))
            # Explicit bounded code intervals, not a complete executable map.
            code_end = 0x3a0000 if name == "program" else 0x209000
            chunks.append(dict(image=name, term=term.decode(), total=len(offsets),
                               bounded_code_end=hex(base + code_end),
                               bounded_code_hits=[hex(base + o) for o in offsets if o < code_end]))

    main_raw = images["program"][1]
    diagnostics = []
    for term in (b"vBin_SetOneRecord", b"ulBin_GetOneRecord", b"ucBin_FileAnalysis"):
        offsets = list(hits(main_raw, term + b"\r\n\0"))
        if len(offsets) != 1:
            raise ValueError("Diagnostic string differs: " + term.decode())
        address = 0x40000000 + offsets[0]
        refs = []
        for name, (_, raw, base) in images.items():
            for delta in range(len(term) + 3):
                refs.extend(dict(image=name, at=hex(base + at), delta=delta)
                            for at in hits(raw, (address + delta).to_bytes(4, "little")))
        diagnostics.append(dict(text=term.decode(), address=hex(address),
                                address_span_references=refs))

    regions = []
    for image, label, start, end in REGIONS:
        path, raw, base = images[image]
        dis, count = checked_disassembly(path, raw,
            ROOT / "work/toolchain/mn10300/mn103-dis", base, start, end)
        regions.append(dict(image=image, label=label, start=hex(start),
                            end_exclusive=hex(end), instructions=count,
                            native_sha256=sha(raw[start-base:end-base]),
                            disassembly_sha256=sha(dis.encode()), source_bytes_match=True))

    report = dict(schema=1, model="GM5 official internal 0110",
        input_sha256={name: sha(raw) for name, (_, raw, _) in images.items()},
        filename=hex(filename), low24_interval=[hex(lower), hex(upper)],
        word_candidates=candidates, string_chunks=chunks, diagnostics=diagnostics,
        native_regions=regions,
        findings={
            "configuration_reads": [dict(start="0x40450edc", bytes=4),
                                     dict(start="0x40450ee0", bytes=4)],
            "unpacked_numeric_table": dict(start="0x40450f70", bytes=42,
                operation="Unpack seven 16-bit words into 28 nibbles; widen the next 28 bytes."),
            "other_numeric_tables": ["0x40450f9a", "0x40450fc4", "0x40450fd2"],
            "verified_filename_consumer": False, "activation_condition_established": False},
        native_execution_performed=False, camera_contacted=False,
        firmware_or_card_written=False, modified_firmware_created=False,
        audit_source_sha256=sha(Path(__file__).read_bytes()),
        limits=[
            "Nearby numeric-table/configuration consumers do not identify a filename consumer.",
            "Raw low24 word matches include code/data coincidences; they are not verified pointers.",
            "The neighborhood scan does not enumerate every relative, copied or relocated string mapping.",
            "Chunk absence in bounded code intervals does not exclude bytewise name construction.",
            "Diagnostic text is not proof that the corresponding function is callable or reads/writes a file.",
            "No file-open, read/write direction, update contract or activation trigger is established."])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(dict(candidates=len(candidates), regions=len(regions),
        instruction_rows=sum(r["instructions"] for r in regions),
        verified_filename_consumer=False, native_cpu_execution=False)))


if __name__ == "__main__":
    main()
