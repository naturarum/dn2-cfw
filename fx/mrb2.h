/* SPDX-License-Identifier: GPL-2.0-or-later */
/*
 * mrb2.h - MRB 2, the multi-reverb of the reverb slot (notes/MR04-new-mrb.md): CHAR is a switch, ROOM 0, HALL 1,
 * SPRING 2 (3..127, from kits of the morphing MRB: 3..42 room, 43..84 hall, 85..127 spring).
 * Only the chosen one runs. Turning the switch fades the wet signal out, clears the state over some blocks and starts
 * the other one from silence.
 *
 * Room and hall (Mv), one routine, two tables: stereo in, eight delay lines at 48 kHz.
 *   each side: high-pass (HPF) -> the character's low-pass -> 4 allpass diffusers -> pre-delay ring
 *   -> 8 early taps (4 a side, each into both outputs) ; pre-delay read + 0.35 x the early taps -> the tank
 *   tank: 8 lines (modulated delays) -> low shelf + one-pole (the decay of lows, mids, highs) -> lines 4..7 one allpass
 *   each -> output taps (even left, odd right) ; three levels of rotations ; the input added ; written
 *   -> (tank + early taps) x wet -> one-pole low-pass (TONE) -> out (wet only)
 *
 * Spring (Ms): SPNG v2 (fx/spring.c, notes/T5.5: three springs at 12 kHz, 16 stretched allpasses each) with SIZE as its
 * MODE (taut and short .. slack and deep), WDTH 96, no DIRT; its loops give spring.c's samples but for values below
 * 1e-15, which it does not set to 0.
 *
 * Every loop over samples is a kernel (mvk_*, msk_*): in C here for the Mac, by hand in tools/dspsplice/src/mrb2_loops.s
 * for the sound processor (-DMB2_ASM leaves the C ones out). The two must agree bit for bit
 * (tools/sharcvm/tests/mrb2check.py; the Mac flushes denormals as the SHARC does).
 *
 * Page: A PRE, B DEC, C CHAR, D SIZE, E HPF, F TONE; knob values 0..127.
 */
#ifndef MRB2_H
#define MRB2_H

#include <stdint.h>
#include "fxmath.h"

enum { M2_PRE = 0, M2_DEC, M2_CHAR, M2_SIZE, M2_HPF, M2_TONE, M2_NPARAMS };

#define M2_B      32           /* the DSP's block */
/* room and hall: ring lengths (multiples of 32, a block's copy behind each) */
#define MV_L0     3680
#define MV_L1     4800
#define MV_L2     5600
#define MV_L3     6592
#define MV_L4     3744
#define MV_L5     4672
#define MV_L6     6208
#define MV_L7     6976
#define MV_A4     576
#define MV_A5     768
#define MV_A6     992
#define MV_A7     1216
#define MV_PL     11264        /* pre-delay ring, a side */
#define MV_DL     256          /* a diffuser's */
#define MV_NRING  22           /* 8 lines, 4 allpasses, 2 pre-delays, 8 diffusers */
#define MV_MEM    (MV_L0 + MV_L1 + MV_L2 + MV_L3 + MV_L4 + MV_L5 + MV_L6 + MV_L7 + MV_A4 + MV_A5 + MV_A6 + MV_A7 \
                   + 2 * MV_PL + 8 * MV_DL + MV_NRING * M2_B)

enum { MVC_PRE = 0, MVC_ELEV, MVC_ESPAN, MVC_BASS, MVC_HZ, MVC_LP, MVC_DIF, MVC_OG, MVC_APG, MVC_N };

typedef struct {               /* a ring of floats: its write place, its first float, its end (words 0..2) */
    float *w;
    float *b;
    float *e;
} MvRing;

typedef struct {               /* a read of a ring, as mvk_place works it out for the block (words 0..3) */
    float *q;                  /* q[1] is the whole delay, q[0] one sample more */
    float f, fi;               /* the fraction at the block's start, its step a sample */
    float *w;                  /* the ring's write place */
} MvPl;

