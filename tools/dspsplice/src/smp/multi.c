/* SPDX-License-Identifier: GPL-2.0-or-later */
/* multi.c - the start of a note of MULTI, machine type 6 (multi.h; notes/MSM1-multi-sample-study.md section 11), linked into a
 * code place of its own (-DPL=<name>; recipe MS2A: place D). The sample engine (smp_eng.c, -DSMP_MULTI) calls it when a voice of
 * type 6 is triggered, and then plays the voice as SAMPLER's.
 *
 * Every address is checked against the piece, and the piece against the pool, before anything is read through it. One way out for
 * each stage: selcc writes a whole epilogue for every return. */
#include <stdint.h>
#include "multi.h"

#define SMP_CAT2(a, b) a##b
#define SMP_CAT1(a, b) SMP_CAT2(a, b)
#define MULTI_START SMP_CAT1(multi_start_, PL)

extern uint32_t smp_eng_knob_pc(uint32_t v, uint32_t i);                /* smp_eng.c: knob i of voice slot v */
extern void mvk_fill(uint32_t *d, const uint32_t *src, int32_t n);      /* mrb2_loops.s: n words, its last access to outer
                                                                           memory well before it returns */

/* -> 1 if it plays */
uint32_t MULTI_START(SmpEv *p, uint32_t v)
{
    const uint32_t *pool = (const uint32_t *)SMP2_POOL_AT;
    MultiEng *m = (MultiEng *)MULTI_ENG_AT;
    uint32_t *in = m->in;
    uint32_t n;
    uint32_t off;
    uint32_t bytes;
    uint32_t i;
    uint32_t x;
    uint32_t frames;
    uint32_t a;
    uint32_t b;
    uint32_t l;
    uint32_t mode;
    uint32_t ok;
    float r;
    float g;
    float t;

    p->on = 0;
    /* the directory entry, and its magic: while that is cleared no note starts */
    n = smp_eng_knob_pc(v, 3);
    ok = 0;
    if (n >= MULTI_FIRST) {
        if (n < SMP2_MAX)
            ok = 1;
    }
    if (ok == 0)
        return 0;
    mvk_fill(in, pool, 2);
    mvk_fill(in + 2, pool + 2 + SMP2_ENT * n, 1);
    off = in[2];
    ok = 0;
    if (in[0] == SMP2_MAGIC) {
        if (n < in[1]) {
            if ((off & 3u) == 0) {
                if (off >= 4u * SMP2_DIR_WORDS) {
                    if (off <= SMP2_POOL_BYTES - 4u * (MSM_HEAD_WORDS + MSM_ZONE_WORDS))
                        ok = 1;
                }
            }
        }
    }
    if (ok == 0)
        return 0;
    /* the header; the piece inside the pool and the zone's entry inside the piece */
    pool = pool + (off >> 2);
    mvk_fill(in, pool, 4);
    bytes = in[3];
    i = smp_eng_knob_pc(v, 2);
    ok = 0;
    if (in[0] == MSM_MAGIC) {
        if (bytes <= SMP2_POOL_BYTES - off) {
            if (4u * (MSM_HEAD_WORDS + MSM_ZONE_WORDS + MSM_ZONE_WORDS * i) <= bytes) {
                if (i < in[2])
                    ok = 1;
            }
        }
    }
    if (ok == 0)
        return 0;
    /* its frames inside the piece; STRT as SAMPLER's, the end is the zone's. Its rate, level and tracking must be
       numbers in their ranges: a level that is none would go through the track's filter and effects as it is */
    in = in + 4;
    mvk_fill(in, pool + MSM_HEAD_WORDS + MSM_ZONE_WORDS * i, 8);
    x = in[1] & ~3u;
    frames = in[2];
    r = *(const float *)(in + 3);
    g = *(const float *)(in + 5);
    t = *(const float *)(in + 7);
    a = (uint32_t)(int32_t)((float)(int32_t)smp_eng_knob_pc(v, 4) * ((float)(int32_t)frames * 0.000032552083f) + 0.5f);
    b = 0;                              /* at the zone's end its shortest part is left, or all of it, never nothing */
    if (frames > SMP_E_LEAST)
        b = frames - SMP_E_LEAST;
    if (a > b)
        a = b;
    ok = 0;
    if (x < bytes) {
        if (frames <= ((bytes - x) >> 1)) {
            if (a + 2 <= frames) {
                /* each range is closed with a "<=": on this processor that is the comparison a value that is not a
                   number fails (a ">" alone it passes) */
                if (r > 0.0f) {
                    if (r <= MSM_RATE_MAX) {
                        if (g >= 0.0f) {
                            if (g <= MSM_GAIN_MAX) {
                                if (t >= -MSM_TRACK_MAX) {
                                    if (t <= MSM_TRACK_MAX)
                                        ok = 1;
                                }
                            }
                        }
                    }
                }
            }
        }
    }
    if (ok == 0)
        return 0;
    b = frames - 2;                     /* the last frame read with its successor; a loop's last */
    l = in[6];
    if (l > b)
        l = b;
    mode = (smp_eng_knob_pc(v, 1) + 128u) >> 8;
    if (mode > 3)
        mode = 3;
    p->mode = mode | (n << 8);
    p->data = SMP2_POOL_AT + off + x;
    p->lo = a;
    p->hi = b;
    p->loop = l;
    p->rate = r;
    p->lev = (float)(int32_t)smp_eng_knob_pc(v, 7) * 0.0000390625f;     /* 100.0 (8.8) -> 1 */
    m->base[v] = SMP2_POOL_AT + off;
    m->track[v] = t;
    m->gain[v] = g;
    p->pos = b;
    p->frac = 0xffffu;
    if (mode >= 2) {
        p->pos = a;
        p->frac = 0;
    }
    if (mode == 1)
        p->frac = 0;
    p->on = 1;
    return 1;
}
