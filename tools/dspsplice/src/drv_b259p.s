// SPDX-License-Identifier: GPL-2.0-or-later
// drv_b259p.s - DRV6 (2026-12-15): the track drive at the pre-filter call 0x1c95c9 for every voice: OD.RT 0 the stock
// tube 0x1cdb56, OD.RT 1 our Buchla 259-style folder. notes/DRV6-drive-pre-filter.md. The folder is drv_b259.s's law
// and state handling, operation for operation (see that file's header and notes/DRV5-b259-unit-candidate.md), made
// shorter so that code2 still ends 72 bytes before the stereo filter's voice data (btb_guard.s, PRM 4-14):
//   - entry drv_pre: IF NOT SV JUMP to the folder; JUMP 0x1CDB56 (two forms the stock image uses; a conditional
//     absolute JUMP is not one). SV is the stock loop's LEFTZ of the voice's OD.RT byte (0x1c94db: 32, so SV, for
//     0); the two PASS between it and the call are ALU operations and leave the shifter's flags; the call is a
//     CJUMP, so the tube gets the caller's frame exactly as before.
//   - the ten saved R are pushed (DM (I7,M7)) under the frame's nine words and read back through I4 (I4 = I7, one
//     read of the free word, ten post-increment reads); I7 does not move between, so nothing is read below it but
//     that free word, whose value is not used;
//   - sc has no upper clamp: sc = max(SCLO, SC0 - SC1 gv_end). G1 >= s0 >= 0.1534, so gv_end >= 0.6 and the sum
//     is SCHI or less but for rounding at OVER 0, where the wet is 0 (shape P: SC1 = 0). SCHI is not used here;
//   - one buffer: the call passes R8 = R12 (0x1c95c6: R8 = PASS R12), so the output is stored behind the read
//     pointer, DM (-2,I4), and I3 is not used; R12 is not read;
//   - dg is kept in F3, so R8 stays the buffer and I12 is not needed;
//   - the sign of v is restored with IF LT F9 = -F9 (no -1.0 in the frame; the same value for every finite s).
// The literal sets (build.py recipes DRQN, DRQP and out/DRV6/run_drv6.py replace every $NAME$), as drv_b259.s's:
// SHAPE_N: T0=0x3F19999A T1=0x403F9DB2 T2=0x40AEB852 T3=0x3FE66666 T4=0x40828F5C C0=0xC1200000 C1=0xC15E703E C2=0xC0F32795 C3=0x41307852 C4=0x41768760 CD=0x40A00000 NEGK=0x40CC9E51 A0=0xBFBB99AC A1=0x41577336 SC0=0x3F000000 SC1=0x3E8E38E4 SCLO=0x3E2AAAAB SCHI=0x3EAAAAAB
//   (T0 0.6, T1 2.994, T2 5.46, T3 1.8, T4 4.08, C0 -10, C1 -13.9024, C2 -7.59858, C3 11.0294, C4 15.4081, CD 5, NEGK 6.39433, A0 -1.46563, A1 13.4656, SC0 0.5, SC1 0.277778, SCLO 0.166667, SCHI 0.333333)
// SHAPE_P: T0=0x3F19999A T1=0x403F9DB2 T2=0x40AEB852 T3=0x3FE66666 T4=0x40828F5C C0=0xC1200000 C1=0xC127739B C2=0xC0C1F931 C3=0x41222960 C4=0x411B89D7 CD=0x40A00000 NEGK=0x414868E3 A0=0xBF6C0AE3 A1=0x411EC0AE SC0=0x3EA00000 SC1=0x00000000 SCLO=0x3EA00000 SCHI=0x3EA00000
//   (T0 0.6, T1 2.994, T2 5.46, T3 1.8, T4 4.08, C0 -10, C1 -10.4657, C2 -6.06167, C3 10.1351, C4 9.72115, CD 5, NEGK 12.5256, A0 -0.922041, A1 9.92204, SC0 0.3125, SC1 0, SCLO 0.3125, SCHI 0.3125)
//
// Interface: R4 the voice's drive state, R8 = R12 the buffer, 32 samples (the stack word n is not read).
// Registers: saves R3 R5 R6 R7 R9 R10 R11 R13 R14 R15; writes R0 R1 R2 R4 R8 R12 I4 I12, ASTAT, the loop stack.
// No SIMD, no S registers, no shift, no data section.
// Frame (I6): -2 CD', -3..-7 C'0..C'4, -8 1.0, -9 dw, -10 dgv; -11..-20 the saved R3 R5 R6 R7 R9 R10 R11 R13 R14 R15.

.SECTION/SW seg_swco;

.GLOBAL drv_pre.;
drv_pre.:
    IF NOT SV JUMP (PC,0x6);        // to .L_drv_fold: six parcels on (selas gives (PC,label) the offset 0)
    JUMP 0x1CDB56;                  // OD.RT 0: the stock tube
