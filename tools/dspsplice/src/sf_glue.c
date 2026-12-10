/* SPDX-License-Identifier: GPL-2.0-or-later */
/* sf_glue.c - SF01 stage 3, SF1: a stereo Multimode filter on every voice, with its SPRD knob (notes/SF01).
 *
 * Every voice is mono until Elektron's pan split. For each voice whose filter is MULTI-MODE (dispatch case 1) this
 * keeps a right channel next to it: the voice's audio as it enters the filter is copied, Elektron's own Multimode
 * filter runs on the copy with a second state record, Elektron's amp envelope
 * runs on it from a copy of the voice's envelope record, the gain ramp and the kill fade are applied as Elektron's
 * inline loops apply them, and after the voice chain the voice's B plane (the pan split's second output) is
 * rewritten from it with pan gain B as the split computes it.
 * SPRD (the voice's sound slot k 80, frame row word 55: filter-spread-dn2 shows it on FLTR 2 knob B) spreads the two
 * cutoffs around the voice's own: the left's up by SPRD / 2 knob steps, the right's down by as much (each clamped to
 * the routine's 0..1; 128 steps = 1). With SPRD 0 both calls get Elektron's cutoff unchanged: the left channel is
 * Elektron's and the right one the left one bit for bit, and so is plane B (SFP0, the coupled emulator).
 *
 * The hook stubs (tools/dspsplice/stub.py; "stockargs" calls a stock routine again with its caller's stack words):
 *   sfh_setup  at 0x1c9268, the call of the coefficient routine 0xb82096 (R4 record, R8 cutoff 0..1, R12 resonance):
 *              sf_setup_pre, then 0xb82096 for the left with its cutoff (largs), then on our record with the right's
 *              (args);
 *   sfh_filter at 0x1c98af, the call of the Multimode filter 0xb82342 (R4 record, R8 = R12 the voice buffer):
 *              sf_filter_pre (copies the input), then 0xb82342 for the left, then on our record and copy;
 *   sfh_amp    at 0x1c99cc, the call of the amp envelope 0xb80345 (R4 its record, R8 = R12 the buffer):
 *              sf_amp_pre (copies the record), 0xb80345 for the left, 0xb80345 on the copies, sf_amp_post (ramp,
 *              fade on the right);
 *   sfh_post   at 0x1c3054, the call after the voice chain (0x1c1738): sf_post (the B planes), then 0x1c1738;
 *   sfh_reset  at 0x1c8d07, 0x1c8d10, 0x1c91c5, 0x1c96a3 (Elektron's record reset 0xb82440, words 0-4 to 0);
 *   sfh_init   at 0x1c8d2b (the record init 0xb81fa4): the right record is copied from the left one next time;
 *   sfh_snap   at 0x1c964b, 0x1c9716 (the smoother snap 0xb81d6d at a new note): run for the left, then on our record;
 *   sfh_late1..3 at 0x1c9935, 0x1c9b7a, 0x1c9b8f (stages placed after the filter): that block stays mono.
 * Addresses: DN2 OS 1.12 section 7, measured in sharcvm with notes playing (notes/SF01 section 8b).
 * Written for selcc's known bugs (see mrb_glue.c): one declaration per variable, no unions, no table indexed by a
 * fresh integer, pointers computed explicitly.
 */
#include <stdint.h>

#define SF_NV 16
#define SF_N 32
#define MM_BASE 0x2505a0u        /* the Multimode records, 0xcc bytes (51 words) a voice */
#define MM_STRIDE 0xccu
#define MM_WORDS 51
#define AMP_BASE 0x2547a0u       /* the amp envelope records, 0x2c bytes (11 words) a voice */
#define AMP_STRIDE 0x2cu
#define AMP_WORDS 11
#define RAMP_BASE 0x254bf4u      /* the gain ramp: start, step at +8; 0x1c a voice */
#define FADE_FLAGS 0x254b94u     /* the kill fade: one byte a voice; and amp record word 5 nonzero */
#define SPLIT_GAIN 0x254db4u     /* the pan split's gains, 0x1c a voice: B start at +0x1c0, B step at +0x1c8 */
#define SPLIT_DEST 0x258ee8u     /* the pan split's destinations: plane A, plane B (byte addresses), 8 a voice */
#define PLANE_B0 0x257f68u       /* voice 0's plane B; voice v's at + 0x100 v (SF5's guard) */
#define FADE_STEP 0xbd042108u    /* -1/31, the step Elektron's division gives for N = 32 */
#define SF_MAGIC 0x5346314bu     /* "SF1K" */
#define FRAME_IMG 0x25c48cu      /* the DSP's copy of the ColdFire frame, 16-bit little-endian words */
#define SPRD_OFF 0x148u          /* voice v's SPRD: row 0xda + 0x92 v, word 55 (+0x6e), k 80 = value << 8 */

