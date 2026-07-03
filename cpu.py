"""
cpu.py — SC16 CPU core: memory, a memory-mapped UART peripheral with
interrupt support, and the fetch-decode-execute loop.
"""

from collections import deque
from isa import (
    decode, disassemble, INSTR_SIZE,
    FLAG_Z, FLAG_C, FLAG_N, FLAG_IF,
    INT_VECTOR_ADDR, UART_DATA_PORT, UART_STATUS_PORT,
)

MEM_SIZE = 0x10000  # 64 KB address space
STATUS_TX_READY = 0b01
STATUS_RX_AVAIL = 0b10


class UART:
    """A minimal memory/port-mapped UART. TX writes are captured to an
    output buffer; RX bytes are fed in from an input queue and raise an
    interrupt request when they arrive (if the CPU polls/checks)."""

    def __init__(self):
        self.tx_log = []          # bytes sent by the program
        self.rx_queue = deque()   # bytes waiting to be read by the program
        self.rx_pending_irq = False

    def feed_rx(self, data: bytes):
        for b in data:
            self.rx_queue.append(b)
        self.rx_pending_irq = len(self.rx_queue) > 0

    def status(self):
        s = STATUS_TX_READY  # TX is always modeled as immediately ready
        if self.rx_queue:
            s |= STATUS_RX_AVAIL
        return s

    def read_data(self):
        if self.rx_queue:
            b = self.rx_queue.popleft()
            self.rx_pending_irq = len(self.rx_queue) > 0
            return b
        return 0

    def write_data(self, b):
        self.tx_log.append(b & 0xFF)


class CPUHalted(Exception):
    pass


