/* SPDX-License-Identifier: GPL-2.0-or-later */
/* smp_place.c - SMP2, the code-place probe (recipe SM3A): one small routine, compiled once for each code place under
 * test (-DPL=a ... f names its functions) and linked there. The link calls it by its address on the ColdFire's
 * request (smp_voice.h, a call frame) and adds what it returns to its sum; the Samples page computes the same value
 * and compares.
 *
 * What it exercises in the place: a loop with a data-dependent branch taken about once in sixteen turns (the kind
 * the branch predictor got wrong in T002-T007; the predictor is off while our code runs), a call to a second
 * function in the same place and its return, integer multiplies and shifts, and a float multiply and compare. It
 * reads and writes its own stack frame only; 256 turns, a few thousand instructions.
 *
 * In unsigned 32-bit arithmetic, for the argument x:
 *     a = x ^ 0x9E3779B9
 *     256 times: a = a * 1664525 + 1013904223; if the low four bits of (a >> 13) are 0: a = mix(a)
 *     result = a + f, where f is 1 if (float)(a & 0xffff) * 0.5 > 16383.0, else 0
 *     mix(a) = (a ^ (a >> 15)) * 0x2C1B3C6D + 0x1234567
 */
#include <stdint.h>

#define SMP_CAT2(a, b) a##b
#define SMP_CAT(a, b) SMP_CAT2(a, b)
#define SMP_MIX SMP_CAT(smp_place_mix_, PL)
#define SMP_PLACE_FN SMP_CAT(smp_place_, PL)

uint32_t SMP_MIX(uint32_t a)
{
    a = a ^ (a >> 15);
    a = a * 0x2C1B3C6Du;
    a = a + 0x1234567u;
    return a;
}

uint32_t SMP_PLACE_FN(uint32_t x)
{
    uint32_t a;
    uint32_t i;
    float f;

    a = x ^ 0x9E3779B9u;
    for (i = 0; i < 256; i++) {
        a = a * 1664525u + 1013904223u;
        if (((a >> 13) & 15u) == 0)
            a = SMP_MIX(a);
    }
    f = (float)(int32_t)(a & 0xffffu) * 0.5f;
    if (f > 16383.0f)
        a = a + 1;
    return a;
}
