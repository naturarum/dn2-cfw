/* SPDX-License-Identifier: GPL-2.0-or-later */
/* msm/smp_eng.c - MSM1 (recipe MS1A): smp/smp_eng.c of Digiwerk 0.6 with the multi-sample machine, type 6, added (msm_eng.h;
 * notes/MSM1-multi-sample-study.md). Everything new is under MSM or in a function of its own; without MSM this file
 * compiles to 0.6's engine. A SAMPLER voice (type 5) is computed as in 0.6, bit for bit.
 *
 * smp_eng.c - SMP6 (recipe SM4A): the SAMPLE machine's engine (smp_eng.h has the pool, the knobs and the arming).
 * Compiled once for each code place that carries a copy (-DPL=<name> names its functions), after the place's probe
 * routine (smp_place.c, included here: the probe and the engine it vouches for lie in the same place).
 *
 * Where it runs: smp_block (code5) calls the armed copy's block routine every block, after the link. It reads the
 * frame as received (0x25c48c: triggers, machine types, notes, each slot's row of knobs) and the pool, and writes
 * each type-5 slot's 32-float buffer (0x804acf90 + 0x80 v), which the stock filter, amp and mix then process, and
 * its own state (SmpEng). A slot of type 5 with nothing to play gets zeros.
 *
 * A note: SAMP picks the sample, STRT and LEN its part (LEN counts from STRT; the part ends at the sample's end at
 * the latest), LOOP the frame a loop returns to (inside the part). Forward plays the part once; forward loop plays to
 * its end and then goes round between LOOP and the end; reverse plays the part once from its end; reverse loop plays
 * from the end down to LOOP and goes round between the two. Linear interpolation, position in 16.16.
 *
 * selcc (notes/T3.11, T5.2, T6.3): one declaration per variable, 32-bit loads only (two frames a word), no call
 * inside the sample loop, no tables (a table would be data, and the data block is full).
 */
#include <stdint.h>
#include "smp_eng.h"
#include "smp_place.c"
#ifdef MSM
#include "msm_eng.h"
#define MSM_E_START SMP_CAT(msm_eng_start_, PL)
#define MSM_E_ENG ((MsmEng *)MSM_ENG_AT)
#endif

#define SMP_E_START SMP_CAT(smp_eng_start_, PL)
#define SMP_E_STEP SMP_CAT(smp_eng_step_, PL)
#define SMP_E_RENDER SMP_CAT(smp_eng_render_, PL)
#define SMP_E_KNOB SMP_CAT(smp_eng_knob_, PL)
#define SMP_E_BLOCK SMP_CAT(smp_eng_, PL)

#define SMP_E_ENG ((SmpEng *)SMP_ENG_AT)
#define SMP_E_POOL ((const uint32_t *)SMP2_POOL_AT)
#define SMP_E_FRAME ((const uint32_t *)0x25c48cu)
#define SMP_E_BUF0 ((float *)0x804acf90u)
#define SMP_E_GAIN 0.0000152587890625f  /* 1 / 65536: a full-scale sample peaks at 0.5 at LEV 100 */

/* knob i of voice slot v: the row's 16-bit word (frame byte 0xda + 0x92 v + 2 i; the frame's 16-bit words lie
   swapped in the DSP's 32-bit words: the one at a byte offset with bit 1 set is the high half) */
uint32_t SMP_E_KNOB(uint32_t v, uint32_t i)
{
    uint32_t off;
    uint32_t x;

    off = 0xdau + 0x92u * v + i + i;
    x = SMP_E_FRAME[off >> 2];
    if ((off & 2u) != 0)
        x = x >> 16;
    return x & 0xffffu;
}

