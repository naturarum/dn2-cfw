# SMP1: a sample machine for Digiwerk, the build plan (2026-12-12)

Owner, 2026-12-12: our own sample machine, a sender "the way they did it" built into the web patcher, one piece
of work, a basic first machine is fine. Follows notes/FUS1-fusion-study.md (no merge with dn2mk2; this repository
stays GPL-2.0-or-later).

It is possible: dn2mk2 ships sample machines on Digitone II units, and every part below has a working model in a
repository we have read. What is ours to do is fit it to Digiwerk's build.

Marks: **[V]** read or measured here, **[T]** their documented fact (dn2mk2 or upstream elekloader), usable as a
fact, **[P]** this plan's choice.

## 1. What the first version is (SM01)

- A new machine, **SAMPLE**, in MACHINE SEL beside FM TONE, FM DRUM, WAVETONE and SWARMER.
- It plays one of a few samples from the Digitone's own memory: one shot, mono, pitch from the note, level and the
  track's filter, amp and FX as any other machine.
- Samples are sent over USB from a page of the web patcher, kept on the +Drive, and loaded at power-on.
- Not in it: loops, slices, a sample browser on the unit, recording, stereo, a large pool.

## 2. Where each part comes from

| part | source | licence |
|---|---|---|
| where a new machine type enters the DSP, how the type reaches it, where a voice writes its sound | dn2mk2's docs (facts) | facts only; our code |
| how MACHINE SEL lists, names and permits a machine | dn2mk2's docs (facts); upstream elekloader `machines-dn2` 0.5 as code to read | facts; GPL-2.0-or-later |
| SysEx in and out of the unit (`ev_sysex`, the stock sender) | upstream elekloader `core-dn2` 0.3-0.5 | GPL-2.0-or-later: adoptable |
| +Drive sectors (`fw_card_read`, `fw_card_write`, `ev_card_ready`) | upstream `core-dn2` 0.5 | GPL-2.0-or-later: adoptable |
| the sender's shape (begin, write pieces, end, status; 7-bit packing) | dn2mk2's tool (design) | design only; our code |
| ColdFire to DSP data | our own frame tail (comp-link, on the unit since CMP2) | ours |
| the voice | ours | ours |

## 3. The design

### 3.1 The machine on the DSP

- The frame carries each track's machine type at byte 148 + 2t [T]. The DSP maps it through an 8-word table at
  0x25d748; entries 5, 6 and 7 are unused and read 0 (FM Tone) [T]. **Entry 5 becomes 5** [P].
- Type 5 already takes the stock dispatch's no-set-up arm (the one MIDI uses), so the stock voice code does nothing
  for it [T].
- Our voice is entered at software address 0x1c9448, after the Swarmer render loop, where dn2mk2 enters theirs [T].
  None of our 18 patched sites is there [V, FUS1 1.2].
- It writes 32 samples a block into the track's buffer (0x804acf90 + 0x80 t), which the stock mix reads [T]. So the
  track's level, pan, sends and master effects apply as for any machine [T]. Whether the stock per-voice filter
  and amp envelope run on that buffer or before it is the first thing to read in the DSP image.
- The voice: a position and a step per track, 16-bit samples, linear interpolation, the step from the note word
  the frame already carries. Trig and note come from the frame's trigger masks and note array [T].

### 3.2 The machine on the ColdFire (OS 1.12 addresses, translated from their 1.11 ones)

| what | 1.11 [T] | 1.12 | |
|---|---|---|---|
| the list MACHINE SEL shows, {0, 2, 1, 3, 4} | 0x401ddd58 | 0x401de168 | read in stock 1.12: the five words are there [V] |
| the name accessors, bounded at 4, 12-byte rows | 0x400dc332, 0x400dc358, 0x400dc37e; rows 0x401f77f4 | 0x400dc496, 0x400dc4bc, 0x400dc4e2; rows 0x401f7c04 | mapped, to read |
| the per-type attribute rows and the permission test | 0x401f7930, 0x400dc19a | 0x401f7d40, 0x400dc2fe | mapped, to read |
| the machine's parameter slots (`slot_to_id`): type 5 sent to WaveTone's | 0x400dc02a | **0x400dc18e** | **vitel2's POOL hooks this very routine in our build**: the two are merged in one hook |
| the frame builder (sends the type byte) | 0x400274ba | 0x400274ba | no change needed [T] |

