# FB01: Digiwerk out of Multitone's memory (29 and 30 December 2026)

Multitone (github.com/w0ts/multitone) starts firmwares from the +Drive. Its published description says what a firmware in one of its slots has to keep to. 0.7.2 follows it, for Multitone 1.2.1 and 1.3.0. Marks: **[verified]** read in the bytes or run in the
emulators; **[inferred]**; **[unit]** only the Digitone can show it.

## 1. What changed against 0.7.1

`STAB['DW72']` in scripts/pack_build.py; its mods by `scripts/fb_build.py`.

| part | change |
|---|---|
| elekloader, the device profile | a second window for the linker, `ELEKLOADER_DN2_WINDOW=low`: 0x47700000 to 0x47800000; regions for mods end at 0x47700000. Without it everything is as before |
| param-grow 0.2 | its table at 0x476F0000 instead of 0x47D00000 |
| sample-store 1.5 | its claim ends at 0x476F0000 instead of 0x47800000. Code, places and names are 1.4's byte for byte (fb_build.py checks it) |
| build-name 0.1, new | the build's four characters and its release, written by pack_build.py for each build |
| boot-mark 0.8 | the start-up animation takes both from there |
| guest-ok 0.1, new | tells Multitone that the build runs (section 2) |
| the container's header | Elektron's own, all 32 bytes: " 1.12" where 0.7.1 has " DW71" |
| the sound engine | 0.7.1's, byte for byte |

**Memory now** [verified, the link map]: sample-store 0x46800000 to 0x476F0000, param-grow 0x476F0000 to 0x47700000, our code and variables from 0x47700000. Nothing of ours above 0x47800000. 0.6.0 to 0.7.1 have param-grow's table at 0x47D00000, where 1.3.0 keeps its copy of
the file: as a guest the sound engine never loads [verified in the emulator: the first read of its own file is wrong]. 0.7.2 reads all of it right, as a guest of either version and flashed. **None of Multitone's own code has run with it** [unit].

## 2. guest-ok: "it runs"

Multitone counts a start that never reports as failed, and after two of them starts Elektron's OS. So a build in a slot has to say once that it runs: in sector 0x4D8000 ('MTRO') `pending` and `tries` go to 0. After `mtguest.c` of Multitone's firmware kit (MIT, LICENSE.kit in the mod's folder).

- **"It runs" means the sound engine too.** The kit waits for 30 s of screen; our usual fault is an engine that stops while the screen lives. Every reply of our engine carries the blocks its reverb has finished (0x80001A2C): 900 passes of the screen's loop in which that moved are half a minute.
- **One sector, or nothing.** Only when the kernel's head at 0x47F00000 says that it started this firmware, and the record is whole, of version 1 and pending. A flashed build reads and writes nothing.
- **The +Drive does not answer:** tried again after three seconds, five times in all.
- The power switch in the first half minute counts as a failed start, as with every slot.

## 3. On the unit [unit]

A test build with this layout (FB01) ran on a Digitone II on 30 Dec 2026, an hour and a half: a pattern with SAMPLER and MULTI, the reverb's knobs, a project loaded while another one played, the power switch, a sample sent from the library page. Nothing was missing, no fault, our code in memory as in the file, and nothing
had written into the memory between our parts. 0.7.2 itself: played on 30 Dec 2026.
