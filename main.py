"""
main.py — Assemble and run the SC16 UART-echo demo, then print a trace
and verify the output.

Usage:
    python3 main.py
"""

from assembler import assemble_file
from cpu import CPU

PROGRAM = "programs/uart_echo.asm"


def build_rx_schedule(text: str, start_cycle: int = 5, gap: int = 40):
    """Feed one input byte every `gap` cycles starting at `start_cycle`,
    simulating bytes arriving asynchronously over serial."""
    schedule = {}
    cycle = start_cycle
    for ch in text.encode():
        schedule[cycle] = bytes([ch])
        cycle += gap
    return schedule


def main():
    image, labels = assemble_file(PROGRAM)
    print(f"Assembled {PROGRAM}: {len(image)} bytes, {len(labels)} labels")
    print(f"Labels: {labels}\n")

    cpu = CPU(image, trace=True)
    message = "Hello, SC16!"
    schedule = build_rx_schedule(message)

    # Run long enough for every byte to arrive and be echoed.
    max_cycles = 5 + len(message) * 40 + 200
    cpu.run(max_cycles=max_cycles, rx_schedule=schedule)

    print("---- Execution trace (last 20 steps) ----")
    for line in cpu.trace_log[-20:]:
        print(line)

    tx_text = bytes(cpu.uart.tx_log).decode(errors="replace")
    print(f"\nInput sent to UART RX:  {message!r}")
    print(f"Output read from UART TX: {tx_text!r}")
    print(f"Total cycles executed: {cpu.cycles}")

    expected = message.upper()
    status = "PASS" if tx_text == expected else "FAIL"
    print(f"\nExpected (uppercased): {expected!r}")
    print(f"Result: {status}")


if __name__ == "__main__":
    main()