typedef struct {
    uint32_t args[3];                    /* R4, R8, R12 of the next stock call (read by the stubs at 0x300000) */
    uint32_t magic;
    uint32_t inited;                     /* bit v: the right record of voice v has been copied from the left */
    uint32_t pending;                    /* bit v: Elektron initialised voice v's record: copy it again */
    uint32_t has_r;                      /* bit v: the right channel of voice v is valid this block */
    uint32_t late;                       /* nonzero: a stage after the filter ran this block: stay mono (SF2: bit v
                                            voice v stays mono, bit 16 the whole block) */
    uint32_t gate;                       /* nonzero: the ramp and the split run (Elektron's R9 != R11) */
    uint32_t n_post;                     /* blocks seen by sf_post */
    uint32_t n_stereo;                   /* voice-blocks written in stereo */
    uint32_t n_bad;                      /* hook calls with a record outside the tables */
    float gain_g;                        /* sf_gain32's start gain (0x300030) and step (0x300034): sf_loops.s */
    float gain_inc;
    uint32_t largs[3];                   /* R4, R8, R12 of the left call of the coefficient routine (0x300038) */
#ifdef SF_SCATTER
    /* SF4 (DW04's fault, 2026-12-08: the state in DDR stopped the DSP at boot on the unit): every piece in L1, in the
     * gaps of a compressor build (build.py sf_recipe_cf_l1): this head, then per voice a chunk of its right record
     * (51 words) and its right channel (32 floats) at sf_vchunk(v), and the amp record copy, the spare record and the
     * scratch channel each at its own address (SF_AREC_ADDR, SF_DUMMY_ADDR, SF_SCRATCH_ADDR) */
    uint32_t late_voice;
    uint32_t late_unknown;
#ifdef SF_POST_GUARD
    uint32_t gate_bits;                  /* SF5: bit v: Elektron's split ran for voice v this block (its R9 != R11) */
    uint32_t post_skip;                  /* SF5: voice-blocks not written: no split, or plane B not the voice's own */
#endif
#else
    float rrec[SF_NV][MM_WORDS];         /* the right Multimode records */
    float dummy_rec[MM_WORDS];           /* for a call with a record outside the table */
    uint32_t arec[SF_NV][AMP_WORDS];     /* the copies of the amp envelope records */
    float rb[SF_NV][SF_N];               /* the right channels */
    float scratch[SF_N];
#ifdef SF_LATE_PER_VOICE
    uint32_t late_voice;                 /* SF2: post-filter stages seen with their voice found */
    uint32_t late_unknown;               /* ... and without (that block stays mono, as SF1) */
#endif
#endif
} SfSlot;

/* sf_loops.s */
void sf_gain32(const float *src, float *dst);
void sf_copy32(const uint32_t *src, uint32_t *dst);
void sf_copy11(const uint32_t *src, uint32_t *dst);
void sf_copy51(const uint32_t *src, uint32_t *dst);
void sf_cuts(uint32_t w, uint32_t cut_bits);

#ifndef SF_SLOT_ADDR                     /* SF1F (a flanger build): 0x308400, build.py's key cdefs */
#define SF_SLOT_ADDR 0x300000u
#endif
#define SLOT ((SfSlot *)SF_SLOT_ADDR)

/* sizeof(SfSlot) as the SHARC build computes it, for build.py's fill */
const uint32_t sf_slot_bytes = (uint32_t)sizeof(SfSlot);