typedef struct {               /* which ring a read is of, and where its MvPl is (words 0..1) */
    MvRing *r;
    MvPl *p;
} MvSt;

typedef struct {               /* a tank line (words 0..12) */
    MvPl p;
    float *o;                  /* its block in s */
    float shk, gb;             /* the shelf's one-pole, how much its lows get */
    float ag, ap;              /* the highs' one-pole: gain, pole */
    float sst, ast;            /* the two states */
    float *x;                  /* what is added at its end, and how much */
    float g;
} MvLine;

typedef struct {               /* an allpass (words 0..5) */
    MvPl p;
    float *x;                  /* the signal, in place */
    float g;
} MvAp;

typedef struct {               /* an early tap (words 0..5) */
    MvPl p;
    float gl, gr;
} MvTap;

typedef struct {               /* a pre-delay read (words 0..6): x = read + k e */
    MvPl p;
    float *e;
    float *x;
    float k;
} MvPre;

typedef struct {               /* a side's input filters (words 0..8) */
    const float *in;
    float *out;
    float hg, lg, lk, lh;
    float hs, s1, s2;
} MvIn;

typedef struct {               /* a side's output (words 0..7) */
    float *s;                  /* its first line's block; the other three are 64 floats apart */
    float *e;
    float *out;
    float k, wv, wi, og, ot;
} MvOut;

/* the reads, in this order in st, d and t: 8 diffusers, 8 early taps, 2 pre-delays, 8 lines, 4 allpasses */
#define MV_NST    30
#define MV_ITAP   8
#define MV_IPRE   16
#define MV_ILIN   18
#define MV_IAP    26

typedef struct {
    float cur[M2_NPARAMS];     /* the knobs, glided, 0..127 */
    int32_t snap, dirty, phase;
    float lbase[8], loop[8];   /* line delays without the modulation; loop lengths */
    float lfo[8];
    float al[3];
    float rc[6];               /* cos, sin of the three levels */
    float wett;
    float c[MVC_N];            /* the character's numbers (mrb2.c) */
    float lnt[12];             /* its lines' and allpasses' lengths, ms */
    float d[MV_NST];           /* every read's delay at the block's start */
    float t[MV_NST];           /* where it goes, at most a sample a block */
    MvSt st[MV_NST];
    MvRing ring[MV_NRING];     /* 8 lines, 4 allpasses, 2 pre-delays, 8 diffusers */
    MvIn in[2];
    MvAp dif[8];
    MvTap tap[8];
    MvPre pre[2];
    MvLine line[8];
    MvAp ap[4];
    MvOut out[2];
    float s[8 * M2_B];         /* work: the lines */
    float x[2 * M2_B];         /* work: in, then the tank's input */
    float e[2 * M2_B];         /* work: the early taps */
} Mv;

#define MS_NS     3
#define MS_M      16
#define MS_RING   2048
#define MS_PRE    4096
#define MS_LB     8            /* and behind each ring a copy of its first 8 */

typedef struct {               /* a spring, as its read kernel wants it (words 0..14) */
    float *rb, *rr, *lo0, *lo1;
    int32_t w0;
    float d, dd, g, lpc, gl, gr, lp, hz;
} MsRd;

typedef struct {               /* a spring's round trip and its slow random wobble */
    float dt, mv, m1, m2;
    uint32_t rnd;
    int32_t cnt;
} MsWob;

typedef struct {               /* the way down to 12 kHz (words 0..4) */
    const float *l, *r;
    float *v;
    float odw, ods;            /* each stage's odd sample held over */
} MsIn;

typedef struct {               /* HPF and clip into the pre-delay ring (words 0..3) */
    const float *v;
    float *w;
    float hpc, hps;
} MsPr;

typedef struct {               /* the pre-delay read (words 0..5) */
    const float *pring;
    float *xx, *lo;
    int32_t w0;
    float pd, pi;
} MsXr;

typedef struct {               /* the mix into a spring (words 0..3) */
    const float *xx, *rr;
    float *e;
    const float *c;
} MsMx;

