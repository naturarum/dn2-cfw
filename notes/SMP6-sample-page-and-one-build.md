# SMP6: the SAMPLE page and one build for everything (study and cost, 2026-12-16)

The owner, 2026-12-16: "cost the page now", and "I want to really get this done and have a test syx that lets us
gather a lot of info." This note costs the Digitakt-style SAMPLE page (notes/SMP5, section 2) and proposes SM04,
one build that carries the page, the engine behind it and every open probe. Nothing here is built.

[V] read or run here; [U] upstream elekloader's machines-dn2 0.5 (GPL-2.0-or-later, OS 1.12; origin/main of the
clone, 2026-12-05); [T] dn2mk2's documents (facts only); [P] proposed.

## 1. What the page needs

**On the main processor.** SAMPLE is WaveTone under another name today (sample-machine-dn2 0.1): its pages, labels
and ranges are WaveTone's. Its own page needs:

| piece | basis |
|---|---|
| seven parameter rows of its own (TUNE, PLAY, SAMP, STRT, LEN, LOOP, LEV) | our param-grow has run on the unit since GT01; rows 0x141-0x155 are named by our mods (the compressor's 20, trig-slide's one), 0x17e-0x17f by an emulator-only test; 0x156-0x17d are free (40) [V] |
| each row on a sound slot, saved with the sound, lockable per step | [U]: page p, knob k is sound slot 25 + 8p + k; a new row is a copy of a plain stock row (0xd5) with its owner and slot set. trig-slide's row 0x155 is our own example of a sound row [V] |
| the slot-to-row answer, the page record, the page count, the header "SAMPLE (1/2)" | sample-machine-dn2 already hooks all four routines (0x400dc196, 0x400c2656, 0x400c2636, the name accessors) and answers them for WaveTone [V]; they answer for SAMPLE instead |
| value texts: PLAY's four names, SAMP's sample names, TUNE in semitones | a row's own text routine (descriptor + 0x34: value, buffer), as the compressor rows use [V] |
| names in the LFO and modulation lists, defaults when SAMPLE is selected, MIDI CC by position | [U] does all three for its pages; to port for one machine |
| page 2: the same knobs over the sample's waveform | a drawing of our own (as comp-ui and the boot picture are); the outline (128 points a sample) is computed by the Samples page and kept with the sample |

**To read first, before any of it is sized finer:** how the stock frame builder turns a WaveTone slot's value into
the frame's halfword (SM01's sample choice arrives halved [V]); whether the fraction of a value survives (STRT, LEN
and LOOP need more than 128 steps). [U]'s voices get plain 8.8 words under FM Tone as host.

**On the DSP.** The knobs arrive in the voice's frame row, halfword 8p + k (frame byte 0xda + 0x92 slot) [V for
word 2, U for the rest]. The voice needs start, length, loop position, the four play modes, level and tune, a
directory larger than eight, and the large pool's format (notes/SMP4, section 6). The voice does not fit where it
is now: SM01's is in code5 with 10 to 14 B free, and SM3A had to leave it out to fit its probes (308 B over) [V]. So **the page's sound depends on a new
code place**, which is SM03's question.

## 2. SM04: one flash, every question [P]

Instead of answering SM02's and SM03's questions first and building the engine after, SM04 carries all of it and
decides on the unit, from the page:

1. **At power-on it is DW01 with probes:** the link, the memory check (SM02's), the code places and marks (SM03's),
   the readers. SAMPLE sounds as FM Tone. Nothing of the new engine runs.
2. **The engine's code lies in two or three of the candidate places**, as dead bytes. The page runs a place's probe
   (code read back, 64 calls); if it passes, the page sends an *arm* frame: the DSP then enters the engine in that
   place and sets the machine lookup to SAMPLE. If a place stops the DSP: power off and on, try the next. The
   placement rule holds: no code of ours runs in a place before its probe passed there, in the same sitting.
3. **Then the real thing plays:** the Digitakt-style page, samples from the upper memory, the four play modes,
   start, length and loop, a different sample on each step.

**What one sitting would tell us:**

| question | from |
|---|---|
| is the upper DSP memory there and sound | the memory check |
| which code places run on the chip; does stock write into the marked memory | Run and Scan |
| how fast USB is, how long a message may be | the `usb` line |
| how long loading takes from the +Drive at each start | the page's timing of a pool of several MB |
| does the engine hold: 16 voices, loops, locks, an hour of play | playing it |
| what it costs the DSP | a load reading the engine reports through the link |
| first readings for the Digitakt's fast link | `cf` and `dsp` lines, addresses given in the guide; no pin is driven |

