// SPDX-License-Identifier: GPL-2.0-or-later
// mrb2_pad.s - MRB 2: fills code2 up to the address where RC8A's tail (btb_guard.s and the sampler's entry stub) begins, so
// that the tail keeps its addresses. Never run. The recipe puts the NOPs in the place of the line below (build.py MRB2_PAD).

.SECTION/SW seg_t38c2;

.GLOBAL mrb2_pad.;
mrb2_pad.:
    NOP;
// NOPS
.ENDSEG;
