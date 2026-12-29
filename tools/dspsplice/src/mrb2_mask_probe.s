// SPDX-License-Identifier: GPL-2.0-or-later
// mrb2_mask_probe.s - mrb2_mask.s for a test build (28 Dec 2026, notes/MR04-new-mrb.md section 15): the reverb, then its twin (mrb2_twin.c,
// which runs while PRE stands at 127); after each the chip's record goes to mrb2_note (mrb2_note.c): the record, 0 the reverb, 1 the twin. The
// interrupt latch is read every block into word 14 of the log (bit 4: an alarm since power-on), for the case that the chip keeps no record.

.SECTION/SW seg_t38c2;

.GLOBAL mrb_glue_process.;
mrb_glue_process.:
    DM (I7,M7) = R4;                // at I6 - 2: p
    DM (I7,M7) = R8;                // at I6 - 3: io
    BIT CLR IMASK 0x10;
    NOP;
    NOP;
    R2 = I6;
    CJUMP mrb2_glue_run. (DB);
    DM (I7,M7) = R2;
    DM (I7,M7) = .L_mpr_a-1;
.L_mpr_a:
    R4 = DM (0x300EC);
    R4 = PASS R4;
    IF EQ JUMP .L_mpr_twin;
    R8 = 0x0;
    DM (0x300EC) = R8;
    R2 = I6;
    CJUMP mrb2_note. (DB);
    DM (I7,M7) = R2;
    DM (I7,M7) = .L_mpr_twin-1;
.L_mpr_twin:
    R4 = DM (-0x2,I6);
    R8 = DM (-0x3,I6);
    R2 = I6;
    CJUMP mrb2_twin. (DB);
    DM (I7,M7) = R2;
    DM (I7,M7) = .L_mpr_b-1;
.L_mpr_b:
    R4 = DM (0x300EC);
    R4 = PASS R4;
    IF EQ JUMP .L_mpr_out;
    R8 = 0x0;
    DM (0x300EC) = R8;
    R8 = 0x1;
    R2 = I6;
    CJUMP mrb2_note. (DB);
    DM (I7,M7) = R2;
    DM (I7,M7) = .L_mpr_out-1;
.L_mpr_out:
    R0 = IRPTL;
    DM (0x2E5D88) = R0;
    I12 = DM (M7,I6);
    JUMP (M14,I12) (DB);
    RFRAME;
    NOP;
.ENDSEG;
