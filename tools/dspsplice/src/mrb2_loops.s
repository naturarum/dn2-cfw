// SPDX-License-Identifier: GPL-2.0-or-later
// mrb2_loops.s - MRB 2's loops over samples (fx/mrb2.c has each of them in C, operation for operation: the Mac runs
// the C, the sound processor runs these, and tools/sharcvm/tests/mrb2check.py compares the two bit for bit).
// Called from selcc code (CJUMP, the arguments in R4 and R8, the return with RFRAME). They write R0-R7, I1-I4 and the
// loop stack, which selcc keeps nothing in across a call; R8-R15, I0 and I5 are put back where used. No shift, no
// conditional jump, no data. A read may go one word past a block's end (never used).
// The rings lie in external memory: at least six instructions stand between the last access to one and the return, which
// flushes the pipeline (notes/MR04 section 12; verify_mrb2.py part ddr checks it).
// The argument blocks are fx/mrb2.h's structs, a word a field.
// The chip's rule (PRM 4-42): the last 11 instructions of a hardware loop are 48-bit. selas widens them up to an inner
// loop's end and not after it, so what follows an inner loop is written in forms that are always 48-bit: MODIFY with a
// number, a compute beside a store (R2 = R2 + R2), or a store at an offset of 0x40 words or more. tools/dspsplice/legal.py checks it; sharcvm does not. DW09
// (27 Dec 2026) stopped at start-up with NOPs and plain stores there.

.SECTION/SW seg_swco;

// void mvk_place(const MvSt *st, float *d, const float *t): 30 of st: 0 r, 1 p; *r: 0 w, 1 b, 2 e; *p: 0 q, 1 f, 2 fi,
// 3 w. In the loop: F4 d and F9 its new value, R5 w, R6 b, R7 e, F10 1/32, F11 0.5, F12 1.0, R13 1, I1 st, I2 d, I3 t
.GLOBAL mvk_place.;
mvk_place.:
    DM (I7,M7) = R8;
    DM (I7,M7) = R9;
    DM (I7,M7) = R10;
    DM (I7,M7) = R11;
    DM (I7,M7) = R12;
    DM (I7,M7) = R13;
    I1 = R4;
    I2 = R8;
    I3 = R12;
    R10 = 0x3D000000;
    R11 = 0x3F000000;
    R12 = 0x3F800000;
    R13 = 0x1;
    LCNTR = 0x1E , DO (PC,.L_place_end) UNTIL LCE;
    R8 = DM (I1,M6);                // R8 holds nothing but addresses in this loop: a read the chip starts too early through
    I4 = R8;                        // I4 then goes to the address before, never to a number (PRM 7-9; notes/MR04 section 9)
    R5 = DM (I4,M6);                // w
    R6 = DM (I4,M6);                // b
    R7 = DM (I4,M5);                // e
    R8 = DM (I1,M6);
    I4 = R8;
    R4 = DM (I2,M5);                // where it is
    R0 = DM (I3,M6);                // where it goes
    F0 = F0 - F4;
    F0 = CLIP F0 BY F12;
    F9 = F4 + F0;
    DM (I2,M6) = R9;
    F0 = F4 + F9;
    F0 = F0 * F11;                  // the middle
    R1 = TRUNC F0;                  // its whole part
    F2 = FLOAT R1;
    F2 = F4 - F2;                   // f
    F3 = F9 - F4;
    F3 = F3 * F10;                  // fi
    R1 = R1 + R13;
    R1 = R1 + R1;
    R1 = R1 + R1;
    R1 = R5 - R1;                   // q
    R7 = R7 - R6;
    R7 = R1 + R7;                   // a ring further on
    R0 = R1 - R6;                   // the distance's sign, not a comparison: the first ring starts at 0x80000000, where
    R0 = PASS R0;                   // signed addresses change sign
    IF LT R1 = PASS R7;             // before the ring's start
    DM (I4,M6) = R1;
    DM (I4,M6) = R2;
    DM (I4,M6) = R3;
.L_place_end:
    DM (I4,M6) = R5;
    I4 = I7;                        // I7 has not moved since the pushes
    R0 = DM (I4,M6);                // the free word under them
    R13 = DM (I4,M6);
    R12 = DM (I4,M6);
    R11 = DM (I4,M6);
    R10 = DM (I4,M6);
    R9 = DM (I4,M6);
    R8 = DM (I4,M6);
    I12 = DM (M7,I6);
    JUMP (M14,I12) (DB);
    RFRAME;
    NOP;

// void mvk_in(MvIn *j): two of 0 in, 1 out, 2 hg, 3 lg, 4 lk, 5 lh, 6 hs, 7 s1, 8 s2
.GLOBAL mvk_in.;
mvk_in.:
    DM (I7,M7) = R8;
    DM (I7,M7) = R9;
    DM (I7,M7) = R12;
    I3 = R4;
    MODIFY (I3,-0x100);             // j's words at 0x40 and up: long forms, also after the inner loop
    LCNTR = 0x2 , DO (PC,.L_in_out) UNTIL LCE;
    I2 = DM (0x40,I3);
    I4 = DM (0x41,I3);
    R4 = DM (0x42,I3);               // hg
    R5 = DM (0x43,I3);               // lg
    R6 = DM (0x44,I3);               // lk
    R7 = DM (0x45,I3);               // lh
    R8 = DM (0x47,I3);
    R9 = PASS R8;                   // s1
    R8 = DM (0x48,I3);
    R12 = PASS R8;                  // s2
    R8 = DM (0x46,I3);               // hs
    LCNTR = 0x20 , DO (PC,.L_in_end) UNTIL LCE;
    R0 = DM (I2,M6);                // u
    F1 = F0 - F8;
    F1 = F1 * F4;                   // e
    F2 = F1 + F8;                   // lp
    F8 = F2 + F1;                   // hs
    F0 = F0 - F2;
    F1 = F6 * F9;                   // lk s1
    F0 = F0 - F1;
    F0 = F0 - F12;
    F0 = F0 * F7;                   // hp
    F1 = F5 * F0;                   // lg hp
    F2 = F1 + F9;
    F9 = F1 + F2;                   // s1
    F1 = F5 * F2;                   // lg bp
    F2 = F1 + F12;                  // lp
