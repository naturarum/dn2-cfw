// SPDX-License-Identifier: GPL-2.0-or-later
// mrb2_mask.s - MRB 2 with the illegal-opcode alarm switched off (28 Dec 2026, notes/MR04-new-mrb.md section 15). The alarm (ILOPI) is
// raised while the chip reads ahead, now and then while the core waits for external memory. All six instructions it ever named on our unit
// were legal ones, and what stopped the engine was the interrupt: Elektron's handler parks the core, and going back from it lands in the
// middle of a loop. So IMASK bit 4 is cleared (PRM 29-31) before the reverb runs, every block, and stays so: the chip only notes the alarm
// down. IRPTL is never written: other interrupts announce themselves there, and the manual does not say what a write does to one that comes
// in the same cycle.
//   mrb_glue_process(p, io)  what the guard (btb_guard.s) calls: mrb2_glue_run (mrb2_glue.c), then the chip's record is read
// The log, L1 at 0x2e5d50 (zeroed at boot; it can be read over USB): +0 blocks after which there was a record, +4 the last one
// (SHDBG_DBGREG_ILLOP: the address, bit 24: in a cycle that takes no interrupt). The last one also goes into the reply (+8).

.SECTION/SW seg_t38c2;

.GLOBAL mrb_glue_process.;
mrb_glue_process.:
    BIT CLR IMASK 0x10;
    NOP;
    NOP;
    R2 = I6;
    CJUMP mrb2_glue_run. (DB);
    DM (I7,M7) = R2;
    DM (I7,M7) = .L_msk_ret-1;
.L_msk_ret:
    R0 = DM (0x300EC);
    R0 = PASS R0;
    IF EQ JUMP .L_msk_out;
    DM (0x2E5D54) = R0;
    DM (0x2C49D8) = R0;
    DM (0x2C59D8) = R0;
    R1 = 0x0;
    DM (0x300EC) = R1;              // the record stays locked until it is written
    R0 = DM (0x2E5D50);
    R1 = 0x1;
    R0 = R0 + R1;
    DM (0x2E5D50) = R0;
.L_msk_out:
    I12 = DM (M7,I6);
    JUMP (M14,I12) (DB);
    RFRAME;
    NOP;
.ENDSEG;