/* frames a sample (16.16) for voice slot v now: the sample's rate, the slot's note and TUNE */
#ifdef MSM
uint32_t SMP_E_STEP(const SmpEv *p, uint32_t v, float track)
#else
uint32_t SMP_E_STEP(const SmpEv *p, uint32_t v)
#endif
{
    uint32_t x;
    float note;
    float f;
    float r;
    int32_t k;

    /* the slot's note word: frame byte 0x02 + 2v */
    x = SMP_E_FRAME[(v + 1) >> 1];
    if ((v & 1u) == 0)
        x = x >> 16;
    note = (float)(int32_t)(x & 0xffffu) * 0.00390625f;
#ifdef MSM
    note = (note - 60.0f) * track + 60.0f;      /* a zone's pitch may follow the key less than a semitone a key, or
                                                   not at all. SAMPLER's 1: the same bits (a note is 16 bits wide) */
#endif
    note = note + (float)(int32_t)SMP_E_KNOB(v, 0) * 0.00390625f - 64.0f;
    if (note > 180.0f)
        note = 180.0f;
    if (note < 0.0f)
        note = 0.0f;
    k = (int32_t)note;
    f = note - (float)k;
    k = k - 60;
    r = p->rate;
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
    if (r > 64.0f)
        r = 64.0f;
    return (uint32_t)(int32_t)(r * 65536.0f);
}

/* a new note on voice slot v: latch the sample, its part and the mode. -> 1 if it plays */
uint32_t SMP_E_START(SmpEv *p, uint32_t v)
{
    const uint32_t *pool = SMP_E_POOL;
    const uint32_t *e;
    uint32_t count;
    uint32_t off;
    uint32_t n;
    uint32_t frames;
    uint32_t a;
    uint32_t b;
    uint32_t l;
    uint32_t mode;
    float fr;
    float r;

    p->on = 0;
#ifdef MSM
    MSM_E_ENG->track[v] = 1.0f;
    MSM_E_ENG->gain[v] = 1.0f;
#endif
    if (pool[0] != SMP2_MAGIC)
        return 0;
    count = pool[1];
    if (count > SMP2_MAX)
        return 0;
    n = (SMP_E_KNOB(v, 3) + 128u) >> 8;
    if (n == 0)
        return 0;
    if (n > count)
        return 0;
    e = pool + 2 + SMP2_ENT * (n - 1);
    off = e[0];
    frames = e[1];
    if (frames < 4)
        return 0;
    if ((off & 3u) != 0)
        return 0;
    if (off < 4u * SMP2_DIR_WORDS)
        return 0;
    if (off >= SMP2_POOL_BYTES)
        return 0;
    if (frames > ((SMP2_POOL_BYTES - off) >> 1))
        return 0;
    r = *(const float *)(e + 2);
    if (!(r > 0.0f))
        return 0;
    /* STRT, LEN, LOOP: 0..120.0 (8.8) of the sample's frames */
    fr = (float)(int32_t)frames * 0.000032552083f;      /* frames / 30720 */
    a = (uint32_t)(int32_t)((float)(int32_t)SMP_E_KNOB(v, 4) * fr);
    b = a + (uint32_t)(int32_t)((float)(int32_t)SMP_E_KNOB(v, 5) * fr);
    l = (uint32_t)(int32_t)((float)(int32_t)SMP_E_KNOB(v, 6) * fr);
    if (b > frames)
        b = frames;
    if (a + 2 > b)
        return 0;
    b = b - 2;                          /* the last frame read with its successor */
    if (l < a)
        l = a;
    if (l > b)
        l = b;
    mode = (SMP_E_KNOB(v, 1) + 128u) >> 8;
    if (mode > 3)
        mode = 3;
    p->mode = mode;
    p->data = SMP2_POOL_AT + off;
    p->lo = a;
    p->hi = b;
    p->loop = l;
    p->rate = r;
    p->lev = (float)(int32_t)SMP_E_KNOB(v, 7) * 0.0000390625f;      /* 100.0 (8.8) -> 1 */
    if (mode >= 2) {
        p->pos = a;
        p->frac = 0;
    } else {
        p->pos = b;
        p->frac = 0xffffu;
    }
    p->on = 1;
    return 1;
}

#ifdef MSM
/* a new note of the multi-sample machine on voice slot v. The main processor has chosen the zone (msm_eng.h): the
   knob row names the extent and the zone in it. Every address is checked against the extent, and the extent against
   the pool, before anything is read through it. One way out for each stage: selcc writes a whole epilogue for every
   return. -> 1 if it plays */