typedef struct {               /* allpass stages over n pairs (words 0..5) */
    float *b;
    const float *ce, *co;
    float *st;
    int32_t n4, m;             /* n / 4, stages */
} MsAp;

typedef struct {
    float cur[M2_NPARAMS];
    int32_t snap, dirty, phase;
    float half, decay, drip, spr;      /* from the knobs: half round trip, -log2 gain a sample, dispersion, spread */
    float pdt;
    int32_t wp, cur_lo;
    MsWob wob[MS_NS];
    float mix[9];                      /* the cross-feed's rows */
    float hb[6];                       /* the half-bands' coefficients: W0, W1, S0a, S0b, S1a, S1b */
    float a[MS_NS * MS_M];
    float apst[MS_NS * 4 * MS_M];
    float hs[9 * 8];                   /* the half-bands' states, 8 a job */
    MsIn dn;
    MsPr pr;
    MsXr xr;
    MsRd rd[MS_NS];
    MsMx mx[MS_NS];
    MsAp ap[9];                        /* down 48, down 24, the three springs, up 24 and 48 left, right */
    float v[64], e[MS_LB], xx[MS_LB];  /* work */
    float rr[MS_NS * MS_LB];
    float lo[4 * MS_LB];               /* the output at 12 kHz: two blocks x left, right */
    float pad[32];                     /* the start clears whole blocks of 32 */
} Ms;

typedef struct {
    float knob[M2_NPARAMS];    /* 0..127 as set */
    int32_t mode;              /* the one that runs: 0 room, 1 hall, 2 spring */
    int32_t want;              /* the one the knob asks for */
    int32_t stage;             /* 0 runs; 1..M2_FADE fading out; then clearing */
    int32_t clr;               /* floats cleared so far */
    float fade[2];             /* the fade's gain and step */
    Ms ms;
    Mv mv;
    float *mem;                /* MV_MEM floats of the caller's: every ring of the reverb that runs (the spring uses the first
                                  part). Apart from the rest because on the DSP only this lies in external memory: a write
                                  there that misses the cache can throw the core off (notes/MR04 section 12) */
} Mrb2;

void mrb2_boot(Mrb2 *s);                            /* s->mem has been set, here and for mrb2_init */
void mrb2_init(Mrb2 *s);
void mrb2_set(Mrb2 *s, int param, float value);     /* 0..127 */
void mrb2_snap(Mrb2 *s);                            /* the next block starts settled, at the knob's character */
void mrb2_process(Mrb2 *s, const float *inL, const float *inR, float *outL, float *outR);    /* one block of 32 */

/* the kernels */
void mvk_place(const MvSt *st, float *d, const float *t);
void mvk_in(MvIn *j);                   /* 2 */
void mvk_dif(MvAp *j);                  /* 8, whole delays */
void mvk_put(const float *x, MvRing *r);        /* 2 */
void mvk_tap(MvTap *j, float *e);       /* 8 */
void mvk_pre(MvPre *j);                 /* 2 */
void mvk_line(MvLine *j);               /* 8 */
void mvk_ap(MvAp *j);                   /* 4 */
void mvk_out(MvOut *j);                 /* 2 */
void mvk_rot(float *s, const float *rc);
void mvk_wr(MvLine *j);                 /* 8 */
void mvk_adv(MvRing *r);                /* MV_NRING */
void mvk_copy(const float *src, float *dst);     /* 32 */
void mvk_fill(float *f, const float *src, int n);
void mvk_zero(float *p, int n32);
void mvk_fade(float *l, float *r, const float *g);
void msk_down(MsIn *j);
void msk_mid(MsIn *j);
void msk_ap(MsAp *j);
void msk_pre(MsPr *j);
void msk_xrd(MsXr *j);
void msk_rd(MsRd *j);
void msk_mix(MsMx *j);
void msk_clip(const float *e, float *w);
void msk_copy8(const float *src, float *dst);
void msk_dup(const float *u, float *t, int n);

#endif
