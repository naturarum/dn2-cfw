// SPDX-License-Identifier: GPL-2.0-or-later
// drv_tube2.s - DRV8 (2026-12-17, the owner after T014 on the unit: the overdrive "sounds great", but keep its volume
// at the stock tube's, and aliasing is heard on high notes): the track drive's TUBE (OD.RT 0), drv_tube.s's law run
// twice a sample, with a level trim. drv_pre (drv_fold2.s) jumps here. notes/DRV8-drive-2x.md.
//
// The law, per sample (the half domain: hu = (gv / 2) x, so the midpoint needs no 0.5):
//   gvh = G (1 + K2H G)                half of DRV7's gv = G (2 + K2 G); ramped from gvh(G0) to gvh(G1) in 32 steps
//   hu  = gvh x                        um = hu1 + hu (the drive at the midpoint between the previous sample and
//                                      this one), u = hu + hu
//   f(u) = p(p(clip(u + B, 1)))        p(q) = q (2 - |q|); B = 0.06 (DRV7)
//   s   = ((2 f(um) + f1) + f(u) - 4 SB) tq       f1 = the previous sample's f(u): the curve at twice the rate,
//                                      taken down with the weights 1/4, 1/2, 1/4; tq = t / 4, t = 0.80 + 0.13 G the
//                                      level trim (ramped with G), SB = p(p(B))
//   y   = (s - x) w + x                the stock's wet (at w = 0 the input bit for bit)
// The previous sample across calls: the state word s4 holds the block's last input x[31] (the stock tube and
// drv_tube.s wrote G0 there and nothing reads it: out/DRV8/poison.txt). At a call's start hu1 = gvh(G0) x_last and
// f1 = f(2 hu1): with a still knob exactly the previous call's last values.
// Constants: K2H = 0x3FC6E4BB (1.553855), B = 0x3D75C28F (0.06), 4 SB = 0x3F608359 (0.877004),
// TQ0 = 0x3E4CCCCD (0.2), TQ1 = 0x3D051EB8 (0.0325).
//
// Interface and state: as the stock tube. R4 the voice's drive state, R8 = R12 the buffer (the call 0x1c95c6 passes
// R8 = PASS R12), 32 samples. G1 = min(max(s0, s1), 1), W1 = min(max(s2, 0), 1), G0 = s5, W0 = s12; s5 = G1,
// s11 = W0, s12 = W1, s6 = dg = (G1 - G0) / 32, s13 = dw = (W1 - W0) / 32, s4 = x[31].
// With the wet 0 for the whole block (W0 = W1 = 0: OVER 0) the routine writes the state and returns: the buffer is
// not touched (the stock tube and drv_tube.s ran their loop to the same result).
// Registers: saves R3 R5 R6 R7 R9 R10 R11 R13 R14 R15 (pushed, read back through I4: I7 does not move between);
// writes R0 R1 R2 R4 R8 R12 I4 I12, ASTAT, the loop stack (what 0x1cdb56 writes). No SIMD, no S registers, no shift,
// no data section, no frame.
// In the loop: F0 the drive's step, F1 work, F2 B, F3 u, F4 gvh, F5 w, F6 dw, F7 4 SB, F8 2, F9 x, F10 work, F11 tq,
// F12 1, F13 tq's step, F14 hu1, F15 f1.

.SECTION/SW seg_t38c5;