- SAMPLE is a WaveTone clone on the ColdFire: its SYN pages, defaults and stored values are WaveTone's, the
  sound's type byte is 5, and **nothing new is stored in a kit** [T]. One WaveTone parameter picks the sample
  (dn2mk2 used TBL1) [P].
- Page labels (SAMP instead of TBL1) come after SM01.

### 3.3 Where the samples live

- **In the DSP:** the unused part of the stock reverb's own memory: 0x80020000-0x80058000, 229,376 bytes, of the
  260,336 free there [V, build.json: MRB uses the first 104,484 of 364,820]. Our reverb already runs in that block
  on the unit. It holds 2.4 s of mono 16-bit sound at 48 kHz, more at lower rates: the "one or two samples" of the
  first version [P]. Caution kept from DW04 (12-08): the stereo filter's state at 0x80050000 in this same block
  stopped the DSP at boot, cause never separated from the branch predictor's; there Elektron's routines worked on
  the data every sample, here only our own code reads it, as MRB does. SM01 is the probe for it.
  The large pool (dn2mk2: from 0x84000000 [T]) is the step after, with its own unit probe.
- **On the +Drive:** our own region with our own header and check sum, at sector 0x7c0000 (3,968 MiB) [P]. Stock
  ends at 2,224 MiB and its file layer refuses writes above [V, FUS1 9]; upstream elekloader states the same and
  keeps its own store from sector 0x800000 [T]; dn2mk2 keeps samples from 0x600000 [T]. A unit runs one firmware
  at a time; our header tells our data from theirs.

### 3.4 From the +Drive to the DSP

- At power-on, after the card is ready, the ColdFire reads our region and sends it to the DSP through the frame
  tail: the 60 bytes of every SPI frame that comp-link already fills (magic, sequence, 27 values, check) [V]. While
  loading, tail frames with a second magic carry sample words; the compressor's values are sent again when it
  ends [P]. At 27 words a frame and 1,500 frames a second that is 40,500 samples a second: a full pool (2.4 s
  of sound) loads in about 2.8 s [P, arithmetic].
- The DSP's tail reader (cmp_tail.c, on the unit since CMP2) gets a second branch that stores the words in the
  pool and keeps a count; the count goes back in the reply so the ColdFire can check and resend [P].
- dn2mk2's faster link (spare audio slots, about 0.7 MB/s [T]) is for the large pool later. It hooks the audio
  interrupt, where our usb-multi also works, so it is not in the first version.

### 3.5 The sender

- SysEx over USB MIDI: begin, write (pieces of a few hundred bytes, 7-bit packed, numbered), end, status; each
  answered by the unit [T, their design]. Our own message class and our own code [P].
- On the unit: `ev_sysex` and the stock sender from upstream core-dn2, ported into our core 0.2 as its rows were
  [P]. Each piece goes to a RAM buffer and to the +Drive in 64 KB steps through the block driver (0x4012ca60 in
  1.12 [V]).
- In the web patcher: a "Samples" page. Pick WAV files, convert to mono 16-bit in the browser, send with Web MIDI,
  show progress and the unit's answer. Web MIDI with SysEx works in Chrome and Edge, not Safari. Elektron Transfer
  has to be closed while sending (one program per MIDI port on Windows [T]).

## 4. Conflicts with the current build, checked

| | finding | plan |
|---|---|---|
| `slot_to_id` (0x400dc18e) | POOL's hook is on it [V] | one merged hook |
| our core is 0.2 | no SysEx event, no card access | port both from upstream 0.5 (GPL-2.0-or-later) |
| L1 code room | block 1's and block 2's proven code regions are full [V]; 0x2e4f46-0x2e6000 (4.2 KB) in block 1 is free and next to our code but has not held code of ours | the voice goes there; SM01 is its probe, with the fault tones in |
| the frame tail | shared with comp-link | second magic (3.4) |
| DSP reply bytes | 0x10-0x15 are the compressor's meters | the load count uses bytes the meters do not |
| parameter table | param-grow moved it | type 5 uses WaveTone's rows, nothing added |
| kit and project storage | none added [T] | a kit with SAMPLE opens on a stock OS as type 5: what stock does with it is to check in the emulator |
| DSP time | dn2mk2 measures a sample voice at about 5,000 instructions a block [T], ours will differ | measured in our interpreter before the unit build |
| 0.6 test builds | their use of L1 not compared here | compare before placing the voice |

## 5. Work order

