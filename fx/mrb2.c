/* SPDX-License-Identifier: GPL-2.0-or-later */
/*
 * mrb2.c - MRB 2, the multi-reverb (mrb2.h, notes/MR04-new-mrb.md). The control part, and every loop over samples as a
 * kernel in C: the reference of tools/dspsplice/src/mrb2_loops.s, operation for operation (-DMB2_ASM leaves them out).
 *
 * Written for selache's selcc as well as clang, as mrb.c and spring.c: one declaration a variable, no local initialised
 * with a comparison, no negative number in a static float table, no pointer chosen in an if, at most three arguments,
 * no void function ending in a switch, no shift. No division.
 */
#include "mrb2.h"

#define M2_BT       (32.0f / 48000.0f)      /* a block's time */
#define M2_FAST     (50.0f * M2_BT)         /* glides, per block */
#define M2_SLOW     (12.0f * M2_BT)         /* SIZE's */
#define M2_FADE     8                       /* blocks of fade when the character changes */
/* marks for a test build (-DMB2_CRUMB): how far the block got, in words +4, +8 and +12 of both reply pages, which nobody
   else writes; the ColdFire has them at 0x80001a24.. and they can be read over USB, also after the sound engine has stopped */
#ifdef MB2_CRUMB
#define M2_MARK(n_) do { *(volatile uint32_t *)0x2c49d4u = (n_); *(volatile uint32_t *)0x2c59d4u = (n_); } while (0)
#define M2_NOTE(n_) do { *(volatile uint32_t *)0x2c49d8u = (n_); *(volatile uint32_t *)0x2c59d8u = (n_); } while (0)
#else
#define M2_MARK(n_) do { } while (0)
#define M2_NOTE(n_) do { } while (0)
#endif
#define M2_CLR      64                      /* times 32 floats cleared a block */
#define MV_MS       48.0f                   /* samples a ms */
#define MV_ISR      (1.0f / 48000.0f)
#define MV_PI       3.14159274f
#define MV_MIND     34.0f                   /* the shortest line read */

/* room, hall: the lines (ms; 0..3 with what their allpass would add), the allpasses of lines 4..7 */
static const float MV_LR[12] = { 31.7f, 41.1f, 49.1f, 60.9f, 31.0f, 44.0f, 55.0f, 62.0f, 5.6f, 7.9f, 10.7f, 13.3f };
static const float MV_LH[12] = { 46.3f, 60.9f, 71.3f, 84.1f, 47.0f, 59.0f, 79.0f, 89.0f, 6.7f, 9.1f, 11.9f, 14.9f };
/* pre-delay ms, early taps' level, their span ms, the lows' decay over the mids', the lines' LFO Hz, low-pass Hz,
   diffusion, output gain, the lines' allpasses */
static const float MV_CR[MVC_N] = { 3.0f, 0.50f, 45.0f, 1.3f, 0.55f, 16000.0f, 0.85f, 0.89f, 0.6f };
static const float MV_CH[MVC_N] = { 10.0f, 0.38f, 80.0f, 1.4f, 0.50f, 15000.0f, 0.90f, 1.0f, 0.55f };
static const float MV_LFOR[8] = { 1.0f, 1.37f, 0.71f, 1.93f, 0.83f, 1.19f, 1.61f, 0.59f };
static const float MV_ALR[3] = { 0.071f, 0.113f, 0.053f };
/* early taps 0..7 (even: from the left, odd: from the right): time over the span, level into the left and the right
   (+ 2: no negative number in a table) */
static const float MV_ET[8] = { 0.05f, 0.17f, 0.24f, 0.42f, 0.50f, 0.71f, 0.81f, 1.0f };
static const float MV_EL[8] = { 2.744f, 2.39f, 1.376f, 2.2925f, 2.456f, 1.7985f, 2.30f, 2.1235f };
static const float MV_ER[8] = { 2.403f, 1.28f, 2.338f, 2.54f, 1.753f, 2.372f, 2.1625f, 2.228f };
static const float MV_DD[8] = { 228.0f, 172.0f, 131.0f, 87.0f, 244.0f, 184.0f, 140.0f, 93.0f };
static const float MV_LF0[8] = { 0.0f, 0.25f, 0.5f, 0.75f, 0.0f, 0.25f, 0.5f, 0.75f };
static const int32_t MV_LEN[MV_NRING] = { MV_L0, MV_L1, MV_L2, MV_L3, MV_L4, MV_L5, MV_L6, MV_L7,
                                          MV_A4, MV_A5, MV_A6, MV_A7, MV_PL, MV_PL,
                                          MV_DL, MV_DL, MV_DL, MV_DL, MV_DL, MV_DL, MV_DL, MV_DL };

/* the springs (fx/spring.c) */
static const float MS_RATIO[MS_NS] = { 1.0f, 1.21f, 1.32f };
static const float MS_APS[MS_NS] = { 1.0f, 0.96f, 0.92f };
/* left and right gain of each (WDTH 96: spring 1 left, 2 right, 3 centre, equal power, x 2.4) */
static const float MS_GL[MS_NS] = { 2.35603118f, 0.457293898f, 1.69705629f };
static const float MS_GR[MS_NS] = { 0.457294047f, 2.35603094f, 1.69705629f };
/* bit patterns (selcc writes negative floats in a table wrong): the cross-feed, a 30-degree rotation about (1,1,1),
   rows; the half-bands' coefficients (48 <-> 24: W0, W1; 24 <-> 12: S0a, S0b, S1a, S1b) */