uint32_t MSM_E_START(SmpEv *p, uint32_t v)
{
    const uint32_t *pool = SMP_E_POOL;
    const uint32_t *h;
    const uint32_t *z;
    MsmEng *m = MSM_E_ENG;
    uint32_t idx;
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
    idx = SMP_E_KNOB(v, 2) | (SMP_E_KNOB(v, 5) << 16);
    ok = 0;
    if (pool[0] == SMP2_MAGIC) {
        if (idx <= (SMP2_POOL_BYTES >> 2) - (MSM_HEAD_WORDS + MSM_ZONE_WORDS))
            ok = 1;
    }
    if (ok == 0)
        return 0;
    /* the header; the extent inside the pool and the zone's entry inside the extent */
    h = pool + idx;
    off = idx << 2;
    bytes = h[3];
    i = SMP_E_KNOB(v, 3);
    ok = 0;
    if (h[0] == MSM_MAGIC) {
        if (bytes <= SMP2_POOL_BYTES - off) {
            if (4u * (MSM_HEAD_WORDS + MSM_ZONE_WORDS + MSM_ZONE_WORDS * i) <= bytes) {
                if (i < h[2])
                    ok = 1;
            }
        }
    }
    if (ok == 0)
        return 0;
    /* its frames inside the extent; STRT as SAMPLER's, the end is the zone's. Its rate, level and tracking must be
       numbers in their ranges: a level that is none would go through the track's filter and effects as it is */
    z = h + MSM_HEAD_WORDS + MSM_ZONE_WORDS * i;
    x = z[1] & ~3u;
    frames = z[2];
    r = *(const float *)(z + 3);
    g = *(const float *)(z + 5);
    t = *(const float *)(z + 7);
    a = (uint32_t)(int32_t)((float)(int32_t)SMP_E_KNOB(v, 4) * ((float)(int32_t)frames * 0.000032552083f));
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
    b = frames - 2;                     /* the last frame read with its successor */
    l = z[6];
    if (l > b)
        l = b;
    mode = (SMP_E_KNOB(v, 1) + 128u) >> 8;
    if (mode > 3)
        mode = 3;
    p->mode = mode;
    p->data = SMP2_POOL_AT + off + x;
    p->lo = a;
    p->hi = b;
    p->loop = l;
    p->rate = r;
    p->lev = (float)(int32_t)SMP_E_KNOB(v, 7) * 0.0000390625f;
    m->track[v] = t;
    m->gain[v] = g;
    p->pos = b;
    p->frac = 0xffffu;
    if (mode >= 2) {
        p->pos = a;
        p->frac = 0;
    }
    p->on = 1;
    return 1;
}
#endif

/* the slot's 32 samples */
void SMP_E_RENDER(SmpEv *p, float *dst, uint32_t step, float gain)
{
    const uint32_t *data = (const uint32_t *)p->data;
    uint32_t pos = p->pos;
    uint32_t frac = p->frac;
    uint32_t hi = p->hi;
    uint32_t loop = p->loop;
    uint32_t mode = p->mode;
    uint32_t on = p->on;
    uint32_t low;
    uint32_t si;
    uint32_t sf;
    uint32_t w;
    uint32_t j;
    int32_t a;
    int32_t b;
    float fa;
    float out;
    int32_t i;

    si = step >> 16;
    sf = step & 0xffffu;
    low = p->lo;
    if (mode == 1)
        low = loop;
    for (i = 0; i < 32; i++) {
        out = 0.0f;
        if (on != 0) {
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
            out = (fa + ((float)b - fa) * ((float)(int32_t)frac * 0.0000152587890625f)) * gain;
            if (mode >= 2) {
                frac = frac + sf;
                pos = pos + si + (frac >> 16);
                frac = frac & 0xffffu;
                if (pos > hi) {
                    if (mode == 2) {
                        pos = loop + (pos - hi - 1);
                        if (pos > hi)
                            pos = loop;
                    } else {
                        pos = hi;
                        on = 0;
                    }
                }
            } else {
                if (frac < sf) {
                    frac = frac + 0x10000u;
                    pos = pos - 1;
                }
                frac = frac - sf;
                pos = pos - si;
                if ((int32_t)pos < (int32_t)low) {
                    if (mode == 1) {
                        pos = hi - (low - pos - 1);
                        if ((int32_t)pos < (int32_t)low)
                            pos = hi;
                        if (pos > hi)
                            pos = hi;
                    } else {
                        pos = low;
                        on = 0;
                    }
                }
            }
        }
        *dst = out;
        dst = dst + 1;
    }
    p->pos = pos;
    p->frac = frac;
    p->on = on;
}