.L_in_end:
    F12 = F1 + F2 , DM (I4,M6) = R2;                    // s2
    DM (0x46,I3) = R8;
    DM (0x47,I3) = R9;
    DM (0x48,I3) = R12;
.L_in_out:
    MODIFY (I3,0x24);
    I4 = I7;                        // I7 has not moved since the pushes
    R0 = DM (I4,M6);                // the free word under them
    R12 = DM (I4,M6);
    R9 = DM (I4,M6);
    R8 = DM (I4,M6);
    I12 = DM (M7,I6);
    JUMP (M14,I12) (DB);
    RFRAME;
    NOP;

// void mvk_dif(MvAp *j): eight of 0 q, 1 f, 2 fi, 3 w, 4 x, 5 g
.GLOBAL mvk_dif.;
mvk_dif.:
    I3 = R4;
    LCNTR = 0x8 , DO (PC,.L_dif_out) UNTIL LCE;
    I2 = DM (0x0,I3);
    I4 = DM (0x3,I3);
    I1 = DM (0x4,I3);
    R4 = DM (0x5,I3);               // g
    R0 = DM (I2,M6);
    R1 = DM (I2,M6);                // d = q[1]
    LCNTR = 0x20 , DO (PC,.L_dif_end) UNTIL LCE;
    F2 = F1 * F4 , R0 = DM (I1,M5);                     // g d; x
    F2 = F0 + F2;                   // u
    F3 = F2 * F4 , DM (I4,M6) = R2;                     // g u
    F3 = F1 - F3 , R1 = DM (I2,M6);                     // d - g u; the next d
.L_dif_end:
    DM (I1,M6) = R3;
.L_dif_out:
    MODIFY (I3,0x18);
    NOP; NOP; NOP; NOP; NOP; NOP;
    I12 = DM (M7,I6);
    JUMP (M14,I12) (DB);
    RFRAME;
    NOP;

// void mvk_put(const float *x, MvRing *r): two blocks of x to two rings' write places; a ring's first block also to
// its end. The second copy always runs: to the end, or once more to the write place
.GLOBAL mvk_put.;
mvk_put.:
    I1 = R4;
    I3 = R8;
    LCNTR = 0x2 , DO (PC,.L_put_out) UNTIL LCE;
    R4 = DM (0x0,I3);               // w
    R5 = DM (0x1,I3);               // b
    R6 = DM (0x2,I3);               // e
    COMP (R4,R5);
    IF NE R6 = PASS R4;
    I2 = DM (0x0,I3);
    I4 = R6;
    LCNTR = 0x20 , DO (PC,.L_put_end) UNTIL LCE;
    R0 = DM (I1,M6);
    DM (I2,M6) = R0;
.L_put_end:
    DM (I4,M6) = R0;
.L_put_out:
    MODIFY (I3,0xC);
    NOP; NOP; NOP; NOP; NOP; NOP;
    I12 = DM (M7,I6);
    JUMP (M14,I12) (DB);
    RFRAME;
    NOP;

// void mvk_ap(MvAp *j): four of mvk_dif's, the delay ramped
.GLOBAL mvk_ap.;
mvk_ap.:
    I3 = R4;
    LCNTR = 0x4 , DO (PC,.L_ap_out) UNTIL LCE;
    I2 = DM (0x0,I3);
    R4 = DM (0x1,I3);               // f
    R5 = DM (0x2,I3);               // fi
    I4 = DM (0x3,I3);
    I1 = DM (0x4,I3);
    R6 = DM (0x5,I3);               // g
    R0 = DM (I2,M6);                // q[0]
    R1 = DM (I2,M6);                // q[1]
    LCNTR = 0x10 , DO (PC,.L_ap_end) UNTIL LCE;
    F2 = F0 - F1;
    F2 = F4 * F2 , R3 = DM (I1,M5);                     // x
    F2 = F1 + F2 , R0 = DM (I2,M6);                     // d; the next q
    F7 = F6 * F2;
    F3 = F3 + F7;                   // u
    F7 = F6 * F3 , DM (I4,M6) = R3;
    F2 = F2 - F7;
    F4 = F4 + F5 , DM (I1,M6) = R2;
    F2 = F1 - F0;                   // the same with R0 and R1 changed over
    F2 = F4 * F2 , R3 = DM (I1,M5);
    F2 = F0 + F2 , R1 = DM (I2,M6);
    F7 = F6 * F2;
    F3 = F3 + F7;
    F7 = F6 * F3 , DM (I4,M6) = R3;
    F2 = F2 - F7;
.L_ap_end:
    F4 = F4 + F5 , DM (I1,M6) = R2;
.L_ap_out:
    MODIFY (I3,0x18);
    NOP; NOP; NOP; NOP; NOP; NOP;
    I12 = DM (M7,I6);
    JUMP (M14,I12) (DB);
    RFRAME;
    NOP;

