.syntax unified
.cpu cortex-m3
.fpu softvfp
.thumb

.section .text
.globl Motor_Asm_Init
.globl Motor_Asm_Loop
.type Motor_Asm_Init, %function
.type Motor_Asm_Loop, %function

/* --- Địa chỉ thanh ghi --- */
.equ RCC_APB2ENR,   0x40021018
.equ RCC_APB1ENR,   0x4002101C

.equ GPIOA_CRL,     0x40010800
.equ GPIOA_ODR,     0x4001080C

.equ GPIOB_CRL,     0x40010C00
.equ GPIOB_CRH,     0x40010C04
.equ GPIOB_IDR,     0x40010C08
.equ GPIOB_ODR,     0x40010C0C

.equ TIM3_CR1,      0x40000400
.equ TIM3_EGR,      0x40000414
.equ TIM3_CCMR1,    0x40000418
.equ TIM3_CCER,     0x40000420
.equ TIM3_PSC,      0x40000428
.equ TIM3_ARR,      0x4000042C
.equ TIM3_CCR1,     0x40000434

.equ SPI2_BASE,     0x40003800
.equ SPI2_CR1,      (SPI2_BASE + 0x00)
.equ SPI2_SR,       (SPI2_BASE + 0x08)
.equ SPI2_DR,       (SPI2_BASE + 0x0C)

/* --- Tham số PWM --- */
.equ PWM_MAX,       1000
.equ PWM_STEP,      100
.equ PWM_INIT,      500

/* --- Chuỗi lệnh 2 byte --- */
// Quay thuận
.equ CMD_FWD_B1,    0x29
.equ CMD_FWD_B2,    0x33
// Quay ngược
.equ CMD_REV_B1,    0x19
.equ CMD_REV_B2,    0x04
// Tăng tốc
.equ CMD_UP_B1,     0x02
.equ CMD_UP_B2,     0x24
// Giảm tốc
.equ CMD_DN_B1,     0x3C
.equ CMD_DN_B2,     0x9E

/* Quy ước thanh ghi:
   r4 = duty lưu trữ (0..1000)
   r5 = trạng thái bật/tắt động cơ (1 = bật, 0 = tắt)
   r6 = trạng thái nhận SPI (0 = chờ byte 1, 1 = chờ byte 2)
   r7 = lưu byte 1 đã nhận qua SPI2
   r3 = mẫu GPIOB_IDR trong vòng lặp (PB4, PB12)
*/

Motor_Asm_Init:
    push    {lr}
    bl      GPIO_Init
    bl      PWM_TIM3_Init
    bl      SPI2_Slave_Init

    mov     r4, #PWM_INIT
    mov     r5, #0              /* Khởi đầu ở trạng thái tắt */
    mov     r6, #0
    mov     r7, #0
    bl      Motor_Apply_State
    pop     {pc}

Motor_Asm_Loop:
    /* 1. Lấy mẫu GPIOB_IDR TRƯỚC khi đọc SPI2_SR (r3 giữ mẫu: PB4 và PB12/NSS)
          Thứ tự này bắt buộc: nếu NSS đã cao ở mẫu này thì byte cuối của khung đã
          nằm sẵn trong DR (RXNE=1) ở lần đọc SR ngay sau đó. */
    ldr     r0, =GPIOB_IDR
    ldr     r3, [r0]
    tst     r3, #(1 << 4)
    beq     Act_Toggle_Power

    /* 2. Kiểm tra có byte mới trên SPI2 (RXNE = bit 0 của SPI2_SR) */
    ldr     r0, =SPI2_SR
    ldr     r1, [r0]
    tst     r1, #(1 << 0)
    bne     SPI2_Handle_Byte

    /* 3. Tự đồng bộ cặp byte: không còn byte nào chờ đọc mà NSS (PB12) đang cao
          => khung đã kết thúc, bỏ byte 1 dang dở (nếu có) để khung sau bắt đầu lại từ byte 1 */
    tst     r3, #(1 << 12)
    beq     Motor_Asm_Loop      /* NSS thấp: đang giữa khung, giữ nguyên */
    mov     r6, #0
    b       Motor_Asm_Loop

