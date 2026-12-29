/* SPDX-License-Identifier: GPL-2.0-or-later */
/* mrb2_glue.c - MRB 2, the multi-reverb (fx/mrb2.c, notes/MR04-new-mrb.md), in the stock reverb slot, in place of
 * mrb_glue.c and with its names, so the hook stubs and the branch predictor guard (btb_guard.s) stay as they are:
 *   mrb_glue_init()              from the effect init 0x1c1445 (its CJUMP at 0x1c1643), in place of the stock reverb's
 *                                init 0xb83dc1, which is NOT run. It does next to nothing (28 Dec 2026): DW09 and RV02 stopped
 *                                the core inside the effect init, before audio is opened, where nothing can be seen;
 *   mrb_glue_process(params, io) from the FX bus 0x1c1738 (its CJUMP at 0x1c1d11), in place of the stock reverb
 *                                0xb836bc: params = the reverb's parameter struct 0x257918, io = the bus's I/O
 *                                descriptor (fxio.h). The wet signal only: the bus adds VOL.
 * The parameter struct holds PRE, DEC, FREQ (CHAR), GAIN (SIZE), HPF, LPF (TONE) as float(w) x 1/32512 = v/127 for the
 * frame word w = v << 8. A knob is set only when it changed. The first block sets everything up (mrb2_boot: the rings are
 * cleared over the next blocks, then the reverb starts), with the branch predictor off and a fault visible.
 * State: one Mrb2Slot in L1 (0x2e7000: pointers, filter states, everything compiled code writes), the rings alone in external memory
 * (0x80000040, in the stock reverb's own DDR state), touched by the hand-written loops only. Until 28 Dec 2026 all of it lay in DDR:
 * a write that misses the 16 KB cache with a jump right behind it threw the core off (notes/MR04 section 12). Written for selcc's known
 * bugs, as mrb_glue.c.
 */
#include <stdint.h>
#include "mrb2.h"
#include "fxio.h"

#define MRB2_GLUE_MAGIC 0x4d524232u     /* "MRB2" */

typedef struct {
    uint32_t magic;                     /* once the first block has run */
    uint32_t blocks;                    /* blocks since power-on */
    float last[M2_NPARAMS];             /* the knobs as applied, 0..127 */
    Mrb2 mb;
} Mrb2Slot;

#ifdef MRB_NATIVE
static Mrb2Slot mrb2_native_slot;       /* the Mac reference build */
static float mrb2_native_mem[MV_MEM];
#define SLOT (&mrb2_native_slot)
#define RINGS mrb2_native_mem
void mrb2_ftz(void)                      /* denormals to 0, as on the SHARC */
{
#ifdef __aarch64__
    unsigned long fp;
    __asm__("mrs %0, fpcr" : "=r"(fp));
    fp |= 1ul << 24;
    __asm__("msr fpcr, %0" : : "r"(fp));
#endif
}
#else
#define SLOT ((Mrb2Slot *)0x2e7000)
#define RINGS ((float *)0x80000040)       /* on a cache line */
#define TABLES ((float *)0x2e8a00)        /* fx/mrb2.c's constant tables as linked; loaded at 0x80058000 (build.py, ddata_load) */
#define TABLES_ROM ((const float *)0x80058000)
#endif

/* sizeof as the SHARC build works it out, for build.py's slot check */
const uint32_t mrb_slot_bytes = (uint32_t)sizeof(Mrb2Slot);
const uint32_t mrb_mem_bytes = (uint32_t)(MV_MEM * 4);
#if defined(MB2_LOG) || defined(MB2_MASK)
const uint32_t mrb_log_bytes = 0xb0u;    /* the log of mrb2_irq.s or mrb2_mask.s at 0x2e5d50 */
#endif

void mrb_glue_init(void)
{
    SLOT->magic = 0u;
}

/* the knobs that changed, back on the frame's 1/256 grid of 0..127 (NaN: 0) */
void mrb2_knobs(Mrb2Slot *t, const float *p);
void mrb2_knobs(Mrb2Slot *t, const float *p)
{
    float *l;
    float v;
    int32_t w;
    int i;
    l = t->last;
    for (i = 0; i < M2_NPARAMS; i++) {
        v = *p * 32512.0f + 0.5f;
        if (!(v >= 0.0f)) v = 0.0f;
        if (v > 32512.5f) v = 32512.5f;
        w = (int32_t)v;
        v = (float)w * 0.00390625f;
        if (v != *l) {
            *l = v;
            mrb2_set(&t->mb, i, v);
        }
        p++;
        l++;
    }
}

#ifdef MB2_CRUMB
#define MARK(n_) do { *(volatile uint32_t *)0x2c49d4u = (n_); *(volatile uint32_t *)0x2c59d4u = (n_); } while (0)
#else
#define MARK(n_) do { } while (0)
#endif

/* the log of mrb2_irq.s: NOHOLD, how many alarms, how many since the last finished block */
#ifdef MB2_LOG
#define LOG_NOHOLD (*(volatile uint32_t *)0x2e5d60u)
#define LOG_COUNT (*(volatile uint32_t *)0x2e5d64u)
#define LOG_STORM (*(volatile uint32_t *)0x2e5df8u)
#endif

#if defined(MB2_LOG) || defined(MB2_MASK)
#define mrb_glue_process mrb2_glue_run          /* mrb2_irq.s (mrb2_mask.s) has mrb_glue_process, which calls this one */
#endif
void mrb_glue_process(const float *p, const FxIo *io);
void mrb_glue_process(const float *p, const FxIo *io)
{
    Mrb2Slot *t = SLOT;
    float **in;
    float **out;
    float *l;
    int i;
    MARK(1);
    if (t->magic != MRB2_GLUE_MAGIC) {
        MARK(2);
        l = t->last;
        for (i = 0; i < M2_NPARAMS; i++) {
            *l = -1.0f;
            l++;
        }
        t->blocks = 0u;
        t->mb.mem = RINGS;
#ifndef MRB_NATIVE
        mvk_fill(TABLES, TABLES_ROM, 192);
#endif
        mrb2_boot(&t->mb);
        t->magic = MRB2_GLUE_MAGIC;
    }
    MARK(3);
    mrb2_knobs(t, p);
    MARK(4);
    in = io->in;
    out = io->out;
    mrb2_process(&t->mb, in[0], in[1], out[0], out[1]);
    t->blocks = t->blocks + 1u;
#ifdef MB2_LOG
    LOG_STORM = 0u;
    if (LOG_COUNT == 0u) {
        *(volatile uint32_t *)0x2c49dcu = t->blocks;    /* reverb blocks finished; after an alarm: where it went back to */
        *(volatile uint32_t *)0x2c59dcu = t->blocks;
    }
    LOG_NOHOLD = 1u;                    /* RV06: the interrupts come through; PRE at 126 and up holds them back */
    if (t->last[0] >= 126.0f) LOG_NOHOLD = 0u;
#elif defined(MB2_CRUMB)
    *(volatile uint32_t *)0x2c49dcu = t->blocks;        /* reverb blocks finished */
    *(volatile uint32_t *)0x2c59dcu = t->blocks;
#endif
    MARK(0x40);
}