// void mvk_tap(MvTap *j, float *e): eight of 0 q, 1 f, 2 fi, 3 w, 4 gl, 5 gr, added to e (left, then right)
.GLOBAL mvk_tap.;
mvk_tap.:
    DM (I7,M7) = R8;
    DM (I7,M7) = R9;
    DM (I7,M7) = R12;
    I3 = R4;
    I2 = R8;                        // e
    R0 = 0x80;
    R0 = R8 + R0;
    I4 = R0;                        // e + 32
    LCNTR = 0x8 , DO (PC,.L_tap_out) UNTIL LCE;
    I1 = DM (0x0,I3);
    R4 = DM (0x1,I3);               // f
    R5 = DM (0x2,I3);               // fi
    R6 = DM (0x4,I3);               // gl
    R7 = DM (0x5,I3);               // gr
    R0 = DM (I1,M6);
    R1 = DM (I1,M6);
    LCNTR = 0x10 , DO (PC,.L_tap_end) UNTIL LCE;
    F2 = F0 - F1;
    F2 = F4 * F2 , R8 = DM (I2,M5);
    F2 = F1 + F2 , R9 = DM (I4,M5);                     // d
    F12 = F2 * F6 , R0 = DM (I1,M6);
    F12 = F2 * F7 , F8 = F8 + F12;
    F9 = F9 + F12 , DM (I2,M6) = R8;
    F4 = F4 + F5 , DM (I4,M6) = R9;
    F2 = F1 - F0;
    F2 = F4 * F2 , R8 = DM (I2,M5);
    F2 = F0 + F2 , R9 = DM (I4,M5);
    F12 = F2 * F6 , R1 = DM (I1,M6);
    F12 = F2 * F7 , F8 = F8 + F12;
    F9 = F9 + F12 , DM (I2,M6) = R8;
.L_tap_end:
    F4 = F4 + F5 , DM (I4,M6) = R9;
    MODIFY (I2,-0x80);
    MODIFY (I4,-0x80);
.L_tap_out:
    MODIFY (I3,0x18);
    I4 = I7;                        // I7 has not moved since the pushes
    R0 = DM (I4,M6);                // the free word under them
    R12 = DM (I4,M6);
    R9 = DM (I4,M6);
    R8 = DM (I4,M6);
    I12 = DM (M7,I6);
    JUMP (M14,I12) (DB);
    RFRAME;
    NOP;

// void mvk_pre(MvPre *j): two of 0 q, 1 f, 2 fi, 3 w, 4 e, 5 x, 6 k: x = read + k e
.GLOBAL mvk_pre.;
mvk_pre.:
    I3 = R4;
    LCNTR = 0x2 , DO (PC,.L_pre_out) UNTIL LCE;
    I1 = DM (0x0,I3);
    R4 = DM (0x1,I3);
    R5 = DM (0x2,I3);
    I2 = DM (0x4,I3);
    I4 = DM (0x5,I3);
    R6 = DM (0x6,I3);
    R0 = DM (I1,M6);
    R1 = DM (I1,M6);
    LCNTR = 0x10 , DO (PC,.L_pre_end) UNTIL LCE;
    F2 = F0 - F1;
    F2 = F4 * F2 , R3 = DM (I2,M6);
    F2 = F1 + F2 , R0 = DM (I1,M6);
    F3 = F6 * F3;
    F2 = F2 + F3;
    F4 = F4 + F5 , DM (I4,M6) = R2;
    F2 = F1 - F0;
    F2 = F4 * F2 , R3 = DM (I2,M6);
    F2 = F0 + F2 , R1 = DM (I1,M6);
    F3 = F6 * F3;
    F2 = F2 + F3;
.L_pre_end:
    F4 = F4 + F5 , DM (I4,M6) = R2;
.L_pre_out:
    MODIFY (I3,0x1C);
    NOP; NOP; NOP; NOP; NOP; NOP;
    I12 = DM (M7,I6);
    JUMP (M14,I12) (DB);
    RFRAME;
    NOP;

// void mvk_line(MvLine *j): eight of 0 q, 1 f, 2 fi, 3 w, 4 o, 5 shk, 6 gb, 7 ag, 8 ap, 9 sst, 10 ast, 11 x, 12 g
.GLOBAL mvk_line.;
mvk_line.:
    DM (I7,M7) = R8;
    DM (I7,M7) = R9;
    DM (I7,M7) = R12;
    DM (I7,M7) = R14;
    I3 = R4;
    MODIFY (I3,-0x100);             // j's words at 0x40 and up: long forms, also after the inner loop
    LCNTR = 0x8 , DO (PC,.L_line_out) UNTIL LCE;
    I1 = DM (0x40,I3);
    R4 = DM (0x41,I3);               // f
    R5 = DM (0x42,I3);               // fi
    I2 = DM (0x44,I3);
    R6 = DM (0x45,I3);               // shk
    R7 = DM (0x46,I3);               // gb
    R8 = DM (0x48,I3);
    R9 = PASS R8;                   // ap
    R8 = DM (0x49,I3);
    R12 = PASS R8;                  // sst
    R8 = DM (0x4A,I3);
    R14 = PASS R8;                  // ast
    R8 = DM (0x47,I3);               // ag
    R0 = DM (I1,M6);
    R1 = DM (I1,M6);
    LCNTR = 0x10 , DO (PC,.L_line_end) UNTIL LCE;
    F2 = F0 - F1;
    F2 = F4 * F2;
    F2 = F1 + F2 , R0 = DM (I1,M6);                     // d; the next q
    F3 = F2 - F12;
    F3 = F6 * F3;
    F12 = F12 + F3;                 // the shelf's low-pass
    F3 = F7 * F12;
    F2 = F2 + F3;
    F2 = F8 * F2;
    F3 = F9 * F14;
    F14 = F2 + F3;
    F4 = F4 + F5 , DM (I2,M6) = R14;
    F2 = F1 - F0;
    F2 = F4 * F2;
    F2 = F0 + F2 , R1 = DM (I1,M6);
    F3 = F2 - F12;
    F3 = F6 * F3;
    F12 = F12 + F3;
    F3 = F7 * F12;
    F2 = F2 + F3;
    F2 = F8 * F2;
    F3 = F9 * F14;
    F14 = F2 + F3;
