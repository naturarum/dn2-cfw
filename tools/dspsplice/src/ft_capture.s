// SPDX-License-Identifier: GPL-2.0-or-later
// ft_capture.s - T006 (2026-12-09): the core's state at a fault, for the screen. T005 stopped with code 0x507 (IVT
// slot 0, "EMUI"), and Elektron's slot-0 handler records DM(I6 - 1) + 1, the active C frame's return address, not
// the PC: 0x18ac42 named mrb_set called for knob 4 (HPF), nothing more. A real EMUI comes only from an emulator or a
// hardware breakpoint, so this tells which: build.py's key parks sends the handlers' park (0x1c07c7) here instead of
// to ft_fault; this stores the registers below into both reply pages from half-word 12 on (word i at byte
// 0x18 + 4i of 0x2c49d0 and 0x2c59d0; the ColdFire sees half-word k at 0x80001a20 + 2k), then jumps to ft_fault
// (faulttone_rep.s, unchanged: the tone, half-words 8..11, the park). dsp-fault-dn2 0.2 shows them.
//   word 0 PCSTK (an interrupt's return PC; stale if the core jumped to slot 0)   1 PCSTKP (the PC stack's depth)
//        2 IMASKP (interrupts being serviced, nesting on)   3 IRPTL (latched)   4 I12 (the last return's base)
//        5 I7   6 I6   7 DM(I6 - 4) (mrb_set's param)   8 SHDBG_BRKSTAT 0x30021   9 SHDBG_BRKCTL 0x30025
//        10 SHBTB_CFG 0x31400   11 SHDBG_EMUN 0x300ae   12 MODE1   13 IMASK   14 DM(I6 - 6) (mrb_set's value)
//        15 DM(I6) (the caller's I6)   16 DM(I6 - 3) (mrb_set's state pointer)   17 the marker 0xca97 << 16 | 18
// The I6-relative words only when I6 lies in L1 block 1 (the Audio Task's stack) or the top of block 0 (the system
// stack); otherwise 0xdeadbeef. Linked at code2's end (recipe key asm_tail), so nothing before it moves.
// No stack, no hardware loop, interrupts already off (the handler cleared IRPTEN).

.SECTION/SW seg_t38c2;

.GLOBAL ft_capture.;
ft_capture.:
    R1 = PCSTK;
    R2 = PCSTKP;
    R3 = IMASKP;
    R5 = IRPTL;
    R6 = I12;
    R7 = I7;
    R8 = I6;
    DM (0x2C49E8) = R1;
    DM (0x2C59E8) = R1;
    DM (0x2C49EC) = R2;
    DM (0x2C59EC) = R2;
    DM (0x2C49F0) = R3;
    DM (0x2C59F0) = R3;
    DM (0x2C49F4) = R5;
    DM (0x2C59F4) = R5;
    DM (0x2C49F8) = R6;
    DM (0x2C59F8) = R6;
    DM (0x2C49FC) = R7;
    DM (0x2C59FC) = R7;
    DM (0x2C4A00) = R8;
    DM (0x2C5A00) = R8;
    R1 = DM (0x30021);
    R2 = DM (0x30025);
    R3 = DM (0x31400);
    R5 = DM (0x300AE);
    R6 = MODE1;
    R7 = IMASK;
    DM (0x2C4A08) = R1;
    DM (0x2C5A08) = R1;
    DM (0x2C4A0C) = R2;
    DM (0x2C5A0C) = R2;
    DM (0x2C4A10) = R3;
    DM (0x2C5A10) = R3;
    DM (0x2C4A14) = R5;
    DM (0x2C5A14) = R5;
    DM (0x2C4A18) = R6;
    DM (0x2C5A18) = R6;
    DM (0x2C4A1C) = R7;
    DM (0x2C5A1C) = R7;
    R1 = 0xDEADBEEF;
    R2 = PASS R1;
    R3 = PASS R1;
    R5 = PASS R1;
    R0 = 0x26E000;
    COMP (R8, R0);
    IF LT JUMP .L_fc_out;
    R0 = 0x270000;
    COMP (R8, R0);
    IF LT JUMP .L_fc_in;
    R0 = 0x2C0000;
    COMP (R8, R0);
    IF LT JUMP .L_fc_out;
    R0 = 0x2F0000;
    COMP (R8, R0);
    IF GE JUMP .L_fc_out;
.L_fc_in:
    R1 = DM (-0x4, I6);
    R2 = DM (-0x6, I6);
    R3 = DM (0x0, I6);
    R5 = DM (-0x3, I6);
.L_fc_out:
    DM (0x2C4A04) = R1;
    DM (0x2C5A04) = R1;
    DM (0x2C4A20) = R2;
    DM (0x2C5A20) = R2;
    DM (0x2C4A24) = R3;
    DM (0x2C5A24) = R3;
    DM (0x2C4A28) = R5;
    DM (0x2C5A28) = R5;
    R1 = 0xCA970012;
    DM (0x2C4A2C) = R1;
    DM (0x2C5A2C) = R1;
    JUMP ft_fault.;
.ENDSEG;