#ifdef SMP_STREAM
/* SMP8 (recipe SM6A; notes/SMP8-400mb-streaming-design.md): the link's LP on, LP off and verify, which smp_link
   leaves in SmpSlot (code5 has no room for them), and the verify's step; every block, before the voices. LP on and LP
   off write back and invalidate the whole DM cache (PRM 8-11) with the port and its DMA off: before the DMA, so that
   no dirty line of the pool is written back over what it brings; after it, so that the engine reads DDR's words */
#include "smp_voice.h"
#define SMP_E_LINK SMP_CAT(smp_eng_link_, PL)
#define SMP_E_SLOT ((SmpSlot *)SMP_SLOT_AT)

static void SMP_E_LINK(void)
{
    SmpSlot *s = SMP_E_SLOT;
    SmpLink *k = &s->link;
    const volatile uint32_t *src;
    uint32_t req;
    uint32_t idx;
    uint32_t n;
    uint32_t ok;
    uint32_t c;
    uint32_t x;
    uint32_t i;
    uint32_t sum;

    req = s->req;
    if (req != 0) {
        s->req = 0;
        idx = s->ridx;
        n = s->rn;
        ok = 0;
        if ((n >= 1) && (n <= SMP_LP_MAX) && (idx <= SMP_LK_SPAN) && (idx <= SMP_LK_SPAN - n))
            ok = 1;
        if (req == SMP_LK_VERIFY) {
            if (ok != 0) {
                s->vpos = SMP_POOL_AT + (idx << 2);
                s->vsum = 0;
                s->vleft = n;
            } else {
                k->frames = k->frames + 1;
            }
        } else {
            *SMP_LP0_CTL = 0;
            *SMP_DMA30_CFG = 0;
            c = *SMP_SHL1C_CFG;
            if ((c & SMP_DMCAEN) != 0) {
                *SMP_SHL1C_CFG = c | SMP_DMCA_WBI;
                c = *SMP_SHL1C_CFG;
                *SMP_SHL1C_CFG = c & ~SMP_DMCA_WBI;
                c = *SMP_SHL1C_CFG;
            }
            x = SMP_LP_OFF;
            if (req == SMP_LK_LPON) {
                x = 0;
                if (ok != 0) {
                    *SMP_DMA30_STAT = 7u;
                    *SMP_LP0_STAT = 0xbu;
                    *SMP_DMA30_ADDRSTART = SMP_POOL_AT + (idx << 2);
                    *SMP_DMA30_XCNT = n;
                    *SMP_DMA30_XMOD = 4u;
                    *SMP_DMA30_CFG = SMP_DMA30_RX;
                    *SMP_LP0_CTL = 1u;
                    x = SMP_LP_ON;
                }
            }
            k->sum = k->sum + x;
            k->frames = k->frames + 1;
        }
    }
    if (s->vleft != 0) {
        n = s->vleft;
        if (n > SMP_VF_STEP)
            n = SMP_VF_STEP;
        src = (const volatile uint32_t *)s->vpos;
        sum = s->vsum;
        for (i = 0; i < n; i++) {
            x = src[i];
            sum = sum + (x & 0xffffu) + (x >> 16);
        }
        s->vsum = sum;
        s->vpos = s->vpos + (n << 2);
        s->vleft = s->vleft - n;
        if (s->vleft == 0) {
            k->sum = k->sum + sum;
            k->frames = k->frames + 1;
        }
    }
}
#endif