All on the Mac until the last line. The owner gets one build.

1. The voice in the SHARC interpreter: entry, table entry 5, a test tone in the pool, a track of type 5 rendered to
   a WAV. Stock tracks bit-identical beside it.
2. The tail's sample branch: pool filled through tail frames in the interpreter, word for word.
3. MACHINE SEL on the ColdFire emulator: SAMPLE listed, chosen, saved and loaded; POOL still works.
4. SysEx in, +Drive write and read back, power-on load, in the ColdFire emulator (it needs a card image: to set up).
5. The web page against the emulator's MIDI, then the patcher build.
6. Brick check (quick), a storage review (this is the first Digiwerk build that writes the +Drive), then **SM01**
   to the unit with a short test guide: back up first, send two samples, play, power cycle, play again.

## 6. Cost

In the project's own measure (a full unit test build has cost 25-30 % of a week): steps 1 to 5 are five pieces of
new code and their emulator checks, and step 6 is one unit build with a review. My estimate is more than one
week's budget in all, most likely two; it is an estimate, and each step gets its own quote before it starts.
It runs beside 0.6, which is in test now.

## 8. Step 1 done: the voice in the interpreter (2026-12-12)

Owner, 12-12: built on DW01, named SAMPLE for now.

**SM1A** = DW01's DSP (recipe SFGC, every block of it at its address and size) + the voice.
`python3 tools/dspsplice/build.py SM1A`; section 7 sha256 `55ba03f1...4a3b`, +2,784 bytes over DW01's.

