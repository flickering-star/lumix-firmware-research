#!/usr/bin/env python3
"""Independently re-decode GX9 peer inventory and certify specific interfaces.

Checks actual original bytes with two unchanged source tables, then verifies
explicit interrupt-registration, loop-trigger and sample-mailbox operands.
This is static evidence, not a CPU execution, physical IRQ or sensor result.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import struct

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
from capstone.arm import ARM_OP_MEM, ARM_REG_PC
from gx9_is_negotiation_probe import BASE, PROFILES, require, sha
from gx9_is_peer_inventory import PEER_HASHES
from gx9_is_peer_startup_audit import component_bytes, gnu_decode, pin, unwind
from gx9_is_peer_expstate_inventory import decoder, operand_signature


def audit(folder, out, portable):
    require(not out.exists() and not portable.exists(), "Preserve earlier evidence")
    record = json.loads((folder / "summary.json").read_text())
    for p in record["source_pins"]:
        path = pin(Path(p["path"]), p["sha256"])
        require((folder / "sources" / path).read_bytes() == path.read_bytes(), "Archived inventory source differs")
    for name, key in (("functions.json", "functions_sha256"), ("sample-handler.json", "sample_handler_sha256")):
        pin(folder / name, record[key])
    manifests = []
    for item in record["decoder_manifests"]:
        manifests.append(pin(Path(item["path"]), item["sha256"]))
    primary, optional = decoder(manifests[0]), decoder(manifests[1], True)
    components = {}
    for version in ("14", "15"):
        root = Path("work/gx9-components-v" + version + "-decoded")
        components[version] = {n: (root / (n + ".plaintext.bin")).read_bytes() for n in PEER_HASHES}
        require(all(sha(b) == PEER_HASHES[n] for n, b in components[version].items()), "Original full peer input differs")
    require(components["14"] == components["15"], "Peer releases differ")
    boot, inst = components["15"]["apu_boot"], components["15"]["apu_inst"]
    functions = json.loads((folder / "functions.json").read_text())
    require([f["frame"] for f in functions] == unwind(boot, inst), "Original unwind-table coverage differs")
    instructions = {}
    for function in functions:
        require(not function["decoder_boundaries"], "Retained FDE has a real decoder boundary")
        start = int(function["frame"]["entry"], 0)
        end = start + function["frame"]["bytes"]
        for row in function["instructions"]:
            pc, size = row["address"], row["length"]
            require(start <= pc < pc+size <= end and pc not in instructions, "FDE instruction overlap/bounds differ")
            raw = component_bytes(boot, inst, pc, size)
            require(row["original_bytes"] == raw.hex(), "Exported instruction is not original code")
            instructions[pc] = row
    requests = [(pc, component_bytes(boot, inst, pc, row["length"]))
                for pc, row in sorted(instructions.items())]
    a = gnu_decode(primary, requests)
    b = gnu_decode(optional, requests)
    supplements, common, optional_rejects = [], 0, 0
    expected_extra = {0x0FFE1A9A: ("clrb_expstate", [0], "00120e"),
                      0x0FFE1BA3: ("setb_expstate", [0], "00100e"),
                      0x13E22EEE: ("wur.expstate", [5], "50e6f3")}
    for first, second in zip(a, b):
        pc = first["address"]
        observed = instructions[pc]
        if pc in expected_extra:
            opcode, operands, raw = expected_extra[pc]
            require(first.get("decode_error") is True and not second.get("decode_error")
                    and second["opcode"] == opcode and [o["value"] for o in second["operands"]] == operands
                    and observed["original_bytes"] == raw
                    and operand_signature(observed) == operand_signature(second)
                    and observed["decoder_provider"] == "QEMU_EXPSTATE_table",
                    "Optional EXPSTATE encoding/operand provenance differs")
            supplements.append(dict(pc=hex(pc), opcode=opcode, operands=operands, original_GNU_rejects=True))
        else:
            require(not first.get("decode_error") and operand_signature(observed) == operand_signature(first)
                    and observed["decoder_provider"] == "GNU_2_42", "Primary original decoder result differs")
        if not first.get("decode_error") and not second.get("decode_error"):
            require(operand_signature(first) == operand_signature(second), "Independent common encodings disagree")
            common += 1
        if second.get("decode_error"):
            optional_rejects += 1
    require(len(instructions) == record["decoded_control_flow_nodes"] == 9748
            and len(functions) == 170 and len(supplements) == 3 and common == 9680,
            "Original FDE/decoder coverage counts differ")

    # Assembly helpers lack FDEs. Check exact native extents separately, without
    # declaring padding or downstream code part of the reviewed functions.
    helpers = []
    for start, end in ((0x13E26DA8, 0x13E26DF1), (0x13E26DF4, 0x13E26E04),
                       (0x13E26E04, 0x13E26E26), (0x13E26E28, 0x13E26E4D)):
        pc, rows = start, []
        while pc < end:
            row = gnu_decode(primary, [(pc, component_bytes(boot, inst, pc, min(24, end-pc)))])[0]
            require(not row.get("decode_error") and pc+row["length"] <= end, "Assembly helper decoder boundary")
            rows.append(row)
            require(pc not in instructions, "Unexpected FDE/helper overlap")
            instructions[pc] = row
            pc += row["length"]
        require(pc == end and rows[-1]["opcode"] == "retw.n", "Assembly helper extent differs")
        helpers.append(dict(start=hex(start), end_exclusive=hex(end), instructions=len(rows),
                            original_sha256=sha(component_bytes(boot, inst, start, end-start))))

    checks = []
    def check(pc, opcode, operands):
        row = instructions[pc]
        require(row["opcode"] == opcode and [o["value"] for o in row["operands"]] == operands,
                "Specific original peer operands differ at " + hex(pc))
        checks.append(dict(pc=hex(pc), opcode=opcode, operands=operands))
    def word(pc):
        return struct.unpack("<I", component_bytes(boot, inst, pc, 4))[0]

    for spec in (
        (0x13E23035, "movi", [10, 3]), (0x13E23038, "l32r", [11, 0x13E22468]),
        (0x13E2303B, "call8", [0x13E26DF4]), (0x13E2303E, "movi.n", [10, 8]),
        (0x13E23040, "call8", [0x13E23054]),
        (0x13E26DF7, "mov.n", [10, 2]), (0x13E26DF9, "mov.n", [11, 3]),
        (0x13E26DFB, "mov.n", [12, 2]), (0x13E26DFD, "call8", [0x13E26DA8]),
        (0x13E26DAE, "bgei", [2, 12, 0x13E26DDD]),
        (0x13E26DB1, "l32r", [5, 0x13E225C4]), (0x13E26DB4, "slli", [8, 2, 3]),
        (0x13E26DB7, "l32r", [7, 0x13E225C8]), (0x13E26DBF, "sub", [7, 7, 8]),
        (0x13E26DC5, "bgeui", [5, 3, 0x13E26DDD]),
        (0x13E26DE1, "s32i", [3, 7, 0x58]), (0x13E26DE4, "s32i", [4, 7, 0x5C]),
        (0x13E26E11, "or", [5, 3, 2]), (0x13E26E16, "and", [5, 5, 6]),
        (0x13E26E19, "wsr.intenable", [5]),
        (0x0FFE2AAF, "l32r", [3, 0x0FFE01A8]), (0x0FFE2AB2, "movi.n", [2, 1]),
        (0x0FFE2AB7, "s32i.n", [2, 3, 0]),
        (0x0FFE2AC7, "l32i.n", [8, 2, 0]), (0x0FFE2AC9, "bnei", [8, 1, 0x0FFE2AC4]),
        (0x0FFE2ACF, "s32i.n", [3, 2, 0]), (0x0FFE2AD4, "call8", [0x0FFE2000]),
        (0x0FFE27B0, "call8", [0x0FFE0760]), (0x0FFE27C7, "call8", [0x0FFE1A94]),
        (0x0FFE1A97, "l32r", [2, 0x0FFE0140]),
        (0x0FFE1AA0, "l16ui", [8, 2, 0xFE]), (0x0FFE1AA5, "extui", [8, 8, 0, 8]),
        (0x0FFE1AA8, "bnez.n", [8, 0x0FFE1ABD]),
        (0x0FFE1AD0, "srli", [11, 11, 8]), (0x0FFE1AD3, "beqz.n", [11, 0x0FFE1AF7]),
        (0x0FFE1AE1, "l16ui", [11, 2, 0xF8]), (0x0FFE1AE7, "l16ui", [12, 2, 0xFA]),
        (0x0FFE1AED, "l16ui", [13, 2, 0xFC]), (0x0FFE1AF0, "call8", [0x0FFE18A0]),
        (0x0FFE1B24, "movi.n", [11, 3]), (0x0FFE1B26, "loopgtz", [11, 0x0FFE1B57]),
        (0x0FFE1B2F, "l16ui", [14, 11, 0xE6]), (0x0FFE1B32, "sext", [14, 14, 15]),
        (0x0FFE1B35, "s32i", [14, 9, 0x1F0]),
        (0x0FFE1B3B, "l16ui", [13, 11, 0xEC]), (0x0FFE1B41, "s32i", [13, 9, 0x1FC]),
        (0x0FFE1B47, "l16ui", [11, 11, 0xF2]), (0x0FFE1B52, "s32i", [11, 9, 0x208]),
        (0x0FFE1B6B, "movi", [15, 15]), (0x0FFE1B6E, "extui", [11, 11, 0, 7]),
        (0x0FFE1B71, "loopgtz", [15, 0x0FFE1B7E]),
        (0x0FFE1B77, "l16ui", [14, 9, 0xE0]), (0x0FFE1B7A, "addi.n", [9, 9, 2]),
        (0x0FFE1B7C, "add.n", [10, 10, 14]), (0x0FFE1B7E, "srli", [15, 10, 8]),
        (0x0FFE1B81, "add.n", [15, 10, 15]), (0x0FFE1B85, "extui", [15, 15, 0, 7]),
        (0x0FFE1B88, "beq", [11, 15, 0x0FFE1B99]),
        (0x0FFE1B93, "s32i", [10, 8, 0x44]),
        (0x0FFE1BA6, "s32i.n", [10, 9, 0]), (0x0FFE1BAD, "s16i", [10, 2, 0xFE]),
    ):
        check(*spec)
    require(word(0x13E22468) == 0x0FFE2AAC and word(0x0FFE01A8) == 0x0FFC001C
            and word(0x0FFE0140) == 0x0FFC8F00, "Callback/trigger/mailbox literals differ")
    require(word(0x13E225C4) == 0x13E20B80 and word(0x13E225C8) == 0x13E27990,
            "Interrupt table literals differ")
    priority = component_bytes(boot, inst, 0x13E20B83, 1)[0]
    require(priority == 1, "Original interrupt 3 priority byte differs")
    slot = word(0x13E225C8) - 8*3 + 0x58
    require(slot == 0x13E279D0, "Callback slot arithmetic differs")

    arm_checks = []
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    md.detail = True
    for version in ("1.4", "1.5"):
        raw = Path("work/gx9-components-v" + version.replace(".", "") + "-decoded/program.plaintext.bin").read_bytes()
        require(sha(raw) == PROFILES[version]["sha256"], "Original full ARM image differs")
        for pc, mnemonic, operands in ((0x040E0746, "ldr", "r0, [pc, #0x64]"),
                                        (0x040E0748, "bx", "lr")):
            row = next(md.disasm(raw[pc-BASE:pc-BASE+4], pc, count=1))
            require((row.mnemonic, row.op_str) == (mnemonic, operands), "Original auxiliary getter operands differ")
            if mnemonic == "ldr":
                mem = next(o.mem for o in row.operands if o.type == ARM_OP_MEM and o.mem.base == ARM_REG_PC)
                at = ((pc+4)&~3) + mem.disp
                require(at == 0x040E07AC and struct.unpack_from("<I", raw, at-BASE)[0] == 0x7C1C8F00,
                        "ARM auxiliary base differs")
            arm_checks.append(dict(version=version, pc=hex(pc), mnemonic=mnemonic, operands=operands))
        shift = -4 if version == "1.4" else 0
        for pc, mnemonic, operands in (
            (0x04138EF2, "ldr", "r0, [pc, #0x3d8]"),
            (0x04138EF4, "ldr", "r0, [r0, #0x10]"),
            (0x04138EF6, "cmp", "r0, #1"),
            (0x04138EF8, "bne", "#" + hex(0x04138F04+shift)),
            (0x04138EFA, "ldr", "r0, [pc, #0x3d4]"),
            (0x04138EFC, "ldrh", "r1, [r0, #8]"),
            (0x04138EFE, "orr", "r1, r1, #2"),
            (0x04138F02, "strh", "r1, [r0, #8]"),
            (0x04138F04, "bx", "lr"),
        ):
            pc += shift
            row = next(md.disasm(raw[pc-BASE:pc-BASE+4], pc, count=1))
            require((row.mnemonic, row.op_str) == (mnemonic, operands), "Original ARM error-signal consumer differs")
            if mnemonic == "ldr" and any(o.type == ARM_OP_MEM and o.mem.base == ARM_REG_PC for o in row.operands):
                mem = next(o.mem for o in row.operands if o.type == ARM_OP_MEM and o.mem.base == ARM_REG_PC)
                literal = ((pc+4)&~3) + mem.disp
                expected = 0x7C1C0000 if pc == 0x04138EF2+shift else 0x7F083000
                require(struct.unpack_from("<I", raw, literal-BASE)[0] == expected,
                        "ARM signal/shared or peripheral base literal differs")
            arm_checks.append(dict(version=version, pc=hex(pc), mnemonic=mnemonic, operands=operands))
    require(0x7C1C8F00 - 0x0FFC8F00 == 0x6C200000, "Prior software address correspondence changed")
    result = dict(schema=1, time_utc=datetime.now(timezone.utc).isoformat(), scope=__doc__, passed=True,
                  inventory_summary_sha256=sha((folder / "summary.json").read_bytes()),
                  original_peer_components=PEER_HASHES, reviewed_FDEs=170, reviewed_FDE_instructions=9748,
                  independently_agreeing_common_instructions=common, optional_table_rejects_retained=optional_rejects,
                  supplemental_instructions=supplements, additional_assembly_helpers=helpers,
                  specific_peer_operand_checks=len(checks), checked_ARM_instructions=len(arm_checks),
                  trigger=dict(registered_interrupt=3, requested_enable_mask="0x8", priority_table_byte=priority,
                               callback="0x0ffe2aac", callback_slot=hex(slot), callback_argument=3,
                               flag="0x0ffc001c", cycle="0x0ffe2000", sample_handler="0x0ffe1a94"),
                  sample_mailbox=dict(peer_data_start="0x0ffc8fe0", ARM_corresponding_start="0x7c1c8fe0",
                                      data_halfwords=15, status_halfword="0x0ffc8ffe", ready_mask="0xff",
                                      checksum_mask="0x7f", checksum="(sum(data_halfwords)+(sum(data_halfwords)>>8))&0x7f",
                                      status_cleared_after_handling=True,
                                      data_copied_before_checksum_branch=True,
                                      checksum_error_flag="0x0ffc00e4", error_signal_flag="0x0ffc0010"),
                  ARM_error_consumer=dict(v14="0x04138eee", v15="0x04138ef2",
                                          shared_flag="0x7c1c0010", condition="flag == 1",
                                          register_update="halfword[0x7f083008] |= 2",
                                          peripheral_side_effect_or_invocation_executed=False),
                  physical_IRQ_source_sample_units_and_mailbox_producer_verified=False,
                  physical_alias_or_cache_coherence_verified=False,
                  peer_CPU_or_full_startup_executed=False, Dual_IS_2_patch_or_physical_success=False,
                  camera_contacted=False,
                  source_pins=record["source_pins"] + [dict(path=str(Path(__file__)), sha256=sha(Path(__file__).read_bytes()))],
                  decoder_manifests=record["decoder_manifests"])
    out.mkdir(parents=True, mode=0o700)
    for path in [Path(__file__), *[Path(p["path"]) for p in record["source_pins"]]]:
        dest = out / "sources" / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(path.read_bytes())
    (out / "operand-checks.json").write_text(json.dumps(dict(peer=checks, ARM=arm_checks), indent=2) + "\n")
    result["operand_checks_sha256"] = sha((out / "operand-checks.json").read_bytes())
    payload = json.dumps(result, indent=2) + "\n"
    (out / "report.json").write_text(payload)
    portable.write_text(payload)
    print(json.dumps(dict(passed=True, FDEs=170, FDE_instructions=9748,
                          peer_operand_checks=len(checks), helper_instructions=sum(h["instructions"] for h in helpers),
                          report=str(out / "report.json"))), flush=True)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--portable", type=Path, required=True)
    args = parser.parse_args()
    audit(args.inventory, args.out, args.portable)
