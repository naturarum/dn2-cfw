// SPDX-License-Identifier: GPL-2.0-or-later
// drv_fold2.s - DRV8 (2026-12-17, the owner after T014 on the unit: the folder is harsh in the last fifth of OVER, and
// aliasing is heard on high notes): the track drive at the pre-filter call 0x1c95c9. drv_pre: OD.RT 0 -> our tube
// (drv_tube2.s), OD.RT 1 -> the Buchla 259-style folder below, shape P (drv_b259p.s's law), run twice a sample.
// notes/DRV8-drive-2x.md.
//
// drv_pre: IF NOT SV JUMP to the folder; JUMP drv_tube2 (two forms the stock image uses). SV is the stock loop's
// LEFTZ of the voice's OD.RT byte (0x1c94db: 32, so SV, for 0); the two PASS between it and the call are ALU
// operations and leave the shifter's flags; the call is a CJUMP, so either routine gets the caller's frame.
//
// The folder, per sample (the half domain: hv = (gv / 2) x):
//   gvh = A0H + A1H G                  half of gv = A0 + A1 G: 0.6 V at OVER 0 .. 6.5 V at the top (T014: 9 V), so
//                                      OVER 127 is about T014's 106; ramped from gvh(G0') to gvh(G1) in 32 steps.
//                                      G0' = max(G0, s1): the drive is never negative, also in a voice's first
//                                      block (G0 = 0 there: T014 turned the polarity over for that block)
//   hv  = gvh x                        vm = hv1 + hv (the midpoint), v = hv + hv
//   f(v) = sign(v) clip(NEGK' + CD' a + sum C'k max(a, Tk), 1), a = |v|      the scale 0.3125 is in the constants
//   s   = (2 f(vm) + (f1 + f(v))) / 4  f1 = the previous sample's f(v): weights 1/4, 1/2, 1/4
//   y   = (s - x) w + x                the stock's wet (at w = 0 the input bit for bit)
// The previous sample across calls: the state word s4 = x[31], as drv_tube2.s (so a voice may change type between
// calls); at a call's start hv1 = gvh(G0') x_last, f1 = f(2 hv1).
// Constants (float32): T0 0x3F19999A (0.6), T1 0x403F9DB2 (2.994), T2 0x40AEB852 (5.46), T3 0x3FE66666 (1.8),
// T4 0x40828F5C (4.08); CD' 0x3FC80000 (1.5625), C'0 0xC0480000 (-3.125), C'1 0xC0515082 (-3.270539),
// C'2 0xBFF2777D (-1.894271), C'3 0x404AB3B8 (3.167219), C'4 0x40426C4D (3.037860), NEGK' 0x407A831C (3.914252):
// drv_b259p.s's shape P times 0.3125 in float32; A0H 0xBE7027AC (-0.234526), A1H 0x405F027B (3.484526).
//
// Interface: R4 the voice's drive state, R8 = R12 the buffer, 32 samples (the stack word n is not read).
// State: G1 = min(max(s0, s1), 1), W1 = min(max(s2, 0), 1), G0 = s5, W0 = s12; s5 = G1, s11 = W0, s12 = W1,
// s6 = dg = (G1 - G0') / 32, s13 = dw, s4 = x[31].
// With the wet 0 for the whole block (W0 = W1 = 0: OVER 0) the routine writes the state and returns: the buffer is
// not touched.
// Registers: saves R3 R5 R6 R7 R9 R10 R11 R13 R14 R15; writes R0 R1 R2 R4 R8 R12 I4 I12, ASTAT, the loop stack.
// No SIMD, no S registers, no shift, no data section.
// Frame (I6): -2 CD', -3..-7 C'0..C'4, -8 1.0, -9 dw, -10 the drive's step, -11 hv1, -12 f(vm), -13 f1, -14 0.25;
// -15..-24 the saved R3 R5 R6 R7 R9 R10 R11 R13 R14 R15.
// In the loop: F0 T4, F1 work, F2 T0, F3 v, F4 gvh, F5 w, F6 F7 the coefficients in turn, F8 a, F9 the sum,
// F10 NEGK', F11 x, F12 work, F13 T1, F14 T2, F15 T3.

.SECTION/SW seg_t38c5;

.GLOBAL drv_pre.;
.GLOBAL drv_fold2.;
.EXTERN drv_tube2.;
drv_pre.:
    IF NOT SV JUMP (PC,0x6);        // to drv_fold2: six parcels on (selas gives (PC,label) the offset 0)
    JUMP drv_tube2.;                // OD.RT 0: our tube