**What it does not answer:** a fast way from the +Drive into the DSP. At the SPI tail's 36 KB/s (at best) a pool of
4 MB (42 s of sound) loads in about two minutes at every start, and SM04 lives with that. Two candidates: the
Digitakt's page link (wiring unknown; readings only in SM04) and the audio link's spare slots, about 0.7 MB/s,
which dn2mk2 runs on testers' units [T]. The second can ride in SM04 as an option (section 3).

SM02 and SM03 stay valid and ready. SM04 does not need their results; if they are run first, their answers come
sooner and SM04's first minutes are known ground.

## 3. Cost

In parts of a week's usage. The record: a full unit test build with new DSP code has cost 25-30 %; my quote for
EEEM was 8-12 % and it cost 28 %. These figures are meant to be the real ones.

| part | what | estimate |
|---|---|---|
| A | the page on the main processor: rows, page record, texts, lists, defaults; emulator checks | 8-10 % |
| B | the voice: start, length, loop, four modes, level, tune, directory; checked in the interpreter | 6-8 % |
| C | SM04 itself: arm frame, the voice in two or three places, the store's part, the Samples page, pack, checks, quick brick check, guide | 8-10 % |
| D | the readings for the fast link: register addresses from the hardware reference, lines in the guide | about 2 % |
| | **SM04 as proposed** | **25-30 %** |
| E, option | page 2 with the waveform | 4-5 % more |
| F, option | the audio-slot link as a second way to load (both processors) | 8-10 % more |

On 2026-12-16 the week stands at 66 % used for this model, the reset is on 2026-12-19; the drive work for 0.6 draws
on the same week.

No long run is needed: the longest single job is the pack with the quick brick check. A reviewer (one agent) is
due for C, since the store writes the +Drive.

## 4. Known conflicts, checked [V]

- **Rows:** 40 free in param-grow; SAMPLE takes 7.
- **Hooks:** the page's routines are already hooked by sample-machine-dn2 itself; vitel2's POOL shares the
  slot-to-row routine's first eight bytes and hands on, as now.
- **DSP code:** code5 is full. The link, the probes and the arm gate must fit there without the voice, as SM3A's
  link does; measured at build time, and the build refuses otherwise.
- **The other session's drive work** in build.py and pack_build.py: additions only, as before.
- **A kit with a SAMPLE track** keeps loading as now; the seven knobs use WaveTone's sound slots, so a sound saved
  on SM01 opens on SM04 with its knobs reading other things. SM01's sounds are test material.

## 5. For the owner (answered 2026-12-16: "Build SM04", without E and F)

1. Go for SM04 as proposed (25-30 %)?
2. With page 2's waveform (E) and the audio-slot link (F), or without?

## 6. Built (2026-12-16)

**What the study got wrong or did not know, found while building.**

- **Stock smooths every knob word on its way to the DSP** (0x400db28e: one pole, 3 % a block, all 1,734 words;
  notes/T2.9 had it). A sample choice or a start point would glide from whatever the voice slot held before, so a
  note after a locked step could start on a sample in between. sample-store 0.4 writes the frame's eight words of
  SAMPLE's SYN slots again from the raw row (0x80003b12 + 0xca v + 2 k) for every voice slot of type 5, each
  frame, at the driver's entry. The frame row is positional: word i is sound slot 25 + i, for every machine [V: the
  builder copies 0x52 bytes from row + 84].
