/* SPDX-License-Identifier: GPL-2.0-or-later */
/* smp_eng.h - SMP6 (recipe SM4A, the unit build SM04's DSP): the SAMPLE machine's engine, the voice behind the
 * Digitakt-style page (notes/SMP6-sample-page-and-one-build.md, notes/SMP5-engine-design.md).
 *
 * The engine's code is linked into several candidate code places and runs in none of them at power-on. The link
 * (smp_link.c, in code5, where our code has run on the unit) arms one copy when the ColdFire asks, which the Samples
 * page does only after that place's probe routine passed there: from then on smp_block calls the armed copy every
 * block and the machine lookup's entry 5 reads 5. Until then a SAMPLE track sounds as FM Tone, as on SM03.
 *
 * The pool, 'DWS2', at 0x84000000 (the upper DDR): 32-bit words
 *     [0] magic  [1] count (1..SMP2_MAX)
 *     then per sample eight words: [0] the byte offset of its data from the pool's start (a multiple of 4)
 *                                  [1] its length in frames  [2] its rate / 48000 as a float  [3] 0
 *                                  [4..7] its name, 16 characters, the first in the low byte (the ColdFire's)
 *     the data: 16-bit signed frames, two to a word, the earlier one in the low half
 *
 * The knobs: the voice slot's row of the frame, 16-bit words, 8.8 (the ColdFire sends SAMPLE's unsmoothed):
 *     [0] TUNE   64 = as recorded, a semitone a step      [1] PLAY  0 reverse, 1 reverse loop, 2 forward loop,
 *     [3] SAMP   0 off, n = sample n                                3 forward
 *     [4] STRT   0..120 of the sample                     [5] LEN   0..120 of the sample
 *     [6] LOOP   0..120 of the sample                     [7] LEV   0..127, 100 = SM01's level
 * SAMP, PLAY, STRT, LEN and LOOP are taken at the note's start; TUNE, LEV and the note's pitch every block.
 */
#ifndef SMP_ENG_H
#define SMP_ENG_H

#include <stdint.h>

#define SMP2_POOL_AT 0x84000000u
#ifdef SMP_POOL400
#define SMP2_POOL_BYTES 0x19000000u     /* SMP10 (SM8A): the link's whole span, 0x84000000-0x9D000000: a sample may
                                           lie anywhere the loader can put it. SM6A kept the 16 MB below and so
                                           refused every sample at or beyond 16 MB */
#else
#define SMP2_POOL_BYTES 0x1000000u      /* 16 MB: 174 s of 16-bit mono at 48 kHz */
#endif
#ifdef SMP_DIR1K
/* SMP16 (recipe RC7A, 0.6.1; notes/SMP16-library-format-and-design.md 6): 'DWS3', 1,024 entries of four words by n = bank x 128 +
   slot (entry 0 is OFF; 128, 256, .. 896 are samples heard without a slot): [0] the byte offset, 0 when nothing is there,
   [1] frames, [2] rate / 48000, [3] 0. SAMP's word: the slot in bits 8 to 14, the bank in bits 0 to 2; the ColdFire sends
   nothing else. A voice whose entry no longer names its data fades out, so the ColdFire can use that memory again */
#define SMP2_MAGIC 0x33535744u          /* 'DWS3', little-endian */
#ifdef SMP_MULTI
#define SMP2_MAX 1152                   /* and the multi-samples' (recipe MS2A, multi.h): 1024 to 1151 */
#else
#define SMP2_MAX 1024
#endif
#define SMP2_ENT 4
#else
#define SMP2_MAGIC 0x32535744u          /* 'DWS2', little-endian */
#define SMP2_MAX 64
#define SMP2_ENT 8                      /* directory words a sample */
#endif
#define SMP2_DIR_WORDS (2 + SMP2_ENT * SMP2_MAX)

/* SMP_CYCLE (recipe RC8A, 0.6.1; notes/SMP16-library-format-and-design.md 13): a loop is as long as its frames, its last one read
   with its first (before, it was a frame or two short, and a looped single cycle sharp); STRT + LEN at 120 is the last frame; the
   three are rounded to the nearest frame, so that one cycle of a row of n is found exactly at multiples of 120 / n;
   a part and a loop have SMP_E_LEAST frames at least, or the whole sample if it is shorter */
#define SMP_E_LEAST 32u

#ifndef SMP_ENG_AT                      /* the 0.6 build's recipes move it (cdefs): the drive shares code5 with the link */
#define SMP_ENG_AT 0x2e5a00u            /* SmpEng: FILL-zeroed at boot (recipe SM4A) */
#endif
#define SMP_ENG_ARMED 0x41524d31u       /* 'ARM1' */
#define SMP_LOOKUP5_AT 0x25d75cu        /* the machine lookup's entry 5 (0x25d748 + 20): 0 FM Tone, 5 ours */

typedef struct {
    uint32_t on;                        /* 0 silent, 1 playing */
    uint32_t mode;                      /* PLAY as taken at the start (SMP_DIR1K: and the directory entry << 8) */
    uint32_t pos;                       /* the frame it reads next (with pos + 1) */
    uint32_t frac;                      /* 16 fraction bits */
    uint32_t data;                      /* the address of the sample's first word */
    uint32_t lo;                        /* the first frame of its part */
    uint32_t hi;                        /* the last frame of its part that can be read with its successor (SMP_CYCLE: a loop's last) */
    uint32_t loop;                      /* the frame a loop returns to */
    float rate;                         /* the sample's rate / 48000 */
    float lev;                          /* the level, moving to the knob's */
} SmpEv;

typedef struct {
    uint32_t armed;                     /* SMP_ENG_ARMED once the ColdFire armed a copy */
    uint32_t entry;                     /* that copy's block routine (a code address) */
    uint32_t notes;                     /* notes started */
    uint32_t refused;                   /* triggers with nothing valid to play */
    SmpEv v[16];
} SmpEng;

extern const uint32_t smp_eng_bytes;

typedef void (*SmpEngFn)(void);

#endif
