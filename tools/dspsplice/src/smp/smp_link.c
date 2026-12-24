/* SPDX-License-Identifier: GPL-2.0-or-later */
/* smp_link.c - SMP1 step 2: sample data from the ColdFire into the pool, through the SPI frame's tail (smp_voice.h
 * has the frame; notes/SMP1-sample-machine-plan.md 3.4). Called first in smp_block, every block.
 *
 * The tail is read from the SPI receive buffer the stock handler reads this block (0x2c29d0 + 0x1000 x DM(0x2c0450),
 * at +0xa80), copied with 32-bit loads and checked on the copy (magic, check word), as cmp_tail.c does. A frame with
 * the compressor's magic, no magic or a bad check word is left alone. A good one is taken once (its sequence against
 * the last one taken; 0 after power-on, so the ColdFire never starts with sequence 0): its words go to the pool at the index it names, after a bounds check. Nothing but the pool,
 * SmpSlot and the reply's 16 unused bytes is written.
 */
#include <stdint.h>
#include "smp_voice.h"
#ifdef SMP_ARM
#include "smp_eng.h"
#define SMP_ENG ((SmpEng *)SMP_ENG_AT)
#endif

#define SMP_SLOT ((SmpSlot *)SMP_SLOT_AT)
#define SMP_RX_HALF ((const volatile uint32_t *)0x2c0450u)
#define SMP_RX_TAIL (0x2c29d0u + 0xa80u)
#define SMP_REPLY0 ((volatile uint32_t *)(0x2c49d0u + 0xa9cu))


