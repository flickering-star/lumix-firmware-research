#!/usr/bin/env python3
"""Trace retained GM5 file-open callers and simple computed constants offline.

Uses the existing GNU listing, checking every listed instruction against pinned
images. This is deliberately a limited straight-line analysis, not an emulator
or a proof of full program reachability. It does not access USB or create an
update image.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
IMAGES = (
    ("retained-main-with-region-change", "work/gm5-region-package-2/expected-region-main.bin",
     0x40000000, "5364cde77a78a40fce270bf1c24642a9fbd2e6d7d3501bb38d8b806548a48d67"),
    ("retained-secondary-0111", "work/gm5-emulator-installed-initializers-final/private-inputs/installed-program2.bin",
     0x7bc00000, "d3953f29553723e7375c537f2cf8e673ade4924e6c0de161243cf106575a74e7"),
)
REGS = {"d0", "d1", "d2", "d3", "a0", "a1", "a2", "a3"}
BRANCHES = {"bra", "beq", "bne", "blt", "ble", "bgt", "bge", "bcs", "bcc",
            "bhi", "bls", "bvc", "bvs", "bpl", "bmi"}
WATCH = {
    0x402362b2: "stdio-open", 0x7bdbf34d: "filesystem-open-client",
    0x7bc7e258: "filesystem-open-error-wrapper",
    0x40239889: "update-header-reader", 0x40239c30: "alternate-update-header-reader",
    0x40239d73: "binary-range-reader", 0x40239e4f: "record-file-reader",
    0x40239f93: "ahx-reader", 0x402721b7: "marker-presence-reader",
}
NATIVE = re.compile(r"([0-9a-f]{8})\s+([^;]+);\s*([0-9a-f]+)")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def split_operands(text):
    return [s.strip() for s in re.split(r",(?![^\(\[]*[\)\]])", text) if s.strip()]


def scalar(text):
    try:
        return int(text, 0) & 0xffffffff
    except ValueError:
        return None


class Trace:
    def __init__(self, images):
        self.images = images
        self.regs = {}
        self.stack = {}

    def clear(self):
        self.regs.clear()
        self.stack.clear()

    def read(self, address, length):
        for _, _, base, raw in self.images:
            if base <= address and address + length <= base + len(raw):
                return raw[address-base:address-base+length]
        return None

    def effective(self, operand):
        if not (operand.startswith("(") and operand.endswith(")")):
            return None
        fields = [f.strip() for f in operand[1:-1].split(",")]
        values = [self.value(f) for f in fields]
        return sum(values) & 0xffffffff if all(v is not None for v in values) else None

    def value(self, operand, length=4, signed=False):
        if operand in REGS:
            return self.regs.get(operand)
        stack = re.fullmatch(r"\(([^,]+),sp\)", operand)
        if stack:
            return self.stack.get(scalar(stack[1])) if length == 4 else None
        if operand.startswith("("):
            address = self.effective(operand)
            if address is None:
                return None
            raw = self.read(address, length)
            return int.from_bytes(raw, "little", signed=signed) & 0xffffffff if raw is not None else None
        return scalar(operand)

    def string(self, address):
        if address is None:
            return None
        raw = self.read(address, 128)
        if raw is None:
            return None
        for encoding, unit in (("ascii", 1), ("utf-16le", 2)):
            terminator = b"\0" * unit
            stop = next((i for i in range(0, len(raw), unit) if raw[i:i+unit] == terminator), None)
            if stop is None or stop < unit:
                continue
            try:
                result = raw[:stop].decode(encoding)
            except UnicodeDecodeError:
                continue
            if all(32 <= ord(c) < 127 for c in result):
                return dict(address=hex(address), encoding=encoding, text=result)
        return None

    def step(self, mnemonic, operands):
        parts = split_operands(operands)
        if len(parts) == 2 and mnemonic.startswith("mov"):
            stack = re.fullmatch(r"\(([^,]+),sp\)", parts[1])
            if stack:
                # Track only an exact, full-word stack store. Partial stores
                # invalidate the containing word rather than merging bytes.
                offset = scalar(stack[1])
                if offset is not None:
                    self.stack[offset & ~3] = self.value(parts[0]) if mnemonic == "mov" and not offset & 3 else None
                return
        if mnemonic == "clr" and len(parts) == 1:
            self.regs[parts[0]] = 0
            return
        if mnemonic in ("inc", "inc4", "dec", "dec4") and len(parts) == 1:
            r = parts[0]
            v = self.regs.get(r)
            self.regs[r] = None if v is None else (v + {"inc": 1, "inc4": 4, "dec": -1, "dec4": -4}[mnemonic]) & 0xffffffff
            return
        if mnemonic in ("extbu", "exthu", "extb", "exth") and len(parts) == 1:
            r = parts[0]
            v = self.regs.get(r)
            bits = 8 if mnemonic in ("extbu", "extb") else 16
            if v is not None:
                v &= (1 << bits) - 1
                if mnemonic in ("extb", "exth") and v & (1 << (bits-1)):
                    v |= 0xffffffff ^ ((1 << bits)-1)
            self.regs[r] = v
            return
        if len(parts) != 2 or parts[1] not in REGS:
            # Unknown instructions that explicitly target a tracked register
            # invalidate that value. Comparisons, tests and stores do not.
            if mnemonic not in ("cmp", "btst", "btst1", "movm", "setlb", "nop") and parts and parts[-1] in REGS:
                self.regs[parts[-1]] = None
            return
        source, dest = parts
        if mnemonic in ("cmp", "btst", "btst1"):
            return
        if mnemonic.startswith("mov"):
            lengths = {"mov": (4, False), "movbu": (1, False), "movhu": (2, False),
                       "movbs": (1, True), "movhs": (2, True)}
            size, signed = lengths.get(mnemonic, (0, False))
            self.regs[dest] = self.value(source, size, signed) if size else None
            return
        v, d = self.value(source), self.regs.get(dest)
        if v is None or d is None:
            self.regs[dest] = None
            return
        if mnemonic == "add":
            result = d + v
        elif mnemonic == "sub":
            result = d - v
        elif mnemonic == "and":
            result = d & v
        elif mnemonic == "or":
            result = d | v
        elif mnemonic == "xor":
            result = d ^ v
        elif mnemonic in ("asl", "lsr", "asr") and v < 32:
            result = (d << v) if mnemonic == "asl" else ((d - 0x100000000 if d & 0x80000000 else d) >> v if mnemonic == "asr" else d >> v)
        else:
            result = None
        self.regs[dest] = None if result is None else result & 0xffffffff


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    if args.out.exists():
        raise ValueError("Refusing existing output")
    images = []
    for name, path, base, digest in IMAGES:
        raw = (ROOT / path).read_bytes()
        if sha(raw) != digest:
            raise ValueError("Pinned input differs: " + name)
        images.append((name, path, base, raw))
    listing = ROOT / "work/gm5-full-code-decompilation-decode-proof-3/gnu-native-spans.asm"
    export = ROOT / "work/gm5-full-code-decompilation-3/summary.json"
    summary = json.loads(export.read_text())
    if (summary["main_sha256"], summary["secondary_sha256"]) != (IMAGES[0][3], IMAGES[1][3]):
        raise ValueError("Instruction-map inputs differ")
    reset_at = {int(f["address"], 16) for f in summary["results"]}
    instructions = []
    for line in listing.read_text().splitlines():
        if not line.strip():
            continue
        match = NATIVE.fullmatch(line.strip())
        if not match:
            raise ValueError("Unknown native listing row")
        at = int(match[1], 16)
        code = bytes.fromhex(match[3])
        owner = next((i for i in images if i[2] <= at and at + len(code) <= i[2] + len(i[3])), None)
        if owner is None or owner[3][at-owner[2]:at-owner[2]+len(code)] != code:
            raise ValueError("Instruction differs from pinned input at " + hex(at))
        text = match[2].strip().split(None, 1)
        mnemonic, operands = text[0], text[1] if len(text) > 1 else ""
        if mnemonic in BRANCHES or mnemonic in ("jmp", "call", "calls"):
            target = scalar(operands.split(",", 1)[0])
            if target is not None:
                reset_at.add(target)
        instructions.append((at, code, mnemonic, operands))

    trace = Trace(images)
    calls, candidates, copies, previous_end = [], [], [], None
    for at, code, mnemonic, operands in instructions:
        if at != previous_end or at in reset_at:
            trace.clear()
        previous_end = at + len(code)
        if mnemonic in ("call", "calls", "jmp"):
            target = scalar(operands.split(",", 1)[0])
            if target == 0x7bc78fe0:
                source, size = trace.regs.get("a1"), trace.regs.get("d0")
                intersects = (source is not None and size is not None and 0 < size <= 0x800000
                              and source < 0x40450f70 and 0x40450f1c < source + size)
                copies.append(dict(at=hex(at), source=hex(source) if source is not None else None,
                    size=size, destination=hex(trace.regs["a0"]) if trace.regs.get("a0") is not None else None,
                    intersects_filename_block=intersects))
            if target in WATCH:
                stack_path = WATCH[target] in ("filesystem-open-client", "filesystem-open-error-wrapper")
                path = trace.stack.get(4) if stack_path else trace.regs.get("a0")
                argument = "caller-SP+4" if stack_path else "A0"
                if target == 0x402721b7:
                    path, argument = None, "fixed inside callee"
                calls.append(dict(at=hex(at), target=hex(target), kind=WATCH[target],
                    constants={r: hex(v) for r, v in sorted(trace.regs.items()) if v is not None},
                    filename_argument=argument,
                    filename_pointer=hex(path) if path is not None else None,
                    filename_literal=trace.string(path),
                    a0_string=trace.string(trace.regs.get("a0")), a1_string=trace.string(trace.regs.get("a1"))))
            # Keep only registers explicitly saved by the automatic CALL frame.
            saved = re.search(r"\[([^]]*)\]", operands)
            trace.regs = {r: v for r, v in trace.regs.items()
                          if mnemonic == "call" and saved and r in saved[1].split(",")}
            trace.stack.clear()
            continue
        if mnemonic in BRANCHES or mnemonic.startswith("ret") or mnemonic in ("movm", "lcs", "llt", "lne", "leq", "lhi", "lls", "lge", "lgt", "lcc"):
            trace.clear()
            continue
        before = trace.regs.copy()
        trace.step(mnemonic, operands)
        for reg, value in trace.regs.items():
            if value is not None and 0x40450f1c <= value < 0x40450f70 and before.get(reg) != value:
                candidates.append(dict(at=hex(at), register=reg, value=hex(value),
                                       instruction=mnemonic + " " + operands))

    result = dict(schema=1, model="retained GM5 0111 instruction map; main has region change",
        source_images={n: dict(path=p, sha256=sha(b)) for n, p, _, b in images},
        listing_sha256=sha(listing.read_bytes()), export_sha256=sha(export.read_bytes()),
        audit_source_sha256=sha(Path(__file__).read_bytes()),
        source_checked_instruction_rows=len(instructions),
        file_entry_calls=calls, computed_filename_candidates=candidates,
        native_memcpy_calls=copies,
        native_cpu_executed=False, camera_contacted=False, modified_firmware_created=False,
        limits=[
            "Only existing listed instructions are covered; this is not complete code discovery.",
            "Constant evaluation follows supported straight-line operations only, resetting at branch targets/gaps and invalidating volatile call outputs.",
            "Only exact straight-line word stores/loads at SP offsets are tracked. Stack aliases, RAM values, unknown arithmetic, path conditions and interprocedural returns are not solved.",
            "The retained region-modified main is explicitly pinned; no claim that the whole image is stock.",
            "An open call with a dynamic path remains unresolved; no trigger or FIRMWARE.BIN contract follows from its existence."])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + "\n")
    counts = {name: sum(c["kind"] == name for c in calls) for name in WATCH.values()}
    print(json.dumps(dict(instruction_rows=len(instructions), calls=counts,
        computed_filename_candidates=len(candidates), memcpy_calls=len(copies),
        known_memcpy_intersections=sum(c["intersects_filename_block"] for c in copies))))


if __name__ == "__main__":
    main()
