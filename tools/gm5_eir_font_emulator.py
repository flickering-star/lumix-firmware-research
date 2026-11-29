#!/usr/bin/env python3
"""Render EIR captions with the installed native font engine, entirely offline.

This tests glyph rasterization into bounded RAM. The display client, RPC,
framebuffer composition and camera screen are not emulated by this probe.
"""
from __future__ import annotations

import argparse
import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import struct
import zlib

from gm5_eir_emulator import PRESERVED
from gm5_eir_ui_interaction import RECORD, template
from gm5_emulator import REGISTERS, put, run_scenario, sha
from gm5_region_persistence import call

FLASH = Path("captures/gm5-flash-backup-9z320rtf/result/flash32m.bin")
FLASH_SHA = "c51dca467a8bd24c0be75915acb54692f9213a7d7b9896c5e50a010d830a35ca"
GUI_SHA = "5e59a45117179101881b5be459056faa86759524a3a60f570787d138b35305c2"
BITMAP, STRIDE, HEIGHT, GUARD = 0x70060000, 512, 40, b"\xa5"*256
EIR_BACKEND = Path("work/toolchain/gdb-mn10300-build/gm5-mn103-sim-write_guard_gui")


def png(path: Path, pixels: bytes, width: int, height: int) -> None:
    """Losslessly display the native 0..15 coverage bytes as grayscale."""
    def chunk(tag, payload):
        return (struct.pack(">I", len(payload))+tag+payload
                +struct.pack(">I", zlib.crc32(tag+payload)))
    rows = b"".join(b"\0"+pixels[y*width:(y+1)*width] for y in range(height))
    path.write_bytes(b"\x89PNG\r\n\x1a\n"
                     +chunk(b"IHDR", struct.pack(">2I5B", width, height, 8, 0, 0, 0, 0))
                     +chunk(b"IDAT", zlib.compress(rows))+chunk(b"IEND", b""))


