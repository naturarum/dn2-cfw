<!-- SPDX-License-Identifier: GPL-2.0-or-later -->
# SMP15: samples stored on the +Drive, and slots of its own for every project (study, 2026-12-25)

The owner, 25 Dec, after notes/SMP14: "i would do 0.6.1 actually. why can't we do per project sample bank ? also why can't we have sample cold
storage like on digitakt". This is the study; built as notes/SMP16 says, released in 0.7.0. [V] read in the code, the image or on the unit, [I] inferred, [U] only the unit can
show it, THEIRS another project's finding (dn2mk2 is AGPL: read for facts, no code taken).

## 1. The answer

**Both can be done; nothing in the Digitone prevents either.** 0.6 has one library of 64, held whole in the sound memory, because that was the
simplest store to make safe first (SM08). dn2mk2 ships both on this machine: a +Drive library with folders since its v0.31 and slots by
project since v0.38 (THEIRS). Our link is faster than the one they describe (about 0.7 MB/s), so a project change costs seconds here.

| | Digitakt II | 0.6.0 | proposed for 0.6.1 |
|---|---|---|---|
| stored on the +Drive | up to 20 GB, in folders | what the 64 slots hold, 419 MB | **20.05 GB**, in folders |
| slots | 1,016 a project | 64, for all projects | **1,016 a project** |
| loaded at once | 400 MB a project | 419 MB in all | 419 MB **a project** |

## 2. What was checked

| question | finding |
|---|---|
| free +Drive | sectors 0x8c0000 to 0x2e19fff: 39,165,952, **20.05 GB** [V arithmetic]. No stock path writes there, formatting and factory reset included [V, notes/SMP3 5 to 7] |
| the active project | a signed byte at **0x405ce899**, 0..127, -1 unsaved; getter 0x400bb868, setter 0x400bb7fa through 0x4003eb62 [V in 1.12; 1.11 had it at 0x405cd899, THEIRS] |
| a project was loaded | 0x40042ed2 in 0x40042e6e(project, slot, progress), reached only when the load worked; one caller, 0x4009c49e [V] |
| a new project | 0x40042af0 sets its slot [V: the bytes are 1.11's] |
| a project was saved | 0x40040190(project, slot, progress); slot 128 is the OS's working copy, not a save [V] |
| ready-made events | upstream's core-dn2 has `ev_project_loaded` and `ev_project_saved` at these addresses (GPL-2.0-or-later). NEW needs one hook of ours |
| a preset is read | one function, 0x4012e194(store, buffer, **slot**), two callers [V] |
| a preset is written | one function, 0x4012ef0c, three callers; it knows the slot [V] |
| a kit is read, written | 0x40130be2 and 0x40130ff2; both know the slot [V] |
| speed | 99.1 MB from the +Drive into the sound memory and checked in 20 to 23 s on the unit [V, notes/SMP8 8] |

At that rate a project with 5 MB of samples needs about 1 s, 20 MB about 4 s, 100 MB about 21 s, a full one about 85 s [I]. Only the active
project's samples load at power-on, so a large library does not slow it down.

## 3. The design

- **The library** (cold storage): samples in folders, up to 16,384. Each has a number that never changes; name, folder and place can.
  Its index and the project lists go behind 0.6's data, inside our checked area (0x888000 to 0x8bffff); the samples from 0x8c0000.
- **A project's slots**: a list of 1,016 sample numbers, about 4 KB. One for each of the 128 projects, one for the active project.
  - Every change is written to the active list at once, so power-off keeps it, as the OS keeps the working project.
  - SAVE PROJECT copies the active list to the project's; LOAD PROJECT copies it back and loads what is missing. Unsaved changes are dropped
    by a reload, as with patterns.
  - A new project starts empty, as on the Digitakt.
- **SAMP's value** is notes/SMP14's: slot and bank, bank A for everything made on 0.6.
- **During a project change** the DSP's directory is emptied first. A track is silent until its sample is in, never playing a wrong one; the
  samples of the current kit go first. Samples both projects use need not be sent again.
- **From 0.6:** its 64 samples become library entries **where they lie**. Every project that exists on that day starts with the same 64
  slots. Nothing is sent again and nothing is moved. 0.6's own catalog is left as it is, so 0.6 still finds them after a step back.
- **The web page:** the +Drive's folders on one side, the project's banks A to H on the other. Files go to the +Drive once and are then
  loaded into any project without the computer.
- **On the unit:** FUNC + YES in SAMP's list opens the +Drive, as on the Digitakt II (manual 9.7.1): folders, preview, load.

## 4. Presets and kits must bring their sample

Today a preset that says "slot 5" is right in every project, since all share one library. **With slots by project the same preset would play
another sample elsewhere.** So slots by project cannot go out without this part:

- when a preset or kit is saved, our area notes which library sample its SAMPLER sounds use (2,048 presets, 1,024 kits of 16 sounds: small);
- when it is loaded, that sample is looked up in the project's slots, put into the first free one if it is not there, and SAMP set to it;
- the note carries a check of the preset, so one replaced over USB is noticed. Without a note: slot n means 0.6's sample n.

Elektron's own preset and kit data are not changed in format.

## 5. One change, not three

Slots, library and project lists share one format on the +Drive. Built one after another, each step would convert everybody's library again.
They belong in one version. MULTI and STRETCH then join 0.7 on top: the index needs room for a multi-sample as an entry of its own from the
start, agreed with the multi-sample work, and MS01's store has to be moved to it.

It writes the +Drive and touches saving and loading, so: a second reviewer, power cuts at every write in the test harness, the takeover of a
0.6 library run on a copy, and a sitting on the unit before anything public.

## 6. Not studied yet

- Whether stock stops a playing pattern on LOAD PROJECT, and what is heard then.
- DELETE, COPY and PASTE of a project in PROJECT MANAGER (their list should follow; dn2mk2 leaves this as a known limit).
- The screens of the +Drive browser on the unit, and its preview.
- The preset browser's preview of a sound whose sample is not loaded.
- A project saved with Elektron Transfer carries no samples (THEIRS, and [I] here: they lie in our area). The page could save a project with its
  samples.
- That the slot byte is right after a real power cycle [U]: one read over USB.