/* no integer multiply or divide here: selcc uses MRF for them, which the hook stubs do not preserve */
static uint32_t sf_x204(uint32_t v) { return (v << 7) + (v << 6) + (v << 3) + (v << 2); }   /* 0xcc */
static uint32_t sf_x44(uint32_t v) { return (v << 5) + (v << 3) + (v << 2); }               /* 0x2c */
static uint32_t sf_x28(uint32_t v) { return (v << 4) + (v << 3) + (v << 2); }               /* 0x1c */
static uint32_t sf_x146(uint32_t v) { return (v << 7) + (v << 4) + (v << 1); }              /* 0x92 */

/* voice v's SPRD frame word (0 .. 0x7f00), read as the aligned 32-bit word that holds it */
static uint32_t sf_sprd_word(uint32_t v)
{
    uint32_t a;
    uint32_t w;
    a = FRAME_IMG + SPRD_OFF + sf_x146(v);
    w = *(const uint32_t *)(a & ~3u);
    if ((a & 2u) != 0)
        w = w >> 16;
    return w & 0xffffu;
}

/* the voice whose record is at rec in a table at base, stride bytes apart, or SF_NV: the quotient by a float
 * multiply (no integer multiply or divide: MRF), then checked exactly with shifts */
static uint32_t sf_mm_voice(uint32_t rec)
{
    uint32_t off;
    uint32_t v;
    uint32_t back;
    float q;
    if (rec < MM_BASE)
        return SF_NV;
    off = rec - MM_BASE;
    if (off > 15u * MM_STRIDE)
        return SF_NV;
    q = (float)off * (1.0f / 204.0f) + 0.25f;     /* right whether the conversion rounds (selcc) or truncates */
    v = (uint32_t)q;
    if (v >= SF_NV)
        return SF_NV;
    back = MM_BASE + sf_x204(v);
    if (back != rec)
        return SF_NV;
    return v;
}

/* the voice of a voice buffer (0x804acf90 + 0x80 v), or SF_NV */
#define VBUF_BASE 0x804acf90u
static uint32_t sf_buf_voice(uint32_t buf)
{
    uint32_t off;
    uint32_t v;
    uint32_t back;
    if (buf < VBUF_BASE)
        return SF_NV;
    off = buf - VBUF_BASE;
    v = off >> 7;
    if (v >= SF_NV)
        return SF_NV;
    back = VBUF_BASE + (v << 7);        /* selcc: (v << 7) != off compared v << 7 with v (2026-11-18) */
    if (back != buf)
        return SF_NV;
    return v;
}

#ifdef SF_SCATTER
/* a voice's chunk: its right record (204 B) then its right channel (128 B), 332 B; voices 0-4 at SF_PA, 5-9 at SF_PB,
 * 10-11 at SF_PC, 12-13 at SF_PD, 14-15 at SF_PE (no integer multiply: x 332 = 256 + 64 + 8 + 4) */
#define SF_CHUNK 332u
static uint32_t sf_x332(uint32_t v) { return (v << 8) + (v << 6) + (v << 3) + (v << 2); }
static uint32_t sf_vchunk(uint32_t v)
{
    if (v < 5u)
        return SF_PA + sf_x332(v);
    if (v < 10u)
        return SF_PB + sf_x332(v - 5u);
    if (v < 12u)
        return SF_PC + sf_x332(v - 10u);
    if (v < 14u)
        return SF_PD + sf_x332(v - 12u);
    return SF_PE + sf_x332(v - 14u);
}
/* the pieces' sizes as this build computes them (build.py's fills read them) */
const uint32_t sf_pa_bytes = 5u * SF_CHUNK;
const uint32_t sf_pb_bytes = 5u * SF_CHUNK;
const uint32_t sf_pc_bytes = 2u * SF_CHUNK;
const uint32_t sf_pd_bytes = 2u * SF_CHUNK;
const uint32_t sf_pe_bytes = 2u * SF_CHUNK;
const uint32_t sf_dummy_bytes = (uint32_t)MM_WORDS * 4u;
const uint32_t sf_arec_bytes = (uint32_t)AMP_WORDS * 4u;
const uint32_t sf_scratch_bytes = (uint32_t)SF_N * 4u;

static uint32_t sf_rrec_addr(uint32_t v)
{
    return sf_vchunk(v);
}

