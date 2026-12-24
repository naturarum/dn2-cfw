// SPDX-License-Identifier: GPL-2.0-or-later
// drv_tube.s - DRV7 (2026-12-15, the owner: "rewrite the tube drive ... more analog ... a bit more range"): the track
// drive's TUBE (OD.RT 0) at the pre-filter call, in place of the stock 0x1cdb56. drv_pre (drv_b259p.s) jumps here.
// notes/DRV7-tube.md. Only what the stock loop uses: multiply, add, abs, clip. No divide, no table, no new state.
//
// The law ("warm"). The stock tube is u = clip(g x), three stages p(u) = u (2 - |u|), g <= 1: an odd curve (odd
// harmonics only) with slope 8 g at 0. Here:
//   gv = G (2 + K2 G)                  the stock's ramped gain G (0.1534 .. 0.9868 over OVER) mapped: 0 at 0, about
//                                      the stock's drive at low OVER, 5.0 at OVER 127 (the stock: 2 x 0.99)
//   u  = clip(gv x + B, 1)             B = 0.06: the two half-waves meet the ceiling at different levels, so there
//                                      are even harmonics, strongest at low drive, and the duty cycle shifts when
//                                      driven hard. The voice chain's DC blocker follows the drive.
//   s  = p(p(u)) - SB                  two stages (1 - (1 - |u|)^4: a rounder knee than the stock's three);
//                                      SB = p(p(B)), so 0 in gives 0 out
//   y  = (s - x) w + x                 the stock's wet (at w = 0 the input bit for bit)
// Slope at 0 at OVER 127: 16.6 (the stock 7.9).
// Constants: K2 = 0x4046E4BB (3.10771), B = 0x3D75C28F (0.06), SB = 0x3E608359 (0.219251, p(p(B)) in float32).
//
// Interface and state: as the stock tube and drv_b259p.s. R4 the voice's drive state, R8 = R12 the buffer (the call
// 0x1c95c6 passes R8 = PASS R12), 32 samples. G1 = min(max(s0, s1), 1), W1 = min(max(s2, 0), 1), G0 = s5, W0 = s12;
// s5 = G1, s4 = G0, s11 = W0, s12 = W1, s6 = (G1 - G0) / 32, s13 = dw = (W1 - W0) / 32. The drive ramps from
// gv(G0) to gv(G1) in 32 equal steps (the step = (gv(G1) - gv(G0)) / 32), the wet from W0 by dw.
// Registers: saves R3 R5 R6 R7 R9 (pushed, read back through I4: I7 does not move between); writes R0 R1 R2 R4 R8 R12
// I4 I12, ASTAT, the loop stack (what 0x1cdb56 writes). No SIMD, no S registers, no shift, no data section, no frame.

.SECTION/SW seg_t38c5;

.GLOBAL drv_tube.;
drv_tube.:
    DM (I7,M7) = R3;
    DM (I7,M7) = R5;
    DM (I7,M7) = R6;
    DM (I7,M7) = R7;
    DM (I7,M7) = R9;
    I4 = R4;                        // the state
    R2 = DM (0x0,I4);               // s0
    R1 = DM (0x1,I4);               // s1
    F2 = MAX(F2,F1) , R9 = DM (0x5,I4);                 // max(s0, s1); G0
    R12 = 0x3F800000;               // 1.0
    F2 = MIN(F2,F12);               // G1
    R1 = DM (0x2,I4);               // s2
    R0 = R0 - R0 , R5 = DM (0xC,I4);                    // 0; W0 (the wet starts there)
    F1 = MAX(F1,F0) , DM (0x4,I4) = R9;                 // s4 = G0
    F1 = MIN(F1,F12) , DM (0xB,I4) = R5;                // W1; s11 = W0
    R0 = 0x3D000000;                // 1/32
    F3 = F2 - F9 , DM (0x5,I4) = R2;                    // G1 - G0; s5 = G1
    F3 = F0 * F3 , DM (0xC,I4) = R1;                    // dg; s12 = W1
    F6 = F1 - F5 , DM (0x6,I4) = R3;                    // W1 - W0; s6 = dg
    F6 = F0 * F6;                   // dw
    R4 = 0x4046E4BB;                // K2
    F1 = F4 * F9 , DM (0xD,I4) = R6;                    // K2 G0; s13 = dw
    F3 = F4 * F2;                   // K2 G1
    I4 = R8;                        // the buffer (the state is done)
    R8 = 0x40000000;                // 2.0
    F1 = F1 + F8;                   // 2 + K2 G0
    F3 = F3 + F8;                   // 2 + K2 G1
    F4 = F1 * F9;                   // gv(G0)
    F3 = F3 * F2;                   // gv(G1)
    F3 = F3 - F4;
    F0 = F0 * F3;                   // the drive's step
    R2 = 0x3D75C28F;                // B
    R7 = 0x3E608359;                // SB
    R9 = DM (I4,M6);                // x
    LCNTR = 0x20 , DO (PC,.L_tube_end) UNTIL LCE;
    F3 = F4 * F9;                   // gv x
    F3 = F3 + F2;                   // + B
    F3 = CLIP F3 BY F12;
    F1 = ABS F3;
    F1 = F8 - F1;
    F3 = F3 * F1;                   // p
    F1 = ABS F3;
    F1 = F8 - F1;
    F3 = F3 * F1;                   // p
    F3 = F3 - F7;                   // - SB
    F3 = F3 - F9;
    F3 = F3 * F5;
    F3 = F3 + F9 , R9 = DM (I4,M6);                     // y; the next x
    F4 = F4 + F0 , DM (-0x2,I4) = R3;                   // the drive's ramp; store y behind the read pointer
.L_tube_end:
    F5 = F5 + F6;                                       // the wet's ramp
    I4 = I7;                        // I7 has not moved since the pushes
    R0 = DM (I4,M6);                // the free word under them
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
