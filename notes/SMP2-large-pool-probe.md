# SMP2: the large-pool probe (plan, 2026-12-15)

The sample machine's next step after SM01 (notes/SMP1-sample-machine-plan.md): prove on the owner's unit that the
DSP's upper DDR can hold a Digitakt II-sized pool, and measure how fast the page's sender is. The owner agreed to
the probe on 15 Dec 2026. This note is the plan and its cost; nothing is built yet. The fast link and the +Drive
format for a full pool are the step after, not part of this.

Each point is marked VERIFIED (checked here, in our files) or INFERRED.

## 1. What is known

- The DDR controller's setup is in the stock 1.12 DSP image: the word 0x0af00622 at offset 0x2888 of section 7,
  followed by the timing words 0x42118959, 0x50ea1450, 0x0044051e. VERIFIED (bytes found in
  out/FUS1/stock112.s7.bin). dn2mk2's docs/link-research.md names the same values as DMC_CFG and TR0-TR2.
- That DMC_CFG value means a 16-bit, 4 Gbit (512 MB) part, 0x80000000-0x9FFFFFFF. INFERRED (their field decode
  and mine, both from memory of the ADSP-2156x manual; no manual copy checked). Their docs give the board's part
  as a 4 Gbit device.
- Stock names no DDR address above 0x8052fbe0. VERIFIED for immediates (notes/FUS1 section 2, their scan agrees);
  pointers computed at run time are not excluded. INFERRED that nothing stock uses lies above.
- dn2mk2 keeps its pool at 0x84000000 and, since its v0.22, runs a RAM check at power-on before using more than
  128 MB (two 256 KB areas 256 MB apart, patterns written and read back, a few hundred words a block so the reads
  come from the RAM and not the data cache). Their docs; not our measurement. The idea is used here, no code.
- SM01 held on the owner's unit (SMP1 13.2): our voice reads its pool from DDR at 0x80020000 every sample, and
  our code runs in code5 (0x2e4f48-0x2e5db8). Both places are now proven.
- SM01's DSP has almost no code room left in proven places. VERIFIED (out/SM1C build record): code5 10 B free,
  code2 156 B (72 of them the margin before data), code4 92 B, code 44 B, code3 20 B.
- The link's pool index is 16 bits of 32-bit words (smp_link.c): it reaches 256 KB, no further. VERIFIED.
- SM01's sender, by design: the USB part is stop-and-wait SysEx; the feed to the DSP carries 24 bytes a frame,
  each piece waiting for the DSP's answer. No speed was measured on the unit.

## 2. What the probe must show

1. **The RAM is there:** patterns written across 0x84000000-0x9D000000 read back right later, from the RAM, with
   no address answering for another (a smaller part or a wrong size field would alias).
2. **Our voice can play from it:** per-sample reads from the upper DDR (DW04's lesson: a new data place that
   code touches every sample needs its own proof).
3. **The sender's speed:** bytes a second over USB, and bytes a second from the ColdFire into the DSP.

## 3. The plan

**Part A, no flash: the speed, on SM01 as it is.** The Samples page times its two phases and shows them at
"Done" (sent N KB in X s; loaded into the DSP in Y s). The owner fills the pool once and reads two numbers.
A page change only.

**Part B, one probe build (SM02):** SM01 with

- the pool moved to 0x84000000, same size and format as SM01's (a constant; the voice then plays from the upper
  DDR, point 2);
- two additions to the DSP's link: a base address the ColdFire sets (the 16-bit index then counts from it), and a
  command that sums a run of words at an index and answers the sum. With these the ColdFire can write and later
  re-read anywhere in the DDR, a few words a frame;
- the check itself in the ColdFire's mod (sample-store 0.2, where room is plentiful): tagged blocks at
  0x84000000 plus every power of two from 1 MB to 256 MB, and at the top (below 0x9D000000), each larger than
  the data cache; all written first, all re-read after. Started from the page by a button, never at power-on;
  the answer (passed, or which address failed) shown on the page;
- at power-on the stored samples are fed only after nothing has failed; before flashing, the owner removes the
  samples with SM01's own Remove button, so the first start writes nothing to the new place.

