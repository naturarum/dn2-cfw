# Digiwerk (repo: dn2-cfw)

Custom firmware for the Elektron Digitone II, OS 1.12: our own effects, a sampler and sequencer features, built by
patching Elektron's own file. One owner, one Digitone, one daily build. This repo is **public**: nothing private goes
into a tracked file. If `CLAUDE.local.md` exists, read it too; it holds what stays on this machine.

## Where to look, in this order

1. **`ROADMAP.md`, section "Now"**: what is released, what comes next, what is waiting, what was dropped.
2. **`HANDOFF.md`**: the running log since December, newest at the bottom. Later entries win over earlier ones. October and
   November are in `HANDOFF-archive.md`, with the file format, the checksums and the memory maps.
3. **`notes/`**: one file per task, with addresses and evidence. Claims carry **[verified]** (run or read in the bytes),
   **[inferred]**, or **[unit]** (only the hardware can show it).
4. **`out/device-tests/INDEX.md`**: every build ever handed over for the unit, with its purpose and state. `out/` is
   ignored by git, so this list exists only on the owner's machine.
5. `docs/DEVELOPERS.md` (history to October, getting started), `VENDOR.md` (upstream clones and pins), `FIRMWARE.md`.

| notes named | are about |
|---|---|
| T0 to T9 | the task numbers of the roadmap's phases (T1 loader and safety, T2 MIDI, T3 DSP, T5 effects, T6 compressor) |
| R1.x | releases and the patcher |
| SMP1 to SMP12 | the sampler; DRV1 to DRV9 the drive; SF the stereo filter; MR the reverb; WOW01 the delay's wow |
| BA, BM01, USB01, SCR1 | base features, the start-up animation, multitrack USB audio, the screensaver |
| JN1 | joining the drive and the sampler in one build (0.6) |
| FUS1, UF01, CS02, overlap-dnfw | other people's projects and how ours relates |

## The parts

- **Main OS**: ColdFire, big-endian, at `0x40000400`. Our changes are elekloader mods in C
  (`vendor/elekloader/examples/*-dn2/`, our fork, branch `dn2-1.12`).
- **Sound engine**: section 7, a SHARC+ (ADSP-2156x) image. Our code is C and assembly in `fx/` and
  `tools/dspsplice/src/`, compiled with selache and spliced in by `tools/dspsplice/build.py`.
- **Emulators**: digikit (`vendor/digikit`) runs the main OS with its screen but no DSP; `tools/sharcvm` runs the DSP.
- **Patcher**: `tools/patcher/` (the web page is `web/`, published on `gh-pages`).

## Rules that must hold

**Safety**
- Only sections 3 (main OS) and 7 (DSP) may differ from Elektron's file. The bootloader is never touched: it holds the
  STARTUP menu, which is the way back from any bad build (stock OS over DIN MIDI).
- No build goes to the unit without `tools/brickcheck`: quick mode for test builds, the full run (ACCEPT 12/12) before
  anything public. It checks that the unit can be recovered, not that a build works.
- The owner does the flashing and the playing. Nothing counts as working until it ran on the unit.
- Whatever writes into saved projects or the +Drive gets a second reviewer.

**DSP memory**
- DSP code and hot data go only where our own code already ran on the unit (`PROVEN` in `tools/dspsplice/build.py`).
  A new place gets a small probe build first. The emulators cannot show this kind of failure.
- Never `0x315f8c-0x318000`. Leave at least 72 bytes between the end of a code region and data after it.
- **Code in L1 blocks 1 and 2 (our regions c1 to c5) never reads or writes L2 or DDR:** the data caches live there, the manual forbids it (PRM 8-2), and
  instructions get lost (notes/MR04 section 16). Whatever touches DDR runs from L2 (places C to F). `tools/dspsplice/blockrule.py NAME` checks it.
- Only hand-written loops touch the DSP's outer memory (DDR), and only for delay lines and samples. Pointers, filter states, tables and everything compiled code
  uses lie in L1: accesses to such data in DDR raised false alarms that derail the core (notes/MR04 section 12; `tools/dspsplice/missflow.py` checks it).
- DSP load: a few points above Elektron's own, never near 90 %, measured on the unit.

