# MR04: a new MRB for 0.6.1, design and prototype

27 Dec 2026. The owner: MRB is "tinny on many configurations"; then "i want a bigger rework actually. before 1.0 we dont need to care about changing the sounds of kits!" and "i want a big reverb change IN 0.6.1 haha. i'm not done with that version
anyways." **State (29 Dec): released in 0.7.0 (DW70) as ROOM, HALL and SPRING:** `fx/mrb2.c`, its loops by hand in `tools/dspsplice/src/mrb2_*.s`, the recipe RC9G, with MULTI MS5A. The test builds that stopped or crackled on the way, and the cause, are sections 8 to 16. Marks: **[verified]** = run here; **[inferred]** = reasoned; **[unit]** = only the Digitone can show it.

Files, all in `out/morph/tone/` (git-ignored): `mrb2_proto.c` (the design; `proto ir` / `proto wav`, knobs, then `key=value` to change a number), `met.c` (the measures), `tune*.py`, `page.py`. The six-number change to today's MRB (notes/MR02, last section, "T2") is
dropped: the rework replaces it.

## 1. Why today's MRB sounds tinny

notes/MR02, last section: a low cut built into the room and spring characters, and four delay lines at 24 kHz where Elektron's reverb has eight at 48 kHz. The owner's Beads original (`fx/morph.c`, eight lines) is as even as Elektron's in its hall, but its small room rings like MRB's [verified].

## 2. The design

The page and the knobs stay: PRE, DEC, CHAR (room, hall, spring), SIZE, HPF, TONE.

- **Eight lines at 48 kHz**, stereo in (today: four, 24 kHz, mono in). Mixed by the original's three levels of rotations.
- **Input:** high-pass (20 Hz unless HPF is up; spring 45 Hz), the character's low-pass, four diffusers a side, *then* the pre-delay: the early reflections and the tank read a smeared signal, so the reverb starts as a wash and not as separate echoes.
- **Early reflections:** eight taps in all, four from each side, each heard in both outputs, more in its own.
- **In the lines:** 0 to 3 carry the spring's dispersion (24 stretched allpasses, as in the original; a plain delay away from the spring), 4 to 7 one allpass each (4.7 to 15 ms x SIZE).
- **Decay in three bands:** the lows ring 1.4 times as long as the mids in the hall, 1.3 in the room, 1.05 in the spring (shelf at 220 Hz); the highs by TONE.
- **SIZE** from 0.41 to 1.6 times (today from 0.25): the smallest rooms ring less.
- **More movement:** 0.55 ms in room and hall (today 0.08 and 0.45).

## 3. Measured [verified, impulse responses, TONE 70]

Density: 1 = noise-like. Flutter: the strongest repeat in the tail, 0 is best. Roughness: spread of the spectrum in 2 Hz steps, 125 Hz to 1 kHz / 1.4 to 5.6 kHz, dB, low is smooth. Levels in dB against 1 kHz.

| setting | | density at 30 ms | flutter | roughness | 63 / 125 Hz | 4 / 8 kHz |
|---|---|---|---|---|---|---|
| CHAR 0, SIZE 20, DEC 40 | now | 0.84 | 0.37 | 6.5 / 6.5 | -3.5 / -3.4 | -4.3 / -13.9 |
| | new | 1.01 | 0.15 | 4.9 / 4.6 | 1.7 / 0.4 | -2.3 / -6.8 |
| CHAR 0, SIZE 64, DEC 64 | now | 0.43 | 0.43 | 7.0 / 5.5 | -6.9 / -0.6 | -4.8 / -13.8 |
| | new | 0.74 | 0.13 | 4.5 / 3.8 | 2.4 / 0.9 | -2.0 / -7.4 |
| CHAR 64, SIZE 20, DEC 40 | now | 0.83 | 0.47 | 6.3 / 5.5 | -1.5 / -1.5 | -5.0 / -15.9 |
| | new | 0.70 | 0.19 | 4.7 / 4.4 | 1.1 / 1.4 | -2.1 / -6.6 |
| CHAR 64, SIZE 64, DEC 64 | now | 0.38 | 0.54 | 6.3 / 4.6 | -3.3 / 1.3 | -4.8 / -13.8 |
| | new | 0.89 | 0.21 | 4.6 / 3.6 | 0.6 / 0.7 | -2.9 / -7.9 |
| CHAR 64, SIZE 127, DEC 90 | now | 0.98 | 0.24 | 4.6 / 3.5 | -0.2 / -0.3 | -5.6 / -16.6 |
| | new | 0.74 | 0.10 | 3.1 / 2.7 | 0.2 / 0.9 | -2.5 / -7.3 |
| CHAR 127, SIZE 64, DEC 64 | now | 0.46 | 0.43 | 5.5 / 5.4 | -9.2 / -3.6 | -9.7 / -31.0 |
| | new | 0.70 | 0.23 | 4.5 / 4.1 | -1.9 / -1.0 | -5.0 / -17.7 |
| Elektron's, DEC 64, LPF 100 | | 1.04 | 0.27 | 4.3 / 4.1 | -0.4 / 0.5 | -4.0 / -9.6 |

A fuller version (16 early taps, an allpass in all eight lines) measured the same within the spread and reads about 45 more lines of memory a block, so it is not used.

## 4. Can it run on the Digitone?

- **Memory:** 297 KB with every ring at its exact length, of the 328 KB free up to SfSlot (0x80050000), MrbSlot's place today [verified by adding up; the control state is small].
- **Code:** it has to be written by hand; the compiler would need five to seven times Elektron's instructions (notes/MR01). Today's MRB and its glue take **24,082 bytes** in c1 to c4, and the new one has to fit in those same places. Our hand-written loops so
  far are far denser than selcc's, so I expect it to fit with room to spare [inferred].