static uint32_t sf_rb_addr(uint32_t v)
{
    return sf_vchunk(v) + 204u;
}

/* one copy: the stub runs the envelope on it at once, voice by voice */
static uint32_t sf_arec_addr(uint32_t v)
{
    v = v;
    return SF_AREC_ADDR;
}
#define SF_DUMMY ((float *)SF_DUMMY_ADDR)
#define SF_SCRATCH ((float *)SF_SCRATCH_ADDR)
#else
static uint32_t sf_rrec_addr(uint32_t v)
{
    return (uint32_t)&SLOT->rrec[0][0] + sf_x204(v);
}

static uint32_t sf_rb_addr(uint32_t v)
{
    return (uint32_t)&SLOT->rb[0][0] + (v << 7);
}

static uint32_t sf_arec_addr(uint32_t v)
{
    return (uint32_t)&SLOT->arec[0][0] + sf_x44(v);
}
#define SF_DUMMY (&SLOT->dummy_rec[0])
#define SF_SCRATCH (&SLOT->scratch[0])
#endif

static void sf_check_magic(void)
{
    SfSlot *s = SLOT;
    if (s->magic != SF_MAGIC) {
        s->magic = SF_MAGIC;
        s->inited = 0;
        s->pending = 0;
        s->has_r = 0;
        s->late = 0;
        s->gate = 1;
    }
}

/* before Elektron's coefficient routine: bring the right record up (a copy of the left one the first time and after
 * Elektron initialised it), and set the arguments of both calls: the left on Elektron's record with its cutoff raised
 * by half the spread, the right on ours with it lowered as much; the same resonance */
void sf_setup_pre(uint32_t rec, uint32_t cut_bits, uint32_t res_bits)
{
    SfSlot *s = SLOT;
    uint32_t v;
    uint32_t bit;
    uint32_t w;
    sf_check_magic();
    s->largs[0] = rec;
    s->largs[1] = cut_bits;
    s->largs[2] = res_bits;
    v = sf_mm_voice(rec);
    if (v >= SF_NV) {
        s->n_bad = s->n_bad + 1;
        sf_copy51((const uint32_t *)rec, (uint32_t *)SF_DUMMY);
        s->args[0] = (uint32_t)SF_DUMMY;
        s->args[1] = cut_bits;
        s->args[2] = res_bits;
        return;
    }
    bit = 1u << v;
    if ((s->inited & bit) == 0 || (s->pending & bit) != 0) {
        sf_copy51((const uint32_t *)rec, (uint32_t *)sf_rrec_addr(v));
        s->inited = s->inited | bit;
        s->pending = s->pending & ~bit;
    }
    s->args[1] = cut_bits;
    w = sf_sprd_word(v);
    if (w != 0)
        sf_cuts(w, cut_bits);                   /* largs[1] = min(cut + w / 65536, 1), args[1] = max(cut - it, 0) */
    s->args[0] = sf_rrec_addr(v);
    s->args[2] = res_bits;
}

/* before Elektron's Multimode filter for the left: copy the voice's input, set the arguments of the second call */
void sf_filter_pre(uint32_t rec, uint32_t buf)
{
    SfSlot *s = SLOT;
    uint32_t v;
    uint32_t bit;
    sf_check_magic();
    v = sf_mm_voice(rec);
    if (v >= SF_NV || (s->inited & (1u << v)) == 0) {
        if (v >= SF_NV)
            s->n_bad = s->n_bad + 1;
        sf_copy51((const uint32_t *)rec, (uint32_t *)SF_DUMMY);
        sf_copy32((const uint32_t *)buf, (uint32_t *)SF_SCRATCH);
        s->args[0] = (uint32_t)SF_DUMMY;
        s->args[1] = (uint32_t)SF_SCRATCH;
        s->args[2] = (uint32_t)SF_SCRATCH;
        return;
    }
    bit = 1u << v;
    if ((s->pending & bit) != 0) {
        sf_copy51((const uint32_t *)rec, (uint32_t *)sf_rrec_addr(v));
        s->pending = s->pending & ~bit;
    }
    sf_copy32((const uint32_t *)buf, (uint32_t *)sf_rb_addr(v));
    s->has_r = s->has_r | bit;
    s->args[0] = sf_rrec_addr(v);
    s->args[1] = sf_rb_addr(v);
    s->args[2] = sf_rb_addr(v);
}