static const uint32_t MS_BITS[15] = {
    0x3f692289u, 0x3eaaaac6u, 0xbe79dfaeu, 0xbe79dfaeu, 0x3f692289u, 0x3eaaaac6u, 0x3eaaaac6u, 0xbe79dfaeu, 0x3f692289u,
    0x3e0d5672u, 0x3f15adcfu, 0x3db77a2cu, 0x3f13bd8eu, 0x3e9f1053u, 0x3f59be80u
};
static const uint32_t MS_RND[MS_NS] = { 0x12345u, 0x9e3779b9u, 0x7f4a7c15u };
static const int32_t MS_PER[MS_NS] = { 467, 541, 613 };     /* blocks a wobble target holds */
static const float MS_AP[16] = {
    0.80f, 0.62f, 0.76f, 0.58f, 0.72f, 0.66f, 0.78f, 0.60f,
    0.74f, 0.64f, 0.70f, 0.56f, 0.79f, 0.63f, 0.68f, 0.61f
};
#ifndef MS_LVL
#define MS_LVL      0.9f                    /* the spring's level beside room and hall */
#endif
#define MS_G60      8.3048e-4f              /* 3 log2(10) / 12000 */
#define MS_WOM      7.5539e-4f              /* 2 pi / (12000 ln 2) */
#define MS_WOB      3.0f                    /* the round trips' wobble, samples */
#define MS_WOBK     0.006f
#define MS_GIN      0.5f                    /* into the springs */
#define MS_HZG      0.017998f               /* the loops' high-pass, 70 Hz */
#define MS_PSLEW    2.0f                    /* the pre-delay's and the round trips' largest steps a block */
#define MS_DSLEW    4.0f
#define MS_DMIN     24.0f
#define MS_DMAX     ((float)(MS_RING - 4))
#define MS_RMASK    (MS_RING - 1)
#define MS_PMASK    (MS_PRE - 1)
#ifdef MS_SPNG                              /* the test against spring.c: its own laws for PRE, DEC and TONE */
#define MS_PREMAX   3000.0f
#define MS_DECX     5.7370f
#define MS_TON0     9.2288187f
#define MS_TONX     4.0f
#else                                       /* room and hall's PRE (120 ms) and DEC; TONE open from 70 up */
#define MS_PREMAX   1440.0f
#define MS_DECX     6.907f
#define MS_TON0     9.9657843f
#define MS_TONX     5.93f
#endif
#define MS_TONM     13.2288187f             /* log2 9600 Hz */

/* 1/x for a positive normal x: a seed from the bits, four Newton steps */
float m2_recip(float x);
float m2_recip(float x)
{
    float r;
    r = fx_i2f(0x7ef311c7u - fx_f2i(x));
    r = r * (2.0f - x * r);
    r = r * (2.0f - x * r);
    r = r * (2.0f - x * r);
    r = r * (2.0f - x * r);
    return r;
}

/* sin over cos, tan(w) for 0 <= w < pi/2 */
float m2_tan(float w);
float m2_tan(float w)
{
    float sn;
    float cs;
    sn = fx_sin_q(w);
    cs = fx_cos_q(w);
    return sn * m2_recip(cs);
}

/* a smooth LFO for a phase in [0, 1): a triangle through a cubic */
float m2_lfo(float phase);
float m2_lfo(float phase)
{
    float x;
    if (phase < 0.5f) {
        x = 4.0f * phase - 1.0f;
    } else {
        x = 3.0f - 4.0f * phase;
    }
    return x * (1.5f - 0.5f * x * x);
}

/* x moved towards t by at most m */
float m2_slew(float x, float t, float m);
float m2_slew(float x, float t, float m)
{
    float d;
    d = t - x;
    if (d > m) d = m;
    if (d < -m) d = -m;
    return x + d;
}

/* cur[] towards the knobs (snap: there at once); 1 when something moved */
int32_t m2_glide(float *cur, const float *knob, int32_t snap);
int32_t m2_glide(float *cur, const float *knob, int32_t snap)
{
    float d;
    float q;
    int i;
    int32_t moved;
    moved = 0;
    for (i = 0; i < M2_NPARAMS; i++) {
        d = *knob - *cur;
        if (d != 0.0f) {
            moved = 1;
            q = M2_FAST;
            if (i == M2_SIZE) q = M2_SLOW;
            if (snap) q = 1.0f;
            if (d < 0.01f) {
                if (d > -0.01f) q = 1.0f;
            }
            if (q == 1.0f) {
                *cur = *knob;
            } else {
                *cur = *cur + q * d;
            }
        }
        cur++;
        knob++;
    }
    return moved;
}

/* ---------------- room and hall: control ---------------- */

/* the lines' lengths, their allpasses, the pre-delay and the early taps: from SIZE and PRE */
void mv_lines(Mv *s);
void mv_lines(Mv *s)
{
    float l2s;
    float sc;
    float so;
    float a;
    float x;
    float pms;
    float span;
    float *n;
    float *b;
    float *l;
    float *t;
    int i;
    l2s = -1.3f + 1.978f * fx_knob01(s->cur[M2_SIZE]);
    sc = fx_exp2(l2s) * MV_MS;
    so = fx_exp2(0.7f * l2s);
    n = s->lnt;
    b = s->lbase;
    l = s->loop;
    for (i = 0; i < 8; i++) {
        x = *n * sc;
        *b = x + 1.0f;
        *l = x;
        n++;
        b++;
        l++;
    }
    l = s->loop + 4;
    t = s->t + MV_IAP;
    for (i = 0; i < 4; i++) {
        a = (float)(int32_t)(*n * sc);                 /* whole samples: no interpolation at rest */
        *t = a;
        *l = *l + a;
        n++;
        l++;
        t++;
    }
    x = fx_knob01(s->cur[M2_PRE]);
    pms = 120.0f * x * x;
    x = (float)(int32_t)((s->c[MVC_PRE] * so + pms) * MV_MS + 1.5f);
    s->t[MV_IPRE] = x;
    s->t[MV_IPRE + 1] = x;
    span = s->c[MVC_ESPAN] * so;
    t = s->t + MV_ITAP;
    for (i = 0; i < 8; i++) {
        a = (1.0f + MV_ET[i] * span + pms) * MV_MS;
        *t = (float)(int32_t)(a + 0.5f);
        t++;
    }
}

