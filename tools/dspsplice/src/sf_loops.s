// SPDX-License-Identifier: GPL-2.0-or-later
// sf_loops.s - SF01 SFP1 (sf_glue.c): the stereo filter's three inner loops, which selcc compiles at about 25
// instructions a sample. Called from sf_glue.c with selcc's convention (CJUMP, R4/R8 the arguments, the return with
// RFRAME); they write only R0-R2, I3, I4 and the loop stack (selcc keeps nothing in R0-R2, I3 or I4 across a call; the
// hook stubs restore I3 at the end). Every instruction has the form of one in Elektron's image (tools/dspsplice/
// audit.py): `I4 = R4`, `I3 = R8`, `R0 = DM (I4,M6)`, `DM (I3,M6) = R0`, the multiply, and the ramp loop's
// `F1 = F12 + F2 , DM (I3,M6) = R1` (0x1c9a1f) with other data registers. No shift by an immediate.
//
//   sf_gain32 (src R4, dst R8): dst[k] = src[k] x g, then g = inc + g, for k = 0..31: the gain ramp at 0x1c99ed, the
//       kill fade at 0x1c9a59 and the pan split's plane B at 0x1c9ae7 compute exactly this (the product first, the
//       step added after, inc + g); g and inc are read from SfSlot's gain_g, gain_inc (sf_glue.c SF_GAIN_G/INC).
//       src may be dst.
//   sf_copy32, sf_copy11, sf_copy51 (src R4, dst R8): copy 32, 11, 51 words.
//   sf_cuts (w R4, cut R8, SF1): the two cutoffs of a voice whose SPRD frame word w is not 0: half = w / 65536 (SPRD /
//       2 knob steps of 1/128), the left's cut + half at most 1.0 into SfSlot.largs[1] (0x30003c), the right's
//       cut - half at least 0 into SfSlot.args[1] (0x300004). In assembly: selcc computed the float from the wrong
//       register (2026-11-18).

.SECTION/SW seg_swco;

.GLOBAL sf_gain32.;
sf_gain32.:
    I4 = R4;
    I3 = R8;
    R2 = DM (0x300030);
    R1 = DM (0x300034);
    LCNTR = 0x20 , DO (PC,.L_sf_gain_end) UNTIL LCE;
    R0 = DM (I4,M6);
    F0 = F2 * F0;
.L_sf_gain_end:
    F2 = F1 + F2 , DM (I3,M6) = R0;
    I12 = DM (M7,I6);
    JUMP (M14,I12) (DB);
    RFRAME;
    NOP;

.GLOBAL sf_copy32.;
sf_copy32.:
    I4 = R4;
    I3 = R8;
    LCNTR = 0x20 , DO (PC,.L_sf_c32_end) UNTIL LCE;
    R0 = DM (I4,M6);
    NOP;
.L_sf_c32_end:
    DM (I3,M6) = R0;
    I12 = DM (M7,I6);
    JUMP (M14,I12) (DB);
    RFRAME;
    NOP;

.GLOBAL sf_copy11.;
sf_copy11.:
    I4 = R4;
    I3 = R8;
    LCNTR = 0xB , DO (PC,.L_sf_c11_end) UNTIL LCE;
    R0 = DM (I4,M6);
    NOP;
.L_sf_c11_end:
    DM (I3,M6) = R0;
    I12 = DM (M7,I6);
    JUMP (M14,I12) (DB);
    RFRAME;
    NOP;

.GLOBAL sf_copy51.;
sf_copy51.:
    I4 = R4;
    I3 = R8;
    LCNTR = 0x33 , DO (PC,.L_sf_c51_end) UNTIL LCE;
    R0 = DM (I4,M6);
    NOP;
.L_sf_c51_end:
    DM (I3,M6) = R0;
    I12 = DM (M7,I6);
    JUMP (M14,I12) (DB);
    RFRAME;
    NOP;

.GLOBAL sf_cuts.;
sf_cuts.:
    F0 = FLOAT R4;
    R1 = 0x37800000;
    F0 = F0 * F1;
    F1 = F8 + F0;
    R2 = 0x3F800000;
    COMP (F1,F2);
    IF LE JUMP .L_sf_cuts_l;
    R1 = PASS R2;
.L_sf_cuts_l:
    DM (0x30003C) = R1;
    F1 = F8 - F0;
    R2 = 0x0;
    COMP (F1,F2);
    IF GE JUMP .L_sf_cuts_r;
    R1 = PASS R2;
.L_sf_cuts_r:
    DM (0x300004) = R1;
    I12 = DM (M7,I6);
    JUMP (M14,I12) (DB);
    RFRAME;
    NOP;

.ENDSEG;
