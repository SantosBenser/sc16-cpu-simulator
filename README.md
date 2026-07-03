# SC16 — Simple Custom 16-bit CPU Simulator

A from-scratch 16-bit CPU simulator in Python: instruction set, a two-pass
assembler, a memory-mapped UART peripheral, and interrupt handling — the
kind of project that normally spans a full "computer architecture" course
or several weeks of solo hobby time.

## What's inside

| File | Purpose |
|---|---|
| `isa.py` | Instruction set definition (opcodes, operand formats), shared encode/decode/disassemble logic |
| `assembler.py` | Two-pass assembler: labels, `.org`/`.word`/`.byte`/`.string` directives, mnemonic parsing |
| `cpu.py` | The CPU core: registers, memory, ALU, flags, stack, UART peripheral, interrupt controller, fetch-decode-execute loop |
| `programs/uart_echo.asm` | Demo program: interrupt-driven UART service that uppercases incoming lowercase bytes |
| `main.py` | Assembles + runs the demo, prints an execution trace and verifies the output |
| `test_cpu.py` | Regression tests (ALU, branching, call/ret, stack safety, UART interrupts) |

## Architecture at a glance

- **Registers:** R0–R7, each 16-bit, plus PC, SP, and a flags register (Z, C, N, IF)
- **Memory:** flat 64 KB address space, fixed 4-byte instruction width
- **Interrupts:** the UART raises an interrupt request when a byte arrives;
  if `IF` is set, the CPU pushes `PC`/flags, disables further interrupts,
  and jumps to the ISR address stored at the fixed vector `0xFFFE`. `IRET`
  restores flags and PC.
- **I/O:** port-mapped via `IN`/`OUT` (port 0 = UART data, port 1 = UART status)

## Running it

```bash
python3 main.py        # assembles + runs the UART echo demo, prints a trace
python3 test_cpu.py    # runs the regression suite
```

Expected `main.py` output ends with:
```
Input sent to UART RX:  'Hello, SC16!'
Output read from UART TX: 'HELLO, SC16!'
Result: PASS
```

## Two real bugs found and fixed during development

Worth knowing about if you extend this, since both are classic
architecture-simulator pitfalls:

1. **Flag-register clobbering interrupt-enable.** `_set_flags()` reset the
   whole flags register to 0 before checking whether interrupts were
   enabled, so *any* ALU instruction after `EI` silently disabled
   interrupts again. Fixed by reading the interrupt-enable bit before the
   reset.
2. **Stack/interrupt-vector collision.** The stack pointer initialized to
   the very top of memory (`0xFFFF`), colliding with the interrupt vector
   stored at `0xFFFE`. The first `PUSH` during an ISR entry silently
   overwrote the vector, corrupting where the *next* interrupt would jump.
   Fixed by starting SP just below the reserved vector region.

## Extending it

- Add opcodes: extend `ISA` in `isa.py`, add the case in `CPU.step()` in `cpu.py`.
- Add peripherals: mimic the `UART` class — a `status()`/`read_data()`/`write_data()`
  trio plumbed through `io_in`/`io_out`, with an interrupt-request flag checked in
  `maybe_service_interrupt`.
- Multiple interrupt sources would need a small priority/vector table instead
  of the single fixed vector used here.
