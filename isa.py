"""
isa.py — Instruction Set Architecture for the SC16 (Simple Custom 16-bit) CPU.

Fixed-width 4-byte instruction encoding:

    byte0            byte1              byte2   byte3
  [ opcode  ] [  dst<<4 | src   ] [      imm16 / addr16      ]

Operand formats determine how byte1 and the imm16 field are interpreted.
This module is the single source of truth for encoding, shared by the
assembler (encode) and the CPU (decode/disassemble).
"""

from enum import IntEnum


class Fmt(IntEnum):
    NONE = 0        # no operands                         e.g. NOP
    RD = 1          # single register                      e.g. NOT R1
    RD_RS = 2        # two registers                        e.g. ADD R1, R2
    RD_IMM = 3       # register + 16-bit immediate           e.g. MOVI R1, 42
    ADDR = 4         # 16-bit address                        e.g. JMP loop
    RD_ADDR = 5      # register + 16-bit address             e.g. LOAD R1, 0x100
    ADDR_RS = 6      # 16-bit address + register             e.g. STORE 0x100, R1
    RD_PORT = 7      # register + 16-bit I/O port             e.g. IN R1, 0
    PORT_RS = 8      # 16-bit I/O port + register             e.g. OUT 0, R1
    VEC = 9          # 8-bit immediate vector                 e.g. INT 3


# name -> (opcode, format)
ISA = {
    "NOP":   (0x00, Fmt.NONE),
    "MOV":   (0x01, Fmt.RD_RS),
    "MOVI":  (0x02, Fmt.RD_IMM),
    "ADD":   (0x03, Fmt.RD_RS),
    "SUB":   (0x04, Fmt.RD_RS),
    "AND":   (0x05, Fmt.RD_RS),
    "OR":    (0x06, Fmt.RD_RS),
    "XOR":   (0x07, Fmt.RD_RS),
    "NOT":   (0x08, Fmt.RD),
    "CMP":   (0x09, Fmt.RD_RS),
    "JMP":   (0x0A, Fmt.ADDR),
    "JZ":    (0x0B, Fmt.ADDR),
    "JNZ":   (0x0C, Fmt.ADDR),
    "JC":    (0x0D, Fmt.ADDR),
    "CALL":  (0x0E, Fmt.ADDR),
    "RET":   (0x0F, Fmt.NONE),
    "PUSH":  (0x10, Fmt.RD),
    "POP":   (0x11, Fmt.RD),
    "LOAD":  (0x12, Fmt.RD_ADDR),
    "STORE": (0x13, Fmt.ADDR_RS),
    "IN":    (0x14, Fmt.RD_PORT),
    "OUT":   (0x15, Fmt.PORT_RS),
    "EI":    (0x16, Fmt.NONE),
    "DI":    (0x17, Fmt.NONE),
    "INT":   (0x18, Fmt.VEC),
    "HALT":  (0x19, Fmt.NONE),
    "ADDI":  (0x1A, Fmt.RD_IMM),
    "SHL":   (0x1B, Fmt.RD),
    "SHR":   (0x1C, Fmt.RD),
    "IRET":  (0x1D, Fmt.NONE),
}

OPCODE_TO_NAME = {op: name for name, (op, _) in ISA.items()}
OPCODE_TO_FMT = {op: fmt for _, (op, fmt) in ISA.items()}

INSTR_SIZE = 4  # bytes, fixed width

# Flag bits within the CPU status register
FLAG_Z = 1 << 0   # zero
FLAG_C = 1 << 1   # carry
FLAG_N = 1 << 2   # negative
FLAG_IF = 1 << 3  # interrupt enable

# Interrupt vector: address of the ISR entry point is stored at this
# fixed memory location. The assembler/programmer writes it with .word.
INT_VECTOR_ADDR = 0xFFFE

# I/O ports for the UART peripheral (used with IN / OUT)
UART_DATA_PORT = 0x0000    # read: RX byte, write: TX byte
UART_STATUS_PORT = 0x0001  # bit0 = TX ready, bit1 = RX data available


def encode(mnemonic, dst=0, src=0, imm=0):
    """Encode one instruction into 4 bytes."""
    mnemonic = mnemonic.upper()
    if mnemonic not in ISA:
        raise ValueError(f"Unknown mnemonic: {mnemonic}")
    opcode, fmt = ISA[mnemonic]
    byte1 = ((dst & 0xF) << 4) | (src & 0xF)
    imm16 = imm & 0xFFFF
    return bytes([opcode, byte1, (imm16 >> 8) & 0xFF, imm16 & 0xFF])


def decode(word4):
    """Decode 4 raw bytes into (mnemonic, dst, src, imm16, fmt)."""
    opcode, byte1, hi, lo = word4
    fmt = OPCODE_TO_FMT.get(opcode)
    name = OPCODE_TO_NAME.get(opcode, "???")
    dst = (byte1 >> 4) & 0xF
    src = byte1 & 0xF
    imm16 = (hi << 8) | lo
    return name, dst, src, imm16, fmt


def disassemble(word4):
    """Human-readable disassembly of one 4-byte instruction."""
    name, dst, src, imm16, fmt = decode(word4)
    if fmt == Fmt.NONE:
        return name
    if fmt == Fmt.RD:
        return f"{name} R{dst}"
    if fmt == Fmt.RD_RS:
        return f"{name} R{dst}, R{src}"
    if fmt == Fmt.RD_IMM:
        return f"{name} R{dst}, #{imm16}"
    if fmt == Fmt.ADDR:
        return f"{name} 0x{imm16:04X}"
    if fmt == Fmt.RD_ADDR:
        return f"{name} R{dst}, 0x{imm16:04X}"
    if fmt == Fmt.ADDR_RS:
        return f"{name} 0x{imm16:04X}, R{src}"
    if fmt == Fmt.RD_PORT:
        return f"{name} R{dst}, port{imm16}"
    if fmt == Fmt.PORT_RS:
        return f"{name} port{imm16}, R{src}"
    if fmt == Fmt.VEC:
        return f"{name} {imm16 & 0xFF}"
    return f"??? ({word4.hex()})"
