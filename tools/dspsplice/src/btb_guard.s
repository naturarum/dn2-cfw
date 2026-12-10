// SPDX-License-Identifier: GPL-2.0-or-later
// btb_guard.s - T008 (2026-12-09): the branch predictor (BP/BTB) off while MRB runs. T005 and T007 stopped inside
// mrb_set (code2, 0x314dd8) with the PC in interrupt-vector slot 0 and no interrupt taken (PCSTKP 0, IMASKP 0, no
// breakpoint), only when several of MRB's knobs changed in one block (a project load, or C, D and B turned together);
// the same code at T001's addresses (0x312768) never did, and the emulators model no branch predictor. If the
// predictor is the cause, MRB with it off does not stop.
//   mrb_glue_guarded(params, io): SHBTB_CFG (core MMR 0x31400) bit 0 DIS set, mrb_glue_process(params, io) called,
//   DIS cleared (the contents kept, no INVAL; Elektron's reset code enables it as DIS 0, INVAL, SRETDIS at
//   0x1c135e, we touch DIS only). The reverb hook's stub calls this instead of mrb_glue_process (build.py SF9C), so
//   MRB's code and the glue stay byte for byte SF8C's; the cost is MRB's branches unpredicted (well under 1 % of a
//   block's cycles). R4 and R8 (the arguments) pass through untouched.
// PRM 4-13: after a write to SHBTB_CFG at least twelve 48-bit instructions without a change of flow: twelve 48-bit
// immediate loads into R1 (scratch in the C convention, as R0 and R2). Entered by CJUMP, returns as selcc does
// (I12 = DM(M7,I6); JUMP (M14,I12) (DB); RFRAME; NOP); its call is selcc's (R2 = I6; CJUMP f (DB); two pushes).
// Linked at code2's end (recipe key asm_tail); code2 must still end at least 72 bytes before the stereo filter's
// voice data at 0x315cf0 (PRM 4-14, restriction 1).

.SECTION/SW seg_t38c2;

.GLOBAL mrb_glue_guarded.;
mrb_glue_guarded.:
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
    CJUMP mrb_glue_process. (DB);
    DM (I7,M7) = R2;
    DM (I7,M7) = .L_bg_ret-1;
.L_bg_ret:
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