**Other people's work**
- No Elektron firmware, or anything extracted from it, in git. The user's own file supplies every Elektron byte.
- This repo is GPL-2.0-or-later. AGPL projects (dn2mk2, dn2_firmware_explore, upstream digikit since October) are read
  for facts only; their code is never copied.
- Before starting something, look whether another Digitone II project already has it (`VENDOR.md`).

**Product**
- A feature is done right or not at all. Study before saying how big it is, and check it against the current build.
- Performance gestures stay as fast as Elektron's: no confirm dialogs on them.
- Until 1.0 a sound may change between versions, and the release notes say so. From 1.0 on, an existing sound that plays
  differently blocks the release.
- Public texts hold verified facts only. No promises.

## Build and check

```bash
python3 tools/dspsplice/build.py RECIPE              # a DSP section -> out/RECIPE/RECIPE-dsp/
venv/bin/python scripts/pack_build.py NAME           # the whole file: mods + DSP -> out/NAME/NAME.syx
scripts/pack_brickcheck.sh -q NAME                   # quick brick check; without -q the full run
scripts/pack-emu.sh NAME ladder                      # boot it in the emulator (the slow part), then:
scripts/pack-emu.sh NAME run t63b_live SCRIPT        # walk through its screens
scripts/hot_walk.sh NAME SCRIPT                      # the same on an earlier boot (sme_boot.py NAME CARD), with the build as it is now
python3 scripts/tidy_out.py                          # out/ has grown: lists what can be made again (--trash moves it)
```

- A build is a **name** (`STAB` or `PROBES` in `pack_build.py`: its DSP recipe, its mods, their link records). Every mod
  and DSP section is pinned by sha256, so a build can be made again byte for byte.
- DSP changes: run the routine alone in sharcvm against a reference first, then the image checks
  (`tools/dspsplice/verify_*.py`), then the encoding audit (`audit.py`) and the chip's own rules (`legal.py`:
  sharcvm runs code that the chip does not). `startcode.py NAME REF` lists the start-up code that is new or has moved against
  an engine that starts on the unit: a stop in there is silent and leaves no record, so keep the list near empty.
- What a DSP change costs: `tools/sharcvm/cycles.py ENGINE SCENE` (cycles by module and function, about three points off the unit at most so far).
- Hand over in `out/device-tests/<group>/<name>/` with the `.syx`, `SHA256SUMS` and `TESTS.md`, and add a row to
  `INDEX.md`. When the owner has played it, write the result there and in the note.
- Names: DW + two digits = daily and release builds, SM = sampler, T = drive tests, JN = trial joins (never for the unit).

## Traps

- The Mac froze once from leaking test workers: at most four at a time, each under `tools/sharcvm/memguard.py`.
  `tools/memwatch.py` for long unattended runs.
- The panel's y 0 is the **bottom** row. Judge a picture only through digikit's `emu.panel`.
- digikit satisfies every waiting semaphore. A mod with its own task needs `DIGIKIT_UNBLOCK_EXCEPT=<its semaphore>` for
  the boot and every run after it (the sampler: `ld_sem` in the build's map).
- digikit's smoothed parameter values show where a value travels, never how large it is. With the audio clock on, it
  loses key presses.
- `emu.harness.call` returns the same way when its instruction limit ran out. Check that the routine came back.
- digikit's Unicorn loses the flags of a bit test right before the last 32 bytes of a 4 KB page in runs with an instruction limit (`scripts/sme_rig.py`):
  `scripts/emu_flags_check.py BUILD` names such places. Look there before believing a FAIL.
- selas: `IF cc JUMP (PC,.label)` assembles as a jump to itself; write a number. m68k-elf-gcc 16.2 can miscompile
  `(aN)+` copies; use a noinline copy helper.
- The DSP's branch predictor can crash rarely-run code depending on its address; `btb_guard.s` is the cure.
- FUNC + power-on is the STARTUP menu. "SUCCESS! REBOOTING" may hang after a finished write: switch off and on.

## Keep these files true

- After a build is played, a decision is made or a plan changes: update `ROADMAP.md` "Now" in the same sitting, and add a
  dated entry at the end of `HANDOFF.md` with a pointer to the note.
- Findings belong in `notes/`, not here. This file changes only when a rule, a tool or the layout changes.
- Several sessions can share this folder. Look at `git status` first, stage only your own files, and leave another
  session's changes alone.
- Committing, pushing, releasing, pull requests and comments: only on the owner's word, each time.