drv_fold2.:
    I7=MODIFY (I7,-0xD)(NW);        // the frame's thirteen words, I6 - 2 .. - 14
    DM (I7,M7) = R3;                // I6 - 15
    DM (I7,M7) = R5;
    DM (I7,M7) = R6;
    DM (I7,M7) = R7;
    DM (I7,M7) = R9;
    DM (I7,M7) = R10;
    DM (I7,M7) = R11;
    DM (I7,M7) = R13;
    DM (I7,M7) = R14;
    DM (I7,M7) = R15;               // I6 - 24; I7 is one word below it
    I4 = R8;                        // the buffer
    R15 = DM (0x1F,I4);             // x[31]: the next call's previous sample
    I4 = R4;                        // the state
    R2 = DM (0x0,I4);               // s0
    R1 = DM (0x1,I4);               // s1
    F2 = MAX(F2,F1) , R13 = DM (0x5,I4);                // max(s0, s1); G0
    F13 = MAX(F13,F1);              // G0' = max(G0, s1)
    R12 = 0x3F800000;
    F2 = MIN(F2,F12) , DM (-0x8,I6) = R12;             // G1; 1.0 in the frame
    R11 = DM (0x4,I4);              // the previous call's last x
    R1 = DM (0x2,I4);               // s2
    R0 = R0 - R0 , R5 = DM (0xC,I4);                    // 0; W0 (the wet starts there)
    F1 = MAX(F1,F0) , DM (0x4,I4) = R15;                // s4 = x[31]
    F1 = MIN(F1,F12) , DM (0xB,I4) = R5;                // W1; s11 = W0
    R0 = 0x3D000000;                // 1/32
    F3 = F2 - F13 , DM (0x5,I4) = R2;                   // G1 - G0'; s5 = G1
    F3 = F0 * F3 , DM (0xC,I4) = R1;                    // dg; s12 = W1
    F12 = F1 - F5 , DM (0x6,I4) = R3;                   // W1 - W0; s6 = dg
    F12 = F0 * F12;                 // dw
    F1 = F1 + F5 , DM (0xD,I4) = R12;                   // W1 + W0; s13 = dw
    IF EQ JUMP (PC,0x108);          // 0: the wet is 0 for the whole block (OVER 0), the buffer stays as it is
    R4 = 0x405F027B;                // A1H
    F1 = F4 * F3;                   // the drive's step = A1H dg
    R0 = 0xBE7027AC;                // A0H
    F3 = F4 * F13 , DM (-0x9,I6) = R12;                // A1H G0'; dw in the frame
    F4 = F0 + F3 , DM (-0xa,I6) = R1;                  // gvh(G0'); the step in the frame
    I4 = R8;                        // the buffer (the state is done)
    R6 = 0x3FC80000;                // CD'
    DM (-0x2,I6) = R6;
    R6 = 0xC0480000;                // C'0
    DM (-0x3,I6) = R6;
    R6 = 0xC0515082;                // C'1
    DM (-0x4,I6) = R6;
    R6 = 0xBFF2777D;                // C'2
    DM (-0x5,I6) = R6;
    R6 = 0x404AB3B8;                // C'3
    DM (-0x6,I6) = R6;
    R6 = 0x40426C4D;                // C'4
    DM (-0x7,I6) = R6;
    R6 = 0x3E800000;                // 0.25
    DM (-0xe,I6) = R6;
    R10 = 0x407A831C;               // NEGK'
    R2 = 0x3F19999A;                // T0
    R13 = 0x403F9DB2;               // T1
    R14 = 0x40AEB852;               // T2
    R15 = 0x3FE66666;               // T3
    R0 = 0x40828F5C;                // T4
    F3 = F4 * F11;                  // hv1 = gvh(G0') x_last
    DM (-0xb,I6) = R3;
    F3 = F3 + F3;                   // its v
    F8 = ABS F3 , R6 = DM (-0x2,I6);                    // a; CD'
    F12 = F8 * F6 , R7 = DM (-0x3,I6);                  // CD' a; C'0
    F1 = MAX(F8,F2) , R6 = DM (-0x4,I6);
    F12 = F1 * F7 , F9 = F10 + F12;                     // C'0 m0; s = NEGK' + CD' a
    F1 = MAX(F8,F13) , R7 = DM (-0x5,I6);
    F12 = F1 * F6 , F9 = F9 + F12;
    F1 = MAX(F8,F14) , R6 = DM (-0x6,I6);
    F12 = F1 * F7 , F9 = F9 + F12;
    F1 = MAX(F8,F15) , R7 = DM (-0x7,I6);
    F12 = F1 * F6 , F9 = F9 + F12;
    F1 = MAX(F8,F0) , R6 = DM (-0x8,I6);                // ; 1.0
    F12 = F1 * F7 , F9 = F9 + F12;
    F9 = F9 + F12;                                      // s complete
    F9 = CLIP F9 BY F6;
    R12 = PASS R3;                                      // the sign of v
    IF LT F9 = -F9;
    DM (-0xd,I6) = R9;              // f1
    R11 = DM (I4,M6);               // x
    LCNTR = 0x20 , DO (PC,.L_fold2_end) UNTIL LCE;
    F1 = F4 * F11 , R3 = DM (-0xb,I6);                  // hv = gvh x; hv1
    F3 = F3 + F1 , DM (-0xb,I6) = R1;                   // vm; hv is the next sample's hv1
    F8 = ABS F3 , R6 = DM (-0x2,I6);                    // f(vm)
    F12 = F8 * F6 , R7 = DM (-0x3,I6);
    F1 = MAX(F8,F2) , R6 = DM (-0x4,I6);
    F12 = F1 * F7 , F9 = F10 + F12;
    F1 = MAX(F8,F13) , R7 = DM (-0x5,I6);
    F12 = F1 * F6 , F9 = F9 + F12;
    F1 = MAX(F8,F14) , R6 = DM (-0x6,I6);
    F12 = F1 * F7 , F9 = F9 + F12;
    F1 = MAX(F8,F15) , R7 = DM (-0x7,I6);
    F12 = F1 * F6 , F9 = F9 + F12;
    F1 = MAX(F8,F0) , R6 = DM (-0x8,I6);
    F12 = F1 * F7 , F9 = F9 + F12;
    F9 = F9 + F12;
    F9 = CLIP F9 BY F6;
    R12 = PASS R3;
    IF LT F9 = -F9;
    R3 = DM (-0xb,I6);              // hv
    F3 = F3 + F3 , DM (-0xc,I6) = R9;                   // v; f(vm) kept
    F8 = ABS F3 , R6 = DM (-0x2,I6);                    // f(v)
    F12 = F8 * F6 , R7 = DM (-0x3,I6);
    F1 = MAX(F8,F2) , R6 = DM (-0x4,I6);
    F12 = F1 * F7 , F9 = F10 + F12;
    F1 = MAX(F8,F13) , R7 = DM (-0x5,I6);
    F12 = F1 * F6 , F9 = F9 + F12;
    F1 = MAX(F8,F14) , R6 = DM (-0x6,I6);
    F12 = F1 * F7 , F9 = F9 + F12;
    F1 = MAX(F8,F15) , R7 = DM (-0x7,I6);
    F12 = F1 * F6 , F9 = F9 + F12;
    F1 = MAX(F8,F0) , R6 = DM (-0x8,I6);
    F12 = F1 * F7 , F9 = F9 + F12;
    F9 = F9 + F12;
    F9 = CLIP F9 BY F6;
    R12 = PASS R3;
    IF LT F9 = -F9;
    R1 = DM (-0xc,I6);              // f(vm)
    F1 = F1 + F1 , R12 = DM (-0xd,I6);                  // 2 f(vm); f1
    F12 = F12 + F9 , DM (-0xd,I6) = R9;                 // f1 + f(v); f(v) is the next sample's f1
    F1 = F1 + F12 , R6 = DM (-0xe,I6);                  // ; 0.25
    F9 = F1 * F6 , R6 = DM (-0x9,I6);                   // s; dw
    F9 = F9 - F11 , R1 = DM (-0xa,I6);                  // ; the drive's step
    F9 = F9 * F5;
    F9 = F9 + F11 , R11 = DM (I4,M6);                   // y; the next x
    F4 = F4 + F1 , DM (-0x2,I4) = R9;                   // the drive's ramp; store y behind the read pointer
.L_fold2_end:
    F5 = F5 + F6;                                       // the wet's ramp
// .L_fold2_out: the early way out lands here (a number in the jump: selas gives (PC,label) the offset 0)
    I4 = I7;                        // I7 has not moved since the pushes
    R0 = DM (I4,M6);                // the free word under them
    R15 = DM (I4,M6);
    R14 = DM (I4,M6);
    R13 = DM (I4,M6);
    R11 = DM (I4,M6);
    R10 = DM (I4,M6);
    R9 = DM (I4,M6);
    R7 = DM (I4,M6);
    R6 = DM (I4,M6);
    R5 = DM (I4,M6);
    R3 = DM (I4,M6);
    I12 = DM (M7,I6);
    JUMP (M14,I12) (DB);
    RFRAME;
    NOP;

.ENDSEG;