- **The emulator's smoothed values are not the unit's**: in digikit's emulator the smoothed table reads 0.03 of
  the raw one for every row, stock tracks included, which no working unit could play with. Frame values read in the
  emulator say where a word is, not how large. (SM01's "the frame's word glides toward half" came from there.)
  The driver's copy into the SPI queue does not run in the live emulator either: the unsmoothed knobs are checked
  by calling the mod's frame routine (sm6_unit.py), not live.
- **The page code must see type 5.** 0.1 answered WaveTone to every reader of the sound's type but the identity
  callers, which is why its SYN page was WaveTone's. With pages of our own the reader answers 5 to all, as
  upstream's machines-dn2 does for a synth with pages; permission and the parameter owner still map 5 to WaveTone
  inside. First emulator run: WaveTone's page; after the change: SAMPLE's.
- **WaveTone's display entries are not reusable** but the tune knob's: Osc Mod's draws its icons, the wavetable's
  draws PRIM/HARM whatever the row's text routine says, Osc1 Waveform's draws nothing outside WaveTone's page.
  Five knobs are plain dials.
- **The engine's state does not fit beside the link's** (L1 block 1 is full to 0x2e7000): code5 gives up its upper
  part, which held SM01's voice, to it (SmpEng, 0x2e5a00, 656 B).

**The DSP (recipe SM4A, section 7 sha256 095ec0fe...).** DW01's, with the link (code5, 2,572 B: data frames to
0x84000000-0x9D000000, peek, call, arm; it answers with a magic of its own, 0xD5A4), smp_place.c in pa, pe, pf and
code5, and smp_eng.c (the probe routine and the engine, 4,328 B) in pb (0x315f90), pc (0x20088400) and pd
(0x200c2000). `smp_block` calls the armed copy; the machine lookup's entry 5 is written by the arm frame, not by
the build. Marks as SM3A's. SM1C, SM2A, SM3A and SFGC rebuild to their known hashes from the same sources.

**The main processor.** sample-machine 0.2 (smp.s, page.c: rows 0x156-0x15c on sound slots 25, 26, 28-32, the
page and type records, two text routines) and sample-store 0.4 (the 'DWS2' image, at most 16 MB, in the claimed
region 0x46800000-0x47800000 and on the +Drive from sector 0x7c0000 under a 'DWS2' header; the knobs; X's arm; the
memory check reading back with peeks). Link record SM6 (scripts/sm6_build.py).