- **Instructions:** counted by operations, about 12k a block for the sound path and 2k for the control, against 19.0k today and 14.6k for Elektron's [inferred; sharcvm will give the number].
- **Memory traffic:** about 72 lines of 16 floats a block, plus the diffusers and the dispersion's state, which should stay in the cache or go to a faster place. Elektron's reverb comes to about the same by its structure (notes/T3.4), today's MRB to about half [inferred]. What
  that costs is **[unit]**: a twin build with the load messages has to be read before a release.

## 5. Three reverbs on a switch, and a real spring (27 Dec, later)

The owner after `listen-new.html`: "love most of the sounds except the spring which doesnt sound like a spring. would it help you if the char control was discrete, as a 3-way switch? the morphing itself doesnt really matter so much and mrb could mean multi-reverb instead".

**So:** CHAR is a switch, ROOM / HALL / SPRING, and MRB stands for multi-reverb. **Room and hall are settled** as in section 2 (the owner likes them). The spring is a reverb of its own.

What the switch gives:
- Only the chosen reverb runs, so each may use the whole load budget. Room and hall lose the spring's 96 dispersion stages (I counted about 5k instructions a block for them) and stay one routine with two tables; the spring is a second routine [inferred].
- Turning the switch: fade out, clear the state over some blocks (297 KB is too much for one), start the other. The tail is cut; the three share the memory.
- Kits: values 0 to 42 room, 43 to 84 hall, 85 to 127 spring; a kit's default of 64 is the hall. The label and the value texts are main-OS work in morph-names (as drive-type does TUBE / FOLD).
- SIZE on the spring is its tension: short and taut to long and slack (October's MODE did the same). PRE, DEC, HPF and TONE stay.

**Why the first one did not sound like a spring** [verified, `springs-october-tank-before.png`]: eight mixed lines turn a click into noise within about 150 ms. In a spring every return is still one curved chirp, longer each time.

**Candidates**, `out/morph/tone/listen-springs.html` (single hits, drums, a pad; same loudness, decay about 2.5 s):

| | what | settings |
|---|---|---|
| A | SPNG v2, October's spring (`fx/spring.c`, notes/T5.5; the owner then: "your spring algo sounds amazing too") | MODE 64 |
| B | the same, slack and deep | MODE 112 |
| C | **the tank** (`tank.c`): three loops, each with 100 stretched allpasses that bend the chirp towards 4 kHz, as measured springs do (Abel et al. 2006, Valimaki et al. 2010; own code); returns at half and whole trips, a slow random wobble, a 10-degree cross-feed | a 0.62, SIZE 50 |
| D | the tank, longer and splashier: 120 stages towards 4.8 kHz, more cross-feed, a soft echo between the returns | a 0.60, SIZE 70 |

The tank is stable at both ends of DEC, SIZE and HPF [verified, five settings]. On the DSP it would run at 24 kHz with 300 or 360 stages a sample in all; by operations about 10k to 13k instructions a block with four springs in two SIMD pairs, less with two [inferred].
October's spring stopped the DSP on the unit (notes/SP02, sections 6 to 8, cause never found). In December the branch predictor was found to send rarely-run code astray; the new code gets that guard, and it is written by hand, not by selcc. Whether that was October's cause is not known.

## 6. Written for the sound processor (27 Dec)

The owner, on the four springs: "A if it's dsp-cheap". It is the cheapest: **A, October's SPNG v2, with SIZE as its MODE.**

- `fx/mrb2.c`, `fx/mrb2.h`: the control in C, and every loop over samples twice: in C (the Mac, the reference) and by hand in `tools/dspsplice/src/mrb2_loops.s` (23 loops). `tools/dspsplice/src/mrb2_glue.c` joins it to the reverb slot under the old names, so the
  hook stubs and the branch predictor guard are unchanged. Recipe **RC9A** = RC8A with it.
- **The spring is October's, sample for sample** [verified: seven settings, 384,000 samples each, against `fx/spring.c` with its own knob laws and without its rounding to 0 below 1e-15]. In MRB it has the others' PRE (120 ms) and DEC, TONE is fully open from 70 up, WDTH is 96, no
  DIRT, and its level is 1 dB lower to sit beside room and hall.
- **Room and hall** measure as the prototype the owner liked (T60, evenness, levels within 0.5 dB up to 8 kHz). The early taps and the pre-delay land on whole samples; TONE starts at 2.5 instead of 3 kHz to make up for the blur that this took away.
- **The switch:** CHAR 0, 1, 2; a kit's old 3 to 127 is read as the nearest (3..42 room, 43..84 hall, 85..127 spring). Eight blocks of fade, 35 blocks of clearing, then the new one from silence: 29 ms.

**Cost** [verified, sharcvm, instructions a block]:

| | still | knobs moving, most |
|---|---:|---:|
| Elektron's reverb | 14,563 | |
| MRB until now | 19,016 | 20,900 |
| room, hall | **16,500** | 19,100 |
| spring | **7,900** (October's, compiled: 22,108) | 9,700 |

One block of 26,400 when the switch has cleared (2 % of a block's cycles once). Code: 22.7 KB with the shared helpers, in MRB's old places, 1.3 KB of code2 left. State 290,716 bytes.

**Checks** [verified]: `tools/sharcvm/tests/mrb2check.py`, 40 cases of 1.5 s, SHARC = Mac bit for bit; the encoding audit without findings (the loops had to be changed to forms Elektron's image has); `tools/dspsplice/verify_mrb2.py RC9A` on the whole image, 21 checks: every reverb
output sample the Mac's, with knobs ramping, jumping and the switch turning; the mix, chorus and delay of RC8A bit for bit with the reverb's VOL at 0; stores only where they belong; silence and the FX-kill state clean.
- **A fault the image check found:** the reverb's memory begins at 0x80000018, and a signed comparison of two addresses went wrong across 0x80000000: room and hall read outside their memory. The separate test ran at 0x80100000 and could not see it; it runs at the unit's address now.

**Main OS:** morph-names 0.2 (`scripts/mr03_make_mod.py`, `scripts/mn2_build.py`): CHAR's row goes 0 to 2, default HALL, with the words ROOM, HALL, SPRING and a small picture of each. RV01 cold-started in the emulator with a filled +Drive (`scripts/sme_boot.py`), the page walked (`scripts/rv01-char.script`, out/RV01/emu/char) [verified]: a kit with the old 64 opens as HALL; its
first turn is clamped to the new maximum, SPRING, then the knob steps 2, 1, 0.

## 7. What is left

1. **RV02** (RV01 mended, section 8), the test build with the load messages: the owner plays it and the load is read [unit].
2. Changes, if any; then DW08's next file without the messages, the full brick check (12 of 12), and the README, the patcher's text and screens, and the release notes (MRB is a multi-reverb; the tail no longer stops at 11 kHz; CHAR is a switch).

## 8. DW09 stopped at start-up: a rule of the chip (27 Dec, night)

**Corrected on 28 Dec: RV02, with all of this mended, stopped in the same place. The broken rule was real, but it was not the whole cause (section 9).**

DW09 (the sampler session's joined file, section 7 7beb0757..., the same as RV01's) gave no sound on the unit and fewer than 150 frame interrupts. 02-DW08, the same without MRB 2, plays. **Cause, as far as it can be known without a fault record:** the reverb's loops.
- **The rule** (PRM 4-42): the last 11 instructions of a hardware loop are 48-bit. selas widens them, but in nested loops only up to the inner loop's end: the rest of the outer loop came out as 16- and 32-bit instructions. `tools/dspsplice/legal.py`: **13 of 73 loops** broke it, among
  them `mvk_zero`, which clears the reverb's memory in the effect init, before any audio [verified]. sharcvm runs such code as if nothing were wrong. The checker has been here since 6 Nov (notes/SP02 section 7); I did not run it.
- **Mended:** what follows an inner loop is written in forms that are always 48-bit; `mvk_zero` and `mvk_adv` are single loops. RC9A now: 72 loops, no problem; the audit without findings; bit for bit as before (40 cases), the whole image (21 checks), the sampler and drive (12 parts).
- **Two more of my slips, not shown to be causes, mended too:** code region c1 ended 16 bytes before the compressor's state (now 90; the rule says 72); and the reverb's init ran without the branch predictor guard (now `mrb2_guard.s`).
- **Open [unit]:** the state reaches from 0x80000018 to 0x80046fb4. MRB's own ran up to 0x8001983c, and SM01's sample pool from 0x80020000 to 0x80058000 (read by its voices, written by its link), so nearly all of it has been used by our code before, but not as state that is read and written in every
  block. By the project's rule that asks for a probe: **RV02 is that probe**, not a release candidate.
- `scripts/pack_build.py` now runs legal.py and refuses to write a file whose DSP fails it. The failed engine's sources are in out/RC9A/failed-2026-12-27/.

## 9. RV02 stops too: not only the loops (28 Dec)

The owner: "crashes, stays at reading the +drive, sequencer doesnt want to start." Read over USB while it stood there:
- **Not one frame ever came from the sound engine** (`frame_count` 0x47e259c4 = 0, twice), the reply page at 0x80001a20 is all zero, so no fault record either. The main OS runs and waits [verified]. `main` runs the effect init (0x1ca804) before it opens audio (0x1ca814) and the link
  (0x1ca822), so the core stops in the effect init or never gets there [inferred]. A stop there cannot show anything: no tone, no record.
- **Ruled out offline:** the system stack (448 of 2,032 bytes in every engine), the boot stream (the same blocks, a little smaller), a timeout in the main OS's loader (there is none), the encodings, the chip's documented rules, reads ahead into memory that is not there (the same three as in RC8A), the place of the state
  (Elektron's own reverb keeps its state from 0x80000018 to 0x8005912c).

**What was wrong with RC9A as an experiment:** it was not "RC8A with another reverb". The pass that shortens code (`peephole.py`) works out over the whole program which registers are in use; mrb2.c calls the shared helpers differently, so the flanger, its glue and the compressor came out slightly different and **moved**.
New tool `tools/dspsplice/startcode.py NAME REF` runs the effect init of both and lists what is not at the same address with the same bytes: **2,118 instructions** in RC9A, 1,078 of them the new reverb's init, 728 the compressor's, 310 the flanger's [verified]. December's crashes (T002 to T007) were of this kind: code that runs rarely and
fails at some addresses, because of the branch predictor. Start-up code runs once and without the guard. That made it the likeliest cause; it was **not shown**. **RV03 showed that it was not the cause (section 10).**

**RC9B** (recipe in build.py; section 7 002f22aaf904...):
- **Nothing but the reverb changes.** Every other function has RC8A's bytes at RC8A's address: the pass runs over RC8A's program (key `peephole_like`), and code region 2 is filled up to where RC8A's tail begins (`mrb2_pad.s`, keys `pad` and `pins`). `verify_mrb2.py`, part `pins`, compares the finished memory images; the same check on RC9A finds 170 places.
- **The reverb does nothing in the effect init.** The first audio block sets it up, its memory is cleared 2,048 words a block (23 ms at power-on), then it starts: the same path as after a turn of CHAR, with the branch predictor off and a fault visible. startcode.py: **9 instructions** are left, the call's target and an empty routine.
- **It leaves marks** of how far it got in three words of the reply that nobody else writes or reads (+4 the place, +8 the clearing, +12 finished blocks; -DMB2_CRUMB). They stay readable over USB after a stop inside a block. They cost about 100 instructions a block and stay in the release, so that the engine that was played is the
  one that ships.
- One loop (`mvk_place`) keeps nothing but addresses in the register it loads its pointer from: the read-ahead checker of November (`out/spring-stop-investigation/chip/specprobe.py`) found 483 reads ahead into missing memory in 9 blocks, now none (MRB until now: 325).
- Checks: the loops 40 of 40 bit for bit; the image 22 of 22 (`verify_mrb2.py`, with the new part `pins`); the sampler and drive 12 of 12; the encoding audit without findings; legal.py 72 loops, ok; the quick brick check on RV03 7 PASS, 0 FAIL, 5 SKIP; RV03's main OS is RV02's byte for byte [verified].
  **A slip found on the way:** `verify_join.py` counted every answer of its part `smp` as a pass, FAIL too. For RC9A and at first for RC9B it had said FAIL: it holds the memory against an engine with the old MRB, and the new one's own state differs. Harmless (no word outside the reverb's state and marks differs), but nobody saw it. Both files mended: the
  reverb's state is left out when the reverb is another, and FAIL is a failure

**RV03** = 02-DW08 with RC9B, morph-names 0.2 and the test messages. What its start will show:

| on the unit | what it means | next |
|---|---|---|
| it plays | the stop was in the start-up code | this engine goes into 0.6.1's file |
| silent again, no frames | neither moved code nor the reverb's init | what is left is loading: the constants at 0x80058000 and the stream itself |
| it plays, then stops | the marks name the routine | mend that routine |

`scripts/pack_build.py` refuses RC9A from now on. Its sources: out/RC9A/failed-2026-12-27/ and failed-2026-12-28/.

## 10. RV03 starts, and names the place (28 Dec)

On the unit at 00:39, the owner: "buggy beep". The engine starts, audio opens, 1,500 frames a second come (32,122 of them 20 s after the start) [verified]. The core stopped in the reverb's **first** block, at mark 0x10 (writing silence into its outputs), no block finished, with a fault record:
**code 0x501, an illegal instruction, address 0x18a85a** [verified, read over USB].
- **The address** lies inside `mvk_zero`, in the middle of the 32-bit return at 0x18a859, three 16-bit steps after 0x18a857, where the code goes on when the loop is over (0x18a854 is its last instruction). Every instruction there has the same bytes as in Elektron's code. So the chip is one step off right after the loop [inferred].
- **All three builds that stopped have it in common:** the first hand-written loop to run is a counter loop of **four instructions of type 0** (DW09 as the inner of two, RV02 and RV03 as the only one). No engine that ever played on the unit has one: 3 instructions in the stereo filter's loops, 8 in RV03's own glue just before the stop, 12 and more
  elsewhere [verified].
- **Type 0** (E2-active) and **type 1** (F1-active) are bit 23 of the DO instruction: when the chip checks the count. The manual (PRM 4-33, 4-37) says the assembler sets type 1 for every loop without a jump, call or IDLE in its last eleven instructions. **In Elektron's image that holds without exception:** 230 loops of type 1, none with a jump there
  (12 of them hold an inner loop there); 57 of type 0, each with a jump or call [verified]. **selas writes type 0 always.** The manual's table of loop costs also names loops of 1, 2 and 4 instructions as a case of their own (4-41).
- What exactly the chip does wrong with such a loop is in no document I have. That type 0 is the cause is **inferred** until RV04 runs.
- **The owner asked: "predictor thing again maybe?"** Not the same: the predictor is off while the reverb runs, the stop is at a fixed place with an illegal instruction, and the glue's loop of 8 ran in the same state.

**RC9C** (section 7 734055f81982...) = RC9B with the type bit set in the 39 loops of `mrb2_loops.s` (build.py, key `fast_loops`, by the manual's own rule) and 12 more marks. My nested loops have counterparts of nearly the same shape in Elektron's code (outer length, distance to the inner, inner length, distance to the end).
- **`legal.py` has a new rule:** a short loop without a change of flow must be of type 1, unless its length has run on the unit as type 0 (3 and 8). RC6A, RC7A and RC8A pass; RC9B has 14 such loops, **ST1A (TT01, the time stretch, never flashed) has 7**, two of 2 and one of 4 instructions among them.
- Checks: exactly 39 bits differ in the loops' object file; the loops 40 of 40 bit for bit; the image 22 of 22 (`pins` included); the sampler and drive 12 of 12; start-up code 9 instructions; the audit without findings; legal.py 72 loops, ok; no read ahead into missing memory; the quick brick check on RV04 7 PASS, 0 FAIL, 5 SKIP; its main OS is RV03's byte for byte [verified]. None of this models the loop type

**RV04** = RV03 with RC9C.

## 11. RV04: the loops run, and a second stop (28 Dec)

On the unit at 00:56: **39 blocks of the reverb finished** (35 that clear its memory, four of real reverb, with every loop of room and hall in them), then the same alarm: code 0x501 at **0x187fa2**, mark 0x2c [verified]. So the loop type of section 10 was a real fault: 105 runs of the loop that had stopped RV03 at its first.
- **The new place** is ordinary compiled code at the end of `mrb2_process`, three instructions after a jump. It had run 39 times. By sharcvm block 40 runs the same instructions as block 38 [verified]. So it is a matter of timing, not of the path.
- **What the address means:** in both stops it is the last 16-bit step of a 32-bit instruction that is itself legal. The alarm (ILOPI) comes from what the chip reads ahead: dn2_firmware_explore measured on a Digitone II that it is raised about 38 steps before the bad instruction is reached (their waverider-dsp-compare.md, section 11; read for
  the fact only). So neither stop need be at a bad instruction.
- **Looked for and not found:** anybody else writing into the reverb's memory; an index and its offset in different memory regions; short or illegal bytes between functions or after the regions' ends; the return address loaded right before the return (Elektron does it 238 times); the sister chips' error 20000083 (speculative reads with a stale
  register; the forum case of an ADSP-SC589 with loops on SDRAM, "An illegal instruction has been detected", is this one): Elektron's compiler writes that pattern 95 times, so it does not work round it for this chip. The newest list for the 2156x, revision J (29 Jan 2026), read in the app's browser: 21 entries, none about loops, the predictor or this alarm, and 20000083 is not among them. New since F: 20000105, 117, 123, 124, 128, 129, 134 (converter, DDR set-up, boot, accelerator interrupts, one-time memory).
- **What could make it a matter of timing:** an interrupt. The audio and link interrupts (SECI) and the 1 kHz tick land in the reverb every few blocks. Why they would harm this reverb and not the last one is **open**.

**RC9D** (section 7 e49a23647982...; `tools/dspsplice/src/mrb2_irq.s`), for a test build:
- **The interrupts wait** while the reverb runs (IMASK bits 5 and up cleared and put back). With PRE at 126 or 127 they come through, so that both can be tried without a new flash.
- **The alarm is survived:** in place of Elektron's handler ours writes down the address, where it goes back to, the mark and the block, clears the chip's record and returns. The first eight and the last are kept (L1 0x2e5d50), the last one also goes into the reply. More than 4,096 in one block: on to Elektron's handler and the tone, as before.
- It can be read over USB, while the engine runs and after a stop.
- Checks: the handler alone in sharcvm: 12 alarms, every register kept, the log right, a storm goes on to Elektron's handler; the image 22 of 22; the sampler and drive 12 of 12; the loops 40 of 40; start-up code 9 instructions; legal.py ok; the audit names two opcodes that Elektron's image never uses, `R0 = IMASK` and `IMASK = R0` (both in the manual; IMASKP is read the same way there); the quick brick check on RV05 7 PASS, 0 FAIL, 5 SKIP; its main OS is RV04's byte for byte [verified]. sharcvm raises no interrupt, so the alarm's way in and out is **for the unit to show**

**RV05** = RV04 with RC9D.

| on the unit | what it means |
|---|---|
| it plays, no alarm logged | interrupts were the trigger; PRE at 127 shows it, with the log |
| it plays, alarms logged | the alarm comes from reading ahead and does no harm; the log has the places |
| it stops | not the interrupts: the reply has the address and where it went back to |

## 12. RV05: the engine lives, and the log gives the cause (28 Dec)

On the unit at 01:29: **it runs.** The engine answers over USB; the reverb finishes 1,500 blocks a second (16,515 after 11 s). The log: 797 alarms by then, from **two places only**, strictly in turn, though the interrupts were held back [verified, read over USB]:
- **A**, first in block 40 as in RV04: address 0x187d42, five steps behind the target of an unconditional JUMP at 0x187c7f; it "went back" to 0x187c8d, which is **behind that JUMP on the path not taken**. Bit 24 of the record is set, and the manual says of that case that a simple RTI does not ensure correct functioning. The reverb lands in its clearing stage each time:
  35 blocks of clearing, 5 of sound, and over again (stage 9 in 86 % of 1,011 samples).
- **B**, once a cycle from the second cycle on, inside `mvk_place` (0x18a4bb, back to 0x18a4b5).
- **Not the interrupts** (they waited), **not damaged code** (408 words of it read back from the running chip: none differs).

**The first reading of it [inferred; half right, see below]:** a write to external memory (DDR) that **misses the DM cache**, with a jump right behind it. Place A is `s->clr = 0;` (DDR, 0x8000005c) and the JUMP after it.
- The reverb's accesses, block by block, through a model of the cache (two ways, 64-byte lines): with **16 KB** that write hits in the first four blocks after a start and **misses for the first time in the fifth**. With 32, 64 and 128 KB it never misses. 16 KB from 0x2ec000 is what brickcheck reads in Elektron's set-up code, and 0x2e8000-0x2ec000 is all zero on the running unit [verified].
- In 45 blocks it is the **only** write in the whole reverb that misses and has a jump, call or return within 8 instructions behind it (counted with the first form of `tools/dspsplice/missflow.py`). For CHAR = SPRING there is none, for ROOM the same one.
- The old reverb has two at distance 4 and 5, one of them in `mrb_set`, where December's crashes happened (T002 to T007), and DW04's filter kept its state in DDR when it stopped (8 Dec). Both may be the same thing.
- RV03's loop of type 0 fits too: at its end the chip has already started the next round's writes, and the fourth of them is on a new line. That is why the type mattered.

**Checked on SPRING the same night: the prediction (no alarm there) was wrong.** 98 alarms in 3 s (4,542 blocks), about 33 a second: some 40 % at place A, the rest in `msk_rd` (0x18ab03, back to 0x18aafd), at a read of the spring's low-pass buffer and without bit 24. A sharper idea, a line thrown out of the cache a moment before, did not fit the log either. The exact trigger is **not known** [unit]. **What holds for every alarm: it is at an access to the reverb's working data in DDR, never at a delay line**, though the delay lines are more than nine in ten of its accesses there [verified in the log].

**What it did to the sound:** the owner on SPRING: "not sounding good at all". Place A throws the reverb into its clearing stage about 13 times a second. Rendered on the Mac at their knobs with that rate of wipes, the spring is 6 to 7 dB quieter and has no tail 100 ms after a hit; undisturbed it rings for about a second [verified]. The algorithm is October's, sample for sample, so nothing was changed in it.

**What follows:** the reverb's working data (6,300 bytes: pointers, filter states) belongs in L1, where a write cannot miss; only the delay lines stay in DDR, touched by loops alone. L1 0x2e6fdc-0x2ec000 is free: all zero on the running unit, unchanged over 20 s, named nowhere in Elektron's code or data [verified].

## 13. RC9E and RV06: the working data in fast memory (28 Dec)

**The change:** `Mrb2Slot` (6,304 bytes: knobs, pointers, filter states, work buffers) lies at **L1 0x2e7000**; `Mrb2.mem` is a pointer to the rings, which stay in the stock reverb's DDR state (0x80000040, 284,416 bytes). The constant tables (668 bytes) are linked for L1 0x2e8a00, loaded at 0x80058000 as before and copied once in the first block (build.py keys `dmda_ddr`, `ddata_load`; `mvk_fill`). Every hand-written loop that touches a ring now has at least six instructions between its last access and the return. The alarm is still logged and survived; the interrupts come through by default (PRE at 126 and up holds them back: RV05 the other way round).

**The new place** [verified]: 0x2e7000-0x2e8000 was probed in December (SM04: code ran there, its marks stayed clean); above it, the manual gives SHL1C_CFG's size field 0 as 128 Kbit (table 33-2), 16 KB from 0x2ec000, and Elektron's start-up writes 0 there. On the running unit 0x2e6fdc-0x2ec000 was all zero.

**A check for the rule**, `tools/dspsplice/missflow.py`, part `ddr` of `verify_mrb2.py`: run instruction by instruction, only the hand-written loops touch DDR, and no jump, return or loop end of type 0 comes within six instructions of an access. RC9D breaks it 739 and 238 times in 12 blocks, RC9E never; its closest is 8.

**Checks** [verified]: mrb2check 40 of 40; verify_mrb2 25 of 25; verify_join 12 of 12 (part `smp` leaves out the slot's new place and the tables' load place, and nothing else); start-up code 9 instructions, as RC9B; legal ok, audit no findings; the handler alone as before; pack checks; the main OS is RV05's byte for byte; quick brick check 7 PASS, 0 FAIL, 5 SKIP. Room left: c1 4, c2 8, c3 58, c4 26 bytes, and L1 0x2e8d00-0x2ec000 (13 KB) once RV06 has shown that the place holds.

**RV06** = RV05 with RC9E, sha256 `dc0444e69e82...`, `out/device-tests/release/rv06/`.

| on the unit | what it means |
|---|---|
| it plays, the log stays empty | the cause is gone; the reverb goes into the next candidate, without marks and log |
| it plays, the log has entries | another place does the same; the log names it |
| it stops | the reply and the fault record name the place |

It also gives the price of a trip to the outer memory: the load on HALL and on SPRING with the same pattern.

**RV06 on the unit** (28 Dec, flashed 11:39, played from 11:41): the owner: "rv06 seems stable. And the new [reverb] definitely sounds much better". No fault up to 11:46, when the unit left USB (as when it is switched off). **Not read:** the alarm list and the load;
the log is gone with the power. Until it was read once after a few minutes on all three reverbs, "the alarms are gone" is not proven, only that nothing is heard of them. Next sitting: a pattern playing, then the counters read over USB, then the load on HALL and on SPRING.

## 14. MS02 on the unit: the engine stops at a delay line (28 Dec, evening)

MS02 is RV06's engine with MULTI (recipe MS2A, notes/MSM1 section 11); the reverb's code is RC9E's, at the same addresses. It ran from 20:16 to 20:24 and from 22:00 to **22:07:01**, when the engine stopped. The owner: "it's beeping. alarm like" (the fault tone). Tracks 1, 2 and 4 were SAMPLER, 3 SWARMER, the project
SMPTESTING; no sample was loaded and no sample voice had played (section "The hold" below), so neither SAMPLER's nor MULTI's part was at work beyond their idle pass. [verified: `out/device-tests/sampler/ms02/unit/`]

**What the reply says** (read over USB): last mark 0x27 (room/hall: the lines); last alarm at **0x18a5ba, `mvk_ap` + 0x32**, bit 24 set, went back to **0x18a5b1, `mvk_ap` + 0x29**; then the fault record 0xab: the abort park. So the alarm was survived in name only: RTI came back into the middle of a hardware loop, and a moment later the core was in
Elektron's abort. The manual says that much of bit 24 ("a simple RTI does not ensure correct functioning").

**The place.** `+0x26` reads the next delay-line sample from DDR (`R0 = DM (I2,M6)`), `+0x29` is the instruction after it, `+0x32` lies three instructions on and is legal; it follows a write to the ring (`+0x2f`). The four places seen so far, all in code that lies in L1:

| build | the alarm names | goes back to | the access just before |
|---|---|---|---|
| RV05 (RC9D) | 0x187d42, in `mrb2_process` | 0x187c8d | write of `s->clr` in DDR, then a JUMP |
| RV05 | 0x18a4bb, `mvk_place` | 0x18a4b5 | the reverb's pointers in DDR |
| RV05 | 0x18ab03, `msk_rd` | 0x18aafd | read of the spring's low-pass buffer in DDR |
| **MS02 (RC9E)** | 0x18a5ba, `mvk_ap` | 0x18a5b1 | **read of a delay line in DDR** |

In the last three the core goes back to the instruction right after the access, and the alarm names one two or three instructions ahead: the chip was waiting for outer memory, and what it had read ahead was taken for an illegal instruction.

**So section 12's "never at a delay line" was wrong:** it is rare there. With the working data in L1 the alarms went from hundreds a second to about one in twenty minutes (RV06's seven minutes on the unit, MS02's fifteen; alarms that were survived would not have been noticed). RV06's list was never read. **RC9E does not go into a release**, and neither does surviving the alarm by RTI.

**What it points to [inferred], for the next round:**

- **Code in L1 against code in L2.** SAMPLER reads its samples from DDR in compiled loops, sixteen voices for hours (SM04 to DW08), and never raised the alarm. Its code lies in L2 (place C) and comes through the instruction cache; every alarm so far was in code that lies in L1. The old reverb is in L1 too, with the predictor off, and has held since T008.
- **Reads and writes of the rings a few instructions apart.** SAMPLER only reads. The old reverb's compiled loops have more between the two.
- **The clean way out:** the core does not touch the rings at all. A block's pieces of the delay lines are brought into L1 before the reverb runs and written back after it, by the chip's own delay-line DMA units, which Elektron does not use, or by one copy routine that has been proven. The reverb's loops then work in L1 alone: no waiting, no alarm, and less load.
- If an alarm is to be survived, then by giving up the block: stacks and loops put back to where the reverb was entered, silence for 0.7 ms. Not by going back.

What decides between them needs the unit, one question a build, and the owner's word for it.

**MS03** (`out/device-tests/sampler/ms03/`) has MULTI on RC8A, DW08's engine with the old reverb: recipe MS3A.

### The hold

All of RV05, RV06 and MS02 came up with the sample store's hold set (flags 8 in the states read at 01:30, 11:40 and 20:16): RV03 and RV04 had stopped before their samples were loaded, two starts in a row, and from then on nothing is loaded at power-on until SAMP is turned or the page's button is pressed. Nobody had said so to the owner, so **RV06 was played without a single sample loaded**.
For the release candidate: the hold should say so on the start screen or let go by itself after a new firmware (the mark could name the build it was set by).

## 15. The alarm switched off, and a twin that provokes it (28 Dec, night)

The owner, after an hour on MS03 (old reverb): "I want the reverb in 0.7 bro". So the question of section 14 again, with the bytes of all six places beside each other [verified, the build folders]:

| build | the alarm names | that instruction | what lies before it |
|---|---|---|---|
| RV03 (RC9B) | 0x18a85a | the second half of a legal 32-bit return | the end of a loop, three steps before |
| RV04 (RC9C) | 0x187fa2 | the second half of a legal 32-bit load of a number | a JUMP, whose target lies five steps before |
| RV05 (RC9D), A | 0x187d42 | the same | a JUMP, five steps before; a write to DDR right before that JUMP |
| RV05, B | 0x18a4bb | a legal 48-bit instruction, whole | an access to DDR, three instructions before |
| RV05, SPRING | 0x18ab03 | the same | the same |
| MS02 (RC9E) | 0x18a5ba | the same | the same, four instructions before |

**Every instruction it ever named is legal**, and none of them had been reached: the interrupt went back to a place two or three instructions earlier. The manual: the check is made on fetching (PRM 9-2); "cache events like misses and hits are all uninterruptible" (8-8), and so is a flush of the pipeline (4-29);
bit 24 of the record is set when the alarm fires in such a cycle, "in this case simple RTI from the ISR does not ensure the correct functioning" (32-11). So what is known to do harm is the **interrupt**: Elektron's handler parks the core, ours went back into the middle of a loop.

**The alarm can be masked**, IMASK bit 4 (PRM 29-31: "except for the RSTI and EMUI bits, all interrupts are maskable"; the latch is set all the same). RC9D had held back the interrupts from bit 5 up and left this one on. Elektron's start-up switches it on, as its handler is installed.

**RC9F** = RC9E with it off (`tools/dspsplice/src/mrb2_mask.s`): `BIT CLR IMASK 0x10` before the reverb runs, every block, and it stays off; Elektron's handler is the stock one again. The chip's own record (SHDBG_DBGREG_ILLOP) is read after the reverb, counted and wiped. **IRPTL is never written:** the
other interrupts announce themselves there, and the manual does not say what a write does to one that arrives in the same cycle. The price: a true illegal instruction gives no tone any more once the reverb has run.
**MS4A** = MULTI on RC9F, the engine meant for 0.7.

**What is not known [unit]:** whether the core, left alone, executes the right instruction after such an alarm. If only the checker is wrong, nothing happens. If the fetch itself is wrong, a wrong instruction runs.

**MS4P**, a test build's engine, asks exactly that. While PRE stands at 127 a **twin** of the reverb (`mrb2_twin.c`, place E) runs on the same input with its working data in DDR, laid out as RC9D had it, 0x18 past a multiple of 8 KB, at 0x9CF00018 in the last MB of the sample memory. RC9D raised the alarm some 70 times a second there. Both start from
nothing in the same block; all 64 samples are compared bit by bit, and the twin's go out. `mrb2_note.c` (place F) keeps a list of the places with how often each. All of it can be read over USB.

**Checks** [verified]: the simulator raises no alarm by itself, so `tools/dspsplice/verify_mask.py` raises it by hand:
- bit 4 is off in all 120 calls, also when somebody switches it on in between; no other bit of IMASK or IRPTL changes;
- an alarm inside the reverb: counted once, its place kept, every sample as without it;
- twin and reverb equal in 639 of 639 blocks for ROOM, HALL and SPRING; one low bit of one sample changed in the twin's ring is found when it is heard;
- PRE 126: no twin, and the samples of MS4A.
- Of MS4P's 135 routines five are not MS2A's (which ran on the unit on 28 Dec): the reverb's entry, the pad and the two new ones, and the old alarm handler is gone. The start-up code: 0 instructions differ. legal.py ok; the audit names one opcode that Elektron's image never uses, `R0 = IRPTL` (a read, the test build only).

**MS04** = MS02 with MS4P, sha256 `7287ae342189...`, `out/device-tests/sampler/ms04/`; its main OS is MS02's byte for byte; quick brick check 7 PASS, 0 FAIL, 5 SKIP.

| on the unit | what it means | next |
|---|---|---|
| the twin runs, many alarms, not one sample different | the alarm is false and harmless | MS4A goes into 0.7's candidate |
| samples differ, or it stops with the twin on | the fetch itself stumbles | the core leaves the rings alone: a copy routine or the delay-line DMA units (section 14) |
| it stops with the twin off | the same | the same |
| no alarm counted with the twin on | the twin does not provoke it | a long run decides |

**MS04 on the unit** (28 Dec, 23:52 to 29 Dec, 00:30) [verified, `out/device-tests/sampler/ms04/unit/`]: started, played, no alarm in 760,000 blocks. At 00:12, on another pattern: "the reverb is crackling all over", with PRE at 0, the twin off, the latch never raised in 1.86 million blocks,
load 76 % typical. So the question of this section was answered without the twin: **the core does stumble, and it can do so without an alarm.** Section 16.

## 16. The cause: code in an L1 block that holds a data cache (29 Dec)

**What the crackle was** [verified on the recording of the reverb's own USB channels, `2026-12-29-crackle.wav`, 8 s, only track 1 playing]:
- The dry track is clean; the reverb has errors at one place in the block of 32, in 15 to 25 % of the blocks. With its last filter undone it is **one wrong sample: the last of the left channel's block, the first of the right's**.
- Its working state, all 6,304 bytes read over USB, is sound: every constant as on the Mac, every ring where it belongs.
- fx/mrb2.c fed with the recorded dry track gives the parts of that sample. 61 % of the large errors on the left are **early taps 3 to 7 missing**, within 12 %; 62 % on the right are **tap 3 alone missing**.
- **One lost instruction explains both:** `F9 = F9 + F12 , DM (I2,M6) = R8` in the first pass of tap 3's loop (`mvk_tap`). The right side's first sample goes without the tap; the left pointer is not moved on, stays one behind for taps 3 to 7, and the block's last sample goes without them. Tap 3 is the one whose second read, right before
  the loop, is the first word of a new cache line (1,441 mod 16): a miss.

**Why.** The manual, PRM 8-2: **"Code segments should not be placed in block1 and block2 when data caches are enabled in those blocks."** The DM cache lies at the end of L1 block 1, the PM cache at the end of block 2, and a miss in the one is looked up in the other (PRM 8-8, "cross-check"): so every miss of a DM access goes into block 2, against
the fetch of the code that lies there. "This dual role introduces the potential for a bank conflict." Elektron's code lies in block 3 and in L2. **Ours, c1 to c5, lies in blocks 1 and 2 since October**; I had not read that page. The sample engine and MULTI are the exception (places C and D, L2), and the only code that reads outer memory hard without ever a complaint.

It fits everything seen since December: all six alarms were in block 2, two to four instructions behind an access to DDR or behind a jump right after one; so were T002 to T007's crashes in `mrb_set` (0x314dd8), which the predictor's guard only happened to move; DW04's filter with its state in DDR; and RV03's loop. Code there that keeps to L1 data (compressor,
flanger, stereo filter) has no misses and has always held. That the rule is the cause was [inferred] here; MS05 has shown it since (below).

**The check:** `tools/dspsplice/blockrule.py NAME`: whole blocks of the engine in sharcvm, which now notes every access to L2 or DDR by an instruction that lies in L1 block 1 or 2 (`vm_set_block_rule`). Accesses a block, mean of the three characters:

| engine | the reverb | the rest |
|---|---|---|
| RC8A, MS3A (0.6's reverb) | 1,700 | 528 |
| MS4A (RC9F) | 1,485 | 528 |
| **MS5A (RC9G)** | **0** | 528 |

The rest: `sf_copy32` (block 2) and one instruction each in `drv_fmfold` and `drv_tube2` (block 1) read one buffer of 32 words at 0x804ad710, which Elektron's code has just written: hits, no misses. To be moved for the release candidate all the same.

**RC9G** = RC9F with `mrb2_loops.s`, every loop of the reverb, in place D (L2, 0x200c2000; 4,198 bytes; key `spots_asm`, `out_of_l1` in build.py), byte for byte the same code. In MS5A MULTI's code comes behind them (key `spots_asm_first`), so that c1 to c5 are RC9G's bytes. The compiled part stays where it is: it touches L1 only (RC9E's rule). **MS5A** = MULTI on it. The alarm stays off and is counted; if it never comes again, Elektron's setting can come back.
**MS5P**, for the test build, has a second reverb as the first one runs (working data in L1 at 0x2e9000, a place not used by us before, rings at 0x9cf00040) while PRE stands at 127, both compared bit by bit.

**Checks** [verified]: verify_mrb2 25 of 25 on RC9G; verify_join on MS5A, every part; verify_mask 7 of 7 on MS5P; legal ok; start-up code 0 instructions against MS2A; blockrule as above; the main OS of MS05 is MS04's byte for byte; quick brick check 7 PASS, 0 FAIL, 5 SKIP. The crackle measured on recordings of the reverb's USB channels: 3.0 and 2.3 for MS04 (1 is clean), 1.1 for the reverb computed on the Mac from the
same track, 8.0 with one lost tap in every seventh block put in by hand.

**MS05 on the unit** (29 Dec, 00:42) [verified, `out/device-tests/sampler/ms05/unit/`]: the owner: "it runs and sounds ok". The reverb's own channel recorded twice, 10 s and 8 s: **clean, 1.1 and 1.0** (MS04: 3.0 and 2.3). No alarm, the latch never raised. Load 71 % typical, 74 % highest with that pattern; 65.5 % typical and 74.9 % highest with the busy one that had crackled on MS04 (the owner: "sounds ok"), and a third recording, over it, is clean too (1.0).
**The two reverbs beside each other: 421,712 blocks (281 s) over HALL, ROOM and SPRING, not one sample different, no alarm** (00:52; "test run just about done, reverb sounds good"). So the rule is the cause, and this engine, MS5A, goes into 0.7. Left: weeks of use.

**0.6.0** has the old reverb in block 2 with its working data in DDR. It has held for weeks in use, but the same fault is possible there. 0.7 replaces it.