.L_line_end:
    F4 = F4 + F5 , DM (I2,M6) = R14;
    DM (0x49,I3) = R12;
    DM (0x4A,I3) = R14;
.L_line_out:
    MODIFY (I3,0x34);
    I4 = I7;                        // I7 has not moved since the pushes
    R0 = DM (I4,M6);                // the free word under them
    R14 = DM (I4,M6);
    R12 = DM (I4,M6);
    R9 = DM (I4,M6);
    R8 = DM (I4,M6);
    I12 = DM (M7,I6);
    JUMP (M14,I12) (DB);
    RFRAME;
    NOP;

// void mvk_rot(float *s, const float *rc): a' = c a - q b, b' = q a + c b, on blocks 1, 2 and 4 lines apart; rc: c, q
// of each level
.GLOBAL mvk_rot.;
mvk_rot.:
    DM (I7,M7) = R8;
    DM (I7,M7) = R12;
    I1 = R4;
    I2 = R4;
    I4 = R8;                        // rc
    R4 = DM (I4,M6);
    R5 = DM (I4,M6);
    MODIFY (I2,0x80);
    LCNTR = 0x4 , DO (PC,.L_rot0_out) UNTIL LCE;
    R2 = DM (I1,M5);
    LCNTR = 0x20 , DO (PC,.L_rot0_end) UNTIL LCE;
    F8 = F2 * F4 , R3 = DM (I2,M5);                     // c a; b
    F12 = F3 * F5;                  // q b
    F12 = F3 * F4 , F0 = F8 - F12;                      // c b; a'
    F8 = F2 * F5 , DM (I1,M6) = R0;                     // q a
    F0 = F8 + F12 , R2 = DM (I1,M5);                    // b'; the next a
.L_rot0_end:
    DM (I2,M6) = R0;
    MODIFY (I1,0x80);
.L_rot0_out:
    MODIFY (I2,0x80);
    MODIFY (I1,-0x400);
    MODIFY (I2,-0x380);
    R4 = DM (I4,M6);
    R5 = DM (I4,M6);
    LCNTR = 0x2 , DO (PC,.L_rot1_out) UNTIL LCE;
    R2 = DM (I1,M5);
    LCNTR = 0x40 , DO (PC,.L_rot1_end) UNTIL LCE;
    F8 = F2 * F4 , R3 = DM (I2,M5);                     // c a; b
    F12 = F3 * F5;                  // q b
    F12 = F3 * F4 , F0 = F8 - F12;                      // c b; a'
    F8 = F2 * F5 , DM (I1,M6) = R0;                     // q a
    F0 = F8 + F12 , R2 = DM (I1,M5);                    // b'; the next a
.L_rot1_end:
    DM (I2,M6) = R0;
    MODIFY (I1,0x100);
.L_rot1_out:
    MODIFY (I2,0x100);
    MODIFY (I1,-0x400);
    MODIFY (I2,-0x300);
    R4 = DM (I4,M6);
    R5 = DM (I4,M6);
    R2 = DM (I1,M5);
    LCNTR = 0x80 , DO (PC,.L_rot2_end) UNTIL LCE;
    F8 = F2 * F4 , R3 = DM (I2,M5);                     // c a; b
    F12 = F3 * F5;                  // q b
    F12 = F3 * F4 , F0 = F8 - F12;                      // c b; a'
    F8 = F2 * F5 , DM (I1,M6) = R0;                     // q a
    F0 = F8 + F12 , R2 = DM (I1,M5);                    // b'; the next a
.L_rot2_end:
    DM (I2,M6) = R0;
    I4 = I7;                        // I7 has not moved since the pushes
    R0 = DM (I4,M6);                // the free word under them
    R12 = DM (I4,M6);
    R8 = DM (I4,M6);
    I12 = DM (M7,I6);
    JUMP (M14,I12) (DB);
    RFRAME;
    NOP;

// void mvk_out(MvOut *j): two of 0 s, 1 e, 2 out, 3 k, 4 wv, 5 wi, 6 og, 7 ot
.GLOBAL mvk_out.;
mvk_out.:
    DM (I7,M7) = R8;
    DM (I7,M7) = R9;
    I3 = R4;
    MODIFY (I3,-0x100);             // j's words at 0x40 and up: long forms, also after the inner loop
    LCNTR = 0x2 , DO (PC,.L_out_out) UNTIL LCE;
    I2 = DM (0x40,I3);
    I1 = DM (0x41,I3);
    I4 = DM (0x42,I3);
    R4 = DM (0x43,I3);               // k
    R8 = DM (0x44,I3);
    R9 = PASS R8;                   // wv
    R6 = DM (0x45,I3);               // wi
    R7 = DM (0x46,I3);               // og
    R8 = DM (0x47,I3);               // ot
    LCNTR = 0x20 , DO (PC,.L_out_end) UNTIL LCE;
    R2 = DM (0x80,I2);
    R3 = PASS R2;
    R2 = DM (0xC0,I2);
    R1 = DM (0x40,I2);
    R0 = DM (I2,M6);
    F0 = F0 + F1;
    F2 = F2 + F3;
    F0 = F0 + F2 , R1 = DM (I1,M6);                     // e
    F0 = F0 * F4;
    F0 = F0 + F1;
    F9 = F9 + F6;                   // the level's ramp
    F0 = F0 * F9;
    F1 = F0 - F8;
    F1 = F1 * F7;
    F0 = F1 + F8;
