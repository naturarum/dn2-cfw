// SPDX-License-Identifier: GPL-2.0-or-later
// smp_entry.s - SMP1: the way back from the SAMPLE machine's stub into the voice dispatch 0x1c8ef1.
// The build writes `JUMP smph_entry` and a 16-bit NOP over the two instructions at SW 0x1c9448 (stock bytes
// 08 9c e8 0a 08 9c 5e 05); the stub saves every register, calls smp_block, restores them and jumps here; this
// runs the two instructions and goes on at SW 0x1c944c.
.SECTION/SW seg_t38c2;

.GLOBAL smp_resume.;
smp_resume.:
    I5 = DM (-0x18,I6);
    R10 = DM (-0x22,I6);
    JUMP 0x1C944C;
.ENDSEG;