.GLOBAL drv_tube2.;
drv_tube2.:
    DM (I7,M7) = R3;
    DM (I7,M7) = R5;
    DM (I7,M7) = R6;
    DM (I7,M7) = R7;
    DM (I7,M7) = R9;
    DM (I7,M7) = R10;
    DM (I7,M7) = R11;
    DM (I7,M7) = R13;
    DM (I7,M7) = R14;
    DM (I7,M7) = R15;
    I4 = R8;                        // the buffer
    R15 = DM (0x1F,I4);             // x[31]: the next call's previous sample
    I4 = R4;                        // the state
    R2 = DM (0x0,I4);               // s0
    R1 = DM (0x1,I4);               // s1
    F2 = MAX(F2,F1) , R9 = DM (0x5,I4);                 // max(s0, s1); G0
    R12 = 0x3F800000;               // 1.0
    F2 = MIN(F2,F12);               // G1
    R14 = DM (0x4,I4);              // the previous call's last x
    R1 = DM (0x2,I4);               // s2
    R0 = R0 - R0 , R5 = DM (0xC,I4);                    // 0; W0 (the wet starts there)
    F1 = MAX(F1,F0) , DM (0x4,I4) = R15;                // s4 = x[31]
    F1 = MIN(F1,F12) , DM (0xB,I4) = R5;                // W1; s11 = W0
    R0 = 0x3D000000;                // 1/32
    F3 = F2 - F9 , DM (0x5,I4) = R2;                    // G1 - G0; s5 = G1
    F3 = F0 * F3 , DM (0xC,I4) = R1;                    // dg; s12 = W1
    F6 = F1 - F5 , DM (0x6,I4) = R3;                    // W1 - W0; s6 = dg
    F6 = F0 * F6;                   // dw
    F1 = F1 + F5 , DM (0xD,I4) = R6;                    // W1 + W0; s13 = dw
    IF EQ JUMP (PC,0x98);           // 0: the wet is 0 for the whole block (OVER 0), the buffer stays as it is
    R13 = 0x3D051EB8;               // TQ1
    F11 = F13 * F9;                 // TQ1 G0
    F13 = F13 * F3;                 // tq's step = TQ1 dg
    R1 = 0x3E4CCCCD;                // TQ0
    F11 = F11 + F1;                 // tq at G0
    R4 = 0x3FC6E4BB;                // K2H
    F1 = F4 * F9;                   // K2H G0
    F3 = F4 * F2;                   // K2H G1
    F1 = F1 + F12;                  // 1 + K2H G0
    F3 = F3 + F12;                  // 1 + K2H G1
    F4 = F1 * F9;                   // gvh(G0)
    F3 = F3 * F2;                   // gvh(G1)
    F3 = F3 - F4;
    F0 = F0 * F3;                   // the drive's step
    I4 = R8;                        // the buffer (the state is done)
    R8 = 0x40000000;                // 2.0
    R2 = 0x3D75C28F;                // B
    R7 = 0x3F608359;                // 4 SB
    F14 = F4 * F14;                 // hu1 = gvh(G0) x_last
    F15 = F14 + F14;                // its u
    F15 = F15 + F2;
    F15 = CLIP F15 BY F12;
    F10 = ABS F15;
    F10 = F8 - F10;
    F15 = F15 * F10;                // p
    F10 = ABS F15;
    F10 = F8 - F10;
    F15 = F15 * F10;                // f1
    R9 = DM (I4,M6);                // x
    LCNTR = 0x20 , DO (PC,.L_tube2_end) UNTIL LCE;
    F3 = F4 * F9;                   // hu
    F1 = F14 + F3;                  // um
    R14 = PASS R3;                  // hu1 for the next sample
    F3 = F3 + F3;                   // u
    F1 = F1 + F2;                   // um + B
    F1 = CLIP F1 BY F12;
    F10 = ABS F1;
    F10 = F8 - F10;
    F1 = F1 * F10;                  // p
    F10 = ABS F1;
    F10 = F8 - F10;
    F1 = F1 * F10;                  // f(um)
    F1 = F1 + F1;                   // 2 f(um)
    F1 = F1 + F15;                  // + f1
    F3 = F3 + F2;                   // u + B
    F3 = CLIP F3 BY F12;
    F10 = ABS F3;
    F10 = F8 - F10;
    F3 = F3 * F10;                  // p
    F10 = ABS F3;
    F10 = F8 - F10;
    F15 = F3 * F10;                 // f(u): the next sample's f1
    F1 = F1 + F15;
    F1 = F1 - F7;                   // - 4 SB
    F1 = F1 * F11;                  // x tq
    F1 = F1 - F9;
    F1 = F1 * F5;
    F1 = F1 + F9 , R9 = DM (I4,M6);                     // y; the next x
    F4 = F4 + F0 , DM (-0x2,I4) = R1;                   // the drive's ramp; store y behind the read pointer
    F11 = F11 + F13;                                    // tq's ramp
.L_tube2_end:
    F5 = F5 + F6;                                       // the wet's ramp
// .L_tube2_out: the early way out lands here (a number in the jump: selas gives (PC,label) the offset 0)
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