/* before Elektron's amp envelope for the left: copy its record (the right runs from the same state) */
void sf_amp_pre(uint32_t rec, uint32_t buf)
{
    SfSlot *s = SLOT;
    uint32_t v;
    uint32_t back;
    uint32_t dst;
    v = sf_buf_voice(buf);
    back = SF_NV;
    if (v < SF_NV)
        back = AMP_BASE + sf_x44(v);
    if (v >= SF_NV || back != rec) {
        s->n_bad = s->n_bad + 1;
        sf_copy11((const uint32_t *)rec, (uint32_t *)sf_arec_addr(0));
        dst = (uint32_t)SF_SCRATCH;
        s->args[0] = sf_arec_addr(0);
        s->args[1] = dst;
        s->args[2] = dst;
        return;
    }
    sf_copy11((const uint32_t *)rec, (uint32_t *)sf_arec_addr(v));
    if ((s->has_r & (1u << v)) != 0)
        dst = sf_rb_addr(v);
    else
        dst = (uint32_t)SF_SCRATCH;
    s->args[0] = sf_arec_addr(v);
    s->args[1] = dst;
    s->args[2] = dst;
}

/* after the amp envelope ran on both: the gain ramp and the kill fade on the right, as Elektron's loops at
 * 0x1c99ed and 0x1c9a59 apply them to the left after the envelope loop (same operations, same order) */
void sf_amp_post(uint32_t buf, uint32_t r9, uint32_t r11)
{
    SfSlot *s = SLOT;
    uint32_t v;
    float *x;
    const float *rp;
    const uint32_t *flags;
    uint32_t fl;
    uint32_t w5;
    uint32_t *ip;
    v = sf_buf_voice(buf);
    if (v >= SF_NV)
        return;
    s->gate = (r9 != r11) ? 1u : 0u;
#ifdef SF_POST_GUARD
    /* SF5 (T002 stopped the DSP when a project was loaded; T001, the same without the filter, did not): the split's
     * gate per voice, not the last voice's for all */
    if (r9 != r11)
        s->gate_bits = s->gate_bits | (1u << v);
    else
        s->gate_bits = s->gate_bits & ~(1u << v);
#endif
    if ((s->has_r & (1u << v)) == 0)
        return;
    x = (float *)sf_rb_addr(v);
    if (r9 != r11) {
        rp = (const float *)(RAMP_BASE + sf_x28(v));
        s->gain_g = rp[0];
        s->gain_inc = rp[2];
        sf_gain32(x, x);
    }
    flags = (const uint32_t *)((FADE_FLAGS + v) & ~3u);
    fl = (flags[0] >> (((FADE_FLAGS + v) & 3u) << 3)) & 0xffu;
    w5 = ((const uint32_t *)(AMP_BASE + sf_x44(v)))[5];
    if (fl != 0 && w5 != 0 && r9 != 0) {
        s->gain_g = 1.0f;
        ip = (uint32_t *)&s->gain_inc;
        *ip = FADE_STEP;
        sf_gain32(x, x);
    }
}

/* after the voice chain: plane B of every stereo voice from its right channel, with pan gain B as the split at
 * 0x1c9ae7 computes it (B[0] = gB x[0]; then gB = step + gB; B[k] = gB x[k]: sf_gain32) */