#ifdef SMP_HEADS
/* SMP12 (recipe SM9A): where the voices play, for the page's playhead. The reply's last 16 bytes (0xaac..0xabb, both
   pages; stock leaves them unwritten, the link's answer is the 16 before them) carry two voices a block, all sixteen
   every eight blocks, two words each:
     [0] the voice in bits 28-31, bit 27 it plays, bits 0-26 its position in frames / 2
     [1] the voice again, bits 20-27 the exclusive or of [0]'s four bytes, bits 0-19 its data's 512-byte sector in
         the pool (which sample it plays: a sample's offset is a multiple of 512) */
#define SMP_E_HEADS ((volatile uint32_t *)(0x2c49d0u + 0xaacu))
#define SMP_E_HEADFN SMP_CAT(smp_eng_heads_, PL)

static void SMP_E_HEADFN(const SmpEng *e)
{
    SmpSlot *s = SMP_E_SLOT;
    volatile uint32_t *rp = SMP_E_HEADS;
    const SmpEv *p;
    uint32_t v;
    uint32_t w;
    uint32_t c;
    uint32_t i;

    v = s->calls;
    s->calls = v + 1;
    v = (v & 7u) << 1;
    p = e->v + v;
    for (i = 0; i < 2; i++) {
        w = v << 28;
        c = w;
        if (p->on != 0) {
            w = w | 0x8000000u | ((p->pos >> 1) & 0x7ffffffu);
            c = c | (((p->data - SMP2_POOL_AT) >> 9) & 0xfffffu);
        }
        c = c | (((w ^ (w >> 8) ^ (w >> 16) ^ (w >> 24)) & 0xffu) << 20);
        rp[0] = w;
        rp[1] = c;
        rp[0x400] = w;                  /* the second reply page, 0x1000 bytes on */
        rp[0x401] = c;
        rp = rp + 2;
        p = p + 1;
        v = v + 1;
    }
}
#endif

/* every block, from smp_block once this copy is armed */
void SMP_E_BLOCK(void)
{
    SmpEng *s = SMP_E_ENG;
    SmpEv *p;
    float *buf;
    uint32_t trig;
    uint32_t bit;
    uint32_t x;
    uint32_t v;
    uint32_t step;
    float t;
#ifdef MSM
    MsmEng *m = MSM_E_ENG;
#endif

#ifdef SMP_STREAM
    SMP_E_LINK();
#endif
    trig = SMP_E_FRAME[8] >> 16;
    bit = 1;
    p = s->v;
    buf = SMP_E_BUF0;
    for (v = 0; v < 16; v++) {
        x = SMP_E_FRAME[37 + (v >> 1)];
        if ((v & 1u) != 0)
            x = x >> 16;
#ifdef MSM
        x = x & 0xffffu;
        if (x == 5u || x == MSM_TYPE) {
            if ((trig & bit) != 0) {
                if (x == 5u)
                    x = SMP_E_START(p, v);
                else
                    x = MSM_E_START(p, v);
                if (x != 0)
                    s->notes = s->notes + 1;
                else
                    s->refused = s->refused + 1;
            }
            step = 0;
            if (p->on != 0) {
                step = SMP_E_STEP(p, v, m->track[v]);
                t = (float)(int32_t)SMP_E_KNOB(v, 7) * 0.0000390625f;
                p->lev = p->lev + (t - p->lev) * 0.25f;
            }
            SMP_E_RENDER(p, buf, step, p->lev * SMP_E_GAIN * m->gain[v]);
        } else {
            p->on = 0;
        }
#else
        if ((x & 0xffffu) == 5u) {
            if ((trig & bit) != 0) {
                if (SMP_E_START(p, v) != 0)
                    s->notes = s->notes + 1;
                else
                    s->refused = s->refused + 1;
            }
            step = 0;
            if (p->on != 0) {
                step = SMP_E_STEP(p, v);
                t = (float)(int32_t)SMP_E_KNOB(v, 7) * 0.0000390625f;
                p->lev = p->lev + (t - p->lev) * 0.25f;
            }
            SMP_E_RENDER(p, buf, step, p->lev * SMP_E_GAIN);
        } else {
            p->on = 0;
        }
#endif
        bit = bit + bit;
        p = p + 1;
        buf = buf + 32;
    }
#ifdef SMP_HEADS
    SMP_E_HEADFN(s);
#endif
}