**The gate before part B: code room.** The two link additions need about 100-200 B of DSP code (INFERRED, not
compiled) and the proven regions have 10 B where the link lives. First task, offline and short: make room
(the build's size passes on the two SAMPLE files, which SM01 compiled without; then hand-tightening), checked by
verify_smp1.py and verify_smp2.py as before. If the room cannot be made in proven places, stop and report: the
alternative is a probe of a new code place first, which is the owner's call.

**Checks before the unit:** verify_smp1/2 extended (base, sum, the pool at 0x84000000); sm2_unit.py with a DSP
memory that aliases on purpose (the check must fail there, and name the address) and one that does not; the page
with the stand-in; pack checks; the quick brick check. No reviewer: no change to the +Drive format or the mix.

**What the emulators cannot show:** whether the RAM is there, the DDR's latency at those addresses, and the
branch predictor (the guard stays as in SM01).

## 4. A finding for the road to 1.0: code room

The larger engine (multi-sample machines, stretch) cannot fit in the proven L1 places: they are full now. Its code
needs a new home, which under the placement rule needs its own probe. The candidate is L2 above the stock image:
dn2mk2 runs about 140 KB of machine code at 0x200c0000-0x200e4000 on testers' units (their docs), while our own
rule still forbids L2 0x200918c0-0x200c2000 after the crashes of October (notes/FUS1, U10 open). An optional
second probe build (SM03: SM02 plus a small routine of ours run from L2 above 0x200c2000) would settle that in
the same sitting. Kept apart from SM02 so that a failure names its cause.

## 5. Cost

Estimates, in parts of a week's usage, by comparison with SM01's steps (a full unit test build has cost about
25-30 %):

| part | what | estimate |
|---|---|---|
| A | the page's timing | about 1 % |
| B gate | making code room, measured | about 2 % |
| B | SM02: DSP link, ColdFire check, page, checks, pack, quick brick check, test guide | about 8-10 % |
| optional | SM03, the L2 code-place probe | about 3-4 % more |

No long run is needed for any of it: the longest single job is the pack with the quick brick check (minutes).

## 7. Built (2026-12-15, the owner: "Go ahead")

**Part A.** The Samples page shows the two times at "Done" ("Sent N KB in X s (.. KB/s); loaded into the DSP in
Y s (.. KB/s)"); smpimage.js's sendImage returns bytes, sendMs, loadMs and now waits up to ten minutes for the
load. Works on SM01 as it is. Seen with the browser stand-in; no number from the unit yet.

**The gate.** Passed without a new place: with the voice's three diagnostic counters (calls, notes, refused) left
out, the link's two additions fit: code5 holds 3,682 B, 14 B free (out/SM2A build record; layout check clean).

**The DSP (recipe SM2A, -DSMP_BIG; section 7 sha256 15ba19f8...).** The pool at 0x84000000, same size and format.
The link's word index is 32 bits (its high half in the frame's word 28, which was 0) and reaches
0x84000000-0x9D000000; a frame whose count has bit 15 set is a read: the DSP adds the words it finds there to its
sum, as it adds the ones it writes. No command was added and no base address: this differs from section 3's sketch
and is smaller. SM1C still rebuilds to acad925d... (the sources differ only under the define).

**The ColdFire (sample-store 0.2, link record SM4).** PROBE over USB starts the check or asks how it stands.
Eleven areas of 16 KB: the reference 0x8C080000, the same address with each of the bits 20..28 turned over
(0x8C180000, 0x8C280000, 0x8C480000, 0x8C880000, 0x8D080000, 0x8E080000, 0x88080000, 0x84080000, 0x9C080000), and
0x9CFFC000, the last 16 KB below 0x9D000000. Every area is written with words of its own (7,524 frames in all for
both passes), then all are read back; the DSP's sum is compared after every frame, and eight answers in a row that
do not fit end the check as failed, with the address. It runs only on the page's button, not while a transfer or a
feed runs; a failed check holds every later feed until power-off. CLEAR now also has the DSP forget its pool at
once (the new pool is not zeroed at power-on). Different from section 3: at power-on a stored image is fed as on
SM01 (the mod keeps no record of a failed check across power-off); the owner removes the samples on SM01 before
flashing, so SM02's first start writes nothing there.

**Why those addresses.** A dead address bit makes the reference and its partner one place; both are written, the
reference first, so its read-back fails. With one dead bit none of the eleven lands in the stock program's own
DDR (below 0x80530000). Two dead bits together (a 64 MB part) could; dn2mk2's docs report pools up to 128 MB
running on units from 0x84000000, which rules that out (their docs, not our measurement).

**Do the reads come from the RAM?** INFERRED, not shown. The data cache's size and setting on this DSP were not
looked up. The check writes 176 KB in all before it reads any of it back, each area waits about half the check's
time between its write and its read, and meanwhile the stock effects walk megabytes of their own DDR lines. A cache
that still held all eleven areas after that would have to be larger than all of it. dn2mk2's check rests on the
same argument (their docs). The guide asks for one run with a pattern playing as well.

**The page.** A "Memory check" section, shown only when the unit answers HELLO with version 2: a button, a bar, and
the result line (passed with the frame count and time, or FAILED with the address and both sums).

**Checks on the Mac.**

- verify_smp1.py SM2A: PASS (identity bit-exact with DW01 without a SAMPLE track, 0 memory words differ, the pool
  piece at 0x84000000 included; the voice plays exactly from the new pool; steps, select, chord, retrigger, empty
  pool; the predictor guard's two writes).
- verify_smp2.py SM2A: PASS (DW01's code blocks unchanged; load, faults, play, reset, mixed with compressor tails;
  far: 12 words written near 0x9CFFC000 through the link, read back by a read frame, and a word changed behind the
  DSP's back shows in the sum).
- test_samples.mjs: 25 of 25 (the times; checkMemory against a model: passed, failed with address and sums, a lost
  start answer, a unit without the command, a busy unit).
- The page in the browser pane with a stand-in: the section hidden for version 1, shown for 2; a passing and a
  failing check; Remove's new line; no console errors.
- pack_build.py SM02: every check ok. Quick brick check: 7 PASS, 0 FAIL, 5 SKIP (quick mode skips the emulated
  boot).
- sm4_unit.py (sample-store 0.2's real code against the real SM2A image, a memory with a dead address bit
  included): PASS on the final code. All of sm2_unit.py's cases with the pool at 0x84000000; a good memory: the
  check passes, 7,524 frames answered, the eleven areas hold their words, the pool as fed and played exactly, a
  feed after it DONE; a dead address bit (28, 24, 20, 26, at reply delays 2, 0, 3, 1): FAIL at 0x8C080000 while
  reading back, and an image sent after it is not fed; every third frame lost: PASS; PROBE during a feed: refused;
  CLEAR: the DSP's magic 0 after 4 frames, the voice silent; a silent DSP: nothing written to the tail, SILENT
  after 784 frames. (The first run, before the eight-in-a-row rule, failed one case through the test's own loop.)

- SM02 in the ColdFire emulator (booted cold, then scripts/sm1-select.script with the audio clock): it boots,
  SAMPLE selects, the sound's type is 5, the held note's voice slot carries type 5 (command word 3). As SM01's.

**What only the unit can show:** whether the RAM is there, the DDR's latency at those addresses under our voice,
the speed of both phases, and everything SM01 already left to the unit.

**The build:** out/device-tests/features/sm02/01-SM02.syx, sha256 bc5bb95b541743c1a414e2699f7c3a254b8bef5d16cf74c44b5dd8e2b51545fb; its guide TESTS.md beside it.

## 8. SM03, the code-place probe (2026-12-16; the owner: "do 1, 2, 3 now", testing rounds as leaps)

Section 4's optional build, made larger so that one flash answers more.

**What was known before.** CP2F's scanner (October) found the memory of 0x315f8c-0x318000 and 0x2e7000-0x2e8000
intact on the unit; CMP2's knob code had stopped the DSP in the first of them, which the branch-predictor finding
of 12-09 explains without blaming the place (notes/T6.3-cmp2f.md, the memory note on the predictor). L2 above the
stock image has never held anything of ours; dn2mk2 runs code at 0x200c0000-0x200e4000 on testers' units (their
docs).

**The DSP (recipe SM3A, section 7 sha256 91d99e57...).** DW01's, with:

- the link's two new frames: a peek (the sum of up to 12 words at any address) and a call (a routine by its code
  address, with an argument; its result added to the sum). With them the sample voice no longer fits code5 (308 B
  over), so SM3A has no voice and leaves the machine lookup as stock: a SAMPLE track sounds as FM Tone;
- smp_place.c, 292 B, linked into six places and, as the reference, into code5: L1 block 1 at 0x2e7000, L1 block 2
  at 0x315f90, L2 at 0x20088400, 0x200c2000, 0x200e4000 and 0x200f7c00. Nothing calls into a place unless a call
  frame names it. The routine: 256 turns of a loop with a branch taken about once in sixteen, a call inside the
  place, integer and float work; it returns a value the page can compute itself;
- marks: 269,720 B of candidate memory zero-filled at boot (the rest of 0x2e7000-0x2e8000 and 0x315f90-0x318000,
  0x20088400-0x20091800, 0x200c2000-0x200f8000). The build refuses if a stock block loads into a mark or a place;
- build.py: keys spots, spots_c and marks (generic), the keep-out rule for 0x315f8c-0x318000 lifted for this
  recipe only.

**The ColdFire (sample-store 0.3, link record SM5).** X over USB relays a peek, a call or a scan (a range read 12
words a frame, ending at the first words that are not zero); an answer is taken when two frames in a row show it.
Three readers besides: SINK (any message; its length and byte sum come back), CFPEEK (up to 48 bytes of the
ColdFire's memory), CARD (one +Drive sector, read only). Which addresses are read and which routines are called
is the page's business: the mod judges nothing. **A test build for the owner's unit only: a call frame runs code
at an address a USB message names.**

**The page.** A "Code places" section for version 3: Scan, a Run button for the reference and each place (the
place's code is read back and compared first, then called 64 times), and a line for the readers: `usb` (the
longest message answered, the rate one at a time and eight at a time), `dsp`, `cf`, `card`. The places and marks
come from tools/patcher/web/sm03-places.json (scripts/sm03_places.py, from the build record).

**Checks on the Mac.**

- verify_smp3.py SM3A: PASS (DW01's code blocks unchanged; identity bit-exact, 0 memory words differ, marks zero;
  peeks at L1, L2 and DDR addresses; all seven copies return the model's values for five arguments; the pool
  still loads; the predictor guard in the stub).
- sm5_unit.py (sample-store 0.3's real code against the real SM3A image): PASS (peeks; every place called through
  X; all six marks scanned clean, 5,623 frames; a planted word found at its 12 words' address; refused requests;
  busy; a silent DSP; SINK, CFPEEK and CARD return what is there and write nothing).
- test_samples.mjs: 35 of 35 (placeValue against the Python model that sharcvm confirmed; checkPlace, scanMarks
  and xdo against a model unit).
- The page in the browser pane with a stand-in: clean scan, a passing place, a place that stops the DSP, changed
  code, a written mark; no console errors.
- pack_build.py SM03: every check ok. Quick brick check: 7 PASS, 0 FAIL, 5 SKIP; "no load block writes into an
  L1/L2 cache range the start-up enables", "every load block lands in a known region".
- sm4_unit.py with sample-store 0.3 and the DSP SM2A (a regression: 0.2's memory check in 0.3's code): every
  case as before (the run's verdict line said FAIL only because the test still expected HELLO's version 2;
  corrected).
- SM03 in the ColdFire emulator (booted cold, then scripts/sm1-select.script with the audio clock): it boots,
  SAMPLE selects, the sound's type is 5, the frame's voice slot carries type 5. As SM01's.

**What only the unit can show:** whether code runs in each place on the chip, whether anything writes into the
marked memory, and the numbers of the `usb` line.

**The build:** out/device-tests/features/sm03/01-SM03.syx, sha256
696c620e2e17817ec0dc1be4f5bdca4f4d55bce68af4a3e675ceaacda317bf67; its guide TESTS.md beside it.

## 6. For the owner to settle

- Go ahead with A and B (about 11-13 % of a week)?
- SM03, the L2 code probe, in the same sitting or later?