/* the absorption of four lines from i0: the decay times of the lows, the mids (DEC) and the highs (TONE) */
void mv_decay(Mv *s, int i0);
void mv_decay(Mv *s, int i0)
{
    float dps;
    float itr;
    float ib;
    float e;
    float gm;
    float gn;
    float p;
    float *l;
    MvLine *n;
    int i;
    /* -60 dB over T60 = 0.3 s x 2^(6.907 DEC), a sample, in log2; the highs' T60 is 0.1 x 2^(3.3 TONE) of it */
    dps = (-9.9657843f * MV_ISR / 0.3f) * fx_exp2(-6.907f * fx_knob01(s->cur[M2_DEC]));
    itr = 10.0f * fx_exp2(-3.3f * fx_knob01(s->cur[M2_TONE]));
    ib = m2_recip(s->c[MVC_BASS]) - 1.0f;
    l = s->loop + i0;
    n = s->line + i0;
    for (i = 0; i < 4; i++) {
        e = dps * *l;
        gm = fx_exp2(e);
        gn = fx_exp2(e * itr);
        p = (gm - gn) * m2_recip(gm + gn);
        n->ap = p;
        n->ag = gm * (1.0f - p);
        n->gb = fx_exp2(e * ib) - 1.0f;
        l++;
        n++;
    }
}

/* HPF, TONE and the level */
void mv_filters(Mv *s);
void mv_filters(Mv *s)
{
    float g;
    float h;
    float x;
    x = 20.0f * fx_exp2(5.6438562f * fx_knob01(s->cur[M2_HPF]));
    g = m2_tan(MV_PI * MV_ISR * x);
    h = g * m2_recip(1.0f + g);
    s->in[0].hg = h;
    s->in[1].hg = h;
    x = 2500.0f * fx_exp2(2.8f * fx_knob01(s->cur[M2_TONE]));
    if (x > 18000.0f) x = 18000.0f;
    g = m2_tan(MV_PI * MV_ISR * x);
    h = g * m2_recip(1.0f + g);
    s->out[0].og = h;
    s->out[1].og = h;
    x = fx_exp2(-0.35f * (6.907f * fx_knob01(s->cur[M2_DEC]) - 3.06f));
    if (x < 0.4f) x = 0.4f;
    if (x > 2.5f) x = 2.5f;
    s->wett = 1.08f * x * s->c[MVC_OG];
}

/* one of the three rotations' angles, slowly modulated */
void mv_rot(Mv *s, int j);
void mv_rot(Mv *s, int j)
{
    float p;
    float th;
    p = s->al[j] + MV_ALR[j] * (4.0f * M2_BT);
    if (p >= 1.0f) p -= 1.0f;
    s->al[j] = p;
    th = 0.7853982f + 0.05f * m2_lfo(p);
    s->rc[2 * j] = fx_cos_q(th);
    s->rc[2 * j + 1] = fx_sin_q(th);
}

/* n floats of 0 or from a table */
/* room (0) or hall (1) from silence: everything but the rings, which are 0 already */
void mv_start(Mv *s, float *mem, int hall);
void mv_start(Mv *s, float *mem, int hall)
{
    float *p;
    float *f;
    MvRing *r;
    MvSt *q;
    MvAp *a;
    MvTap *t;
    MvPre *e;
    MvLine *l;
    MvIn *in;
    MvOut *out;
    float g;
    float x;
    int i;
    mvk_zero((float *)s, (int)(sizeof(Mv) / 128u));
    if (hall) {
        mvk_fill(s->c, MV_CH, MVC_N);
        mvk_fill(s->lnt, MV_LH, 12);
    } else {
        mvk_fill(s->c, MV_CR, MVC_N);
        mvk_fill(s->lnt, MV_LR, 12);
    }
    mvk_fill(s->t, MV_DD, 8);
    mvk_fill(s->lfo, MV_LF0, 8);
    p = mem;
    r = s->ring;
    for (i = 0; i < MV_NRING; i++) {
        r->w = p;
        r->b = p;
        p = p + MV_LEN[i];
        r->e = p;
        p = p + M2_B;
        r++;
    }
    /* the reads in the order of st: diffusers, early taps, pre-delays, lines, allpasses */
    q = s->st;
    a = s->dif;
    r = s->ring + 14;
    g = 0.65f * s->c[MVC_DIF];
    p = s->x;
    for (i = 0; i < 8; i++) {
        q->r = r;
        q->p = &a->p;
        a->g = g;
        a->x = p;
        if (i == 3) p = p + 32;
        q++;
        a++;
        r++;
    }
    t = s->tap;
    g = s->c[MVC_ELEV];
    for (i = 0; i < 8; i++) {
        r = s->ring + 12;
        if (i & 1) r++;
        q->r = r;
        q->p = &t->p;
        x = MV_EL[i];
        t->gl = (x - 2.0f) * g;
        x = MV_ER[i];
        t->gr = (x - 2.0f) * g;
        q++;
        t++;
    }
    e = s->pre;
    r = s->ring + 12;
    p = s->x;
    f = s->e;
    for (i = 0; i < 2; i++) {
        q->r = r;
        q->p = &e->p;
        e->k = 0.35f;
        e->x = p;
        e->e = f;
        p = p + 32;
        f = f + 32;
        q++;
        r++;
        e++;
    }
    l = s->line;
    r = s->ring;
    f = s->s;
    for (i = 0; i < 8; i++) {
        q->r = r;
        q->p = &l->p;
        l->o = f;
        l->shk = 0.028388f;                            /* 1 - exp(-2 pi 220 / 48000) */
        p = s->x;
        if (i & 1) p = p + 32;
        l->x = p;
        g = 0.7f;
        if (i == 5) g = -g;
        if (i == 6) g = -g;
        l->g = g;
        f = f + 32;
        q++;
        r++;
        l++;
    }
    a = s->ap;
    f = s->s + 128;
    g = s->c[MVC_APG];
    for (i = 0; i < 4; i++) {
        q->r = r;
        q->p = &a->p;
        a->g = g;
        a->x = f;
        f = f + 32;
        q++;
        r++;
        a++;
    }
    /* the character's low-pass (SVF, Q 0.7) and the outputs */
    g = m2_tan(MV_PI * MV_ISR * s->c[MVC_LP]);
    x = m2_recip(1.0f + (1.0f / 0.7f) * g + g * g);
    in = s->in;
    out = s->out;
    p = s->x;
    f = s->s;
    for (i = 0; i < 2; i++) {
        in->lg = g;
        in->lk = (1.0f / 0.7f) + g;
        in->lh = x;
        in->out = p;
        out->k = 0.715f;
        out->s = f;
        out->e = p + 64;                               /* e follows x */
        p = p + 32;
        f = f + 32;
        in++;
        out++;
    }
    s->al[1] = 0.5f;
    for (i = 0; i < 3; i++) mv_rot(s, i);
    s->snap = 1;
}