.L_out_end:
    F8 = F0 + F1 , DM (I4,M6) = R0;
    DM (0x44,I3) = R9;
    DM (0x47,I3) = R8;
.L_out_out:
    MODIFY (I3,0x20);
    I4 = I7;                        // I7 has not moved since the pushes
    R0 = DM (I4,M6);                // the free word under them
    R9 = DM (I4,M6);
    R8 = DM (I4,M6);
    I12 = DM (M7,I6);
    JUMP (M14,I12) (DB);
    RFRAME;
    NOP;

// void mvk_wr(MvLine *j): eight lines' ends: w = o + g x
.GLOBAL mvk_wr.;
mvk_wr.:
    I3 = R4;
    LCNTR = 0x8 , DO (PC,.L_wr_out) UNTIL LCE;
    I4 = DM (0x3,I3);
    I1 = DM (0x4,I3);
    I2 = DM (0xB,I3);
    R4 = DM (0xC,I3);
    R2 = DM (I2,M6);
    LCNTR = 0x20 , DO (PC,.L_wr_end) UNTIL LCE;
    F1 = F4 * F2 , R0 = DM (I1,M6);
    F0 = F0 + F1 , R2 = DM (I2,M6);
.L_wr_end:
    DM (I4,M6) = R0;
.L_wr_out:
    MODIFY (I3,0x34);
    NOP; NOP; NOP; NOP; NOP; NOP;
    I12 = DM (M7,I6);
    JUMP (M14,I12) (DB);
    RFRAME;
    NOP;

// void mvk_adv(MvRing *r): 22 of 0 w, 1 b, 2 e: every write place a block on
.GLOBAL mvk_adv.;
mvk_adv.:
    I3 = R4;
    R3 = 0x80;
    LCNTR = 0x16 , DO (PC,.L_adv_end) UNTIL LCE;
    R0 = DM (0x0,I3);
    R1 = DM (0x1,I3);
    R2 = DM (0x2,I3);
    R0 = R0 + R3;
    COMP (R0,R2);
    IF EQ R0 = PASS R1;
    DM (0x0,I3) = R0;
.L_adv_end:
    MODIFY (I3,0xC);
    I12 = DM (M7,I6);
    JUMP (M14,I12) (DB);
    RFRAME;
    NOP;

// void mvk_zero(float *p, int n32): n32 x 32 words of 0
.GLOBAL mvk_zero.;
mvk_zero.:
    I4 = R4;
    R0 = R0 - R0;
    R1 = R8 + R8;
    R1 = R1 + R1;
    R1 = R1 + R1;                   // four words a pass
    LCNTR = R1 , DO (PC,.L_zero_end) UNTIL LCE;
    DM (I4,M6) = R0;
    DM (I4,M6) = R0;
    DM (I4,M6) = R0;
.L_zero_end:
    DM (I4,M6) = R0;
    NOP; NOP; NOP; NOP; NOP; NOP;
    I12 = DM (M7,I6);
    JUMP (M14,I12) (DB);
    RFRAME;
    NOP;

// void mvk_copy(const float *src, float *dst): 32 words
.GLOBAL mvk_copy.;
mvk_copy.:
    I4 = R4;
    I3 = R8;
    LCNTR = 0x10 , DO (PC,.L_copy_end) UNTIL LCE;
    R0 = DM (I4,M6);
    R1 = DM (I4,M6);
    DM (I3,M6) = R0;
.L_copy_end:
    DM (I3,M6) = R1;
    NOP; NOP; NOP; NOP; NOP; NOP;
    I12 = DM (M7,I6);
    JUMP (M14,I12) (DB);
    RFRAME;
    NOP;

// void mvk_fill(float *f, const float *src, int n): n words of a table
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

// void mvk_fade(float *l, float *r, const float *g): both x g[0], g[0] + g[1], ...
.GLOBAL mvk_fade.;
mvk_fade.:
    I1 = R4;
    I2 = R8;
    I4 = R12;
    R4 = DM (I4,M6);
    R5 = DM (I4,M6);
    LCNTR = 0x20 , DO (PC,.L_fade_end) UNTIL LCE;
    R0 = DM (I1,M5);
    F0 = F0 * F4 , R1 = DM (I2,M5);
    F1 = F1 * F4 , DM (I1,M6) = R0;
.L_fade_end:
    F4 = F4 + F5 , DM (I2,M6) = R1;
    I12 = DM (M7,I6);
    JUMP (M14,I12) (DB);
    RFRAME;
    NOP;

// void msk_down(MsIn *j): 0 l, 1 r, 2 v, 3 odw: v[2m] = (l + r)[2m] / 2, v[2m+1] = the odd sample before
.GLOBAL msk_down.;
msk_down.:
    I4 = R4;
    R0 = DM (I4,M6);
    I1 = R0;
    R0 = DM (I4,M6);
    I2 = R0;
    R0 = DM (I4,M6);
    I3 = R0;
    R5 = DM (I4,M5);                // od; I4 stays there
    R4 = 0x3F000000;                // 0.5
    LCNTR = 0x10 , DO (PC,.L_down_end) UNTIL LCE;
    R0 = DM (I1,M6);
    R1 = DM (I2,M6);
    F0 = F0 + F1 , R2 = DM (I1,M6);
    F0 = F0 * F4 , R3 = DM (I2,M6);
    F2 = F2 + F3 , DM (I3,M6) = R0;
    DM (I3,M6) = R5;