- **Code:** `tools/dspsplice/src/smp/smp_voice.c` (the voice, C), `smp_voice.h` (the pool's layout), `smp_entry.s`
  (the two displaced instructions and the jump back). build.py gained a fifth code region linked after everything
  else (keys c5, asm5, stubs5, code5), a jump patch over two stock instructions (key jumps) and a data-word patch
  (key words). SFGC still builds to DW01's sha256 `62eac896...206c` [V].
- **Placement** (as rebuilt for step 2): the voice's code from 0x2e4f48 in L1 block 1 after code4, where no code of
  ours has run on the unit (the build's proven check lists it as PROBE); its state (SmpSlot) at 0x2e5e00; the stub
  and the resume code (388 B) at the end of code2, a proven region.
- **Patches:** SW 0x1c9448 `JUMP smph_entry` + NOP over `08 9c e8 0a 08 9c 5e 05`; lookup word 0x25d75c 0 -> 5.
  The resume code assembles to the same 8 stock bytes [V].
- **Facts settled in sharcvm on DW01's DSP** [V]: the lookup is {0,1,2,3,4,0,0,0}; the entry bytes are the ones
  dn2mk2 documents; the frame copy at 0x25c48c is this block's frame; the note cell 0x254b14 + 4v lags the trigger
  by a block, so the voice takes its note from the frame's note word; the frame's 16 rows are voice slots, not
  tracks, so a SAMPLE track plays chords with no extra work.

**Check** (`python3 tools/dspsplice/verify_smp1.py SM1A`, out/SM1A/verify-smp1.json): **PASS**.

| case | result |
|---|---|
| identity (no SAMPLE slot, the 13-note chord, 90 blocks) | every output sample bit for bit DW01's; every memory word outside our ranges equal; I12 filled with a pattern at the hand-back changes nothing |
| play (slot 13, note 60) | the slot's buffer bit for bit a float32 model of the voice, every block to the sample's end and the zeros after; every register but I12 as at the stub's entry; the other 15 slots' buffers equal to DW01's; the 440 Hz test tone in the main output (55 times its level at 660 Hz) |
| pitch | step 65,536 at note 60, 131,072 at 72, 32,768 at 48 |
| select | the row's word 2 picks sample 1 (rate 0.5: step 32,768) |
| chord | three SAMPLE slots triggered in one block, each exact |
| retrigger, empty pool | the sample starts again; with no pool the trigger is refused and the buffer is zeros |

**Cost** (`render_smp1.py`, instructions a block in our code): 887 with no SAMPLE slot; about 760 for a SAMPLE slot
that is silent; about 2,590 for one that plays. A stock FM Tone slot in the same place costs more than that idle.

**To hear:** out/SM1A/sample-voice-demo.wav (1.6 s: a generated plucked tone played as C, E, G, C an octave up, then
the chord, through the track's filter and amp and the master chain).

**For the unit build, not in SM1A:** the branch predictor guard around smp_block (as T008's around MRB: the voice's
branches change from block to block); the fault tones are DW01's.

**Not checked yet:** what the ColdFire really sends in a row's word 2 for a WaveTone sound (step 3); that the
trigger bit is set for one frame only on the unit (dn2mk2 relies on it; our frames here are hand-made); the amp
envelope's behaviour on a one-shot when the note is released early (the stock envelope, to hear on the unit).

## 9. Step 2 done: samples into the DSP through the frame tail (2026-12-12)

What this step is: the Digitone's own start-up copy. Samples live on the +Drive; the DSP can only play what is in its
memory, so the main processor sends them over at power-on. This is the DSP's end of that path.

**SM1B** = SM1A + `tools/dspsplice/src/smp/smp_link.c`. `python3 tools/dspsplice/build.py SM1B`; section 7 sha256
`69039ec9...1035`. DW01's five code and data blocks are byte for byte DW01's in it [V].

- **The frame** (smp_voice.h): the SPI frame's 30 tail words, under a magic of its own (0xD5A1): sequence, the pool
  word index, a count, 12 pool words (24 frames of sound), a check word. A count of 0 is a command; RESET clears the
  pool's magic, stops every voice and zeroes the counters. The directory, with the magic, is sent last.
- **The answer:** 16 bytes at +0xa9c of both SPI reply pages, which the stock code leaves unwritten: the last
  sequence taken, the frames taken, the sum of their words and indices, the frames refused. The ColdFire can send
  and wait for each answer, or stream and compare at the end; that choice is step 4's.
- **Sharing the tail with the compressor:** a frame carries the compressor's knobs or sample data, told apart by
  the magic. cmp_tail.c is untouched: it keeps its values through a frame that is not its own.
- **Speed:** 24 frames of sound a SPI frame, 36,000 a second when every frame carries data: a full pool in about
  3.2 s [arithmetic].

**Check** (`python3 tools/dspsplice/verify_smp2.py SM1B`, out/SM1B/verify-smp2.json): **PASS**; and
`verify_smp1.py SM1B` (the voice, on this image): **PASS**.

| case | result |
|---|---|
| identity (no link frame, no SAMPLE slot) | output bit for bit DW01's; memory equal outside our ranges and the 16 answer bytes |
| load (a reset, 141 frames, one a block, the directory last) | the pool in the DSP word for word the pool sent, nothing after it touched; both reply pages carry the sequence, 141 frames and the sum computed here |
| faults | a wrong check word: not taken; a repeated sequence: taken once; a word index past the pool and a count of 13: refused, counted, no pool word changed |
| mixed (compressor tails and link frames in turn, 284 blocks) | the main output bit for bit that of compressor tails alone; the compressor's reader took all 142 of its tails, the link all 141 of its own |
| play | the loaded sample, triggered: bit for bit the model reading the same pool |
| reset while playing | the voice stops, the next trigger is refused |

**Cost:** our code with a link frame 1,839 instructions a block. With no SAMPLE slot and no link frame the whole
block is 1,409 instructions above DW01's (0.3 % of our 499k measure).

**Room is now the tight part** [V]: the voice's region has 10 bytes left (it ends 72 bytes before its state, the
margin btb_guard.s keeps); code2 has 120 usable. T008's branch-predictor wrapper is about 210 bytes, so the unit
build needs room found for a guard: by trimming, by one shared guard routine, or by a new place. To settle before
step 6; the steps before it add nothing to the DSP.

## 10. Step 3 done: SAMPLE in MACHINE SEL, in the emulator (2026-12-12)

**sample-machine 0.1** (`vendor/elekloader/examples/sample-machine-dn2/`: smp.s, mod.json; 428 bytes, 17 sites,
assembly only). `venv/bin/python scripts/sm1_build.py` builds it and links it with core 0.2 and vitel2's POOL on stock
1.12 (out/SM1/, stock DSP, for the emulator only).

- **How:** on the main processor SAMPLE is WaveTone under another name. The sound's type byte holds 5, saved,
  loaded and sent to the DSP by the stock code. The OS's type reader answers WaveTone (1) to every caller but the
  ten that need the machine itself; the routines that take a type as an argument (permission, descriptor, page count,
  page, parameter slot) get WaveTone in their own argument slot. Nothing is stored that stock does not store.
- **Where the addresses came from:** upstream elekloader's machines-dn2 0.5 (GPL-2.0-or-later, OS 1.12) has the
  whole site set and the host-type scheme; this mod is that, cut down to one machine with no table of its own.
  Each site's stock bytes were read in stock 1.12 here before use [V]. dn2mk2's 1.11 list translates to the same
  routines.
- **POOL:** no merged hook was needed. POOL takes the first eight bytes of the parameter-slot routine and hands back
  at 0x400dc196, where this mod's hook starts.
- **With all of DW01:** elekloader's lint passes on DW01's 20 mods plus this one, and they link (RAM 36,908 bytes).

**In the emulator** (scripts/sm1-ui.script, sm1-select.script, sm1_emucheck.py, sm1_loadcheck.py):

| check | result |
|---|---|
| MACHINE SEL | FM TONE, FM DRUM, WAVETONE, SWARMER, **SAMPLE**, a divider, MIDI; SAMPLE selects with YES |
| SYN pages on a SAMPLE track | WaveTone's three pages, knobs turn |
| the sound's type byte | 5 after the selection (track 1) |
| the frame to the DSP (audio clock on, a trig key held) | the note's voice slot carries type 5, command word 3 |
| vitel2's POOL | "PRST Preset Pool" is in the LFO's DEST list on the SAMPLE track, after Master Fine |
| loading | the loader's own instructions, run on stored types 0..7 and 0xff: with the mod 5 loads as 5 (6 and 7 as 0); without it 5 loads as 0 |

**Seen, to keep in mind:**
- The SYN page's title still reads "WaveTone (1/3)" and MACHINE SEL shows WaveTone's picture: cosmetic, for after SM01.
- The other 15 voice slots of the frame read type 1 while track 1 is SAMPLE (idle slots get the answer the reader
  gives everyone else). Harmless to the DSP: they render an idle WaveTone voice.
- A kit with a SAMPLE track opened on Elektron's OS, or on DW01 without this mod, loads that track as FM Tone;
  saving it there loses SAMPLE.

**Not checked:** a project saved and loaded through the menus (the emulator's +Drive is empty; notes/T6.5); whether
a new note's voice slot shows type 5 in the very frame its trigger bit is set (the DSP voice needs both in one
frame; dn2mk2 relies on the same on units; to watch in step 4's emulator runs, or to make the voice tolerant of a
frame's delay once there is code room); SAMPLE with every other DW01 mod running together in the emulator (linted
and linked only).

## 11. Step 4 done: USB, the +Drive and the feed, in the emulator (2026-12-12)

**sample-store 0.1** (`vendor/elekloader/examples/sample-store-dn2/`: store.c, hooks.s, mod.json; 3,416 bytes of code,
230,256 of RAM, 3 sites). `venv/bin/python scripts/sm2_build.py` builds it with sample-machine, core 0.2 and POOL on
stock 1.12 (out/SM2/, stock DSP, for the emulator only). elekloader's lint passes on DW01's 20 mods plus the two
SAMPLE mods; they link (RAM 270,580 of 1,048,576 bytes).

**The image:** the DSP's pool as 16-bit words (the DSP's 32-bit word k = words 2k, its low half, and 2k + 1): 52
directory words, then the samples' frames; at most 114,688 words. The same words in RAM, on the +Drive and on the wire.

**USB** (the MIDI task; hook at the SysEx router 0x4012197a, as upstream core-dn2's `ev_sysex`): only from USB.

    to the unit    F0 7D 44 57 53 cmd  <body, 7 bytes in 8, the high bits first>  F7
    its answer     F0 7D 44 57 53 cmd|0x40 status <state, 24 bytes, packed the same>  F7

| cmd | body (big-endian) | does |
|---|---|---|
| 1 HELLO, 5 STATUS | none | answers the state |
| 2 BEGIN | words (32 bits; even, 52..114,688) | stops a feed, starts a reception |
| 3 WRITE | word offset (32 bits), then words (16 bits each; 96 a message in the test) | takes them in order; the piece just taken may come again |
| 4 END | the sum of all words (32 bits) | checks length and sum, saves to the +Drive, starts the feed |

Status: 0 ok, 1 bad message, 2 out of order, 3 wrong sum, 4 the +Drive refused (the DSP is fed all the same). State:
version, receiving, the feed's state (0 idle, 1 waiting for the DSP, 2 reset, 3 data, 4 verify, 5 done, 6 failed),
the +Drive's last result, capacity in words, words held, words received, pieces the DSP confirmed, the image's sum.

**The +Drive** (the stock block driver, 0x4012c87a read, 0x4012ca60 write, as upstream core-dn2 0.5 exports them):
sector 0x7c0000 a header ('DWS1', version, words, sum), the image from 0x7c0001 (at most 449 sectors). A save clears
the header, writes the image, writes the header. At power-on (hook where the init task stores the card's status,
0x400cf0f2) the image is read and checked; a missing or bad one leaves the unit as it is.

**The feed** (hook at the DSPI2 driver's entry 0x400cf922, which comp-link's tail writer jumps to when it is done;
its own site at 0x40025e9e is untouched): waits until the DSP's answer appears in the SPI reply, so nothing is ever
sent to a DSP without the receiver; then a reset, then each piece (12 pool words) sent every frame until the answer
names its sequence, samples first, directory last; then its count and sum against the DSP's. Changed from 3.4's
plan: confirmed piece by piece instead of streamed, because the unit's answer delay is not known here. At a delay
of 2 frames that is 12,000 frames of sound a second: a full pool in about 10 s, a 1 s sample in 4 s [arithmetic
from the measured 3 SPI frames a piece].

**Check** (`scripts/sm2_unit.py`, out/SM2/sm2_unit.json): **PASS**. The mod's code as linked, called in the ColdFire
emulator; the DSP's end is the real SM1B image in sharcvm, answer delays of 0, 1, 2 and 3 frames.

| case | result |
|---|---|
| USB: HELLO, then a 3,352-word image in 37 messages | every answer ok, the image in RAM as sent, answers go to USB (port 2) |
| +Drive | header and image on the card as sent; the header cleared first and written last; sectors 0x7c0000-0x7c000e only |
| feed, each delay | ends DONE; the DSP's pool word for word the image; 141 pieces on both sides, sums equal, none refused; 144 / 285 / 427 / 569 frames; the SAMPLE voice then plays the sample exactly (delays 0 and 2) |
| power-on | a fresh machine with that card: the image loads, the feed fills a fresh DSP |
| a wrong sum at END | refused, nothing written to the card, no feed |
| WRITE out of order, BEGIN too long or odd, a message from DIN, another maker's SysEx | status 2, 1, 1, ignored, ignored |
| the card refuses the write | status 4; the DSP is fed anyway |
| a bad header, a damaged image, a card that is down | no image, no feed |
| a DSP that never answers (Elektron's) | the feed waits; no tail frame is ever written |
| every third frame lost | still ends DONE, the pool exact |
| a DSP that answers but never takes a frame | FAILED after 786 frames; nothing written to the tail afterwards |

Live in the emulator with the audio clock (the build booted cold; scripts/sm1-select.script on SM2): frames flow
through the driver hook (command word 3), SAMPLE selects and its voice slot carries type 5; the card hook ran at
boot (the emulator's card is down: status 7, recorded).

**Stood in for, so not exercised:** the stock block driver and the stock SysEx sender (each made to return at once,
its work done by the test), the SPI itself, and the OS's own SysEx reception up to the router hook. **Unknown until
the unit:** the longest SysEx message the OS hands the router (the test's are 235 bytes); how long a 229 KB card
write holds the MIDI task; the answer delay; whether the unit's +Drive is reconfigured (dn2mk2's E1; a sector at
3,968 MiB needs the 23 GiB layout or more). comp-link and the store ran in one image only as linked, not together
in the emulator; the DSP's side of their sharing was checked in step 2.

## 12. Step 5 done: the Samples page (2026-12-14)

`tools/patcher/web/`: **samples.html**, samples.css, **samples.js** (the page: files, Web MIDI, progress) and
**smpimage.js** (no DOM: WAV reading, the image, the messages, the answer parser, the send-and-wait driver), with
`test_samples.mjs`. It is a page of its own in the patcher's style, **not linked from the patcher's index and not
in build.mjs's file list**: nothing of it is staged to out/patcher/web or published.

- **What it does:** up to 8 WAV files (PCM 8, 16, 24 or 32 bits, or 32-bit float; stereo mixed to mono), each kept at
  its own rate (the directory's rate plays it at pitch) or at half or a quarter of it to save room (a plain averaging
  of 2 or 4 frames); the room used shown against 114,636 frames; then HELLO, BEGIN, the WRITEs (96 words each, 231
  bytes on the wire), END, and STATUS polled until the DSP has it. Each message is sent until answered, three times
  at most. Everything stays in the page and goes to the instrument only.
- **On the unit** [V, emulator, scripts/sm2-tbl1.script]: the sample is picked by **knob B on SAMPLE's second SYN
  page** (WaveTone's TBL1, "Osc1 Wave Table": PRIM is sample 1, HARM sample 2). Its value 1 is 0x100 in the parameter
  mirror; the frame's row word 2 glides toward half of that (0x80), which the voice reads as sample 2. The page says
  so in three lines.

**Checks:**

| check | result |
|---|---|
| `node tools/patcher/web/test_samples.mjs` | 17 of 17: the WAV reader on three formats and a non-WAV, the image's layout, a too-long image refused, the packing both ways, the driver against a model unit (plain, every fourth answer lost, a DSP that refuses, a silent device) |
| `scripts/sm3_check.py` (the page's bytes, unit code in the ColdFire emulator, SM1B in sharcvm) | **PASS**: the page's image byte for byte the pool Python builds from the same three WAVs; its 162 messages all answered ok by sample-store, the image in RAM and on the card; fed to the DSP, its pool the page's image; each sample then plays bit for bit the model, steps 65,536 / 60,211 (44.1 kHz) / 32,768 (24 kHz) |
| in the browser (the app's pane, localhost) | the page draws in both widths with no console error; three WAVs dropped list with their lengths and the room; Connect with no MIDI permission says so; with a stand-in MIDI device put into the page, Connect, Send and the load run to "Done", 166 messages, the device's image equal to the Node test's |

**Not exercised:** real Web MIDI to a Digitone (the pane's browser refuses MIDI; no unit build yet), Chrome's SysEx
pacing, the unit's longest accepted message.

**Known limits of the first version:** the voice takes the sample choice from a word that glides, at the note's
first block: a TBL1 changed just before a note (a p-lock on the step) can still read the old sample. The quality
choice is a crude decimation, not a resampler. No sample names on the unit.

## 13. Step 6: SM01, the build for the unit (2026-12-14)

**SM01** = DW01's 20 mods + sample-machine 0.1 + sample-store 0.1, on the DSP **SM1C**.
`out/SM01/SM01.syx`, sha256 `8ced83a8c22f4a7525c70d029c749619f2e44b94f6b8b9d4827db8fcf871cdde`; handed over as
`out/device-tests/features/sm01/01-SM01.syx` with TESTS.md (the vault's "SM01 - the SAMPLE machine (test)").
`python3 tools/dspsplice/build.py SM1C`, `venv/bin/python scripts/sm2_build.py`, `venv/bin/python scripts/pack_build.py SM01`.

- **The branch-predictor guard** (SM1C, stub.py's `btb`): SHBTB_CFG's DIS is set in the stub right after R0 and R1
  are saved and cleared before the register loads, so the stub's own 25 saves and 26 loads are PRM 4-13's twelve
  48-bit instructions: 36 bytes instead of T008's 210-byte wrapper. Section 9's room problem is gone: code2 ends
  156 bytes before the filter's voice data (72 needed). SM1C section 7 sha256 `acad925d...4c33`. verify_smp1 and
  verify_smp2 PASS on SM1C (one core-register write before smp_block and one after it in every block; none in SM1B);
  SFGC and SM1B rebuild to their sha256s.
- **The pack** (pack_build.py `STAB['SM01']`; SM2's link record pins the two mods): every check ok, among them the
  DSP's 16 hooks, its one jump and one data word as the recipe names them, the fault tones, sections 2, 4, 5, 8
  stock, and the main OS's 326 changed ranges each inside a mod's site.
- **Brick check, quick** (`scripts/pack_brickcheck.sh -q SM01`): 7 PASS, 0 FAIL, 5 SKIP (the quick mode's skips); the
  DSP's dynamic run 1,500 blocks with no trap.
- **The storage review** (one reviewer, Opus 5.5, on store.c, hooks.s, smp.s, the compiled object and the stock
  image at each site): no blocker. Clean: every index, every driver call (sectors 0x7c0000-0x7c01c0, at most 448
  data sectors, exactly the image buffer), card_load on a hostile header, the task/interrupt races, the DSP's answer
  (compared only, never an index), the reply buffer (36 of 64 bytes), every hook's stack, registers and resume
  address. Its points and what was done:

  | point | done |
  |---|---|
  | the driver's other caller (the test mode's handler, 0x400d1150) also sends 0xa80 bytes | smps_frame acts only on the engine's buffer (tx_buf 0x80005e60) |
  | only fd.state was volatile: the order of the stores round it was the compiler's | the whole struct is volatile |
  | a command byte of 0x80 or more would put a status byte in our answer | such a message is ignored |
  | no way to skip a stored image at power-on | a CLEAR command (6) and a "Remove the samples" button on the page |
  | our answers are sent from inside the SysEx router: they would mix with a SysEx dump the OS is sending, and a host that stops reading holds the MIDI task | **not fixed in 0.1**; in the test guide (no dump during a transfer). Needs the Digitone's "USB SysEx busy" state, as Modwerk's Rytm link checks it |

- **After the fixes** (sample-store 0.1 sha256 `3693dba8...`): SM2 booted cold again; sm2_unit.py PASS (now also the
  test mode's buffer, a command byte of 0x80, CLEAR and the power-on after it); sm3_check.py PASS; the page's Node
  test 18 of 18.
- **SM01 in the emulator** (booted cold; the audio clock on for the first): SAMPLE in MACHINE SEL, selected, its
  voice slot's type 5 in the frame, the feed idle with no image; without the audio clock the SYN pages, "Preset
  Pool" in the DEST list, and DW01's three compressor pages (web-comp.script) draw. The tail's words read 0 in the
  live emulator for DW01's own builds too (it does not model the DSPI2 status bit comp-link waits for), so
  comp-link and the feed sharing the driver call was seen only as: frames flow, nothing breaks.

**What only the unit can tell** (the test guide's twelve steps): the new L1 code place and the pool in the reverb's
DDR block; the trigger and the type in one frame; Elektron's block driver and SysEx sender as we call them; the
answer delay and so the load time; Chrome's Web MIDI to the unit; the longest SysEx message the OS hands over.

### 13.1 First report from the unit: "It does not answer" (2026-12-15)

The owner opened the page in Brave with SM01 on the unit: "It does not answer."

- Cause found in the page, not in the build. VERIFIED in the browser pane with a MIDI stand-in that fires a state
  change when a port opens, as Chrome's does: a device that answers HELLO correctly was first shown as found, then,
  1.5 s later, as silent. The state change started a second ask; the first ask's wait was overwritten, ran out, and
  spoke last. The step-5 stand-in fired no state change, so step 5 did not see it.
- Fixed in `samples.js`: a state change starts an ask only when the set of devices changed; only the latest ask
  speaks; a wait that ends clears only itself; the ports are opened before the first message; HELLO is sent up to
  three times; the failure line names the port and says whether anything came back. `samples.html` loads
  `samples.js?v=2` so a browser cannot keep the old copy. VERIFIED with the same stand-in: found and kept (one
  HELLO), a sample sent to "Done", a silent device and one that sends other messages each reported as such, no
  console errors; `test_samples.mjs` 18 of 18.
- Read in the stock OS while looking (VERIFIED, static): every F0 message that is not F0 7E reaches the router hook
  (0x4012194e, entered through the system-message table at 0x40207fa4); the stock source-to-port routine
  0x40122e6a takes source bits 2|4 as USB and 8|16 as DIN and answers USB on port 2, as `store.c` does; the sender
  0x401236d2 sends only when the cell 0x446488d0 is set (set at start-up, 0x4004e18e) and passes port 2 to the USB
  writer alone. Stock handlers take the length with the F7 (INFERRED from their own arithmetic: length - 3 after
  F0 7E, length - 7 after the six Elektron header bytes).
- NOT yet known: whether the unit answers the fixed page. If it still reports nothing back, the fault is on the
  Digitone's side of USB and the next step is a look at the stock path between the USB reader and the router.

### 13.2 SM01 on the unit (owner's report, 2026-12-15)

- The owner, after the page fix of 13.1: "the whole thing works" (the page connects from Brave, samples are sent,
  SAMPLE plays them, they are there after a power cycle, DW01's features as before). Owner's words; no
  measurements taken (load time at power-on, longest message, pitch).
- Withdrawn the same day: the owner first reported that the trigs in the sequencer were gone after "Remove the
  samples" and a restart, then corrected it: the trigs were not lost. No fault.

## 7. For the owner to settle

1. ~~The base~~: DW01 (owner, 12-12).
2. The +Drive region (3.3): sector 0x7c0000, or another.
3. ~~The name~~: SAMPLE for now (owner, 12-12).
