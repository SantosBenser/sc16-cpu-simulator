"""
test_cpu.py — regression tests for the SC16 CPU + assembler.
Run with: python3 test_cpu.py
"""

from assembler import Assembler
from cpu import CPU


def run_asm(lines, max_cycles=1000, rx_schedule=None):
    image, labels = Assembler().assemble(lines)
    cpu = CPU(image)
    cpu.run(max_cycles=max_cycles, rx_schedule=rx_schedule)
    return cpu, labels


def check(name, cond):
    status = "PASS" if cond else "FAIL"
    print(f"[{status}] {name}")
    assert cond, name


def test_arithmetic():
    cpu, _ = run_asm([
        "MOVI R0, 10",
        "MOVI R1, 32",
        "ADD  R0, R1",     # R0 = 42
        "MOVI R2, 100",
        "SUB  R2, R0",     # R2 = 58
        "HALT",
    ])
    check("ADD computes 10+32=42", cpu.reg[0] == 42)
    check("SUB computes 100-42=58", cpu.reg[2] == 58)


def test_branching():
    cpu, labels = run_asm([
        "MOVI R0, 5",
        "MOVI R1, 5",
        "CMP  R0, R1",
        "JZ   equal",
        "MOVI R2, 999",   # should be skipped
        "HALT",
        "equal:",
        "MOVI R2, 111",
        "HALT",
    ])
    check("JZ branches correctly on equal values", cpu.reg[2] == 111)


def test_stack_call_ret():
    cpu, _ = run_asm([
        "JMP main",
        "add5:",
        "ADDI R0, 5",
        "RET",
        "main:",
        "MOVI R0, 10",
        "CALL add5",
        "HALT",
    ])
    check("CALL/RET returns correctly, R0 == 15", cpu.reg[0] == 15)


def test_stack_does_not_corrupt_interrupt_vector():
    # Push many values and make sure the interrupt vector region survives.
    lines = ["MOVI R0, 1"]
    for _ in range(50):
        lines.append("PUSH R0")
    lines.append("HALT")
    cpu, _ = run_asm(lines)
    check("Stack pushes never touch the interrupt vector table",
          cpu.read16(0xFFFE) == 0)


def test_uart_interrupt_echo():
    program = open("programs/uart_echo.asm").read().splitlines()
    schedule = {5: b"a", 45: b"Z", 85: b"m"}
    cpu, _ = run_asm(program, max_cycles=200, rx_schedule=schedule)
    tx = bytes(cpu.uart.tx_log).decode()
    check("UART ISR uppercases lowercase / passes through others",
          tx == "AZM")


if __name__ == "__main__":
    test_arithmetic()
    test_branching()
    test_stack_call_ret()
    test_stack_does_not_corrupt_interrupt_vector()
    test_uart_interrupt_echo()
    print("\nAll tests passed.")