/* --- Nút PB4: Nhấn một lần đảo trạng thái Bật/Tắt (active low) --- */
Act_Toggle_Power:
    bl      Delay_Debounce      /* Chờ hết dội phím lúc nhấn xuống */
    ldr     r0, =GPIOB_IDR
    ldr     r1, [r0]
    tst     r1, #(1 << 4)
    bne     Motor_Asm_Loop      /* Nếu chỉ là nhiễu thoáng qua thì bỏ qua */

    /* Đảo trạng thái r5 (0 <-> 1) */
    cmp     r5, #0
    ite     eq
    moveq   r5, #1
    movne   r5, #0
    bl      Motor_Apply_State

    /* Chờ nhả nút hẳn (mức 1) rồi chống dội thêm lần nữa trước khi quay lại vòng lặp */
    bl      Wait_Release_PB4
    bl      Delay_Debounce
    b       Motor_Asm_Loop

/* --- Nhận 2 byte qua SPI2 Slave --- */
SPI2_Handle_Byte:
    ldr     r0, =SPI2_DR
    ldr     r2, [r0]
    uxtb    r2, r2

    cmp     r6, #0
    beq     SPI2_Got_Byte1

    /* Đã có byte 1 trong r7, đây là byte 2 trong r2 */
    mov     r6, #0

    cmp     r7, #CMD_FWD_B1
    bne     Check_Rev_Pair
    cmp     r2, #CMD_FWD_B2
    beq     Act_Forward

Check_Rev_Pair:
    cmp     r7, #CMD_REV_B1
    bne     Check_Up_Pair
    cmp     r2, #CMD_REV_B2
    beq     Act_Reverse

Check_Up_Pair:
    cmp     r7, #CMD_UP_B1
    bne     Check_Dn_Pair
    cmp     r2, #CMD_UP_B2
    beq     Act_Speed_Up

Check_Dn_Pair:
    cmp     r7, #CMD_DN_B1
    bne     Motor_Asm_Loop
    cmp     r2, #CMD_DN_B2
    beq     Act_Speed_Down

    b       Motor_Asm_Loop

SPI2_Got_Byte1:
    mov     r7, r2
    mov     r6, #1
    b       Motor_Asm_Loop

/* --- Tác vụ 1: Quay thuận (29 33) --- */
Act_Forward:
    ldr     r0, =GPIOA_ODR
    ldr     r1, [r0]
    bic     r1, r1, #(1 << 1)
    orr     r1, r1, #(1 << 0)
    str     r1, [r0]
    cmp     r4, #0
    itt     eq
    moveq   r4, #PWM_INIT
    moveq   r5, #1
    bl      Motor_Apply_State
    b       Motor_Asm_Loop

/* --- Tác vụ 2: Quay ngược (19 04) --- */
Act_Reverse:
    ldr     r0, =GPIOA_ODR
    ldr     r1, [r0]
    bic     r1, r1, #(1 << 0)
    orr     r1, r1, #(1 << 1)
    str     r1, [r0]
    cmp     r4, #0
    itt     eq
    moveq   r4, #PWM_INIT
    moveq   r5, #1
    bl      Motor_Apply_State
    b       Motor_Asm_Loop

/* --- Tác vụ 3: Tăng tốc (02 24) --- */
Act_Speed_Up:
    add     r4, r4, #PWM_STEP
    cmp     r4, #PWM_MAX
    it      gt
    movgt   r4, #PWM_MAX
    bl      Motor_Apply_State
    b       Motor_Asm_Loop

/* --- Tác vụ 4: Giảm tốc (3C 9E) --- */
Act_Speed_Down:
    cmp     r4, #PWM_STEP
    ite     hs
    subhs   r4, r4, #PWM_STEP
    movlo   r4, #0
    bl      Motor_Apply_State
    b       Motor_Asm_Loop

