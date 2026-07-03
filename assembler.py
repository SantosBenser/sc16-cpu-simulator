"""
assembler.py — Two-pass assembler for the SC16 CPU.

Supported syntax:
    label:                      define a label at the current address
    MOVI R1, 65                 mnemonic with register/immediate operands
    .org 0x0000                 set the current address
    .word 0x1234                emit a raw 16-bit word
    .byte 0x12                  emit a raw byte
    .string "Hello"             emit ASCII bytes + NUL terminator
    ; comment                   line comment
    R0..R7                      registers
    0x1F, 42, 'A', label        immediates (hex, decimal, char, or label)
"""

import re
from isa import encode, ISA, Fmt, INSTR_SIZE

TOKEN_RE = re.compile(r"""
    (?P<comment>;.*)                     |
    (?P<string>"(?:[^"\\]|\\.)*")        |
    (?P<char>'(?:[^'\\]|\\.)')           |
    (?P<word>[A-Za-z_.][A-Za-z0-9_]*)    |
    (?P<num>0[xX][0-9A-Fa-f]+|\d+)       |
    (?P<colon>:)                         |
    (?P<comma>,)                         |
    (?P<ws>\s+)
""", re.VERBOSE)


class AsmError(Exception):
    pass


def _tokenize_line(line):
    tokens = []
    pos = 0
    while pos < len(line):
        m = TOKEN_RE.match(line, pos)
        if not m:
            raise AsmError(f"Unexpected character: {line[pos:]!r}")
        kind = m.lastgroup
        if kind not in ("ws", "comment"):
            tokens.append((kind, m.group(kind)))
        pos = m.end()
        if kind == "comment":
            break
    return tokens


def _parse_immediate(tok, labels):
    kind, val = tok
    if kind == "num":
        return int(val, 0)
    if kind == "char":
        return ord(val[1:-1].encode().decode("unicode_escape"))
    if kind == "word":
        if val.upper().startswith("R") and val[1:].isdigit():
            raise AsmError(f"Expected immediate, got register {val}")
        if val in labels:
            return labels[val]
        raise AsmError(f"Unknown label or symbol: {val}")
    raise AsmError(f"Cannot parse immediate from token {tok}")


def _parse_register(tok):
    kind, val = tok
    if kind == "word" and re.fullmatch(r"[Rr][0-7]", val):
        return int(val[1:])
    raise AsmError(f"Expected register (R0-R7), got {tok}")


class Assembler:
    def __init__(self):
        self.labels = {}

    def assemble(self, source_lines):
        # ---- Pass 1: collect labels & compute addresses ----
        addr = 0
        layout = []  # (addr, tokens) for each real statement
        for raw in source_lines:
            line = raw.strip()
            if not line:
                continue
            tokens = _tokenize_line(line)
            if not tokens:
                continue

            # strip leading label(s): `loop:`
            while len(tokens) >= 2 and tokens[0][0] == "word" and tokens[1][0] == "colon":
                self.labels[tokens[0][1]] = addr
                tokens = tokens[2:]
            if not tokens:
                continue

            directive = tokens[0][1].lower() if tokens[0][0] == "word" else None
            if directive == ".org":
                addr = _parse_immediate(tokens[1], self.labels)
                continue
            elif directive == ".word":
                layout.append((addr, tokens))
                addr += 2
                continue
            elif directive == ".byte":
                layout.append((addr, tokens))
                addr += 1
                continue
            elif directive == ".string":
                s = self._decode_string(tokens[1][1])
                layout.append((addr, tokens))
                addr += len(s) + 1
                continue
            else:
                layout.append((addr, tokens))
                addr += INSTR_SIZE

        # ---- Pass 2: encode using resolved labels ----
        image = bytearray()
        max_addr = 0
        chunks = []  # (addr, bytes)
        for addr, tokens in layout:
            directive = tokens[0][1].lower() if tokens[0][0] == "word" else None
            if directive == ".word":
                val = _parse_immediate(tokens[1], self.labels) & 0xFFFF
                data = bytes([(val >> 8) & 0xFF, val & 0xFF])
            elif directive == ".byte":
                val = _parse_immediate(tokens[1], self.labels) & 0xFF
                data = bytes([val])
            elif directive == ".string":
                data = self._decode_string(tokens[1][1]) + b"\x00"
            else:
                data = self._encode_instruction(tokens)
            chunks.append((addr, data))
            max_addr = max(max_addr, addr + len(data))

        image = bytearray(max_addr)
        for addr, data in chunks:
            image[addr:addr + len(data)] = data
        return bytes(image), dict(self.labels)

    @staticmethod
    def _decode_string(literal):
        return literal[1:-1].encode().decode("unicode_escape").encode()

    def _encode_instruction(self, tokens):
        mnemonic = tokens[0][1].upper()
        if mnemonic not in ISA:
            raise AsmError(f"Unknown instruction: {mnemonic}")
        _, fmt = ISA[mnemonic]
        ops = [t for t in tokens[1:] if t[0] != "comma"]

        dst = src = imm = 0
        if fmt == Fmt.NONE:
            pass
        elif fmt == Fmt.RD:
            dst = _parse_register(ops[0])
        elif fmt == Fmt.RD_RS:
            dst = _parse_register(ops[0])
            src = _parse_register(ops[1])
        elif fmt == Fmt.RD_IMM:
            dst = _parse_register(ops[0])
            imm = _parse_immediate(ops[1], self.labels)
        elif fmt == Fmt.ADDR:
            imm = _parse_immediate(ops[0], self.labels)
        elif fmt == Fmt.RD_ADDR:
            dst = _parse_register(ops[0])
            imm = _parse_immediate(ops[1], self.labels)
        elif fmt == Fmt.ADDR_RS:
            imm = _parse_immediate(ops[0], self.labels)
            src = _parse_register(ops[1])
        elif fmt == Fmt.RD_PORT:
            dst = _parse_register(ops[0])
            imm = _parse_immediate(ops[1], self.labels)
        elif fmt == Fmt.PORT_RS:
            imm = _parse_immediate(ops[0], self.labels)
            src = _parse_register(ops[1])
        elif fmt == Fmt.VEC:
            imm = _parse_immediate(ops[0], self.labels)
        return encode(mnemonic, dst=dst, src=src, imm=imm)


def assemble_file(path):
    with open(path) as f:
        lines = f.readlines()
    return Assembler().assemble(lines)
