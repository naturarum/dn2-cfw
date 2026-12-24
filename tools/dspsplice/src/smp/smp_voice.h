/* SPDX-License-Identifier: GPL-2.0-or-later */
/* smp_voice.h - SMP1: the SAMPLE machine's voice on the DSP (smp_voice.c). */
#ifndef SMP_VOICE_H
#define SMP_VOICE_H

#include <stdint.h>

/* the pool: the unused part of the stock reverb's own DDR state (0x80000018-0x8005912c; MRB's slot ends at
   0x8001983c, its constant data starts at 0x80058000). The boot stream zero-fills it, so an empty pool has no magic. */
#ifdef SMP_BIG
/* SMP2 (the large-pool probe, recipe SM2A; notes/SMP2-large-pool-probe.md): the pool in the upper DDR, above
   everything the stock program names (it ends at 0x8052fbe0), the same size and format; nothing zero-fills it, so
   the ColdFire clears the magic through the link when it has no image to feed. The link reaches the whole range a
   large pool would use, 0x84000000-0x9D000000 (SMP_LK_SPAN words), for the ColdFire's memory check. */
#define SMP_POOL_AT 0x84000000u
#define SMP_LK_SPAN ((0x9D000000u - SMP_POOL_AT) >> 2)
#else
#define SMP_POOL_AT 0x80020000u
#define SMP_LK_SPAN (SMP_POOL_BYTES >> 2)
#endif
#define SMP_POOL_BYTES 0x38000u         /* 229,376 B: about 2.4 s of 16-bit mono at 48 kHz */
#define SMP_MAGIC 0x31535744u           /* 'DWS1', little-endian */
#define SMP_MAX 8                       /* samples in the directory */
/* pool words: [0] magic, [1] count, then per sample [2 + 3n] the byte offset of its data from the pool's start (a
   multiple of 4), [3 + 3n] its length in frames, [4 + 3n] its rate / 48000 as a float; the data are 16-bit signed
   frames, two to a 32-bit word, the earlier one in the low half */
#define SMP_DIR_WORDS (2 + 3 * SMP_MAX)

#define SMP_SLOT_AT 0x2e5e00u           /* SmpSlot: FILL-zeroed at boot (recipe SM1A) */

typedef struct {
    uint32_t on;                        /* 1 while the voice plays */
    uint32_t pos;                       /* the frame it reads next */
    uint32_t frac;                      /* 16 fraction bits between pos and pos + 1 */
    uint32_t step;                      /* frames a sample, 16.16 */
    uint32_t data;                      /* the address of the sample's first word */
    uint32_t frames;
} SmpVoice;

/* SMP1 step 2: the link, ColdFire -> DSP, in the SPI frame's tail (frame bytes 0xa80..0xabb, 30 16-bit words; the
   3-band compressor's knobs travel there under their own magic, cmp_tail.h, and a frame carries one or the other):
     word 0      SMP_LK_MAGIC
     word 1      sequence: a frame is taken when its sequence differs from the last one taken (0 at power-on)
     word 2      where: the pool's 32-bit word index the data go to
     word 3      how many 32-bit words (1..SMP_LK_MAX); 0: a command in word 4 (SMP_LK_RESET)
     words 4..27 the data: 12 pool words, each two 16-bit frames, the earlier one first
     word 28     0. SMP_BIG: the word index's bits 16 and up (0 for the pool itself), and word 3's bit 15 set
                 makes the frame a read: the DSP takes no data but adds the words it finds at the index to its
                 sum, as it adds the ones it writes (the ColdFire's memory check re-reads what it wrote)
     word 29     ~(sum of words 0..28), low 16 bits
   and the DSP's answer in the 32 bytes of the SPI reply the stock code leaves unwritten (reply bytes 0xa9c..0xaab,
   both reply pages, every block), four 32-bit words: SMP_LK_REPLY | the last sequence taken << 16; the data frames
   taken since the last reset; the sum of their data words and their word indices; the frames refused (a word
   index or count outside the pool). */
#define SMP_LK_MAGIC 0xD5A1u
#define SMP_LK_REPLY 0xD5A2u
#define SMP_LK_MAX 12
#define SMP_LK_RESET 1u                 /* the pool's magic cleared (no new note plays), every voice stopped, the
                                           counters zeroed: sent before a pool is written; the directory, with the
                                           magic, is written last */
#define SMP_LK_NL 15                    /* the tail's 30 words as 15 longs */
#ifdef SMP_PLACE
/* SMP2, the code-place probe (recipe SM3A; notes/SMP2-large-pool-probe.md 8): two more frames, both answered like a
   data frame (one more frame counted, the sum grown):
     a peek   word 3 = 0x8000 | n (1..12): the DSP adds the n 32-bit words it finds at the address in words 2 (low
              half) and 28 (high half) to its sum; nothing is written
     a call   word 3 = 0, word 4 = SMP_LK_CALL: the DSP calls the function whose code address is in words 6, 7 with
              the argument in words 2 and 28, and adds what it returns to its sum
   For a test build on the owner's unit only: the ColdFire's mod sends them on the Samples page's request. */
#define SMP_LK_CALL 2u
typedef uint32_t (*SmpPlaceFn)(uint32_t);
#endif
#ifdef SMP_ARM
/* SMP6 (recipe SM4A; notes/SMP6-sample-page-and-one-build.md): the link of the build that carries the engine
   (smp_eng.h). With SMP_BIG and SMP_PLACE: data frames reach 0x84000000-0x9D000000 by a 32-bit word index, a count
   with bit 15 is a peek at an address (SMP_BIG's own read frame is not built), and one more command:
     arm      word 3 = 0, word 4 = SMP_LK_ARM: the engine copy whose block routine's code address is in words 6, 7
              runs from the next block on and the machine lookup's entry 5 becomes 5; address 0 disarms (entry 5
              back to 0, FM Tone). Answered like a data frame, SMP_ENG_ARMED added to the sum.
   The reply's magic is SMP_LK_REPLY4, by which the ColdFire knows this link. */
