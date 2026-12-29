/* SPDX-License-Identifier: GPL-2.0-or-later */
/* msm_eng.h - MSM1 (recipe MS1A, the unit build MS01's DSP): the multi-sample machine, machine type 6, in the sample
 * engine (msm/smp_eng.c, a copy of smp/smp_eng.c with this machine added; notes/MSM1-multi-sample-study.md).
 *
 * A multi-sample is one extent of the pool: a header, its zones, then each zone's frames. The main processor chooses
 * the zone a note plays (by key, velocity, round robin) and names it in the voice's knob row; the DSP plays it. So
 * the DSP keeps no list of multi-samples. The sample directory's magic (pool word 0, smp_eng.h) stands for these
 * extents too: while it is cleared no note starts.
 *
 * The extent, 32-bit words:
 *     [0] MSM_MAGIC  [1] its format's minor version (0)  [2] zones  [3] the extent's bytes
 *     [4..7] its name, 16 characters, the first in the low byte        [8..15] 0
 *     then eight words a zone:
 *       [0] low key | high key << 8 | low velocity << 16 | high velocity << 24 (each 0..127); bit 15 set: the zone
 *           loops (from [6] to its last frame but one, whose successor is a copy of the frame at [6])
 *       [1] its frames' byte offset from the extent's start (a multiple of 512)   [2] its frames
 *       [3] rate: (its sample rate / 48000) x 2^(((60 - root) x track + tune) / 12), a float: what a step is at
 *           key 60 with TUNE at 0
 *       [4] round robin: its place | the round's length << 8 (0: none); random: from << 16 | to << 24, of 255
 *       [5] its level, a float (1 = as recorded)   [6] the frame a loop returns to
 *       [7] track: how far the pitch follows the key, a float (1 = a semitone a key, 0 = the same pitch on every key)
 *     the frames: 16-bit signed, two to a word, the earlier one in the low half
 * The DSP reads [0], [2], [3] of the header and [1], [2], [3], [5], [6], [7] of a zone; the rest is the main processor's.
 * It refuses a zone number at or beyond [2], a rate outside 0..MSM_RATE_MAX (0 itself too), a level outside 0..MSM_GAIN_MAX and a
 * tracking outside -MSM_TRACK_MAX..MSM_TRACK_MAX (which also keeps anything that is not a number out).
 *
 * The knobs (the voice slot's row of the frame; the main processor writes all eight for a voice of type 6):
 *     [0] TUNE   8.8, as SAMPLER's           [1] PLAY  8.8: 0 reverse, 1 reverse loop, 2 forward loop, 3 forward
 *     [2] the extent's pool word index, low half       [5] its high half       [3] the zone's number, from 0
 *     [4] STRT   8.8, 0..120 of the zone     [7] LEV   8.8
 * [1] to [5] are taken at the note's start; TUNE, LEV and the note's pitch every block.
 */
#ifndef MSM_ENG_H
#define MSM_ENG_H

#include <stdint.h>
#include "smp_eng.h"
#include "smp_voice.h"

#define MSM_TYPE 6u
#define MSM_MAGIC 0x314D5744u           /* 'DWM1', little-endian */
#define MSM_HEAD_WORDS 16
#define MSM_ZONE_WORDS 8
#define MSM_RATE_MAX 65536.0f           /* a zone's rate, above 0 up to this */
#define MSM_GAIN_MAX 16.0f              /* a zone's level, 0 to this (24 dB) */
#define MSM_TRACK_MAX 16.0f             /* how far its pitch follows the key, to either side */

/* MsmEng lies in SmpSlot's sixteen SmpVoice records (smp_voice.h: 384 B from SmpSlot + 16), which belong to SM01's
   voice and are not used by any build with the engine (SMP_NOVOICE). SmpSlot has held our state on the unit since
   SM01 and its fill zeroes it at boot */
#define MSM_ENG_AT (SMP_SLOT_AT + 16u)

typedef struct {
    float track[16];                    /* a voice's zone: how far its pitch follows the key (1 for SAMPLER) */
    float gain[16];                     /* its level (1 for SAMPLER) */
} MsmEng;

#endif
