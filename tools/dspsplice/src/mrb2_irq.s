// SPDX-License-Identifier: GPL-2.0-or-later
// mrb2_irq.s - MRB 2 on the chip (28 Dec 2026, notes/MR04-new-mrb.md section 11). RV04 ran 39 blocks of the new reverb and then stopped with
// an illegal-opcode interrupt (ILOPI) at a place it had passed 39 times. The chip raises ILOPI while it reads ahead, so the
// instruction need not have run. Two things here:
//   mrb_glue_process(p, io)  what the guard (btb_guard.s) calls: the reverb (mrb2_glue_run, C) with every interrupt but the
//                            chip's own fault ones held back (IMASK bits 5 and up; they stay latched and are served right after),
//                            unless the word NOHOLD is set (the glue sets it while PRE stands at 126 or 127)
//   mrb_ilop                 in place of Elektron's ILOPI handler at 0xb8b560 (build.py key ilopi): writes down where it happened,
//                            clears the chip's record and goes back. More than 4,096 since the reverb last finished a block: on to
//                            Elektron's handler, as before (the fault tone)
// The log, L1 at 0x2e5d50 (zeroed at boot; it can be read over USB while the engine runs):
//   +0x00 R0 R1 R2 I4 saved   +0x10 NOHOLD   +0x14 how many   +0x18 the first eight and, ninth, the last: SHDBG_DBGREG_ILLOP
//   (0x300ec: the address, bit 24: in a cycle that takes no interrupt), PCSTK (where it goes back to)   +0x60 for each of them
//   the mark and the reply's word +12   +0xa8 how many since the last finished block
// The last one also goes into the reply (words +8 and +12), so that it can be read when the engine has stopped after all.
// Entered with the status stack pushed by the chip (MODE1, ASTAT), which RTI pops. Absolute addresses only, no stack.
// selas writes RTI wrong; build.py puts Elektron's bytes (0x0bfe RTI (DB), 0x0001 NOP, as at 0x1c0b5a) in the place of
// R15 = 0x5EED.

.SECTION/SW seg_t38c2;

.GLOBAL mrb_glue_process.;
mrb_glue_process.:
    R0 = IMASK;
    DM (I7,M7) = R0;                // at I6 - 2
    R1 = DM (0x2E5D60);
    DM (I7,M7) = R1;                // at I6 - 3: the glue may change the word during the call
    R1 = PASS R1;
    IF NE JUMP .L_irq_run;
    BIT CLR IMASK 0xFFFFFFE0;
    NOP;
    NOP;
.L_irq_run:
    R2 = I6;
    CJUMP mrb2_glue_run. (DB);
    DM (I7,M7) = R2;
    DM (I7,M7) = .L_irq_ret-1;
.L_irq_ret:
    R1 = DM (-0x3,I6);
    R1 = PASS R1;
    IF NE JUMP .L_irq_out;
    R0 = DM (-0x2,I6);
    IMASK = R0;
    NOP;
.L_irq_out:
    I12 = DM (M7,I6);
    JUMP (M14,I12) (DB);
    RFRAME;
    NOP;

.GLOBAL mrb_ilop.;
mrb_ilop.:
    DM (0x2E5D50) = R0;
    DM (0x2E5D54) = R1;
    DM (0x2E5D58) = R2;
    DM (0x2E5D5C) = I4;
    BIT CLR MODE1 0xE0A000;         // SIMD, broadcast, truncation, saturation off; RTI brings MODE1 back
    NOP;
    R0 = DM (0x2E5DF8);
    R1 = 0x1;
    R0 = R0 + R1;
    DM (0x2E5DF8) = R0;
    R2 = 0x1000;
    COMP (R0, R2);
    IF GT JUMP .L_ilop_park;
    R0 = DM (0x2E5D64);
    R2 = 0x8;
    R2 = MIN (R0, R2);
    R0 = R0 + R1;
    DM (0x2E5D64) = R0;
    R2 = R2 + R2;
    R2 = R2 + R2;
    R2 = R2 + R2;
    R1 = 0x2E5D68;
    R2 = R1 + R2;
    I4 = R2;
    R0 = DM (0x300EC);
    R1 = PCSTK;
    DM (0x0,I4) = R0;
    DM (0x1,I4) = R1;
    R2 = DM (0x2C49D4);
    DM (0x12,I4) = R2;
    R2 = DM (0x2C49DC);
    DM (0x13,I4) = R2;
    DM (0x2C49D8) = R0;
    DM (0x2C59D8) = R0;
    DM (0x2C49DC) = R1;
    DM (0x2C59DC) = R1;
    R0 = 0x0;
    DM (0x300EC) = R0;
    I4 = DM (0x2E5D5C);
    R2 = DM (0x2E5D58);
    R1 = DM (0x2E5D54);
    R0 = DM (0x2E5D50);
    R15 = 0x5EED;                   // RTI (DB); NOP;
    NOP;
.L_ilop_park:
    BIT CLR MODE1 0x1000;           // what the jump at 0xb8b560 stands on
    R4 = 0x8;
    JUMP 0xB8B565;
.ENDSEG;