.L_down_end:
    F5 = F2 * F4;
    DM (I4,M5) = R5;
    I12 = DM (M7,I6);
    JUMP (M14,I12) (DB);
    RFRAME;
    NOP;

// void msk_mid(MsIn *j): 2 v, 4 ods: v[2m] = (v[4m] + v[4m+1]) / 2, v[2m+1] = the odd one before
.GLOBAL msk_mid.;
msk_mid.:
    I4 = R4;
    R0 = DM (0x2,I4);
    I1 = R0;
    I3 = R0;
    R5 = DM (0x4,I4);
    R4 = 0x3F000000;
    LCNTR = 0x8 , DO (PC,.L_mid_end) UNTIL LCE;
    R0 = DM (I1,M6);
    R1 = DM (I1,M6);
    F0 = F0 + F1 , R2 = DM (I1,M6);
    F0 = F0 * F4 , R3 = DM (I1,M6);
    F2 = F2 + F3 , DM (I3,M6) = R0;
    DM (I3,M6) = R5;
.L_mid_end:
    F5 = F2 * F4;
    DM (0x4,I4) = R5;
    I12 = DM (M7,I6);
    JUMP (M14,I12) (DB);
    RFRAME;
    NOP;

// void msk_ap(MsAp *j): 0 b, 1 ce, 2 co, 3 st, 4 n4, 5 m: m stages over 4 n4 pairs. In the loop: F4 ae, F8 ao,
// F6 xe, F5 ye, F10 xo, F9 yo, R13 the loop's count, I0 ce, I5 co (put back), I4 st, I3 j
.GLOBAL msk_ap.;
msk_ap.:
    DM (I7,M7) = R8;
    DM (I7,M7) = R9;
    DM (I7,M7) = R10;
    DM (I7,M7) = R13;
    DM (I7,M7) = R14;
    R0 = I0;
    DM (I7,M7) = R0;
    R0 = I5;
    DM (I7,M7) = R0;
    I3 = R4;                        // j
    I4 = R4;
    R0 = DM (I4,M6);
    R14 = DM (I4,M6);
    R1 = DM (I4,M6);
    R7 = DM (I4,M6);                // st
    R13 = DM (I4,M6);               // n4
    R2 = DM (I4,M5);                // m
    I0 = R14;                       // ce
    I5 = R1;                        // co
    R13 = R13 + R13;                // the loop takes two pairs
    I4 = R7;
    LCNTR = R2 , DO (PC,.L_msap_out) UNTIL LCE;
    R4 = DM (I0,M6);
    R8 = DM (I5,M6);
    I2 = DM (0x0,I3);               // b: read, and written behind it
    I1 = DM (0x0,I3);
    R6 = DM (I4,M5);                // xe
    R5 = DM (0x1,I4);               // ye
    R10 = DM (0x2,I4);              // xo
    R9 = DM (0x3,I4);               // yo
    R0 = DM (I2,M6);
    LCNTR = R13 , DO (PC,.L_msap_end) UNTIL LCE;
    F2 = F0 - F5 , R1 = DM (I2,M6);                     // v even in F0, odd in F1
    F2 = F2 * F4;
    F5 = F6 + F2;
    F3 = F1 - F9 , DM (I1,M6) = R5;
    F3 = F3 * F8;
    F9 = F10 + F3 , R6 = DM (I2,M6);                    // the next even one in F6
    F2 = F6 - F5 , DM (I1,M6) = R9;                     // the same with R0/R6 and R1/R10 changed over
    F2 = F2 * F4 , R10 = DM (I2,M6);
    F5 = F0 + F2;
    F3 = F10 - F9 , DM (I1,M6) = R5;
    F3 = F3 * F8;
    F9 = F1 + F3 , R0 = DM (I2,M6);
.L_msap_end:
    DM (I1,M6) = R9;
    R2 = R2 + R2 , DM (I4,M6) = R6;
    R2 = R2 + R2 , DM (I4,M6) = R5;
    R2 = R2 + R2 , DM (I4,M6) = R10;
.L_msap_out:
    R2 = R2 + R2 , DM (I4,M6) = R9;
    I4 = I7;
    R0 = DM (I4,M6);
    R0 = DM (I4,M6);
    I5 = R0;
    R14 = DM (I4,M6);
    I0 = R14;
    R14 = DM (I4,M6);
    R13 = DM (I4,M6);
    R10 = DM (I4,M6);
    R9 = DM (I4,M6);
    R8 = DM (I4,M6);
    I12 = DM (M7,I6);
    JUMP (M14,I12) (DB);
    RFRAME;
    NOP;

// void msk_pre(MsPr *j): 0 v, 1 w, 2 hpc, 3 hps
.GLOBAL msk_pre.;
msk_pre.:
    I4 = R4;
    R0 = DM (I4,M6);
    I1 = R0;
    R0 = DM (I4,M6);
    I3 = R0;
    R4 = DM (I4,M6);                // hpc
    R5 = DM (I4,M5);                // hs; I4 stays there
    R6 = 0x3FC00000;                // 1.5
    R7 = 0x3E17B426;                // 4/27
    LCNTR = 0x8 , DO (PC,.L_mspr_end) UNTIL LCE;
    R0 = DM (I1,M6);
    R1 = DM (I1,M6);
    F0 = F0 + F1;
    R1 = 0x3F000000;
    F0 = F0 * F1;                   // y
    F1 = F0 - F5;
    F1 = F1 * F4;                   // u
    F2 = F1 + F5;                   // l
    F5 = F2 + F1;
    F0 = F0 - F2;
    F0 = CLIP F0 BY F6;
    F1 = F0 * F7;
    F1 = F1 * F0;
    F1 = F1 * F0;
    F0 = F0 - F1;
