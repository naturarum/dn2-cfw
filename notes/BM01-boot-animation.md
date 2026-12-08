# BM01: Digiwerk's own start-up animation (boot-mark 0.3), and the five stock animations

Date: 2026-12-03. Marks: **[verified]** = run (offline harness, emulator, build check) or read in the bytes, evidence
named; **[inferred]** = reasoned. Nothing flashed.

| | |
|---|---|
| asked | the owner: personalize the boot screen and start-up animation further |
| picked | the owner, 2026-12-03, from mockups (vault code/Digitone2/Boot screen/): **Mockup 2, scan and wave**, with a **version line**, the tunnel not played |
| mod | fork `examples/boot-mark-dn2/` **0.3** (`bm.c`, `bm_art.h`, `mod.json`; 0.2 is in the fork's git history); generator `scripts/bm1_make_boot.py`; link record `scripts/bm1_build.py` -> `out/BM1/` (core 0.2 + boot-mark 0.3 on stock, `--version BM1K`) |
| test image | **`out/BMEM/BMEM.syx`**: VTEM's mods with boot-mark 0.3 in 0.2's place (`pack_build.py` STAB `BMEM`), EEEM's DSP; sha256 `730905b86de71d39d9951015b4c65593ab731265374cd270f4aac57dca5f1cc4`; every pack check ok (`out/BMEM/build-BMEM.json`). The first draft (the tunnel replaced, 150 frames, `ddb6ba6b...`) is in `out/BMEM-draft150/`: refused by the brick checker (section 5), never handed over |

## 1. The power-on screen is the bootloader's [verified, T1.8]

The screen before the animation (the logo, `B`, the version) is drawn by the bootstrap (section 2), not the main OS
(notes/T1.8 section 2: `FUN_800009c6`). Digiwerk never changes the bootloader. The only part a build can change is
the 4-character version field (container `0x14..0x17`), which every Digiwerk build already sets to its name; check 2
of the brick checker refuses any other header change. So nothing more is done there.

## 2. The main OS has five start-up animations; only the tunnel ever plays [verified]

The chooser `0x400d3eea` (the intro task's entry, created at about 64.6M instructions into a cold boot) walks a
cascade on the stock random generator `0x40150950` (ANSI C's LCG, state `0x405ce95c`) and hands the player
`0x400d3d0a` one of five lists of `{function, frames}` (each ended by `{0, 0}`), as on the Digitakt II (octplane's
digitakt-ii-splash-screens, MIT, for the DT2's addresses: facts only):

| list | first draw ... | function | frames | what it shows (rendered offline) |
|---|---|---|---|---|
| `0x4028c694` | <= 32,735 | `0x400d39ea` | 175 | the tunnel (Elektron's emblem, DIGIWERK since boot-mark 0.1) |
| `0x4028c6d4` | > 32,735, 2nd <= 16,382 | `0x400d36e4` | 170 | a boombox with the emblem, its speakers pumping |
| `0x4028c6c4` | 3rd <= 16,382 | `0x400d36c8` | 180 | MORE IS MORE: a face, the words, two emblems, held still (Bitmap `0x44648554`) |
| `0x4028c6b4` | 4th <= 4,094 | `0x400d3654` | 180 | a line portrait that slides in |
| `0x4028c6a4` | else | `0x400d32a6` | 180 | a dithered scene that builds out of dots (clears 24 KB at `0x42c466a4`, the tunnel's area) |

Nothing seeds the generator: its seed function `0x4015099a` (stores the argument at `0x405ce95c`) has no caller (no
absolute reference in the image, no PC-relative call within reach). So every boot draws the same numbers and the
first list wins: the other four never play on a stock unit. Renders: `scripts/` none (scratch harness on BA03's
booted snapshot `out/BA03/emu/snapshots/boot400M.snap`, each function called as the step calls it); GIFs in the
vault's Boot screen folder. The four are Elektron's art, already in the firmware; shown to the owner only.

## 3. boot-mark 0.3, first draft (the tunnel replaced) [verified]

Section 6 has the version handed over; this draft is kept for the record.

Two sites, both data: the first list's function pointer `0x4028c694` (`ptr`, stock `400d39ea`) -> `bm_intro`, and its
frame count `0x4028c698` (`bytes`, data, `000000af` -> `00000096`, 150). The step `0x400d3dc8` calls `bm_intro` as it
called the tunnel: (the frame, the count, the panel Bitmap `0x42c4c6ac`). Each frame `bm_intro` clears the panel
with the stock fill `0x40115074` (bitmap, 0, 1; as the stock intros do) and sets pixels with the stock setPixel
`0x40113e70`, the picture's row r at y = 63 - r (the panel's rows run up). 0.2's site (the tunnel's logo blit
`0x400d3ac4`) is gone: the tunnel no longer runs.

The animation (scripts/bm1_make_boot.py's layout): a bar sweeps down 2 rows a frame and draws DIGI over WERK (our
pixel letters at scale 2, rows 3-41) and the version line (our 3 x 5 font, rows 45-49); from frame 34 a sine wave
(rows 53-59, x 8-119) runs, phase-modulated by a sine at twice its rate, the depth rising over 60 frames; from frame
128 a wipe clears 6 columns a frame; frame 149 is blank. The version line is `BM_RELEASE` ("0.4") then two spaces
and the build's name, read from the main OS's header cache (`0x4463fc2c` +0x14, only when the flag `0x4463fc28` is
1: never fetched from flash here; os-version's notes); without it, the release alone.

- **The code draws the model** [verified]: BM1's linked `bm_intro` (`0x47e002e4`, the run region copied as the core's
  boot copies it) called for frames 0-149 on BA03's booted snapshot, the panel buffer filled with 1s before each
  call: all 150 frames equal `bm1_make_boot.py --render`'s, byte for byte (name BMEM); with no header cached, the
  line reads `0.4` alone, centred.
- **The cost** [verified, a code hook counting instructions]: 8,396 instructions at frame 0, at most 150,110 a frame
  (the wave's frames), 63,865 at frame 140; the tunnel took 1.08M-1.29M a frame and hundreds of millions at frame 0
  (its table, soft-float). So 0.3 keeps the stock pace; the tunnel's slow start is gone [inferred: the pace is the
  step's semaphore `0x42c42614`].

## 4. The emulator, first draft [verified]

`out/BM1/BM1.syx` (core + boot-mark 0.3 on stock, stock DSP) cold-booted in digikit (`emu.checkpoint make` at 60M,
now `out/BM1/emu-draft150/snapshots/boot60M.snap`), then `tools/guirun.py` from 60M with hooks:

- The intro task (entry `0x400d3eea`) is created about 4.6M instructions after the snapshot; `bm_intro` is called
  **150 times**, the step 151 (the last ends the list), the chooser once; the boot goes on.
- **The panel, as emu.panel decodes it** (guirun's `--png-at`, which latches the front buffer at the panel flush
  `0x40131fd2`, `*0x402a10c8`: the DN2 profile's panel_diff/fb_front, the same flush the intro's step calls): every
  0.25M from +4M to +63.75M, 27 distinct frames (`out/BM1/emu-draft150/intro/f*.png`, `sheet.png`): the bar drawing DIGI over
  WERK, **the right way up** (DIGI above WERK, the wave at the bottom), the version line **`0.4  BM1K`** (the link
  build's name, read from the header cache in the real boot: the flag was 1 by then), the wave deepening, the wipe
  from the left, then blank. At the emulator's timer rate the whole animation takes about 14M instructions.
- First captures were blank: guirun counts `--png-at` from the snapshot, not from power-on, so 62M..300M there was
  122M..360M, after the animation had ended.
- **BMEM itself** [verified]: cold-booted the same way (`out/BMEM-draft150/emu/snapshots/boot60M.snap`, then guirun from it,
  captures every 0.25M from +4M): 26 distinct frames (`out/BMEM-draft150/emu/intro/sheet.png`), the same animation the right
  way up, the version line **`0.4  BMEM`**, then blank. (BMEM's `bm_intro` is at `0x47e01e50`, after the other mods.)
- **BM1's cold boot to 400M** (`emu.checkpoint make 60000000,400000000`, `out/BM1/emu-draft150/checkpoint.log`): the same 8
  tasks as BA03's at 400M (the intro task at 64.8M, the UI task `0x4002ed34` at 315.7M). In this run (no saved timer
  cadence) the intro's counters at 400M read frame 1 of list 0: it drew its first frame and waits on its tick
  semaphore `0x42c42614` (BA03's tunnel at 400M was still inside its first frame, building its table); the boot does
  not wait for the intro. guirun (with timers) runs all 150.

## 5. The brick checker: REFUSE (check 8), a harness timing case [verified as far as stated]

`tools/brickcheck/brickcheck out/BMEM/BMEM.syx --intended-main out/BMEM/BMEM.main.bin --intended-dsp
out/EEEM/EEEM-dsp/section7.bin`, on the draft (`out/brickcheck/BMEM-draft150-2026-12-03/`, 1,946 s): **REFUSE**, 11 PASS, check 8 FAIL. The
emulated boot (the cold boot to 400M, then `tools/emucheck.py` 600M more) never latched the main screen: tasks 0,
+Drive not formatted, `satisfied=0`. VTEM, same checker, same day: PASS, `satisfied=175`. Both flash watches pass
(no write, erase or protect command). Checks 1-7 and 9-12 pass. **Not handed over.**

What the two 400M rungs hold (read from the checker's own snapshots):

- **VTEM:** the tunnel is inside its first frame (frame 1 of the list, 0 done: the table build, soft-float, at
  priority 7, the highest here). The UI task (`0x4002ed34`, priority 6, created at 315.7M) has never run: its stack
  holds only its entry. In emucheck the tunnel's 175 frame waits are force-satisfied as they are made
  (`satisfied=175`), the tunnel ends, and the boot goes on.
- **BMEM:** our animation drew its first frame at about 65M and parked on its frame semaphore `0x42c42614` (count 0,
  waiter `0x42c46624`, the intro task). With the CPU free, the UI task ran during the boot to 400M and parked inside
  its start-up (stack: `0x40001488` in the kernel's pend, then `0x4012ca0e`, `0x4012c87a`, `0x4012d3e6`, `0x4012d530`
  ...), before its wait for the intro's end (`0x400d39da`, the done semaphore `0x42c4261c`).
- The boot to 400M (`emu.checkpoint make`) runs with no timers and no `unblock`; emucheck's `unblock` force-satisfies
  a wait only at the moment `sem_pend` is called (`emu/longrun.py` `satisfy`, hooked at the pend's entry), and holds
  the PITs while the intro is live (`setup`: `Pits(hold=intro)`, released at intro_done). So a wait entered before the
  rung is never released after it.

Diagnostics (scratch wrappers around digikit's emucheck, not the checker; outputs in `out/BMEM-draft150/emu/`):

| run | result |
|---|---|
| emucheck, PIT hold off (PIT3 ticks, as on the unit), from the 400M rung: VTEM | PASS (tasks 6, +Drive formatted, `satisfied=9`: the tunnel paced by real ticks) |
| the same: BMEM | FAIL: the animation runs to its end (`satisfied=101`, intro_done fired, PIT3 off, the done semaphore posted, count 1, untaken), then nothing: the UI task stays parked, the init task spins in its `bra self` at `0x400cf246` (priority 1, the lowest), no task created in 600M |
| 60M trace and 30M basic-block profile after the BMEM rung | the init's `bra self` and our frames are the only work; the UI task is never scheduled |
| digikit's standard emucheck from a 60M rung (before the intro task), 1,000M: BMEM and VTEM | both FAIL alike (4 tasks, about 17-18M forced pends): emucheck only works from the standard 400M rung, so this rung says nothing |

The init task's end (`0x400cf248`: `jsr 0x4012235a; jsr 0x4002e8d0`, then `bra self`) creates the UI tasks; the UI
task waits for the intro's end only after its own start-up. On the unit the waits are posted by their real sources
(timers, eSDHC); in the emulator they are posted, or forced, only if entered after the rung.

Why this is [inferred] a harness case and not a hang on the unit: the four other stock animations are as cheap per
frame as ours (MORE IS MORE is one blit a frame), so the stock firmware is built to boot with an intro that leaves the
CPU free from its first frame; on the Digitakt II, octplane's patch made all five play on hardware "across ordinary
restarts". Not shown here: a DN2 booting with a cheap intro.

## 6. boot-mark 0.3 as handed over: the stock timeline kept [verified as stated]

So that the boot runs as on every stock boot (and as the brick checker can follow), `bm_intro` first calls the stock
tunnel `0x400d39ea` with the same arguments, every frame, then clears the panel and draws scan and wave over it. The
list's count stays 175 (one site: the `ptr` at `0x4028c694`); our timing: the scan over frames 0-31, the wave from
34, the wipe from 153, blank at 174. The tunnel's picture never reaches the panel (the step flushes after
`bm_intro` returns). Cost on the unit: the tunnel's (1.08M-1.29M a frame, its first frame's table build) plus at most
153,438 instructions a frame of ours. Seen by the owner: the same animation; it starts after the stock delay (the
tunnel's first frame), as the tunnel did, and lasts 175 frames.

- **The code draws the model** [verified]: BM1's rebuilt `bm_intro` on BA03's booted snapshot, the tunnel stubbed to
  `rts` (offline only), frames 0-174 equal `bm1_make_boot.py --render`'s byte for byte (name BMEM).
- **BMEM's real boot in the emulator** [verified]: `out/BMEM/BMEM.syx` cold-booted to 60M
  (`out/BMEM/emu/snapshots/boot60M.snap`), then guirun with hooks and a capture every 4M (`out/BMEM/emu/intro/`):
  `bm_intro` (`0x47e01e50` in BMEM) called 175 times, the tunnel 175 times, intro_done once. The panel (emu.panel)
  shows only our animation, the right way up, the line `0.4  BMEM`, then blank; no frame of the tunnel reaches it.
- **Brick checker: ACCEPT, 12 PASS, 0 FAIL** (`out/brickcheck/BMEM-2026-12-03/report.md`, 1,808 s): check 8's emucheck
  PASS (tasks 6, +Drive formatted, `satisfied=175` as VTEM's), the main screen byte-identical to stock's
  (`out/T1.1/main-screen.png`); no write, erase or protect command in either phase.
- **Handed over:** `out/device-tests-bmem/` (`01-BMEM.syx`, `SHA256SUMS`, `TESTS.md`); vault code/Digitone2/Boot
  animation test (BMEM).md and the Boot screen folder (mockups, the five stock animations, the previews).

## Open

- Unit only: how it looks on the panel, its pace (the tunnel's), the wave's motion.
- An animation that starts at once (without the tunnel's first frame underneath) needs the brick checker's emulated
  boot to follow a boot whose UI task starts early (section 5): a harness change (our `tools/brickcheck`, or digikit's
  emucheck), the owner's call.
- The four other stock animations (section 2) could be offered later: a random pick needs a seed (a running timer read
  at boot; dnfw's display-path notes call the DN2's DTIM0 counter one that nothing drives: to be checked), and each frees the CPU early as the first draft did.
