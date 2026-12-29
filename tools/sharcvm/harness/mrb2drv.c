/* SPDX-License-Identifier: GPL-2.0-or-later */
/* mrb2drv.c - one entry point for MRB 2 (fx/mrb2.c), built twice: with selache's selcc and the hand-written loops for
 * the SHARC interpreter, and with clang as a native library (tools/sharcvm/tests/mrb2check.py). */
#include <stdint.h>
#include "mrb2.h"

typedef struct {
    int32_t cmd;        /* 0 init, 1 set, 2 snap, 3 process */
    void *state;
    const float *inL, *inR;     /* init: inL the rings' memory */
    float *outL, *outR;
    int32_t n;
    int32_t param;
    float value;
} M2Ctx;

void mrb2drv(M2Ctx *c)
{
    Mrb2 *s = (Mrb2 *)c->state;
    if (c->cmd == 0) {
        s->mem = (float *)c->inL;
        mrb2_init(s);
    }
    if (c->cmd == 1) mrb2_set(s, c->param, c->value);
    if (c->cmd == 2) mrb2_snap(s);
    if (c->cmd == 3) mrb2_process(s, c->inL, c->inR, c->outL, c->outR);
}

#ifdef __SHARC_HARNESS__
int main(void) { return 0; }
#else
/* the Mac flushes denormals to 0, as the SHARC does */
void mrb2_ftz(void)
{
#ifdef __aarch64__
    unsigned long fp;
    __asm__("mrs %0, fpcr" : "=r"(fp));
    fp |= 1ul << 24;
    __asm__("msr fpcr, %0" : : "r"(fp));
#endif
}
#endif