/* a quarter of what follows from the knobs */
void mv_part(Mv *s, int32_t p4);
void mv_part(Mv *s, int32_t p4)
{
    if (p4 == 0) mv_lines(s);
    if (p4 == 1) mv_decay(s, 0);
    if (p4 == 2) mv_decay(s, 4);
    if (p4 == 3) mv_filters(s);
}

/* once a block: the glides, a part of the coefficients when a knob has moved, the lines' LFOs */
void mv_control(Mv *s, const float *knob);
void mv_control(Mv *s, const float *knob)
{
    float *t;
    float *l;
    const float *r;
    float *b;
    float x;
    float ph;
    float hz;
    int i;
    int32_t p4;
    p4 = s->phase;
    s->phase = (p4 + 1) & 3;
    if (p4 < 3) mv_rot(s, p4);
    if (m2_glide(s->cur, knob, s->snap)) s->dirty = 4;
    if (s->snap) {
        for (i = 0; i < 4; i++) mv_part(s, i);
        s->dirty = 0;
    }
    if (s->dirty) {
        mv_part(s, p4);
        s->dirty = s->dirty - 1;
    }
    hz = s->c[MVC_HZ] * M2_BT;
    l = s->lfo;
    r = MV_LFOR;
    b = s->lbase;
    t = s->t + MV_ILIN;
    for (i = 0; i < 8; i++) {
        ph = *l + hz * *r;
        if (ph >= 1.0f) ph -= 1.0f;
        *l = ph;
        x = *b + (0.55f * MV_MS) * m2_lfo(ph);
        if (x < MV_MIND) x = MV_MIND;
        *t = x;
        l++;
        r++;
        b++;
        t++;
    }
    x = s->wett;
    if (s->snap) {
        mvk_fill(s->d, s->t, MV_NST);
        s->out[0].wv = x;
        s->out[1].wv = x;
        s->snap = 0;
    }
    x = (x - s->out[0].wv) * (1.0f / 32.0f);           /* both sides have the same level */
    s->out[0].wi = x;
    s->out[1].wi = x;
}

/* a block; the inputs and outputs are in s->in, s->out */
void mv_block(Mv *s);
void mv_block(Mv *s)
{
    MvRing *r;
    int i;
    M2_MARK(0x21);
    mvk_place(s->st, s->d, s->t);
    mvk_in(s->in);
    mvk_dif(s->dif);
    M2_MARK(0x24);
    mvk_put(s->x, &s->ring[12]);
    mvk_zero(s->e, 2);
    mvk_tap(s->tap, s->e);
    mvk_pre(s->pre);
    M2_MARK(0x27);
    mvk_line(s->line);
    mvk_ap(s->ap);
    M2_MARK(0x29);
    mvk_out(s->out);
    mvk_rot(s->s, s->rc);
    M2_MARK(0x2b);
    mvk_wr(s->line);
    M2_MARK(0x2c);
    /* a block just written at a ring's start: its copy behind the end */
    r = s->ring;
    for (i = 0; i < MV_NRING; i++) {
        if (r->w == r->b) mvk_copy(r->b, r->e);
        r++;
    }
    mvk_adv(s->ring);
}

/* ---------------- the spring: control ---------------- */

/* from the knobs: the springs' character (SIZE is spring.c's MODE), the decay, the filters, the pre-delay */
void ms_laws(Ms *s);
void ms_laws(Ms *s)
{
    float k;
    float f;
    float v0;
    float v1;
    float v2;
    float w;
    float sn;
    float cs;
    float x;
    k = s->cur[M2_SIZE];
    if (k > 64.0f) {
        f = (127.0f - k) * 0.015873017f;
        v0 = 127.0f + (64.0f - 127.0f) * f;            /* DRIP */
        v1 = 16.0f + (64.0f - 16.0f) * f;              /* TENS */
        v2 = 1.2f + (1.0f - 1.2f) * f;                 /* the springs' spread */
    } else {
        f = k * 0.015625f;
        v0 = 30.0f + (64.0f - 30.0f) * f;
        v1 = 110.0f + (64.0f - 110.0f) * f;
        v2 = 0.85f + (1.0f - 0.85f) * f;
    }
    x = fx_knob01(v0);
    s->drip = x * (2.0f - x);
    s->half = fx_exp2(9.2403125f - 1.8f * fx_knob01(v1));
    s->spr = v2;
    s->decay = MS_G60 * fx_exp2(-(-1.7369656f + MS_DECX * fx_knob01(s->cur[M2_DEC])));
    /* HPF: TPT one-pole, 40 Hz .. 1 kHz */
    w = (FX_PI / 12000.0f) * fx_exp2(5.3219281f + 4.6438562f * fx_knob01(s->cur[M2_HPF]));
    sn = fx_sin_q(w);
    cs = fx_cos_q(w);
    s->pr.hpc = fx_exp2(fx_log2(sn) - fx_log2(sn + cs));
    /* TONE: the loops' low-pass */
    x = MS_TON0 + MS_TONX * fx_knob01(s->cur[M2_TONE]);
    if (x > MS_TONM) x = MS_TONM;
    x = 1.0f - fx_exp2(-MS_WOM * fx_exp2(x));
    s->rd[0].lpc = x;
    s->rd[1].lpc = x;
    s->rd[2].lpc = x;
    x = fx_knob01(s->cur[M2_PRE]);
    x = MS_PREMAX * x * x;
    s->pdt = (float)(int32_t)(x + 0.5f);
}

/* spring k's round trip, loop gain and dispersion */
void ms_spring(Ms *s, int k);
void ms_spring(Ms *s, int k)
{
    float r;
    float sc;
    float dt;
    float q;
    float *a;
    int j;
    r = MS_RATIO[k];
    r = 1.0f + (r - 1.0f) * s->spr;
    sc = MS_APS[k];
    dt = r * s->half;
    if (dt < 0.5f * MS_DMIN) dt = 0.5f * MS_DMIN;
    if (dt > 0.5f * MS_DMAX) dt = 0.5f * MS_DMAX;
    dt = 2.0f * (float)(int32_t)(dt + 0.5f);
    s->wob[k].dt = dt;
    s->rd[k].g = fx_exp2(-s->decay * (dt + 2.0f * (float)MS_M));
    a = s->a;
    a = a + MS_M * k;
    q = s->drip;
    for (j = 0; j < MS_M; j++) a[j] = -q * sc * MS_AP[j];
}