void sf_post(void)
{
    SfSlot *s = SLOT;
    uint32_t v;
    uint32_t bits;
    const float *gp;
    float *dst;
#ifdef SF_LATE_PER_VOICE
    uint32_t late;
#endif
#ifdef SF_POST_GUARD
    uint32_t gates;
#endif
    sf_check_magic();
    s->n_post = s->n_post + 1;
    bits = s->has_r;
    s->has_r = 0;
#ifdef SF_LATE_PER_VOICE
    late = s->late;
    s->late = 0;
#ifdef SF_POST_GUARD
    gates = s->gate_bits;
    s->gate_bits = 0;
    if ((late & 0x10000u) != 0)
        return;
    bits = bits & ~late;
#else
    if ((late & 0x10000u) != 0 || s->gate == 0)
        return;
    bits = bits & ~late;
#endif
#else
    if (s->late != 0 || s->gate == 0) {
        s->late = 0;
        return;
    }
#endif
    for (v = 0; v < SF_NV; v++) {
        if ((bits & (1u << v)) == 0)
            continue;
        gp = (const float *)(SPLIT_GAIN + sf_x28(v));
        s->gain_g = gp[0x70];
        s->gain_inc = gp[0x72];
        dst = (float *)(((const uint32_t *)(SPLIT_DEST + (v << 3)))[1]);
#ifdef SF_POST_GUARD
        /* SF5: only a voice whose split ran this block, and only into its own plane B (0x257f68 + 0x100 v, as the
         * split's table holds it in play) */
        if ((gates & (1u << v)) == 0 || (uint32_t)dst != PLANE_B0 + (v << 8)) {
            s->post_skip = s->post_skip + 1;
            continue;
        }
#endif
        sf_gain32((const float *)sf_rb_addr(v), dst);
        s->n_stereo = s->n_stereo + 1;
    }
}

/* before Elektron's smoother snap 0xb81d6d (a new note: the coefficient smoothers jump to their targets; R4 the
 * record, no stack words; called at 0x1c964b and 0x1c9716): the same snap on the right record, to its own targets */
void sf_snap_pre(uint32_t rec)
{
    SfSlot *s = SLOT;
    uint32_t v;
    v = sf_mm_voice(rec);
    if (v >= SF_NV || (s->inited & (1u << v)) == 0) {
        sf_copy51((const uint32_t *)rec, (uint32_t *)SF_DUMMY);
        s->args[0] = (uint32_t)SF_DUMMY;
        return;
    }
    s->args[0] = sf_rrec_addr(v);
}

#ifndef SF_SETUP_ASM
/* Elektron's reset 0xb82440 is about to zero words 0-4 of a record: zero the right one's as well (SF6: dropped; that
 * helper resets the 5-word records at 0x250160 + 0x14 v, never a Multimode record, digikit finding 96) */
void sf_reset(uint32_t rec)
{
    SfSlot *s = SLOT;
    uint32_t v;
    float *r;
    v = sf_mm_voice(rec);
    if (v >= SF_NV)
        return;
    r = (float *)sf_rrec_addr(v);
    r[0] = 0.0f;
    r[1] = 0.0f;
    r[2] = 0.0f;
    r[3] = 0.0f;
    r[4] = 0.0f;
    s->magic = s->magic;
}

/* Elektron's init 0xb81fa4 is about to set a record up: copy it to the right one at its next use */
void sf_init(uint32_t rec)
{
    SfSlot *s = SLOT;
    uint32_t v;
    v = sf_mm_voice(rec);
    if (v >= SF_NV)
        return;
    s->pending = s->pending | (1u << v);
}
#endif

#ifdef SF_LATE_PER_VOICE
/* SF2 (DW03, the owner's report 12-08: BW.RT on POST on one track made every track mono): a stage placed after the
 * filter ran on a voice: that voice stays mono this block (the right channel does not get those stages), the others
 * stay stereo. The voice from its buffer (0x804acf90 + 0x80 v), in R8, R12 or R4 of the stage's call; none of them:
 * the whole block stays mono, as SF1 */
void sf_late(uint32_t r8, uint32_t r4, uint32_t r12)
{
    SfSlot *s = SLOT;
    uint32_t v;
    v = sf_buf_voice(r8);
#ifndef SF_LATE_R8_ONLY
    if (v >= SF_NV)
        v = sf_buf_voice(r12);
    if (v >= SF_NV)
        v = sf_buf_voice(r4);
#else
    r4 = r12;
    r12 = r4;
#endif
    if (v >= SF_NV) {
        s->late = s->late | 0x10000u;
        s->late_unknown = s->late_unknown + 1;
        return;
    }
    s->late = s->late | (1u << v);
    s->late_voice = s->late_voice + 1;
}
#else
/* a stage placed after the filter ran: this block stays mono (SFP1 does not copy those stages to the right) */
void sf_late(void)
{
    SLOT->late = 1;
}
#endif