**The Samples page** (HELLO's version 4): the 'DWS2' image with names, room and loading time from the build's
answer, eight pieces at a time on request (it falls back by itself), one END with a long wait, Arm and Disarm
beside the places that hold the engine (Arm is enabled when that place's run has passed in the sitting),
sm04-places.json (scripts/sm04_places.py).

**The review (one agent, the store, the page code, the link and the engine)** found two defects, both fixed:
the memory check's area 0x84080000 lies inside the 16 MB pool, so a check after a feed wrote over sample data (a
check that passes now feeds the image again); a data frame's index near 2^32 passed the link's bound (bounded
without the sum now; no sender of ours makes such an index). And one assumption: END's answer comes only after the
+Drive write, which for a large image outlasts the page's three seconds (one END, a wait by size). It found no way
to write outside the sample area of the +Drive, outside the image region, the frame or the pool.

**Checks on the Mac.**

| check | result |
|---|---|
| verify_smp4.py SM4A | PASS: DW01's code blocks unchanged; not armed: outputs bit for bit DW01's, no memory word differs, entry 5 is 0; peeks; calls in all seven places; a pool through the link; a wrapped index refused; each of the three copies armed and played against a float32 model, bit for bit: forward, a part, forward loop, reverse, reverse loop, pitch, TUNE and LEV moving, three slots, a second trigger, SAMP off or past the count, an empty part; the chord's 13 slots DW01's throughout; reset; disarm |
| sm6_unit.py (the mods' real code in the ColdFire emulator against SM4A in sharcvm) | PASS: HELLO 4 and 16 MB; send, region, card ('DWS2'); feed; the knob words raw for a type-5 slot and untouched otherwise; probes; arm of each copy and a note bit for bit the model; disarm; a start from the card alone; SM01's card not read; the memory check passing and feeding again, and failing with a dead address bit |
| test_samples.mjs | 45 of 45 |
| the page in the browser pane with a stand-in for version 4 | the room and the hint for 64 samples, Memory check and Code places shown, Arm disabled until a run passes, Arm and Disarm answered, no console error |
| SM6 in the ColdFire emulator (sm6-page.script, a directory with names put into the snapshot) | the title SAMPLE, seven knobs in the Digitakt's places, each turned: the raw row holds TUNE 64.01, PLAY 1, SAMP 3, STRT 5, LEN 116, LEV 102 (the emulator loses some turns); "Play Mode=RLOOP", "Sample=BLIP-F32-MON" |
| SM04 whole (its 22 mods) in the ColdFire emulator, booted cold, sm6-page.script | it boots, SAMPLE selects, the SYN page is SAMPLE's with its seven knobs, the knobs turn and the raw row holds their values |
| pack_build.py SM04 | 18 checks ok |
| quick brick check | 7 PASS, 0 FAIL, 5 SKIP; the DSP run 393,474 instructions a block (stock 320,281; DW01's own figure applies, the engine is not armed there) |

**Not done of what section 2 listed:** the load reading through the link (no cycle counter read is proven in our
tool chain; the interpreter counts a playing SAMPLE voice as cheaper than an idle FM Tone slot), and the DSP's
side of the fast-link readings (the link port's register addresses were not looked up). The guide asks for the
main processor's side: the Rapid GPIO registers and the pin assignment, which stock's DSP set-up routine writes
(0x400cf618).

**What only the unit can show:** everything section 2's table lists; whether a machine type of 5 seen by every
reader upsets anything on the main processor (the emulator shows the page, MACHINE SEL and the knobs); whether
SAMPLE's knobs appear in the LFO's destination list; sample locks.

**The build:** out/device-tests/features/sm04/01-SM04.syx, its guide TESTS.md beside it.


## 7. On the unit (2026-12-16, the owner's sitting)

The owner: "place C and D both held with 16 voices", "I think all testing passed". The page's log and readings,
with what they mean ([V] checked here against stock or the unit's own answers, [I] inferred):

| item | result |
|---|---|
| scan of memory cleared at boot | clean: 6 ranges, 252 KB, all still zero (16 s) |
| places: the reference, A, B, C, D, E, F | each passed: code intact, 64 calls, every answer right |
| the engine armed in B, C and D in turn | each played SAMPLE; C and D held a 16-note chord on a 12 s sample; no stop, no fault tone |
| a silence after arming B | not a fault: the knobs were at LEN 0 and LEV 0 (read over USB with scripts/sm04_usb.py: engine armed, fault record empty, 77 notes refused for an empty part) [V] |
| silence while a set loads into the DSP | by design: the reset clears the directory and the feed writes it last, so no half-loaded sample plays [V] |
| `usb` | messages up to 16,384 bytes answered; 875.5 KB/s one at a time, 896.5 KB/s eight at a time |
| `cf 0x4461c6b0 1` | 0x02E1A000 = 48,340,992 sectors (23 GiB), the part table's figure; from our area at 0x7C0000 to the end: 40,214,528 sectors, about 19 GiB [V] |
| `card 0x7c0000` | 'DWS2', 2, 3,215,928 words, sum 0xB28C9888: the set the unit reports (6.4 MB) is on the +Drive whole [V] |
| `dsp 0x31070040 1` (the DSP's DDR controller, DMC0_CFG) | 0x622: the size field 6 = 4 Gbit = 512 MB, 16-bit interface and device [I: the field layout from memory of the ADSP-2156x manual, agreeing with a third-party record]; the upper bits stock writes (0x0AF0....) read as zero, very likely not readable [I] |
| `cf 0x8c000000 3 2` (Rapid GPIO direction, data, enable) | 0xFF80, 0x0000, 0xFF81: exactly what stock's set-up 0x400cf618 writes: bits 15-8 data and bit 7 strobe out, bit 0 in [V] |
| `cf 0xec09404f 9 1` (pin assignment) | 0x80 0x75 0x00 0x00 0x55 0x75 0x05 0x00 0x00: the fields 0x400cf618 clears for those pins are clear [V] |

**What it settles.**

- **The engine's home can be the large memory (L2).** Both large-memory copies held the heavy case, so the
  engine family (SAMPLE, MULTI, STRETCH) has room there; the 8 KB fast memory (B) is not needed. [V on the unit,
  by ear; no load figure]
- **USB is not the bottleneck.** About 0.9 MB/s from the computer: 400 MB once in about 7.5 minutes. Eight at a
  time adds little; longer messages are what count (the page still sends 235-byte pieces).
- **The +Drive and the DSP's memory have room for the Digitakt II's 400 MB.** About 19 GiB above our area; the
  DSP's DDR is set up as 512 MB, from 0x80000000.
- **The bottleneck is the ColdFire-to-DSP link at every start** (36 KB/s, the SPI frame's tail).
- **The Digitakt's page link: the ColdFire's half is set up at every start on this unit**, pins and direction
  exactly as the stock sender needs; the ready line (bit 0) reads low: nothing answers. The stock sender
  (0x400cf2dc) waits for ready high with no time limit [V], so a probe must never call it as it is: its own sender
  with a time-out, or a check of the ready line first. Still unknown: whether the board wires these lines to the
  DSP's link port.

**Still to hear from the owner:** whether SAMPLE's knobs show in the LFO's destination list and take parameter
locks; the timing line of the one-minute send and how long the load at start took.