/* the springs from silence; their rings (0 already) in mem */
void ms_start(Ms *s, float *mem);
void ms_start(Ms *s, float *mem)
{
    float *p;
    float *q;
    float *e;
    MsRd *r;
    MsMx *x;
    MsAp *a;
    int i;
    mvk_zero((float *)s, (int)(sizeof(Ms) / 128u));
    mvk_fill(s->mix, (const float *)MS_BITS, 15);
    p = s->v;
    s->dn.v = p;
    s->pr.v = p;
    s->xr.pring = mem;
    e = s->xx;
    s->xr.xx = e;
    /* the springs' jobs */
    a = s->ap + 2;
    r = s->rd;
    x = s->mx;
    for (i = 0; i < MS_NS; i++) {
        s->wob[i].rnd = MS_RND[i];
        a->b = s->e;
        a->n4 = 1;
        a->m = MS_M;
        p = s->a + MS_M * i;
        a->ce = p;
        a->co = p;
        a->st = s->apst + 4 * MS_M * i;
        r->rb = mem + (MS_PRE + MS_LB) + (MS_RING + MS_LB) * i;
        r->rr = s->rr + MS_LB * i;
        r->gl = MS_GL[i] * MS_LVL;
        r->gr = MS_GR[i] * MS_LVL;
        x->xx = e;
        x->rr = s->rr;
        x->e = s->e;
        x->c = s->mix + 3 * i;
        a++;
        r++;
        x++;
    }
    /* the half-bands' jobs: 0 and 1 down (48 -> 24 -> 12 kHz), 5 to 8 up (12 -> 24 -> 48, left, right; their b at
       48 kHz is the output) */
    p = s->hb;
    q = s->hs;
    a = s->ap;
    for (i = 0; i < 9; i++) {
        if (i < 2 || i > 4) {
            a->b = s->v;
            a->n4 = 2;
            a->m = 2;
            a->ce = p + 2;
            a->co = p + 4;
            if (i == 0 || i == 6 || i == 8) {
                a->n4 = 4;
                a->m = 1;
                a->ce = p;
                a->co = p + 1;
            }
            a->st = q;
        }
        q = q + 8;
        a++;
    }
    s->snap = 1;
}

/* a third of what follows from the knobs, and the laws */
void ms_part(Ms *s, int32_t p4);
void ms_part(Ms *s, int32_t p4)
{
    if (p4 == 0) {
        ms_laws(s);
    } else {
        ms_spring(s, p4 - 1);
    }
}

void ms_control(Ms *s, const float *knob);
void ms_control(Ms *s, const float *knob)
{
    float x;
    float e;
    MsRd *r;
    MsWob *w;
    uint32_t u;
    int k;
    int32_t p4;
    s->xr.pd = m2_slew(s->xr.pd, s->pdt, MS_PSLEW);    /* where the last block's ramp ended */
    if (m2_glide(s->cur, knob, s->snap)) s->dirty = 4;
    p4 = s->phase;
    s->phase = (p4 + 1) & 3;
    if (s->snap) {
        for (k = 0; k < 4; k++) ms_part(s, k);
        s->dirty = 0;
        s->xr.pd = s->pdt;
    }
    if (s->dirty) {
        ms_part(s, p4);
        s->dirty = s->dirty - 1;
    }
    r = s->rd;
    w = s->wob;
    for (k = 0; k < MS_NS; k++) {
        r->d = r->d + 8.0f * r->dd;
        if (s->snap) r->d = w->dt;
        w->cnt = w->cnt - 1;
        if (w->cnt <= 0) {                             /* a new wobble target, -1..1 */
            u = w->rnd * 1664525u + 1013904223u;
            w->rnd = u;
            w->mv = (float)(int32_t)((u & 0xfffffe00u) ^ 0x80000000u) * 4.65661287e-10f;
            w->cnt = MS_PER[k];
        }
        x = w->m1;
        x = x + MS_WOBK * (w->mv - x);
        w->m1 = x;
        e = w->m2;
        e = e + MS_WOBK * (x - e);
        w->m2 = e;
        x = m2_slew(r->d, w->dt + MS_WOB * e, MS_DSLEW);
        r->dd = (x - r->d) * 0.125f;
        r++;
        w++;
    }
    s->xr.pi = (m2_slew(s->xr.pd, s->pdt, MS_PSLEW) - s->xr.pd) * 0.125f;
    s->snap = 0;
}

/* a block: in s->dn (l, r); out: the block before, at 48 kHz, into outL and outR */
void ms_block(Ms *s, float *outL, float *outR);
void ms_block(Ms *s, float *outL, float *outR)
{
    float *p;
    float *lo;
    int32_t w;
    int k;
    /* mono, 48 -> 24 -> 12 kHz, into the pre-delay */
    msk_down(&s->dn);
    msk_ap(&s->ap[0]);
    msk_mid(&s->dn);
    msk_ap(&s->ap[1]);
    M2_MARK(0x34);
    w = s->wp;
    p = (float *)s->xr.pring;
    p = p + w;
    s->pr.w = p;
    msk_pre(&s->pr);
    if (w == 0) msk_copy8(p, p + MS_PRE);
    lo = s->lo + 2 * MS_LB * s->cur_lo;
    s->xr.lo = lo;
    s->xr.w0 = w;
    msk_xrd(&s->xr);
    /* the springs: the reads (and the output taps) of all three first, then the mix into each loop */
    for (k = 0; k < MS_NS; k++) {
        s->rd[k].w0 = w;
        s->rd[k].lo0 = lo;
        s->rd[k].lo1 = lo + MS_LB;
        msk_rd(&s->rd[k]);
    }
    M2_MARK(0x38);
    for (k = 0; k < MS_NS; k++) {
        msk_mix(&s->mx[k]);
        msk_ap(&s->ap[2 + k]);
        p = s->rd[k].rb;
        p = p + (w & MS_RMASK);
        msk_clip(s->e, p);
        if ((w & MS_RMASK) == 0) msk_copy8(p, p + MS_RING);
    }
    M2_MARK(0x3c);
    s->wp = (w + MS_LB) & MS_PMASK;
    /* the block before -> 48 kHz: each sample doubled into a pair, the pair through the half-band's two branches */
    s->cur_lo = 1 - s->cur_lo;
    lo = s->lo + 2 * MS_LB * s->cur_lo;
    msk_dup(lo, s->v, 8);
    msk_ap(&s->ap[5]);
    msk_dup(s->v, outL, 16);
    s->ap[6].b = outL;
    msk_ap(&s->ap[6]);
    msk_dup(lo + MS_LB, s->v, 8);
    msk_ap(&s->ap[7]);
    msk_dup(s->v, outR, 16);
    s->ap[8].b = outR;
    msk_ap(&s->ap[8]);
}

