"""Strict inferred graphics-program selection/fetch, without an invented ISA.

Original CPU code emits class45/index0, index18 and A0. Native transform
controls prove masks1..7 with optional bit31; the image caller also emits
zero with selector28. The initialized path worker emits1/3.
Treating A0 as dispatch and index18 as a12-byte
program-record offset is an explicit hypothesis. Fetch uses actual modeled
program storage after its successful copy. Every undecoded instruction stops;
zero words are not silently treated as NOP and no completion event is created.
"""
from __future__ import annotations

from gm5_arm_graphics_fifo import number

MODEL = "inferred_gv210_program_fetch_v1"


def supported_mode_flags(value):
    """Reviewed CPU-emitted transform masks, without assigning GPU effects."""
    return 0 <= value <= 0xFFFFFFFF and (value == 0 or bool(value & 7)) and not (value & ~0x80000007)


def initial_state():
    return dict(model=MODEL, record_bytes_fixture=12, dispatch_attempts=0, instruction_fetches=0,
                instructions_executed=0, last_fetch=None)


class ProgramFetch:
    def __init__(self, state):
        fields = {"model", "record_bytes_fixture", "dispatch_attempts", "instruction_fetches", "instructions_executed", "last_fetch"}
        if not isinstance(state, dict) or set(state) != fields or state["model"] != MODEL or number(state["record_bytes_fixture"]) != 12:
            raise ValueError("Graphics program fetch requires its explicit12-byte record hypothesis")
        self.attempts, self.fetches, self.executed = (number(state[k]) for k in ("dispatch_attempts", "instruction_fetches", "instructions_executed"))
        if not 0 <= self.fetches <= self.attempts <= 0xFFFFFFFF or self.executed:
            raise ValueError("No GPU instruction execution has been implemented")
        item = state["last_fetch"]
        self.last = None
        if item is not None:
            expected = {"mode_flags", "entry_record", "gpu_pc_record", "word_offset", "raw_words"}
            if not isinstance(item, dict) or set(item) != expected or not isinstance(item["raw_words"], list):
                raise ValueError("Program-fetch observation has unreviewed fields")
            words = [number(w) for w in item["raw_words"]]
            mode, entry, pc, offset = (number(item[k]) for k in ("mode_flags", "entry_record", "gpu_pc_record", "word_offset"))
            if not supported_mode_flags(mode) or (mode == 0 and entry != 28) or not 0 <= entry == pc <= 0xFFFFFFFF // 12 or offset != entry * 3 or len(words) != 3 or any(not 0 <= w <= 0xFFFFFFFF for w in words):
                raise ValueError("Program-fetch observation differs from the unexecuted entry record")
            self.last = dict(mode_flags=mode, entry_record=entry, gpu_pc_record=pc, word_offset=offset,
                             raw_words=[hex(w) for w in words])
        if bool(self.fetches) != bool(self.last):
            raise ValueError("Program-fetch counters/last observation differ")

    @staticmethod
    def control(index, values):
        if index not in (0, 0x18) or len(values) != 1 or not 0 <= values[0] <= 0xFFFFFFFF:
            raise ValueError("Unknown graphics dispatch-control extent")
        if index == 0 and not supported_mode_flags(values[0]):
            raise ValueError("Only zero or native transform masks1..7 with optional bit31 are accepted")

    def dispatch(self, header, engine):
        if header != 0xA0000000:
            raise ValueError("Unreviewed standalone graphics work opcode")
        self.attempts += 1
        flags = engine.registers.get("45:000")
        if (not isinstance(flags, list) or len(flags) != 1 or not supported_mode_flags(flags[0]) or "45:018" not in engine.registers
                or engine.last != dict(opcode=0x45, index=0x1C, values=[0])):
            raise ValueError("Program fetch lacks observed mode/selector/preceding serialization")
        if not engine.stats["transfers"] or "45:028" not in engine.registers:
            raise ValueError("Program fetch has no successfully copied program prefix")
        count = engine.registers["45:028"][0] + 1
        entry = engine.registers["45:018"][0]
        if flags[0] == 0 and entry != 28:
            raise ValueError("Zero transform flags are reviewed only with image selector28")
        offset = entry * 3
        if not 0 <= offset < offset + 3 <= count <= len(engine.program):
            raise ValueError("Selected GPU record is outside the last successfully copied program prefix")
        words = list(engine.program[offset:offset + 3])
        self.fetches += 1
        self.last = dict(mode_flags=engine.registers["45:000"][0], entry_record=entry, gpu_pc_record=entry,
                         word_offset=offset, raw_words=[hex(w) for w in words])
        # No ISA opcode, operands, memory effects, branch, NOP or return is
        #guessed here. The caller must stop before consuming this dispatch.
        raise ValueError("Undecoded GPU instruction at inferred record " + str(entry) + ": " + ",".join(hex(w) for w in words))

    def snapshot(self):
        return dict(model=MODEL, record_bytes_fixture=12, dispatch_attempts=self.attempts,
                    instruction_fetches=self.fetches, instructions_executed=self.executed, last_fetch=self.last)
