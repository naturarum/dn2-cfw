/* SPDX-License-Identifier: GPL-2.0-or-later */
/* smp_voice.c - SMP1 step 1: the SAMPLE machine's voice (notes/SMP1-sample-machine-plan.md).
 *
 * Where it runs: the voice dispatch 0x1c8ef1 is patched at SW 0x1c9448, after the stock machines' render loops, to
 * jump to the stub smph_entry, which calls smp_block and resumes the stock code (smp_entry.s). The frame's machine
 * type 5 reaches each voice record through the lookup at 0x25d748, whose entry 5 the build sets to 5 (stock 0, FM
 * Tone); the stock dispatch then takes its no-set-up arm for the slot and renders nothing into its buffer.
 *
 * What it reads (the engine's own copies, written before the dispatch runs):
 *   the frame as received, at 0x25c48c: the voice slots' note triggers (frame bytes 0x22-0x23, bit v), each slot's
 *     machine type (0x94 + 2v), and the slot row's word 2 (0xde + 0x92 v: WaveTone's TBL1, sent at half the sound's
 *     value), whose bits 7 and up pick the sample, and the slot's note (0x02 + 2v: semitones x 256). The engine's
 *     own note cell (0x254b14 + 4v, the same word / 256 as a float) still holds the slot's last note in the block
 *     the trigger arrives (measured in sharcvm), so the note is taken from the frame.
 * What it writes: the slot's 32-float buffer 0x804acf90 + 0x80 v, which the stock filter, amp and mix then process,
 * and its own state (SmpSlot). A slot of type 5 with nothing to play gets zeros.
 *
 * The sample is read with linear interpolation, position and step in 16.16 fixed point; 60 (C4) plays it at its own
 * rate. One shot: it stops at its last frame.
 *
 * selcc (notes/T3.11, T5.2, T6.3): one declaration per variable, 32-bit loads only (two frames a word), no call
 * inside the sample loop.
 */
#include <stdint.h>
#include "smp_voice.h"
#ifdef SMP_ARM
#include "smp_eng.h"
const uint32_t smp_eng_bytes = (uint32_t)sizeof(SmpEng);
#endif

const uint32_t smp_slot_bytes = (uint32_t)sizeof(SmpSlot);

#define SMP_SLOT ((SmpSlot *)SMP_SLOT_AT)
#define SMP_POOL ((const uint32_t *)SMP_POOL_AT)
#define SMP_FRAME ((const uint32_t *)0x25c48cu)
#define SMP_BUF0 ((float *)0x804acf90u)
#define SMP_GAIN 0.0000152587890625f    /* 1 / 65536: a full-scale sample peaks at 0.5 */

#ifdef SMP_NOVOICE
/* SMP2 8 (recipe SM3A, the code-place probe): no voice: the link alone, every block. The machine lookup's entry 5 is
   left as stock in that build, so a SAMPLE track sounds as FM Tone. */