/* ---------------- the switch ---------------- */

void mrb2_start(Mrb2 *s);
void mrb2_start(Mrb2 *s)
{
    s->mode = s->want;
    if (s->mode == 2) {
        ms_start(&s->ms, s->mem);
    } else {
        mv_start(&s->mv, s->mem, s->mode);
    }
    s->stage = 0;
}

/* power-on, from the first block: nothing runs yet; the rings are cleared a part a block (as after a turn of CHAR), then
   the reverb the knobs ask for starts. The caller has set the knobs. */
void mrb2_boot(Mrb2 *s)
{
    s->mode = -1;
    s->stage = M2_FADE + 1;
    s->clr = 0;
}

/* everything at once: for the tests on the Mac and in sharcvm (the DSP boots with mrb2_boot) */
void mrb2_init(Mrb2 *s)
{
    mvk_zero(s->mem, MV_MEM / 32);
    s->knob[M2_PRE] = 0.0f;
    s->knob[M2_DEC] = 64.0f;
    s->knob[M2_CHAR] = 64.0f;
    s->knob[M2_SIZE] = 64.0f;
    s->knob[M2_HPF] = 0.0f;
    s->knob[M2_TONE] = 70.0f;
    s->want = 1;
    mrb2_start(s);
}

void mrb2_set(Mrb2 *s, int param, float value)
{
    float x;
    int32_t w;
    x = value;
    if (x < 0.0f) x = 0.0f;
    if (x > 127.0f) x = 127.0f;
    s->knob[param] = x;
    if (param == M2_CHAR) {
        /* 0, 1, 2 the switch (on its way from one to the next: the nearest); above, a kit of the morphing MRB, whose
           room was 0, hall 64 and spring 127 */
        w = 2;
        if (x < 85.0f) w = 1;
        if (x < 43.0f) w = 0;
        if (x < 3.0f) w = 2;
        if (x < 1.5f) w = 1;
        if (x < 0.5f) w = 0;
        s->want = w;
    }
}

/* the next block plays settled at the knobs; another character than the one that runs: at once, from cleared rings
   (only when nothing has been played yet, or the caller can wait) */
void mrb2_snap(Mrb2 *s)
{
    if (s->want != s->mode) {
        mvk_zero(s->mem, MV_MEM / 32);
        mrb2_start(s);
    }
    s->mv.snap = 1;
    s->ms.snap = 1;
}

void mrb2_block(Mrb2 *s, float *outL, float *outR);
void mrb2_block(Mrb2 *s, float *outL, float *outR)
{
    if (s->mode == 2) {
        M2_MARK(0x30);
        ms_control(&s->ms, s->knob);
        M2_MARK(0x31);
        ms_block(&s->ms, outL, outR);
    } else {
        s->mv.out[0].out = outL;
        s->mv.out[1].out = outR;
        M2_MARK(0x20);
        mv_control(&s->mv, s->knob);
        mv_block(&s->mv);
    }
}

/* one block of 32 */
void mrb2_process(Mrb2 *s, const float *inL, const float *inR, float *outL, float *outR)
{
    float *p;
    int32_t g;
    s->mv.in[0].in = inL;
    s->mv.in[1].in = inR;
    s->ms.dn.l = inL;
    s->ms.dn.r = inR;
    g = s->stage;
    if (g == 0) {
        if (s->want != s->mode) g = 1;
    }
    if (g <= M2_FADE) {
        mrb2_block(s, outL, outR);
        if (g > 0) {
            s->fade[0] = (float)(M2_FADE + 1 - g) * (1.0f / (float)M2_FADE);
            s->fade[1] = -1.0f / (32.0f * (float)M2_FADE);
            M2_MARK(0x15);
            mvk_fade(outL, outR, s->fade);
            g = g + 1;
        }
        s->clr = 0;
    } else {
        /* silence, a part of the rings cleared (the last one takes the end) */
        M2_MARK(0x10);
        mvk_zero(outL, 1);
        mvk_zero(outR, 1);
        M2_MARK(0x14);
        g = s->clr;
        if (g > MV_MEM - 32 * M2_CLR) g = MV_MEM - 32 * M2_CLR;
        p = s->mem;
        p = p + g;
        mvk_zero(p, M2_CLR);
        s->clr = g + 32 * M2_CLR;
        g = M2_FADE + 1;
        if (s->clr >= MV_MEM) {
            M2_MARK(0x11);
            mrb2_start(s);
            M2_MARK(0x12);
            g = 0;
        }
    }
    s->stage = g;
}

/* ---------------- the kernels (mrb2_loops.s has the same, by hand) ---------------- */
#ifndef MB2_ASM

/* where every read of the block starts: its delay moves from d to t, at most a sample a block */
void mvk_place(const MvSt *st, float *d, const float *t)
{
    int i;
    for (i = 0; i < MV_NST; i++) {
        MvRing *r = st[i].r;
        MvPl *p = st[i].p;
        float da = d[i], db = t[i] - da, m;
        int32_t n;
        FX_CLAMP(db, -1.0f, 1.0f);
        db = da + db;
        d[i] = db;
        m = (da + db) * 0.5f;
        n = (int32_t)m;
        p->f = da - (float)n;
        p->fi = (db - da) * 0.03125f;
        p->q = r->w - (n + 1);
        if (p->q < r->b) p->q = p->q + (r->e - r->b);
        p->w = r->w;
    }
}