.L_mspr_end:
    DM (I3,M6) = R0;
    DM (I4,M5) = R5;
    NOP; NOP; NOP; NOP; NOP; NOP;
    I12 = DM (M7,I6);
    JUMP (M14,I12) (DB);
    RFRAME;
    NOP;

// void msk_xrd(MsXr *j): 0 pring, 1 xx, 2 lo, 3 w0, 4 pd, 5 pi. R4 pring, F5 pd, F6 pi, R7 w0 + m - 1, R8 the mask,
// F9 0.5, R10 1, R11 0
.GLOBAL msk_xrd.;
msk_xrd.:
    DM (I7,M7) = R8;
    DM (I7,M7) = R9;
    DM (I7,M7) = R10;
    DM (I7,M7) = R11;
    I4 = R4;
    R4 = DM (I4,M6);
    R0 = DM (I4,M6);
    I1 = R0;
    R0 = DM (I4,M6);
    I2 = R0;
    R7 = DM (I4,M6);
    R5 = DM (I4,M6);
    R6 = DM (I4,M6);
    R8 = 0xFFF;
    R9 = 0x3F000000;
    R10 = 0x1;
    R11 = R11 - R11;
    R7 = R7 - R10;
    LCNTR = 0x8 , DO (PC,.L_xrd_end) UNTIL LCE;
    F5 = F5 + F6;
    R0 = TRUNC F5;                  // the whole part
    F1 = FLOAT R0;
    F1 = F5 - F1;                   // the fraction
    R0 = R7 - R0;
    R0 = R0 AND R8;
    R0 = R0 + R0;
    R0 = R0 + R0;
    R0 = R0 + R4;
    I4 = R0;
    R2 = DM (I4,M6);                // x1
    R3 = DM (I4,M5);                // x0
    F2 = F2 - F3;
    F2 = F1 * F2;
    F3 = F3 + F2;
    F3 = F3 * F9;
    DM (I1,M6) = R3;
    DM (0x8,I2) = R11;
    DM (I2,M6) = R11;
.L_xrd_end:
    R7 = R7 + R10;
    I4 = I7;
    R0 = DM (I4,M6);
    R11 = DM (I4,M6);
    R10 = DM (I4,M6);
    R9 = DM (I4,M6);
    R8 = DM (I4,M6);
    I12 = DM (M7,I6);
    JUMP (M14,I12) (DB);
    RFRAME;
    NOP;

// void msk_rd(MsRd *j): 0 rb, 1 rr, 2 lo0, 3 lo1, 4 w0, 5 d, 6 dd, 7 g, 8 lpc, 9 gl, 10 gr, 11 lp, 12 hz.
// In the loop: R4 rb, F5 d, F6 dd, R7 w0 + m, R8 the mask, F9 lp, F10 hz, F11 the fraction, F12 0.5, F13 lpc, F14 g,
// I3 j, I1 rr, I2 lo0 (lo1 is lo0 + 8), I4 the read place
.GLOBAL msk_rd.;
msk_rd.:
    DM (I7,M7) = R8;
    DM (I7,M7) = R9;
    DM (I7,M7) = R10;
    DM (I7,M7) = R11;
    DM (I7,M7) = R12;
    DM (I7,M7) = R13;
    DM (I7,M7) = R14;
    DM (I7,M7) = R15;
    I4 = R4;
    R15 = R4;
    R4 = DM (I4,M6);
    R0 = DM (I4,M6);
    I1 = R0;
    R0 = DM (I4,M6);
    I2 = R0;
    R0 = DM (I4,M6);                // lo1, not needed
    R7 = DM (I4,M6);
    R5 = DM (I4,M6);
    R6 = DM (I4,M6);
    R14 = DM (I4,M6);
    R13 = DM (I4,M6);
    R0 = DM (I4,M6);
    R0 = DM (I4,M6);
    R9 = DM (I4,M6);
    R10 = DM (I4,M5);
    R8 = 0x7FF;
    R12 = 0x3F000000;
    I3 = R15;
    LCNTR = 0x8 , DO (PC,.L_rd_end) UNTIL LCE;
    F5 = F5 + F6;                   // d
    F0 = F5 * F12;                  // half of it
    R1 = TRUNC F0;
    F2 = FLOAT R1;
    F11 = F0 - F2;
    R1 = R7 - R1;
    R2 = 0x1;
    R1 = R1 - R2;
    R1 = R1 AND R8;
    R1 = R1 + R1;
    R1 = R1 + R1;
    R1 = R1 + R4;
    I4 = R1;
    R1 = DM (I4,M6);                // x1
    R0 = DM (I4,M5);                // x0
    F1 = F1 - F0;
    F1 = F11 * F1;
    F0 = F0 + F1;                   // the output tap
    R1 = DM (0x9,I3);
    F1 = F1 * F0 , R2 = DM (I2,M5);
    F2 = F2 + F1;
    R1 = DM (0xA,I3);
    F1 = F1 * F0 , R3 = DM (0x8,I2);
    F3 = F3 + F1;
    DM (0x8,I2) = R3;
    DM (I2,M6) = R2;
    R1 = TRUNC F5;
    F2 = FLOAT R1;
    F11 = F5 - F2;
    R1 = R7 - R1;
    R2 = 0x2;
    R1 = R1 - R2;
    R1 = R1 AND R8;
    R1 = R1 + R1;
    R1 = R1 + R1;
    R1 = R1 + R4;
    I4 = R1;
    R0 = PASS R7;
    DM (0x4,I3) = R0;               // w0 + m waits on j, rb is there, while R4 and R7 work
    R0 = DM (I4,M6);                // x2
    R1 = DM (I4,M6);                // x1
    R2 = DM (I4,M6);                // x0
    R3 = DM (I4,M5);                // xm
    F4 = F0 - F3;
    F4 = F4 * F12;                  // (x2 - xm) / 2
    F0 = F0 * F12;                  // x2 / 2
    F7 = F2 - F1;
    R15 = 0x3FC00000;
    F7 = F15 * F7;                  // 1.5 (x0 - x1)
    F4 = F4 + F7;                   // c3
    R15 = 0x40200000;
    F7 = F15 * F2;                  // 2.5 x0
    F7 = F3 - F7;
    F15 = F1 + F1;                  // 2 x1
    F7 = F7 + F15;
    F7 = F7 - F0;                   // c2
    F1 = F1 - F3;
    F1 = F1 * F12;                  // c1
    F0 = F4 * F11;
    F0 = F0 + F7;
    F0 = F0 * F11;
    F0 = F0 + F1;
    F0 = F0 * F11;
    F0 = F0 + F2;                   // r
    F0 = F0 - F9;
    F0 = F13 * F0;
    F9 = F9 + F0;                   // lp
    F0 = F9 - F10;
    R1 = 0x3C93708B;                // 0.017998
    F0 = F0 * F1;                   // u
    F1 = F0 + F10;                  // l
    F10 = F1 + F0;                  // hz
    F0 = F9 - F1;
    F0 = F0 * F14;
    DM (I1,M6) = R0;
    R4 = DM (0x0,I3);
    R7 = DM (0x4,I3);
    R0 = 0x1;
