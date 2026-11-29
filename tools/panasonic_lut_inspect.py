#!/usr/bin/env python3
"""Inspect official Panasonic LUT files without assuming a rendering algorithm."""
from __future__ import annotations

import argparse
from collections import Counter
from decimal import Decimal, ROUND_FLOOR, ROUND_HALF_EVEN, ROUND_HALF_UP
import hashlib
import json
import math
from pathlib import Path
import re
import zipfile


SOURCES = Path("work/panasonic-lut-sources-1")


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def numeric_row(line: str, *, integer=False) -> tuple:
    tokens = line.split()
    if len(tokens) != 3:
        raise ValueError("A LUT row must contain exactly three channel values")
    if integer and any(not re.fullmatch(r"[0-9]+", token) for token in tokens):
        raise ValueError("VLT outputs must be decimal integers")
    values = tuple(int(token) if integer else float(token) for token in tokens)
    if any(not math.isfinite(value) for value in values):
        raise ValueError("LUT values must be finite")
    return values


def parse(raw: bytes, extension: str) -> dict:
    if len(raw) > 8*1024*1024:
        raise ValueError("LUT exceeds the research fixture size limit")
    extension = extension.lower()
    if extension == ".vlt":
        lines = raw.decode("ascii").splitlines()
        if (len(lines) < 4 or lines[0].strip() != "# panasonic vlt file version 1.0"
                or not re.fullmatch(r'# source vlt file "[^"\r\n]*"', lines[1].strip())
                or lines[2].strip() != "LUT_3D_SIZE 17" or lines[3].strip()):
            raise ValueError("VLT does not match the manufacturer Rev1.0 header/profile")
        rows = [numeric_row(line, integer=True) for line in lines[4:] if line.strip()]
        if len(rows) != 17**3 or any(not 0 <= value <= 4095 for row in rows for value in row):
            raise ValueError("VLT requires4913rows with outputs0..4095")
        return {"format": "Panasonic VLT Rev1.0", "size": 17, "rows": rows,
                "input_anchors": list(range(0, 4096, 256))+[4095],
                "order": "red_fastest_then_green_then_blue", "comments": lines[:2]}
    if extension != ".cube":
        raise ValueError("Only VLT and3D Cube are in this inspector's profile")
    size, rows, comments, headers, domain = None, [], [], [], {}
    for line in raw.decode("utf-8-sig").splitlines():
        line = line.strip()
        if not line: continue
        if line.startswith("#"):
            comments.append(line); continue
        words = line.split()
        if words[0] == "TITLE":
            if rows or not re.fullmatch(r'TITLE\s+"[^"\r\n]*"', line):
                raise ValueError("Invalid Cube title")
            headers.append(line); continue
        if words[0] == "LUT_3D_SIZE":
            if size is not None or rows or len(words) != 2 or not words[1].isdigit():
                raise ValueError("Invalid or repeated Cube size")
            size = int(words[1])
            if not 2 <= size <= 33:
                raise ValueError("Cube grid is outside the researched2..33profile")
            continue
        if words[0] in ("DOMAIN_MIN", "DOMAIN_MAX"):
            if words[0] in domain or rows:
                raise ValueError("Invalid or repeated Cube domain")
            domain[words[0]] = numeric_row(" ".join(words[1:])); continue
        if size is None:
            raise ValueError("Cube data or an unsupported directive precedes its3D size")
        rows.append(numeric_row(line))
        if len(rows) > size**3:
            raise ValueError("Cube has excess rows")
    if size is None or len(rows) != size**3:
        raise ValueError("Cube row count differs from its declared grid")
    low, high = domain.get("DOMAIN_MIN", (0, 0, 0)), domain.get("DOMAIN_MAX", (1, 1, 1))
    if any(a >= b for a, b in zip(low, high)):
        raise ValueError("Cube domain must increase on every axis")
    return {"format": "3D Cube", "size": size, "rows": rows, "comments": comments,
            "headers": headers, "explicit_domain": domain,
            "order": "red_fastest_for_the_observed_official_files"}


def compare_quantel(cube: bytes, quantel: bytes) -> list[dict]:
    parsed = parse(cube, ".cube"); size = parsed["size"]
    lines = quantel.decode("ascii").splitlines()
    if lines[:4] != ["max value 1023", f"vertices {size}", "blue is fastest changing", "red is slowest changing"]:
        raise ValueError("Quantel fixture does not have the documented original header")
    marker = lines.index("cube data")
    txt = [numeric_row(line, integer=True) for line in lines[marker+2:] if line.strip()]
    if len(txt) != size**3:
        raise ValueError("Quantel grid differs")
    values = []
    for r in range(size):
        for g in range(size):
            for b in range(size):
                values.extend(zip(parsed["rows"][r+size*g+size*size*b], txt[b+size*g+size*size*r]))
    hypotheses = []
    for scale in (1023, 1024):
        for label, rounding in (("floor", ROUND_FLOOR), ("half_even", ROUND_HALF_EVEN), ("half_up", ROUND_HALF_UP)):
            differences = [abs(max(0, min(1023, int((Decimal(str(a))*scale).to_integral_value(rounding=rounding))))-b)
                           for a, b in values]
            hypotheses.append({"cube_multiplier": scale, "host_rounding": label, "clip": [0, 1023],
                               "maximum_difference": max(differences), "different_values": sum(bool(x) for x in differences),
                               "compared_values": len(differences), "camera_algorithm_established": False})
    return hypotheses


def inspect(output: Path) -> dict:
    manifest = json.loads((SOURCES/"archives.json").read_text())
    observed = []
    for source in manifest["sources"]:
        path = Path(source["path"])
        if digest(path.read_bytes()) != source["sha256"]:
            raise ValueError("Official source archive changed")
        members = {item["name"]: item for item in source["files"]}
        with zipfile.ZipFile(path) as archive:
            for name, member in members.items():
                suffix = Path(name).suffix.lower()
                if suffix not in (".cube", ".vlt"): continue
                raw = archive.read(name)
                if digest(raw) != member["sha256"]:
                    raise ValueError("Official source member changed")
                lut = parse(raw, suffix); rows = lut.pop("rows")
                lut.update(archive=path.name, name=name, sha256=digest(raw), row_count=len(rows),
                           minimum=[min(row[c] for row in rows) for c in range(3)],
                           maximum=[max(row[c] for row in rows) for c in range(3)])
                observed.append(lut)
    with zipfile.ZipFile(SOURCES/"VLog_to_V709_forV35_EN.zip") as archive:
        prefix = "VLog_to_V709_forV35_EN/VLog_to_V709_forV35_ver100"
        comparison = compare_quantel(archive.read(prefix+".cube"), archive.read(prefix+".txt"))
    result = {"schema": 1, "scope": "Actual official Panasonic LUT structures and numerical relationships; rendering implementation unresolved",
              "sources": manifest["sources"], "file_count": len(observed),
              "counts": dict(Counter(item["format"] for item in observed)), "files": observed,
              "legacy_cube_quantel_hypotheses": comparison, "interpolation_implemented_or_proven": False,
              "camera_contacted": False, "driver_sha256": digest(Path(__file__).read_bytes())}
    if output.exists():raise ValueError("Output already exists")
    output.write_text(json.dumps(result, indent=2)+"\n")
    print(json.dumps({"files": len(observed), "counts": result["counts"], "comparison": comparison}), flush=True)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(); inspect(args.out)


if __name__ == "__main__":main()
