/* SPDX-License-Identifier: GPL-2.0-or-later */
/* mrb2_twin.c - a test build's second MRB 2 (28 Dec 2026, notes/MR04-new-mrb.md section 15). While PRE stands at 127 the reverb runs twice on the
 * same input: once as it ships (working data in L1), once with its working data in external memory, laid out as RC9D had it, which raised the
 * false illegal-opcode alarm some 70 times a second on the unit. Both start from the same state; every sample is compared bit by bit and the
 * twin's is what is heard. So minutes show whether an alarm that is only noted down does any harm. It lies in the last MB of the sample
 * memory: a build for the owner's unit, with less than 418 MB of samples loaded. Written for selcc's known bugs, as mrb2_glue.c.
 * The log (words from 0x2e5d50): 4 it runs, 8 blocks compared, 9 blocks that differed, 10 the first of them, 11 the first sample (+32 right),
 * 12 the reverb's, 13 the twin's */
#include <stdint.h>
#include "mrb2.h"
#include "fxio.h"

#define MRB2_GLUE_MAGIC 0x4d524232u
typedef struct {                        /* as in mrb2_glue.c */
    uint32_t magic;
    uint32_t blocks;
    float last[M2_NPARAMS];
    Mrb2 mb;
} Mrb2Slot;
#define SHIPS ((float *)0x2e7000)
#ifdef TWIN_AT                          /* MS5P (notes/MR04 section 16): a fair twin, working data in L1 as the first one's, the rings alone in DDR */
#define TWIN TWIN_AT
#define RINGS_AT TWIN_RINGS
#else                                   /* MS4P: 0x18 past a multiple of 8 KB, as RC9D's 0x80000018: the same lines of the cache */
#define TWIN 0x9cf00018u
#define RINGS_AT (TWIN + (uint32_t)sizeof(Mrb2Slot))
#endif
#define OUT_AT ((uint32_t *)0x2e88c0)   /* 64 words between the slot and the tables */
#define SLOT_32 50                      /* the slot in 32 words, rounded up */
#define LOG(n_) (*(volatile uint32_t *)(0x2e5d50u + 4u * (n_)))

void mrb2_knobs(Mrb2Slot *t, const float *p);
void mrb2_twin(const float *p, const FxIo *io);
void mrb2_twin(const float *p, const FxIo *io)
{
    Mrb2Slot *t = (Mrb2Slot *)TWIN;
    float **in;
    float **out;
    float *l;
    uint32_t *a;
    uint32_t *b;
    uint32_t bad;
    int i;
    if (*p < 0.99606f) {                /* 126.5 of 127 */
        LOG(4) = 0u;
        return;
    }
    if (LOG(4) == 0u) {                 /* both from nothing, in the next block */
        mvk_zero(SHIPS, SLOT_32);
        mvk_zero((float *)TWIN, SLOT_32);
        LOG(4) = 1u;
        return;
    }
    if (t->magic != MRB2_GLUE_MAGIC) {
        l = t->last;
        for (i = 0; i < M2_NPARAMS; i++) {
            *l = -1.0f;
            l++;
        }
        t->mb.mem = (float *)RINGS_AT;
        mrb2_boot(&t->mb);
        t->magic = MRB2_GLUE_MAGIC;
    }
    mrb2_knobs(t, p);
    in = io->in;
    out = io->out;
    b = OUT_AT;
    mrb2_process(&t->mb, in[0], in[1], (float *)b, (float *)(b + 32));
    bad = 0u;
    a = (uint32_t *)out[0];
    for (i = 0; i < 64; i++) {
        if (i == 32) a = (uint32_t *)out[1];
        if (*a != *b) {
            if (LOG(9) + bad == 0u) {
                LOG(10) = LOG(8);
                LOG(11) = (uint32_t)i;
                LOG(12) = *a;
                LOG(13) = *b;
            }
            bad = 1u;
        }
        *a = *b;
        a++;
        b++;
    }
    LOG(8) = LOG(8) + 1u;
    LOG(9) = LOG(9) + bad;
}