/* --- Áp dụng trạng thái Bật/Tắt & Duty (r4) ra PWM --- */
Motor_Apply_State:
    ldr     r0, =TIM3_CCR1
    cmp     r5, #0
    ite     eq
    moveq   r1, #0
    movne   r1, r4
    str     r1, [r0]
    bx      lr

/* --- Cấu hình GPIOA & GPIOB --- */
GPIO_Init:
    ldr     r0, =RCC_APB2ENR
    ldr     r1, [r0]
    orr     r1, r1, #((1 << 2) | (1 << 3))
    str     r1, [r0]

    /* PA0, PA1: Output PP 50MHz (0x3); PA6: Alt PP 50MHz (0xB) */
    ldr     r0, =GPIOA_CRL
    ldr     r1, [r0]
    ldr     r2, =0x0F0000FF
    bic     r1, r1, r2
    ldr     r2, =0x0B000033
    orr     r1, r1, r2
    str     r1, [r0]

    /* PB4: Input Pull-up/Pull-down (0x8) -> CRL bits 19..16 */
    ldr     r0, =GPIOB_CRL
    ldr     r1, [r0]
    ldr     r2, =0x000F0000
    bic     r1, r1, r2
    ldr     r2, =0x00080000
    orr     r1, r1, r2
    str     r1, [r0]

    /* PB12 (NSS): Input Pull-up/Pull-down (0x8)
       PB13 (SCK): Input Floating (0x4)
       PB14 (MISO): Alt Output PP 50MHz (0xB)
       PB15 (MOSI): Input Floating (0x4) */
    ldr     r0, =GPIOB_CRH
    ldr     r1, [r0]
    ldr     r2, =0xFFFF0000
    bic     r1, r1, r2
    ldr     r2, =0x4B480000
    orr     r1, r1, r2
    str     r1, [r0]

    /* Pull-up cho PB4 và PB12 (NSS) */
    ldr     r0, =GPIOB_ODR
    ldr     r1, [r0]
    ldr     r2, =((1 << 4) | (1 << 12))
    orr     r1, r1, r2
    str     r1, [r0]
    bx      lr

/* --- Cấu hình SPI2 Slave, 8-bit, Mode 0, NSS phần cứng (PB12) --- */
SPI2_Slave_Init:
    ldr     r0, =RCC_APB1ENR
    ldr     r1, [r0]
    orr     r1, r1, #(1 << 14)
    str     r1, [r0]

    ldr     r0, =SPI2_CR1
    mov     r1, #(1 << 6)         /* SPE = 1, MSTR = 0, SSM = 0, CPOL = 0, CPHA = 0 */
    str     r1, [r0]
    bx      lr

/* --- Cấu hình TIM3_CH1 (PA6) phát PWM 1 kHz --- */
PWM_TIM3_Init:
    ldr     r0, =RCC_APB1ENR
    ldr     r1, [r0]
    orr     r1, r1, #(1 << 1)
    str     r1, [r0]

    ldr     r0, =TIM3_PSC
    mov     r1, #7
    str     r1, [r0]

    ldr     r0, =TIM3_ARR
    mov     r1, #999
    str     r1, [r0]

    ldr     r0, =TIM3_CCMR1
    mov     r1, #0x0068
    str     r1, [r0]

    ldr     r0, =TIM3_CCER
    mov     r1, #0x0001
    str     r1, [r0]

    ldr     r0, =TIM3_EGR
    mov     r1, #0x0001
    str     r1, [r0]

    ldr     r0, =TIM3_CR1
    mov     r1, #0x0081
    str     r1, [r0]
    bx      lr

Delay_Debounce:
    ldr     r2, =160000         /* ~60ms ở xung 8 MHz để lọc dội phím cơ */
Loop_Dly:
    subs    r2, r2, #1
    bne     Loop_Dly
    bx      lr

Wait_Release_PB4:
    ldr     r0, =GPIOB_IDR
    ldr     r1, [r0]
    tst     r1, #(1 << 4)
    beq     Wait_Release_PB4
    bx      lr

.size Motor_Asm_Init, .-Motor_Asm_Init
.size Motor_Asm_Loop, .-Motor_Asm_Loop
.end