.L_drv_fold:
    I7=MODIFY (I7,-0x9)(NW);        // the frame's nine words, I6 - 2 .. - 10
    DM (I7,M7) = R3;                // I6 - 11
    DM (I7,M7) = R5;
    DM (I7,M7) = R6;
    DM (I7,M7) = R7;
    DM (I7,M7) = R9;
    DM (I7,M7) = R10;
    DM (I7,M7) = R11;
    DM (I7,M7) = R13;
    DM (I7,M7) = R14;
    DM (I7,M7) = R15;               // I6 - 20; I7 is one word below it
    I4 = R4;
    R2 = DM (0x0,I4);               // s0
    R1 = DM (0x1,I4);               // s1
    F2 = MAX(F2,F1) , R13 = DM (0x5,I4);                // max(s0, s1); G0
    R12 = 0x3F800000;
    F2 = MIN(F2,F12) , DM (-0x8,I6) = R12;             // G1; 1.0 in the frame
    R1 = DM (0x2,I4);               // s2
    R0 = R0 - R0 , R5 = DM (0xC,I4);                    // 0; W0 (the wet starts there)
    F1 = MAX(F1,F0) , DM (0x4,I4) = R13;                // s4 = G0
    F1 = MIN(F1,F12) , DM (0xB,I4) = R5;                // W1; s11 = W0
    R0 = 0x3D000000;                // 1/32
    F3 = F2 - F13 , DM (0x5,I4) = R2;                   // s5 = G1
    F3 = F0 * F3 , DM (0xC,I4) = R1;                    // dg; s12 = W1
    F12 = F1 - F5 , DM (0x6,I4) = R3;                   // s6 = dg
    F12 = F0 * F12;                 // dw
    R4 = $A1$;
    F1 = F4 * F3 , DM (0xD,I4) = R12;                   // dgv = A1 dg; s13 = dw
    R0 = $A0$;
    F6 = F4 * F2 , DM (-0x9,I6) = R12;                 // dw in the frame
    F6 = F0 + F6 , DM (-0xa,I6) = R1;                  // gv at the block's end; dgv in the frame
    F3 = F4 * F13;
    F4 = F0 + F3;                   // gv0 = A0 + A1 G0
    I4 = R8;                        // the buffer (the state is done)
    R7 = $SC1$;
    F7 = F6 * F7;
    R6 = $SC0$;
    F7 = F6 - F7;
    R6 = $SCLO$;
    F7 = MAX(F7,F6);                // sc
    R6 = $CD$;
    F6 = F7 * F6;
    R1 = $C0$;
    F1 = F7 * F1 , DM (-0x2,I6) = R6;                   // C'0; CD' in the frame
    R6 = $C1$;
    F6 = F7 * F6 , DM (-0x3,I6) = R1;
    R1 = $C2$;
    F1 = F7 * F1 , DM (-0x4,I6) = R6;
    R6 = $C3$;
    F6 = F7 * F6 , DM (-0x5,I6) = R1;
    R1 = $C4$;
    F1 = F7 * F1 , DM (-0x6,I6) = R6;
    R10 = $NEGK$;
    F10 = F7 * F10 , DM (-0x7,I6) = R1;                // NEGK'; C'4 in the frame
    R2 = $T0$;
    R13 = $T1$;
    R14 = $T2$;
    R15 = $T3$;
    R0 = $T4$;
    R11 = DM (I4,M6);
    LCNTR = 0x20 , DO (PC,.L_drv_end) UNTIL LCE;
    F3 = F4 * F11 , R6 = DM (-0x2,I6);                  // v = gv x; CD'
    F8 = ABS F3 , R7 = DM (-0x3,I6);                    // a; C'0
    F12 = F8 * F6 , R6 = DM (-0x4,I6);                 // CD' a; C'1
    F1 = MAX(F8,F2);
    F12 = F1 * F7 , F9 = F10 + F12;                     // C'0 m0; s = NEGK' + CD' a
    F1 = MAX(F8,F13) , R7 = DM (-0x5,I6);
    F12 = F1 * F6 , F9 = F9 + F12;
    F1 = MAX(F8,F14) , R6 = DM (-0x6,I6);
    F12 = F1 * F7 , F9 = F9 + F12;
    F1 = MAX(F8,F15) , R7 = DM (-0x7,I6);
    F12 = F1 * F6 , F9 = F9 + F12;
    F1 = MAX(F8,F0) , R6 = DM (-0x8,I6);
    F12 = F1 * F7 , F9 = F9 + F12;
    F9 = F9 + F12;                                      // s complete
    F9 = CLIP F9 BY F6 , R6 = DM (-0x9,I6);            // clip to +-1; dw
    R12 = PASS R3 , R1 = DM (-0xa,I6);                 // the sign of v; dgv
    IF LT F9 = -F9;
    F9 = F9 - F11;
    F9 = F9 * F5;
    F9 = F9 + F11 , R11 = DM (I4,M6);                   // y; the next x
    F4 = F4 + F1 , DM (-0x2,I4) = R9;                   // gv ramp; store y behind the read pointer
.L_drv_end:
    F5 = F5 + F6;                                       // wet ramp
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