/* the two sides' input: TPT one-pole high-pass, then the SVF low-pass */
void mvk_in(MvIn *j)
{
    int i, n;
    for (i = 0; i < 2; i++, j++) {
        float hs = j->hs, s1 = j->s1, s2 = j->s2;
        for (n = 0; n < 32; n++) {
            float u = j->in[n];
            float e = (u - hs) * j->hg;
            float lp = e + hs;
            float hp, bp;
            hs = lp + e;
            u = u - lp;
            hp = u - j->lk * s1;
            hp = (hp - s2) * j->lh;
            bp = j->lg * hp;
            lp = bp + s1;
            s1 = bp + lp;
            bp = j->lg * lp;
            lp = bp + s2;
            s2 = bp + lp;
            j->out[n] = lp;
        }
        j->hs = hs;
        j->s1 = s1;
        j->s2 = s2;
    }
}

/* eight allpasses with whole delays, one after the other */
void mvk_dif(MvAp *a)
{
    int i, n;
    for (i = 0; i < 8; i++, a++)
        for (n = 0; n < 32; n++) {
            float d = a->p.q[n + 1];
            float u = a->x[n] + a->g * d;
            a->p.w[n] = u;
            a->x[n] = d - a->g * u;
        }
}

/* the two sides' blocks into the pre-delay rings (and behind the end, when they are a ring's first) */
void mvk_put(const float *x, MvRing *r)
{
    int i, n;
    for (i = 0; i < 2; i++, r++, x += 32)
        for (n = 0; n < 32; n++) {
            r->w[n] = x[n];
            if (r->w == r->b) r->e[n] = x[n];
        }
}

/* four allpasses, their delays ramped */
void mvk_ap(MvAp *a)
{
    int i, n;
    for (i = 0; i < 4; i++, a++) {
        float f = a->p.f;
        for (n = 0; n < 32; n++) {
            float d = a->p.q[n + 1];
            float t = f * (a->p.q[n] - d);
            float u;
            d = d + t;
            u = a->x[n] + a->g * d;
            a->p.w[n] = u;
            a->x[n] = d - a->g * u;
            f = f + a->p.fi;
        }
    }
}

/* eight early taps, added to e (left, then right) */
void mvk_tap(MvTap *a, float *e)
{
    int i, n;
    for (i = 0; i < 8; i++, a++) {
        float f = a->p.f;
        for (n = 0; n < 32; n++) {
            float d = a->p.q[n + 1];
            float t = f * (a->p.q[n] - d);
            d = d + t;
            e[n] = e[n] + a->gl * d;
            e[n + 32] = e[n + 32] + a->gr * d;
            f = f + a->p.fi;
        }
    }
}

void mvk_pre(MvPre *j)
{
    int i, n;
    for (i = 0; i < 2; i++, j++) {
        float f = j->p.f;
        for (n = 0; n < 32; n++) {
            float d = j->p.q[n + 1];
            float t = f * (j->p.q[n] - d);
            d = d + t;
            j->x[n] = d + j->k * j->e[n];
            f = f + j->p.fi;
        }
    }
}

/* eight lines read, through the shelf and the one-pole */
void mvk_line(MvLine *a)
{
    int i, n;
    for (i = 0; i < 8; i++, a++) {
        float f = a->p.f, ss = a->sst, as = a->ast;
        for (n = 0; n < 32; n++) {
            float d = a->p.q[n + 1];
            float t = f * (a->p.q[n] - d);
            d = d + t;
            ss = ss + a->shk * (d - ss);
            d = d + a->gb * ss;
            as = a->ag * d + a->ap * as;
            a->o[n] = as;
            f = f + a->p.fi;
        }
        a->sst = ss;
        a->ast = as;
    }
}

/* three levels of rotations over the eight lines' blocks: (0,1)(2,3).., (0,2)(1,3).., (0,4)(1,5).. */
void mvk_rot(float *s, const float *rc)
{
    int l, i, n;
    for (l = 0; l < 3; l++) {
        int h = l == 0 ? 1 : (l == 1 ? 2 : 4);
        float c = rc[2 * l], q = rc[2 * l + 1];
        for (i = 0; i < 8; i++) {
            if (i & h) continue;
            for (n = 0; n < 32; n++) {
                float a = s[32 * i + n], b = s[32 * (i + h) + n];
                float ca = a * c, sb = b * q, cb = b * c, sa = a * q;
                s[32 * i + n] = ca - sb;
                s[32 * (i + h) + n] = sa + cb;
            }
        }
    }
}

void mvk_out(MvOut *j)
{
    int i, n;
    for (i = 0; i < 2; i++, j++) {
        float wv = j->wv, ot = j->ot;
        for (n = 0; n < 32; n++) {
            float a = j->s[n] + j->s[n + 64];
            float b = j->s[n + 128] + j->s[n + 192];
            float e;
            a = a + b;
            a = a * j->k;
            a = a + j->e[n];
            wv = wv + j->wi;
            a = a * wv;
            e = (a - ot) * j->og;
            a = e + ot;
            ot = a + e;
            j->out[n] = a;
        }
        j->wv = wv;
        j->ot = ot;
    }
}

void mvk_wr(MvLine *a)
{
    int i, n;
    for (i = 0; i < 8; i++, a++)
        for (n = 0; n < 32; n++) a->p.w[n] = a->o[n] + a->g * a->x[n];
}

void mvk_copy(const float *src, float *dst)
{
    int n;
    for (n = 0; n < 32; n++) dst[n] = src[n];
}

/* n words of a table (they lie in external memory too) */
void mvk_fill(float *f, const float *src, int n)
{
    int i;
    for (i = 0; i < n; i++) f[i] = src[i];
}

/* every write place a block on */
void mvk_adv(MvRing *r)
{
    int i;
    for (i = 0; i < MV_NRING; i++, r++) {
        r->w += 32;
        if (r->w == r->e) r->w = r->b;
    }
}

void mvk_zero(float *p, int n32)
{
    int n;
    for (n = 0; n < 32 * n32; n++) p[n] = 0.0f;
}

