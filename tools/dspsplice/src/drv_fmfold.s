// SPDX-License-Identifier: GPL-2.0-or-later
// drv_fmfold.s - DRV9 (2026-12-17, the owner after T015 on the unit: the folder "doesn't really sound as good as the
// one on the FM drum machine ... let's use Elektron's folder routine for the folder and keep the drive like I just
// tested"): the track drive at the pre-filter call 0x1c95c9. drv_pre: OD.RT 0 -> our tube (drv_tube2.s, T015's),
// OD.RT 1 -> FM Drum's own fold, the stock routine 0x1c8832, called on the voice's buffer. notes/DRV9-fm-drum-fold.md.
//
// Nothing of the fold is ours: its code (0x1c8832), its table (0x267428) and its scratch (0x2673a8) are Elektron's,
// in their places. This file only lends it the voice's drive state for the call:
//   the fold reads   s0 gain target, s1 wet target, s3 current gain, s10 current wet
//   and writes       s2, s3, s4, s9, s10, s11
// Before the call (the drive's own values are kept in registers the fold saves):
//   wet target  W1 = min(max(s2, 0), 1)             the drive's own wet (OVER 1-16 fades in), as the tube's
//   s10 = s12                                       the fold's current wet = the drive's current wet (shared with
//                                                   the tube, so a change of type keeps the wet)
//   s1  = W1
//   s3  = max(0.07 + K (s5 - 0.1534), 0.07)         the fold's current gain from the drive's current gain s5
//   s0  = max(0.07 + K (s0 - 0.1534), 0.07)         its gain target from the drive's gain target: FM Drum's law
//                                                   0.07 + (OVER/127)^2 (the drive's s0 is 0.1534 + 0.8466 (OVER/128)^2,
//                                                   so K = (128/127)^2 / 0.8466); 1.07 at OVER 127, as FOLD 127
// After it:
//   s12 = s10 (the wet now), s5 = the drive's s0 (the tube's current gain follows), s0 and s1 as they were,
//   s4 = x[31] (the tube's previous sample, drv_tube2.s)
// With the wet 0 for the whole block (W1 = 0 and s12 = 0: OVER 0) the fold is not called: s5 = s0, s4 = x[31], and
// the buffer is not touched.
// s3, s9 and s10 are words the drive never used; nothing reads them (out/DRV8/poison_fold_words.txt). s2 is written
// again by the stock set-up every block before the voices.
// Constants: 0.1534 = 0x3E1D14E4 and 0.07 = 0x3D8F5C29 (the stock's own), K = 0x3F999558 (1.199870).
//
// Interface: R4 the voice's drive state, R8 = R12 the buffer, 32 samples: the stock call's (0x1c95c6). The fold is
// called as C calls it (the block length pushed, R2 = I6, CJUMP, the two pushes) and keeps R3, R5-R7, R9-R11,
// R13-R15, I0-I3, I5; it writes R0-R2, R4, R8, R12, I4, I12 and M4 (scratch in the C convention).
// Registers here: saves R3 R5 R6 R7 (pushed, read back through I4); writes R0 R1 R2 R4 R8 R12 I4 I12 M4, ASTAT.
// No SIMD, no S registers, no shift, no data section, no frame of its own.

.SECTION/SW seg_t38c5;

.GLOBAL drv_pre.;
.GLOBAL drv_fmfold.;
.EXTERN drv_tube2.;
drv_pre.:
    IF NOT SV JUMP (PC,0x6);        // to drv_fmfold: six parcels on (selas gives (PC,label) the offset 0)
    JUMP drv_tube2.;                // OD.RT 0: our tube
drv_fmfold.:
    DM (I7,M7) = R3;
    DM (I7,M7) = R5;
    DM (I7,M7) = R6;
    DM (I7,M7) = R7;
    I4 = R8;                        // the buffer
    R6 = DM (0x1F,I4);              // x[31]: the tube's previous sample after this call
    I4 = R4;                        // the state
    R3 = R4;                        // kept over the call
    R7 = DM (0x0,I4);               // s0: the drive's gain target
    R2 = DM (0x2,I4);               // s2 = 8 r
    R0 = R0 - R0 , R1 = DM (0xC,I4);                    // 0; s12: the drive's current wet
    R12 = 0x3F800000;               // 1.0
    F2 = MAX(F2,F0) , R5 = DM (0x1,I4);                 // ; s1 as it is
    F2 = MIN(F2,F12) , R4 = DM (0x5,I4);                // W1; s5: the drive's current gain
    DM (0x4,I4) = R6;               // s4 = x[31]
    F0 = F1 + F2 , DM (0x5,I4) = R7;                    // W0 + W1; s5 = the drive's gain target
    IF EQ JUMP (PC,0x3F);           // 0: the wet is 0 for the whole block (OVER 0), the buffer stays as it is
    DM (0xA,I4) = R1;               // s10 = the current wet
    DM (0x1,I4) = R2;               // s1 = the wet target
    R12 = 0x3E1D14E4;               // 0.1534
    R0 = 0x3F999558;                // K
    R2 = 0x3D8F5C29;                // 0.07
    F1 = F7 - F12;                  // the gain target: s0 - 0.1534
    F1 = F0 * F1;
    F1 = F1 + F2;
    F1 = MAX(F1,F2);
    DM (0x0,I4) = R1;               // s0 = the fold's gain target
    F1 = F4 - F12;                  // the current gain, from the drive's
    F1 = F0 * F1;
    F1 = F1 + F2;
    F1 = MAX(F1,F2);
    DM (0x3,I4) = R1;               // s3 = the fold's current gain
    R4 = R3;                        // the state
    R12 = R8;                       // out = in
    R0 = 0x20;
    DM (I7,M7) = R0;                // the block length, where the fold reads it (its DM (I6 + 1))
    R2 = I6;
    CJUMP 0x1C8832 (DB);
    DM (I7,M7) = R2;
    DM (I7,M7) = .L_fmf_ret-1;
.L_fmf_ret:
    I7=MODIFY (I7,0x1)(NW);         // the block length off the stack
    I4 = R3;
    R0 = DM (0xA,I4);
    DM (0xC,I4) = R0;               // s12 = the wet now
    DM (0x0,I4) = R7;               // s0 as it was
    DM (0x1,I4) = R5;               // s1 as it was
    DM (0x4,I4) = R6;               // s4 = x[31] (the fold put its gain step there)
// .L_fmf_out: the early way out lands here (a number in the jump: selas gives (PC,label) the offset 0)
    I4 = I7;                        // I7 is where the pushes left it
    R0 = DM (I4,M6);                // the free word under them
    R7 = DM (I4,M6);
    R6 = DM (I4,M6);
    R5 = DM (I4,M6);
    R3 = DM (I4,M6);
    I12 = DM (M7,I6);
    JUMP (M14,I12) (DB);
    RFRAME;
    NOP;

.ENDSEG;