class CPU:
    def __init__(self, image: bytes, trace=False):
        self.mem = bytearray(MEM_SIZE)
        self.mem[:len(image)] = image
        self.reg = [0] * 8
        self.pc = 0
        # Stack grows downward from just below the reserved interrupt
        # vector table (INT_VECTOR_ADDR..0xFFFF), so pushes never clobber it.
        self.sp = INT_VECTOR_ADDR
        self.flags = 0
        self.uart = UART()
        self.trace = trace
        self.trace_log = []
        self.cycles = 0
        self.halted = False

    # ---------- memory helpers ----------
    def read16(self, addr):
        return (self.mem[addr & 0xFFFF] << 8) | self.mem[(addr + 1) & 0xFFFF]

    def write16(self, addr, val):
        val &= 0xFFFF
        self.mem[addr & 0xFFFF] = (val >> 8) & 0xFF
        self.mem[(addr + 1) & 0xFFFF] = val & 0xFF

    def push16(self, val):
        self.sp = (self.sp - 2) & 0xFFFF
        self.write16(self.sp, val)

    def pop16(self):
        val = self.read16(self.sp)
        self.sp = (self.sp + 2) & 0xFFFF
        return val

    # ---------- flags ----------
    def _set_flags(self, result, carry=False):
        was_if_enabled = self.interrupts_enabled()  # must read before reset
        self.flags = 0
        if (result & 0xFFFF) == 0:
            self.flags |= FLAG_Z
        if result & 0x8000:
            self.flags |= FLAG_N
        if carry:
            self.flags |= FLAG_C
        if was_if_enabled:
            self.flags |= FLAG_IF

    def interrupts_enabled(self):
        return bool(self.flags & FLAG_IF)

    # ---------- I/O ----------
    def io_in(self, port):
        if port == UART_DATA_PORT:
            return self.uart.read_data()
        if port == UART_STATUS_PORT:
            return self.uart.status()
        return 0

    def io_out(self, port, val):
        if port == UART_DATA_PORT:
            self.uart.write_data(val)

    # ---------- interrupt handling ----------
    def maybe_service_interrupt(self):
        if self.interrupts_enabled() and self.uart.rx_pending_irq:
            isr_addr = self.read16(INT_VECTOR_ADDR)
            if isr_addr != 0:
                self.push16(self.pc)
                self.push16(self.flags)
                self.flags &= ~FLAG_IF  # disable further interrupts (IRET restores)
                self.pc = isr_addr
                self.uart.rx_pending_irq = False

    # ---------- execution ----------
    def step(self):
        if self.halted:
            raise CPUHalted()

        self.maybe_service_interrupt()

        word = bytes(self.mem[self.pc:self.pc + INSTR_SIZE])
        name, dst, src, imm16, fmt = decode(word)
        if self.trace:
            self.trace_log.append(f"{self.pc:04X}: {disassemble(word)}")
        self.pc = (self.pc + INSTR_SIZE) & 0xFFFF

        r = self.reg
        if name == "NOP":
            pass
        elif name == "MOV":
            r[dst] = r[src]
        elif name == "MOVI":
            r[dst] = imm16
        elif name == "ADD":
            result = r[dst] + r[src]
            r[dst] = result & 0xFFFF
            self._set_flags(r[dst], carry=result > 0xFFFF)
        elif name == "ADDI":
            result = r[dst] + imm16
            r[dst] = result & 0xFFFF
            self._set_flags(r[dst], carry=result > 0xFFFF)
        elif name == "SUB":
            result = r[dst] - r[src]
            r[dst] = result & 0xFFFF
            self._set_flags(r[dst], carry=result < 0)
        elif name == "AND":
            r[dst] &= r[src]
            self._set_flags(r[dst])
        elif name == "OR":
            r[dst] |= r[src]
            self._set_flags(r[dst])
        elif name == "XOR":
            r[dst] ^= r[src]
            self._set_flags(r[dst])
        elif name == "NOT":
            r[dst] = (~r[dst]) & 0xFFFF
            self._set_flags(r[dst])
        elif name == "SHL":
            result = r[dst] << 1
            r[dst] = result & 0xFFFF
            self._set_flags(r[dst], carry=result > 0xFFFF)
        elif name == "SHR":
            carry = bool(r[dst] & 1)
            r[dst] = r[dst] >> 1
            self._set_flags(r[dst], carry=carry)
        elif name == "CMP":
            result = r[dst] - r[src]
            self._set_flags(result & 0xFFFF, carry=result < 0)
        elif name == "JMP":
            self.pc = imm16
        elif name == "JZ":
            if self.flags & FLAG_Z:
                self.pc = imm16
        elif name == "JNZ":
            if not (self.flags & FLAG_Z):
                self.pc = imm16
        elif name == "JC":
            if self.flags & FLAG_C:
                self.pc = imm16
        elif name == "CALL":
            self.push16(self.pc)
            self.pc = imm16
        elif name == "RET":
            self.pc = self.pop16()
        elif name == "PUSH":
            self.push16(r[dst])
        elif name == "POP":
            r[dst] = self.pop16()
        elif name == "LOAD":
            r[dst] = self.read16(imm16)
        elif name == "STORE":
            self.write16(imm16, r[src])
        elif name == "IN":
            r[dst] = self.io_in(imm16)
        elif name == "OUT":
            self.io_out(imm16, r[src])
        elif name == "EI":
            self.flags |= FLAG_IF
        elif name == "DI":
            self.flags &= ~FLAG_IF
        elif name == "INT":
            pass  # software interrupts unused in this demo
        elif name == "IRET":
            self.flags = self.pop16()
            self.pc = self.pop16()
        elif name == "HALT":
            self.halted = True
        else:
            raise ValueError(f"Illegal opcode at {self.pc - INSTR_SIZE:04X}: {word.hex()}")

        self.cycles += 1

    def run(self, max_cycles=200000, rx_schedule=None):
        """Run until HALT or max_cycles. rx_schedule: dict {cycle: bytes}
        used to feed the UART RX buffer at specific points in time,
        simulating asynchronous incoming serial data."""
        rx_schedule = rx_schedule or {}
        try:
            while self.cycles < max_cycles:
                if self.cycles in rx_schedule:
                    self.uart.feed_rx(rx_schedule[self.cycles])
                self.step()
        except CPUHalted:
            pass
        return self.uart.tx_log