void mvk_fade(float *l, float *r, const float *g)
{
    float v = g[0];
    int n;
    for (n = 0; n < 32; n++) {
        l[n] = l[n] * v;
        r[n] = r[n] * v;
        v = v + g[1];
    }
}

/* L + R halved, in pairs (x[2m], x[2m-1]) */
void msk_down(MsIn *j)
{
    float od = j->odw;
    int m;
    for (m = 0; m < 16; m++) {
        j->v[2 * m] = (j->l[2 * m] + j->r[2 * m]) * 0.5f;
        j->v[2 * m + 1] = od;
        od = (j->l[2 * m + 1] + j->r[2 * m + 1]) * 0.5f;
    }
    j->odw = od;
}

/* the 24 kHz samples (each the mean of a pair), paired again */
void msk_mid(MsIn *j)
{
    float od = j->ods;
    int m;
    for (m = 0; m < 8; m++) {
        float y0 = (j->v[4 * m] + j->v[4 * m + 1]) * 0.5f;
        float y1 = (j->v[4 * m + 2] + j->v[4 * m + 3]) * 0.5f;
        j->v[2 * m] = y0;
        j->v[2 * m + 1] = od;
        od = y1;
    }
    j->ods = od;
}

/* m stages of first-order allpasses over 4 n4 pairs, in place: the even samples through ce[j], the odd through co[j] */
void msk_ap(MsAp *a)
{
    float *st = a->st;
    int j, i;
    for (j = 0; j < a->m; j++) {
        float ae = a->ce[j], ao = a->co[j];
        float xe = st[0], ye = st[1], xo = st[2], yo = st[3];
        for (i = 0; i < 4 * a->n4; i++) {
            float v = a->b[2 * i];
            float t = ae * (v - ye);
            ye = xe + t;
            xe = v;
            a->b[2 * i] = ye;
            v = a->b[2 * i + 1];
            t = ao * (v - yo);
            yo = xo + t;
            xo = v;
            a->b[2 * i + 1] = yo;
        }
        st[0] = xe;
        st[1] = ye;
        st[2] = xo;
        st[3] = yo;
        st += 4;
    }
}

/* the pairs' means through HPF and the soft clip into the pre-delay ring */
void msk_pre(MsPr *j)
{
    float hs = j->hps;
    int m;
    for (m = 0; m < 8; m++) {
        float y = (j->v[2 * m] + j->v[2 * m + 1]) * 0.5f;
        float u = (y - hs) * j->hpc;
        float l = u + hs;
        float t;
        hs = l + u;
        y = y - l;
        FX_CLAMP(y, -1.5f, 1.5f);
        t = y * 0.14814815f;
        t = t * y;
        t = t * y;
        j->w[m] = y - t;
    }
    j->hps = hs;
}

/* the pre-delay read (its ramp of this block) into xx; the output's block to 0 */
void msk_xrd(MsXr *j)
{
    float pd = j->pd;
    int m;
    for (m = 0; m < 8; m++) {
        int32_t di;
        const float *p;
        float f, x0, x1;
        pd = pd + j->pi;
        di = (int32_t)pd;
        f = pd - (float)di;
        p = j->pring + ((j->w0 + m - di - 1) & MS_PMASK);
        x1 = p[0];
        x0 = p[1];
        x1 = f * (x1 - x0);
        x0 = x0 + x1;
        j->xx[m] = x0 * MS_GIN;
        j->lo[m] = 0.0f;
        j->lo[m + 8] = 0.0f;
    }
}

/* a spring's block read: the output tap at half the round trip, the round trip (Catmull-Rom) through the loop's filters */
void msk_rd(MsRd *j)
{
    float d = j->d, lp = j->lp, hz = j->hz;
    int m;
    for (m = 0; m < 8; m++) {
        int32_t di;
        const float *p;
        float f, x0, x1, xm, x2, r, c1, c2, c3, u, l;
        d = d + j->dd;
        r = d * 0.5f;
        di = (int32_t)r;
        f = r - (float)di;
        p = j->rb + ((j->w0 + m - di - 1) & MS_RMASK);
        x1 = p[0];
        x0 = p[1];
        x1 = f * (x1 - x0);
        r = x0 + x1;
        j->lo0[m] = j->lo0[m] + j->gl * r;
        j->lo1[m] = j->lo1[m] + j->gr * r;
        di = (int32_t)d;
        f = d - (float)di;
        p = j->rb + ((j->w0 + m - di - 2) & MS_RMASK);
        x2 = p[0];
        x1 = p[1];
        x0 = p[2];
        xm = p[3];
        c1 = (x1 - xm) * 0.5f;
        c2 = xm - 2.5f * x0;
        c2 = c2 + 2.0f * x1;
        c2 = c2 - 0.5f * x2;
        c3 = (x2 - xm) * 0.5f;
        c3 = c3 + 1.5f * (x0 - x1);
        r = c3 * f;
        r = r + c2;
        r = r * f;
        r = r + c1;
        r = r * f;
        r = r + x0;
        lp = lp + j->lpc * (r - lp);
        u = (lp - hz) * MS_HZG;
        l = u + hz;
        hz = l + u;
        j->rr[m] = (lp - l) * j->g;
    }
    j->lp = lp;
    j->hz = hz;
}

/* what goes into a spring: the input and its row of the cross-feed */
void msk_mix(MsMx *j)
{
    int m;
    for (m = 0; m < 8; m++) {
        float y = j->xx[m] + j->c[0] * j->rr[m];
        y = y + j->c[1] * j->rr[m + 8];
        j->e[m] = y + j->c[2] * j->rr[m + 16];
    }
}

/* the spring's end: the soft clip, into its ring */
void msk_clip(const float *e, float *w)
{
    int m;
    for (m = 0; m < 8; m++) {
        float y = e[m];
        float t;
        FX_CLAMP(y, -1.5f, 1.5f);
        t = y * 0.14814815f;
        t = t * y;
        t = t * y;
        w[m] = y - t;
    }
}

void msk_copy8(const float *src, float *dst)
{
    int m;
    for (m = 0; m < 8; m++) dst[m] = src[m];
}

void msk_dup(const float *u, float *t, int n)
{
    int m;
    for (m = 0; m < n; m++) {
        t[2 * m] = u[m];
        t[2 * m + 1] = u[m];
    }
}
#endif
