// SPDX-License-Identifier: GPL-2.0-or-later
// multi_fill.s - what multi.c reads from the sound memory, in an engine without MRB 2 (recipe MS3A): mvk_fill of
// src/mrb2_loops.s, instruction for instruction, in MULTI's own code place. Called from selcc code (CJUMP, the arguments in
// R4, R8 and R12, the return with RFRAME); build.py sets the loop type (key fast_loops). Six NOPs lie between its last access
// to outer memory and the return (notes/MR04-new-mrb.md section 13).

.SECTION/SW seg_t38pd;

// void mvk_fill(uint32_t *d, const uint32_t *src, int n): n words
.GLOBAL mvk_fill.;
mvk_fill.:
    I4 = R8;
    I3 = R4;
    LCNTR = R12 , DO (PC,.L_fill_end) UNTIL LCE;
    R0 = DM (I4,M6);
    NOP;
.L_fill_end:
    DM (I3,M6) = R0;
    NOP; NOP; NOP; NOP; NOP; NOP;
    I12 = DM (M7,I6);
    JUMP (M14,I12) (DB);
    RFRAME;
    NOP;
.ENDSEG;