def tests(output: Path, native: dict, backend: Path = EIR_BACKEND) -> dict:
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    flash = FLASH.read_bytes()
    if len(flash) != 0x2000000 or sha(flash) != FLASH_SHA:
        raise ValueError("The retained complete installed NOR backup differs")
    gui = flash[0x800000:0x1400000]
    if sha(gui) != GUI_SHA:
        raise ValueError("The installed native GUI/font resource image differs")
    gui_path = output/"installed-gui.bin"
    gui_path.write_bytes(gui)
    gui_path.chmod(0o400)
    seed = template(native)
    seed["maps"].append([0x40800000, len(gui)])
    seed["images"].append({"path": str(gui_path), "address": 0x40800000, "sha256": GUI_SHA})
    seed["rom_write_protection"].append({"address": 0x40800000, "size": len(gui)})
    seed["budget"], seed["trace_every"] = 5000000, 1000
    seed["assumptions"].append("Calls the unchanged native font engine with a bounded RAM bitmap, without display RPC, display-client flag writes or host glyph generation.")

    def execute(spec, code, directory):
        spec["memory"].append(put(0x70008000, code+b"\xff"))
        spec["registers"].update(pc=0x70008000, sp=0x700F0000)
        spec["stops"] = {"returned": 0x70008000+len(code)}
        result = run_scenario(spec, backend, directory)
        cpu = result["result"]
        if (cpu["stop"] != "returned" or int(cpu["registers"][0], 0)
                or cpu["rom_write_protection"]["write_attempts"]):
            raise ValueError(f"Native font execution failed:{directory}:{cpu}")
        for name, wanted in PRESERVED.items():
            if int(cpu["registers"][REGISTERS[name]], 0) != wanted:
                raise ValueError(f"Native font engine damaged preserved{name}")
        return result

    initialized = output/"font-initialization"
    init = execute(copy.deepcopy(seed), call(b"", 0x4023AEAD, 0xF0, 52), initialized)
    ram = (initialized/"ram.data").read_bytes()
    allocator, handle = struct.unpack_from("<II", ram, 0xA68484)
    if not (0x70000000 <= allocator < 0x71000000 and 0x70000000 <= handle < 0x71000000):
        raise ValueError("Native font initialization returned no RAM allocator/engine")
    if ram[0xA917F4]:
        raise ValueError("This isolated rasterization proof must not enable the RPC display client")

    # Restore all regions from one completed native execution, including its
    # RTOS locks/pools. Mixing an old kernel snapshot with new RAM is invalid.
    resumed = copy.deepcopy(seed)
    for image in resumed["images"]:
        for dump in seed["dumps"]:
            path = initialized/dump["name"]
            if image["address"] == dump["address"] and path.exists():
                image.update(path=str(path), sha256=sha(path.read_bytes()))
                break
    resumed["dumps"] = [
        {"name": "bitmap.data", "address": BITMAP, "size": STRIDE*HEIGHT},
        {"name": "before.data", "address": BITMAP-len(GUARD), "size": len(GUARD)},
        {"name": "after.data", "address": BITMAP+STRIDE*HEIGHT, "size": len(GUARD)},
        {"name": "display-client.data", "address": 0x70A917F4, "size": 4},
    ]
    cases, rows = [], []
    for resource in [*range(7800, 7809), *range(7810, 7815)]:
        spec = copy.deepcopy(resumed)
        spec["name"] = f"native_glyph_{resource}"
        spec["memory"] += [put(BITMAP-len(GUARD), GUARD), put(BITMAP, bytes(STRIDE*HEIGHT)),
                           put(BITMAP+STRIDE*HEIGHT, GUARD),
                           put(0x700F0004, struct.pack("<I", BITMAP)),
                           put(RECORD, struct.pack("<6H", 256, 512, 5120, 3584, 4352, 0xE1C1))]
        # Resolve through the patched original resource entry; pass that actual
        # UTF-16 pointer into the unchanged bitmap rasterizer4023b516.
        code = b"\xfc\xcc"+struct.pack("<I", resource)
        code = call(code, 0x7BD605AA, 0, 0)
        code += b"\x91\x90\0"  # MOV A0,A1; MOV0,A0 (native default font style).
        code += b"\xfc\xcc"+struct.pack("<I", STRIDE)+b"\xfc\xcd"+struct.pack("<I", HEIGHT)
        code = call(code, 0x4023B516, 0xF0, 112)
        directory = output/spec["name"]
        result = execute(spec, code, directory)
        raw = (directory/"bitmap.data").read_bytes()
        if (not any(raw) or max(raw) > 15
                or (directory/"before.data").read_bytes() != GUARD
                or (directory/"after.data").read_bytes() != GUARD
                or any((directory/"display-client.data").read_bytes())):
            raise ValueError("Native glyphs are empty, exceed4-bit coverage or overrun their bitmap")
        points = [(i % STRIDE, i//STRIDE) for i, value in enumerate(raw) if value]
        bounds = [min(x for x, _ in points), min(y for _, y in points),
                  max(x for x, _ in points)+1, max(y for _, y in points)+1]
        if bounds[2] >= STRIDE or bounds[3] >= HEIGHT:
            raise ValueError("The caption reaches the bounded raster's clipping edge")
        rows.append(raw)
        cases.append({"resource_id": resource, "bitmap_sha256": sha(raw), "nonzero_pixels": len(points),
                      "bounds": bounds, "execution": result})
    # A contact sheet contains ONLY byte-scaled native raster output.
    sheet = b"".join(bytes(value*17 for value in raw) for raw in rows)
    png(output/"native-captions.png", sheet, STRIDE, HEIGHT*len(rows))
    report = {"schema": 1, "time_utc": datetime.now(timezone.utc).isoformat(),
              "native_build": {k: native[k] for k in ("main_sha256", "secondary_sha256", "symbols")},
              "gui_sha256": GUI_SHA, "font_initialization": init, "font_engine": hex(handle),
              "cases": cases, "native_glyph_rasterization_verified": True,
              "display_client_enabled": False, "display_callback_pixels_verified": False,
              "camera_contacted": False, "image_pipeline_hook_implemented": False,
              "driver_sha256": sha(Path(__file__).read_bytes())}
    (output/"summary.json").write_text(json.dumps(report, indent=2)+"\n")
    (output/"driver-source.py").write_bytes(Path(__file__).read_bytes())
    print(f"Passed{len(cases)}native caption rasterization cases", flush=True)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--native-build", type=Path, required=True)
    parser.add_argument("--backend", type=Path, default=EIR_BACKEND)
    args = parser.parse_args()
    tests(args.out, json.loads(args.native_build.read_text()), args.backend)
