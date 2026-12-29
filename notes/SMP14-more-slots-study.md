<!-- SPDX-License-Identifier: GPL-2.0-or-later -->
# SMP14: more than 64 sample slots (study, 2026-12-24)

The owner, 24 Dec, with 0.6 out: "why is there a limit of 64 sample slots?", then "i dont see why there should be a limit, or at least
nothing under 500. how does the digitakt handle it?" This note answers both and proposes **1,016 slots, 8 banks of 127, as on the Digitakt II**.
**25 Dec: the owner wants this in 0.6.1, not 0.7, and with a sample store on the +Drive and slots by project: notes/SMP15, which replaces sections
4 (where the catalog lies) and 5 (which version) here.** This is the study; built as notes/SMP16 says, released in 0.7.0. [V] read in the code or the manual, [I] inferred, [U] only the unit can show it.

## 1. Where 64 comes from

A choice of SM04's (16 Dec), when the whole pool was 16 MB. SM06 grew the pool to 400 MB and kept it: "More samples is library work, for
later" (notes/SMP8 2). No part of the hardware asks for it. 400 MB over 64 samples is 68 s each, so short samples run out of slots first.

## 2. How the Digitakt II does it (OS 1.17)

- **1,016 slots a project, 400 MB a project** (user manual OS 1.17: section 9.7, and "13.6.1 Loading a sample"). The original Digitakt: 127 slots, 64 MB
  (its manual, OS 1.54). The first position is OFF.
- **The +Drive's sample bank (up to 20 GB) is not slots.** It holds files in folders. A project's slots point at files, and loading the project
  copies them into the sample memory.
- **1,016 = 8 banks x 127** [V]. The OS has three parameter rows a machine for the one choice:

  | row | sound slot | range | CC | LFO |
  |---|---|---|---|---|
  | "Sample Bank" BANK | 29 | 0..7 | 24 | the row's flags allow it; the manual's list names Sample Slot only |
  | "Sample Slot" SLOT | 30 | 0..127 | 19 | yes |
  | "Sample Slot" SAMP, the knob on SRC | 28 | raw 0..1023 (its max is 0x3ff, not a whole number << 8) | none | no |

  The number is bank x 128 + slot (0x40018740 to 0x40018758: d4 mod 128 + (d2 << 7)) [V]. Position 0 of a bank is empty [I, from 1,016].
- So a knob there does count past 127: the value is a 16-bit word, and SAMP uses its low ten bits instead of its high byte.

## 3. What ours can hold

| part | today | for 1,016 | evidence |
|---|---|---|---|
| the value in a sound | slot << 8 (0x0100 to 0x4000) | **(slot << 8) \| bank**, slot 0..127, bank 0..7 in the low byte, which is 0 in every 0.6 sound | [V] page.c; so a 0.6 sound is bank A and plays the same sample |
| p-locks | 16 bits a step | the same: the lane loader 0x400de682 copies the whole word, -1 is "no lock" | [V] |
| the row's max | 64 << 8 | 0x7f07, so a value in a later bank is not cut | [I]: whether stock cuts a loaded sound's value to the row's max was not read |
| LFO on SAMP | moves the slot | moves the slot inside the bank, as the Digitakt's SLOT | [I] |
| the frame word | raw + modulation | knobs() must send the modulated slot and the **raw** word's bank: a modulated low byte is not a bank | design |
| the DSP's directory | 64 x 32 B, 2,056 B | 32,520 B; the pool keeps 64 KB for it | [V] arithmetic, DATA0 = 0x10000 |
| the engine | SMP2_MAX 64, one index | the constant and the index bank x 127 + slot - 1: a few instructions; place C has 2,214 B left in 0.6, 414 with MULTI | [V] room; the size [I] |
| memory on the main processor | 20 KB | names and entries 48,832 B, outlines 260,096 B, in our own 16 MB region | [V] arithmetic |
| the list of operations of a load | 500 | up to 6,106 (98 KB) in the worst scattered library | [V] arithmetic from full_ops() |
| the +Drive | two catalogs of 20,480 B in front of the data | does not fit there (106 slots at most); **112 MiB of our checked area lies free behind the data** (sectors 0x888000 to 0x8bffff) | [V] notes/SMP3 1; mod.json's claim ends at 0x888000 and must grow |
| USB | one byte for a slot | two; protocol version 10 | [V] |

## 4. The design

- **A new catalog behind the data**, 'DWS5': header and entries only, 48,832 B, two copies written in turn as today. A change writes 49 KB
  instead of 20.
- **The outlines apart**, one sector a slot, written before the catalog that names them. A put removes the slot's old sample first, so a power cut
  between the two leaves an empty slot, never a wrong picture.
- **A 0.6 library is taken over where it lies.** No 'DWS5': read 'DWS4', write 'DWS5' with the same offsets as bank A, 1 to 64. No sample moves, nothing
  is sent again.
- **Back to 0.6:** the old catalog stays valid, so 0.6 would show the library of the day it was taken over, and leave out by its own check any
  sample since overwritten. Better, and proposed: every change also writes 'DWS4' for bank A, 1 to 64. To settle: which wins after
  changes made on 0.6 (compare the 'DWS4' sequence number kept in 'DWS5').
- **Power-on:** each sample costs a check and a directory entry, each a few frames (1,500 a second). With 1,016 samples that is some seconds
  more than today [I]. The directory should go over the fast link as one stream; the checks stay. The bytes cost what they cost today.
- **On the unit:** the list gets banks A to H; how the Digitakt's list moves between them is to be read in the emulator first. The knob's
  picture shows bank and number (B12).
- **The web page:** banks A to H, 127 squares each. Entries are read at once (127 questions of 8), waveforms for the bank shown.

## 5. Beside the other work for 0.7

- **MULTI (MS01)** keeps its 20 multi-samples in the 960 bytes 'DWS4' leaves free (notes/MSM1 1). In 'DWS5' they get entries of their own, and 20 need not
  be the limit. notes/MSM1's table priced "1,024 slots" with the outlines inside the catalog and the data moved (311 KB a commit, a library to convert);
  the catalog behind the data and the outlines apart avoid both.
- **STRETCH (TT01)** starts its notes from the same directory: the same index change in its own start routine (place F, 796 of 1,024 B).
- All three machines share sample-store. The layout belongs to the multi-sample work, so this is one change for the joined 0.7,
  agreed there first, not a third copy of the store.
- MS01 and TT01 can be played as they are: neither writes anything the takeover could not read.
- It writes the +Drive, so it needs a second reviewer, and the power-cut cases of scripts/sma_unit.py for the takeover.

## 6. Not studied

- Slots by project, as on the Digitakt. Ours is one library for all projects, loaded at power-on. About 20 GB of the +Drive lie behind our area
  (sector 0x8c0000 to the end), so the room is there; loading with a project, and what a running pattern does meanwhile, is a study of its own.
- How stock treats a sound's value above the row's max; the randomiser on SAMP; the time of 1,016 checks on the unit [U].