#ifdef SMP_FIXED
extern void SMP_FIXED(void);
#endif
void smp_block(void)
{
#ifdef SMP_ARM
    SmpEng *g = (SmpEng *)SMP_ENG_AT;
#endif

    smp_link();
#ifdef SMP_FIXED
    /* SMP7 (recipe SM5A): the copy in the engine's home (-DSMP_FIXED=its block routine) armed from the first block;
       the build sets the machine lookup's entry 5. Called as SM4A's armed copy was (the copy in place C held 16
       voices on the owner's unit, 2026-12-16) */
    if (g->armed != SMP_ENG_ARMED) {
        g->entry = (uint32_t)&SMP_FIXED;
        g->armed = SMP_ENG_ARMED;
    }
#endif
#ifdef SMP_ARM
    /* SMP6 (recipe SM4A): the engine's armed copy, if the ColdFire armed one (smp_link.c) */
    if (g->armed == SMP_ENG_ARMED)
        ((SmpEngFn)g->entry)();
#endif
}
#else
/* a new note on voice slot v: latch the sample and the step. -> 1 if it plays */
static uint32_t smp_start(SmpVoice *p, uint32_t v)
{
    const uint32_t *pool = SMP_POOL;
    const uint32_t *e;
    uint32_t count;
    uint32_t off;
    uint32_t x;
    uint32_t n;
    uint32_t frames;
    float note;
    float f;
    float r;
    int32_t k;

    p->on = 0;
    if (pool[0] != SMP_MAGIC)
        return 0;
    count = pool[1];
    if (count == 0)
        return 0;
    if (count > SMP_MAX)
        return 0;
    /* the row's word 2: frame byte 0xde + 0x92 v, the high half of its long for an even v, the low half for an odd */
    off = 0xdeu + 0x92u * v;
    x = SMP_FRAME[off >> 2];
    if ((off & 2u) != 0)
        x = x >> 16;
    n = (x & 0xffffu) >> 7;
    if (n >= count)
        n = 0;
    e = pool + 2 + 3 * n;
    off = e[0];
    frames = e[1];
    if (frames < 2)
        return 0;
    if ((off & 3u) != 0)
        return 0;
    if (off < 4u * SMP_DIR_WORDS)
        return 0;
    if (off >= SMP_POOL_BYTES)
        return 0;
    if (frames > ((SMP_POOL_BYTES - off) >> 1))
        return 0;
    r = *(const float *)(e + 2);
    if (!(r > 0.0f))
        return 0;
    /* the slot's note word: frame byte 0x02 + 2v, the high half of its long for an even v */
    x = SMP_FRAME[(v + 1) >> 1];
    if ((v & 1u) == 0)
        x = x >> 16;
    note = (float)(int32_t)(x & 0xffffu) * 0.00390625f;
    if (note > 127.0f)
        note = 127.0f;
    k = (int32_t)note;
    f = note - (float)k;
    k = k - 60;
    while (k >= 12) {
        r = r + r;
        k = k - 12;
    }
    while (k < 0) {
        r = r * 0.5f;
        k = k + 12;
    }
    while (k > 0) {
        r = r * 1.0594631f;
        k = k - 1;
    }
    r = r * (1.0f + f * 0.0577623f);
    if (r > 16.0f)
        r = 16.0f;
    p->step = (uint32_t)(int32_t)(r * 65536.0f);
    p->data = SMP_POOL_AT + off;
    p->frames = frames;
    p->pos = 0;
    p->frac = 0;
    p->on = 1;
    return 1;
}

/* the slot's 32 samples */
static void smp_render(SmpVoice *p, float *dst)
{
    const uint32_t *data = (const uint32_t *)p->data;
    uint32_t pos = p->pos;
    uint32_t frac = p->frac;
    uint32_t step = p->step;
    uint32_t last = p->frames - 1;
    uint32_t on = p->on;
    uint32_t w;
    uint32_t j;
    int32_t a;
    int32_t b;
    float fa;
    float out;
    int32_t i;

    for (i = 0; i < 32; i++) {
        out = 0.0f;
        if (on != 0) {
            if (pos >= last) {
                on = 0;
            } else {
                w = data[pos >> 1];
                if ((pos & 1u) != 0)
                    w = w >> 16;
                a = (int32_t)((w & 0xffffu) ^ 0x8000u) - 0x8000;
                j = pos + 1;
                w = data[j >> 1];
                if ((j & 1u) != 0)
                    w = w >> 16;
                b = (int32_t)((w & 0xffffu) ^ 0x8000u) - 0x8000;
                fa = (float)a;
                out = (fa + ((float)b - fa) * ((float)(int32_t)frac * 0.0000152587890625f)) * SMP_GAIN;
                frac = frac + (step & 0xffffu);
                pos = pos + (step >> 16) + (frac >> 16);
                frac = frac & 0xffffu;
            }
        }
        *dst = out;
        dst = dst + 1;
    }
    p->pos = pos;
    p->frac = frac;
    p->on = on;
}

void smp_block(void)
{
    SmpSlot *s = SMP_SLOT;
    SmpVoice *p;
    float *buf;
    uint32_t trig;
    uint32_t bit;
    uint32_t x;
    uint32_t v;

#if !defined(SMP_BIG) && !defined(SMP_PLACE)
    s->calls = s->calls + 1;
#endif
#ifdef SMP_LINK
    smp_link();
#endif
    trig = SMP_FRAME[8] >> 16;
    bit = 1;
    p = s->v;
    buf = SMP_BUF0;
    for (v = 0; v < 16; v++) {
        x = SMP_FRAME[37 + (v >> 1)];
        if ((v & 1u) != 0)
            x = x >> 16;
        if ((x & 0xffffu) == 5u) {
            if ((trig & bit) != 0) {
#if defined(SMP_BIG) || defined(SMP_PLACE)
                smp_start(p, v);        /* SMP2: the three counters given up for the link's code (10 B were free) */
#else
                if (smp_start(p, v) != 0)
                    s->notes = s->notes + 1;
                else
                    s->refused = s->refused + 1;
#endif
            }
            smp_render(p, buf);
        } else {
            p->on = 0;
        }
        bit = bit + bit;
        p = p + 1;
        buf = buf + 32;
    }
}
#endif