.L_rd_end:
    R7 = R7 + R0;
    DM (0xB,I3) = R9;
    DM (0xC,I3) = R10;
    I4 = I7;
    R0 = DM (I4,M6);
    R15 = DM (I4,M6);
    R14 = DM (I4,M6);
    R13 = DM (I4,M6);
    R12 = DM (I4,M6);
    R11 = DM (I4,M6);
    R10 = DM (I4,M6);
    R9 = DM (I4,M6);
    R8 = DM (I4,M6);
    I12 = DM (M7,I6);
    JUMP (M14,I12) (DB);
    RFRAME;
    NOP;

// void msk_mix(MsMx *j): 0 xx, 1 rr, 2 e, 3 c: e = xx + c0 rr[m] + c1 rr[m+8] + c2 rr[m+16]
.GLOBAL msk_mix.;
msk_mix.:
    I4 = R4;
    R0 = DM (I4,M6);
    R1 = DM (I4,M6);
    R2 = DM (I4,M6);
    I2 = R2;                        // e
    I3 = R0;                        // xx
    R0 = DM (I4,M5);
    I4 = R0;
    R4 = DM (I4,M6);
    R5 = DM (I4,M6);
    R6 = DM (I4,M5);
    I4 = R1;                        // rr
    LCNTR = 0x8 , DO (PC,.L_mix_end) UNTIL LCE;
    R2 = DM (0x8,I4);
    R3 = DM (0x10,I4);
    R1 = DM (I4,M6);
    F1 = F4 * F1 , R0 = DM (I3,M6);
    F0 = F0 + F1;
    F2 = F5 * F2;
    F0 = F0 + F2;
    F3 = F6 * F3;
    F0 = F0 + F3;
.L_mix_end:
    DM (I2,M6) = R0;
    I12 = DM (M7,I6);
    JUMP (M14,I12) (DB);
    RFRAME;
    NOP;

// void msk_clip(const float *e, float *w): the soft clip x - 4/27 x^3, |x| at most 1.5
.GLOBAL msk_clip.;
msk_clip.:
    I4 = R4;
    I3 = R8;
    R6 = 0x3FC00000;
    R7 = 0x3E17B426;
    LCNTR = 0x8 , DO (PC,.L_clip_end) UNTIL LCE;
    R0 = DM (I4,M6);
    F0 = CLIP F0 BY F6;
    F1 = F0 * F7;
    F1 = F1 * F0;
    F1 = F1 * F0;
    F0 = F0 - F1;
.L_clip_end:
    DM (I3,M6) = R0;
    NOP; NOP; NOP; NOP; NOP; NOP;
    I12 = DM (M7,I6);
    JUMP (M14,I12) (DB);
    RFRAME;
    NOP;

// void msk_copy8(const float *src, float *dst)
.GLOBAL msk_copy8.;
msk_copy8.:
    I4 = R4;
    I3 = R8;
    LCNTR = 0x8 , DO (PC,.L_copy8_end) UNTIL LCE;
    R0 = DM (I4,M6);
    NOP;
.L_copy8_end:
    DM (I3,M6) = R0;
    NOP; NOP; NOP; NOP; NOP; NOP;
    I12 = DM (M7,I6);
    JUMP (M14,I12) (DB);
    RFRAME;
    NOP;

// void msk_dup(const float *u, float *t, int n): each of n words twice
.GLOBAL msk_dup.;
msk_dup.:
    I4 = R4;
    I3 = R8;
    LCNTR = R12 , DO (PC,.L_dup_end) UNTIL LCE;
    R0 = DM (I4,M6);
    DM (I3,M6) = R0;
.L_dup_end:
    DM (I3,M6) = R0;
    I12 = DM (M7,I6);
    JUMP (M14,I12) (DB);
    RFRAME;
    NOP;

.ENDSEG;