#define SMP_LK_ARM 3u
#define SMP_LK_REPLY4 0xD5A4u
#endif
#ifdef SMP_FIXED
/* SMP7 (recipe SM5A; notes/SMP7-engine-home-and-fast-link.md): the engine's copy in place C runs from the first
   block (smp_block arms it; the build sets the machine lookup's entry 5), so the arm and call frames are not built:
   nothing runs DSP code at an address a frame names. Peeks stay. Two commands test the Digitakt's page link
   (Rapid GPIO on the ColdFire -> link port 0 here; the pins are already in link-port mode at boot: PORTB_FER 0x7fd0,
   PORTB_MUX 0x200, read on the owner's unit), both answered like a data frame:
     LP on    word 3 = 0, word 4 = SMP_LK_LPON: link port 0 receives, its DMA (channel 30, stop mode, no interrupt)
              writing the words that arrive to SMP_POOL_AT + 4 x (the word index in words 2 and 28), as many as
              words 6, 7 say (1..SMP_LP_MAX, inside the link's span; else refused: nothing set, 0 added). SMP_LP_ON
              added to the sum.
     LP off   word 3 = 0, word 4 = SMP_LK_LPOFF: link port 0 and its DMA off. SMP_LP_OFF added.
   The ColdFire reads the port's and the DMA's state with peeks (LP0_STAT, DMA30_STAT, DMA30_XCNT_CUR, the words). */
#define SMP_LK_LPON 4u
#define SMP_LK_LPOFF 5u
#define SMP_LP_MAX 0x40000u             /* words: 1 MB */
#define SMP_LP_ON 0x4E4F504Cu           /* 'LPON' */
#define SMP_LP_OFF 0x46504C00u
#define SMP_LP0_CTL ((volatile uint32_t *)0x30FFE000u)
#define SMP_LP0_STAT ((volatile uint32_t *)0x30FFE004u)
#define SMP_DMA30_ADDRSTART ((volatile uint32_t *)0x30FFF004u)
#define SMP_DMA30_CFG ((volatile uint32_t *)0x30FFF008u)
#define SMP_DMA30_XCNT ((volatile uint32_t *)0x30FFF00Cu)
#define SMP_DMA30_XMOD ((volatile uint32_t *)0x30FFF010u)
#define SMP_DMA30_STAT ((volatile uint32_t *)0x30FFF030u)
/* DMA_CFG (HWR table 27-21): EN | WNR (to memory) | SYNC | PSIZE 4 bytes (2 << 4) | MSIZE 4 bytes (2 << 8); FLOW 0
   (stop), INT 0 (no interrupt), 1D */
#define SMP_DMA30_RX 0x227u
#endif
#ifdef SMP_STREAM
/* SMP8 (recipe SM6A; notes/SMP8-400mb-streaming-design.md): the pool loaded from the +Drive over the page link.
     LP on    as SMP_FIXED's, for up to the whole span (SMP_LP_MAX), after a write-back and invalidation of the whole DM
              cache (PRM 8-11): no dirty line of the pool is left to be written back over what the DMA brings
     LP off   as SMP_FIXED's, then the same write-back and invalidation: the engine's next read of the pool is DDR's
     verify   word 3 = 0, word 4 = SMP_LK_VERIFY: the 16-bit halves of n 32-bit words from SMP_POOL_AT + 4 x (the word
              index in words 2 and 28) summed, SMP_VF_STEP words a block; the frame is counted, and the sum added,
              only when the last block is done (n as LP on's; out of bounds: counted at once with 0 added)
   A reset also ends a verify. */
#undef SMP_LP_MAX
#define SMP_LP_MAX SMP_LK_SPAN
#define SMP_LK_VERIFY 6u
#define SMP_VF_STEP 4096u
#define SMP_SHL1C_CFG ((volatile uint32_t *)0x3E000u)    /* core MMR, as btb_guard.s's SHBTB_CFG 0x31400 */
#define SMP_DMCAEN 0x100u
#define SMP_DMCA_WBI 0xC000u                             /* DMCAWB | DMCAINV: write-back invalidation (PRM 8-11) */
#endif

typedef struct {
    uint32_t seq;                       /* the last sequence taken (0 after power-on: the ColdFire starts at 1) */
    uint32_t frames;                    /* data frames taken since the last reset */
    uint32_t sum;                       /* the sum of their data words and word indices */
    uint32_t refused;
    uint32_t t[SMP_LK_NL];              /* the tail as copied */
} SmpLink;

typedef struct {
    uint32_t calls;                     /* blocks run */
    uint32_t notes;                     /* notes started */
    uint32_t refused;                   /* triggers with no valid sample to play */
    uint32_t pad;
    SmpVoice v[16];
    SmpLink link;
#ifdef SMP_STREAM
    uint32_t req;                       /* SMP8: a command for the engine (smp_eng.c): LP on, LP off or verify; 0 none */
    uint32_t ridx;                      /* its word index and count */
    uint32_t rn;
    uint32_t vpos;                      /* the verify's next address, the words left, the sum so far */
    uint32_t vleft;
    uint32_t vsum;
#endif
} SmpSlot;

extern const uint32_t smp_slot_bytes;

/* every block, from the voice dispatch (after the stock machines' render loops): each voice slot whose machine
   type is 5 gets its 32 samples */
void smp_block(void);
/* every block, first: one frame of the link, if this block's SPI frame carries one; then the answer */
void smp_link(void);

#endif
