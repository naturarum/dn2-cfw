// SPDX-License-Identifier: GPL-2.0-or-later
// mrb2_guard.s - MRB 2: btb_guard.s's wrapper for the reverb's init. The effect init calls it once at power-on: code that
// runs once is what the branch predictor sent astray in December (btb_guard.s has the story and the rule for the twelve
// 48-bit instructions). mrb_glue_init_guarded(): the predictor off, mrb_glue_init(), the predictor as it was set up.
// Linked at code2's end, before btb_guard.s.

.SECTION/SW seg_t38c2;

.GLOBAL mrb_glue_init_guarded.;
mrb_glue_init_guarded.:
    R0 = DM (0x31400);
    R1 = 0x1;
    R0 = R0 OR R1;
    DM (0x31400) = R0;
    R1 = 0x12345678;
    R1 = 0x12345678;
    R1 = 0x12345678;
    R1 = 0x12345678;
    R1 = 0x12345678;
    R1 = 0x12345678;
    R1 = 0x12345678;
    R1 = 0x12345678;
    R1 = 0x12345678;
    R1 = 0x12345678;
    R1 = 0x12345678;
    R1 = 0x12345678;
    R2 = I6;
    CJUMP mrb_glue_init. (DB);
    DM (I7,M7) = R2;
    DM (I7,M7) = .L_bgi_ret-1;
.L_bgi_ret:
    R0 = DM (0x31400);
    R1 = -0x2;
    R0 = R0 AND R1;
    DM (0x31400) = R0;
    R1 = 0x12345678;
    R1 = 0x12345678;
    R1 = 0x12345678;
    R1 = 0x12345678;
    R1 = 0x12345678;
    R1 = 0x12345678;
    R1 = 0x12345678;
    R1 = 0x12345678;
    R1 = 0x12345678;
    R1 = 0x12345678;
    R1 = 0x12345678;
    R1 = 0x12345678;
    I12 = DM (M7, I6);
    JUMP (M14, I12) (DB);
    RFRAME;
    NOP;
.ENDSEG;
