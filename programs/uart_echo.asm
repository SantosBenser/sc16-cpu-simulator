; uart_echo.asm — interrupt-driven UART echo/uppercase service.
;
; Main loop does nothing but wait for interrupts (busy NOP loop with
; interrupts enabled). Whenever a byte arrives on the UART RX line,
; the ISR fires: it reads the byte, converts lowercase a-z to
; uppercase, writes it back out on TX, and returns.
;
; R0: scratch / received byte
; R1: constant 'a' (0x61)
; R2: constant 'z' (0x7A)
; R3: constant 0x20 (case-shift amount, 'a' - 'A')
; R7: loop counter (used just to bound the demo run)

.org 0x0000
        JMP     start

; --- interrupt vector table entry ---
.org 0xFFFE
        .word   isr

.org 0x0010
start:
        MOVI    R1, 0x61        ; 'a'
        MOVI    R2, 0x7A        ; 'z'
        MOVI    R3, 0x20        ; case shift
        MOVI    R7, 0           ; iteration counter
        EI                      ; enable interrupts
wait:
        NOP
        ADDI    R7, 1
        JMP     wait            ; idle loop; ISR does the real work
        HALT

isr:
        IN      R0, 0           ; read received byte from UART_DATA
        CMP     R0, R1          ; R0 - 'a'
        JC      send            ; carry set -> R0 < 'a' -> not lowercase
        CMP     R0, R2          ; R0 - 'z'
        JC      lower           ; carry set -> R0 < 'z' -> lowercase
        JZ      lower           ; zero set  -> R0 == 'z' -> lowercase
        JMP     send            ; otherwise R0 > 'z' -> not lowercase
lower:
        SUB     R0, R3          ; uppercase it: byte -= 0x20
send:
        OUT     0, R0           ; write byte back out on UART_DATA (TX)
        IRET