void smp_link(void)
{
    SmpSlot *s = SMP_SLOT;
    SmpLink *k = &s->link;
#ifdef SMP_ARM
    SmpEng *g = SMP_ENG;
#endif
    const volatile uint32_t *src;
    volatile uint32_t *rp;
    uint32_t *dst;
    uint32_t x;
    uint32_t sum;
    uint32_t chk;
    uint32_t seq;
    uint32_t idx;
    uint32_t n;
    uint32_t i;

    x = *SMP_RX_HALF & 1u;
    src = (const volatile uint32_t *)(SMP_RX_TAIL + (x << 12));
    dst = k->t;
    sum = 0;
    for (i = 0; i < SMP_LK_NL; i++) {
        x = src[i];
        dst[i] = x;
        sum = sum + (x & 0xffffu) + (x >> 16);
    }
    chk = k->t[SMP_LK_NL - 1] >> 16;
    sum = sum - chk;
    if ((k->t[0] & 0xffffu) == SMP_LK_MAGIC) {
        if (((~sum) & 0xffffu) == chk) {
            seq = k->t[0] >> 16;
            if (seq != k->seq) {
                idx = k->t[1] & 0xffffu;
                n = k->t[1] >> 16;
#ifdef SMP_BIG
                idx = idx | ((k->t[SMP_LK_NL - 1] & 0xffffu) << 16);
#ifndef SMP_ARM
                n = n & 0x7fffu;
#endif
#endif
#ifdef SMP_PLACE
                x = idx | ((k->t[SMP_LK_NL - 1] & 0xffffu) << 16);
                if (n > 0x8000u) {
                    n = n - 0x8000u;
                    if (n <= SMP_LK_MAX) {
                        dst = (uint32_t *)x;
                        sum = k->sum;
                        for (i = 0; i < n; i++)
                            sum = sum + dst[i];
                        k->sum = sum;
                        k->frames = k->frames + 1;
                    }
                } else
#endif
                if (n == 0) {
                    if ((k->t[2] & 0xffffu) == SMP_LK_RESET) {
                        *(uint32_t *)SMP_POOL_AT = 0;
                        for (i = 0; i < 16; i++)
#ifdef SMP_ARM
                            g->v[i].on = 0;
#else
                            s->v[i].on = 0;
#endif
                        k->frames = 0;
                        k->sum = 0;
#ifdef SMP_STREAM
                        s->vleft = 0;
                        s->req = 0;
#endif
                    }
#if defined(SMP_FIXED) && !defined(SMP_STREAM)
                    /* SMP7: the page link's test (smp_voice.h). The port is turned off before its DMA and on after
                       it (HWR 27, DMA_CFG.EN); the status bits are write-1-to-clear */
                    if ((k->t[2] & 0xffffu) == SMP_LK_LPON) {
                        n = k->t[3];
                        x = 0;
                        if ((n >= 1) && (n <= SMP_LP_MAX) && (idx <= SMP_LK_SPAN) && (idx <= SMP_LK_SPAN - n)) {
                            *SMP_LP0_CTL = 0;
                            *SMP_DMA30_CFG = 0;

                            *SMP_DMA30_STAT = 7u;
                            *SMP_LP0_STAT = 0xbu;
                            *SMP_DMA30_ADDRSTART = SMP_POOL_AT + (idx << 2);
                            *SMP_DMA30_XCNT = n;
                            *SMP_DMA30_XMOD = 4u;
                            *SMP_DMA30_CFG = SMP_DMA30_RX;
                            *SMP_LP0_CTL = 1u;
                            x = SMP_LP_ON;
                        }
                        k->sum = k->sum + x;
                        k->frames = k->frames + 1;
                    }
                    if ((k->t[2] & 0xffffu) == SMP_LK_LPOFF) {
                        *SMP_LP0_CTL = 0;
                        *SMP_DMA30_CFG = 0;

                        k->sum = k->sum + SMP_LP_OFF;
                        k->frames = k->frames + 1;
                    }
#endif
#ifdef SMP_STREAM
                    /* SMP8: LP on, LP off and verify are done by the engine in place C, later in this block
                       (smp_eng.c), which counts the frame: code5 has no room for them */
                    x = k->t[2] & 0xffffu;
                    if ((x == SMP_LK_LPON) || (x == SMP_LK_LPOFF) || (x == SMP_LK_VERIFY)) {
                        s->ridx = idx;
                        s->rn = k->t[3];
                        s->req = x;
                    }
#endif
#if defined(SMP_ARM) && !defined(SMP_FIXED)
                    if ((k->t[2] & 0xffffu) == SMP_LK_ARM) {
                        g->armed = 0;
                        for (i = 0; i < 16; i++)
                            g->v[i].on = 0;
                        g->entry = k->t[3];
                        if (k->t[3] != 0) {
                            *(uint32_t *)SMP_LOOKUP5_AT = 5;
                            g->armed = SMP_ENG_ARMED;
                        } else {
                            *(uint32_t *)SMP_LOOKUP5_AT = 0;
                        }
                        k->sum = k->sum + SMP_ENG_ARMED;
                        k->frames = k->frames + 1;
                    }
#endif
#if defined(SMP_PLACE) && !defined(SMP_FIXED)
                    if ((k->t[2] & 0xffffu) == SMP_LK_CALL) {
                        k->sum = k->sum + ((SmpPlaceFn)k->t[3])(x);
                        k->frames = k->frames + 1;
                    }
#endif
#ifdef SMP_ARM
                /* the review of 2026-12-16: idx + n could wrap for an index near 2^32 (no sender of ours makes one) */
                } else if ((n <= SMP_LK_MAX) && (idx <= SMP_LK_SPAN) && (idx <= SMP_LK_SPAN - n)) {
#else
                } else if ((n <= SMP_LK_MAX) && (idx + n <= SMP_LK_SPAN)) {
#endif
                    dst = (uint32_t *)SMP_POOL_AT + idx;
                    sum = k->sum + idx;
                    for (i = 0; i < n; i++) {
#if defined(SMP_BIG) && !defined(SMP_ARM)
                        if ((k->t[1] >> 31) != 0) {
                            x = dst[i];
                        } else {
                            x = k->t[2 + i];
                            dst[i] = x;
                        }
#else
                        x = k->t[2 + i];
                        dst[i] = x;
#endif
                        sum = sum + x;
                    }
                    k->sum = sum;
                    k->frames = k->frames + 1;
                } else {
                    k->refused = k->refused + 1;
                }
                k->seq = seq;
            }
        }
    }
#ifdef SMP_ARM
    x = SMP_LK_REPLY4 | (k->seq << 16);
#else
    x = SMP_LK_REPLY | (k->seq << 16);
#endif
    rp = SMP_REPLY0;
    for (i = 0; i < 2; i++) {
        rp[0] = x;
        rp[1] = k->frames;
        rp[2] = k->sum;
        rp[3] = k->refused;
        rp = rp + 0x400;                /* the second reply page, 0x1000 bytes on */
    }
}
