<!-- SPDX-License-Identifier: GPL-2.0-or-later -->
# SMP9: SM07, a send that gives way, and the LFO on SAMPLE's knobs

The owner, 2026-12-17, after SM06 on the unit (notes/SMP8 section 8): "build SM07 with the send lag fix and the LFO".
SM07 is SM06 with sample-store 0.7 and the Samples page version 7. The DSP is SM6A, unchanged.

## 1. The send's lag

**What SM06 showed.** During the first large send, the owner found the whole Digitone a lot slower: "everything
with like a one or two second delay", but no odd sound. A load showed no lag and no starved task (SMP8 8).

**What a send does in SM06** [V, store.c 0.6]. For each piece (6,144 words, about 14 KB on the wire), the OS's
MIDI-in task (priority 7, above the UI at 6) does four things:
- it receives the SysEx;
- our router hook unpacks it and converts it into the write buffer;
- it writes the piece to the +Drive (fw_card_write blocks the caller, CPU free);
- it answers.

The page sends the next piece as soon as the answer comes. So the MIDI task and USB are busy almost all the time.

**Why that holds the UI back** [I]. The work at priority 7 and in the interrupts comes back as soon as the page
answers. The UI only runs in the gaps. A second cause can't be ruled out offline: the OS writing to the +Drive
itself and waiting behind our writes. SM07 measures both (PROF, section 3).

**The fix in 0.7.** The MIDI task only takes the piece: it unpacks it, converts it into the write buffer and keeps
the directory's words. It then hands the write to our loader task (priority 2: below every stock task but the
idle spin) and answers at once, with a new flag, "writing" (bit 1 of the answer's second byte). The loader task
writes the piece. Only then are the words received and the sum moved on, and the flag cleared, last.

The page (version 7) asks STATUS every 2 ms or so until the flag clears. Then it sends the next piece.

A piece is therefore done only when every stock task above priority 2 has had what it wanted. When the Digitone
is idle, the send goes as fast as before: the write was already in the critical path. Only the asking adds a few
milliseconds a piece. When the owner plays, the send slows down instead of the UI.

Side effects:
- The MIDI task no longer blocks on the +Drive during a send.
- Every answer still comes from the MIDI task, so two tasks never send SysEx at once.

Details:
- A WRITE while a piece is being written is answered busy and changes nothing (the write buffer is in use). So
  are END and BEGIN while the task has a job, and CLEAR while a piece or the mark is being written.
- A piece the +Drive refuses is not taken: the received count stays, the +Drive's error is in the answer, and the
  page sends the piece again (its existing "stuck" path).
- BEGIN also waits while the task clears the "loading" mark after a load. That closes a small race in 0.6: BEGIN's
  header and the mark's header could be written in either order.

**If the lag remains.** The page has a pause between pieces (0 by default; Diagnostics, 0-200 ms). PROF shows
where the time goes.

## 2. The LFO on SAMPLE's knobs

**SM05's finding** (SMP7 8): the OS's frame word for TUNE swept with the LFO while the raw knob held still. Since
0.4, knobs() rewrites SAMPLE's eight frame words from the raw row, so that SAMP and STRT jump instead of gliding.
That threw the LFO away.

**Where the modulation is added** [V, stock 1.12 listing]:
- 0x40027174 calls the smoothing 0x400db28e with the raw block 0x80003af0 (all voices' rows: word i).
- The smoothing is one pole, 3 % a block. Its 16.16 state is at 0x8000de60 + 4 i. Its output is
  (state + 0x8000) >> 16, at 0x800068e4 + 2 i. Stock then copies three discrete slots' raw words over the output.
- The smoothing returns 0x800068e4, and 0x400db390 is called with it (0x40027196). This adds the modulations
  (five sources, four destinations each, through 0x400db340: msacw, then saturation to 0..0x7fff) **in place** on
  that output. The frame builder copies the output into the frame.
- SM05's capture fits this. With the LFO off, frame word = output word = raw (17263). With it on, the frame swept
  15746 → 0 and stayed clipped at 0 while the raw knob held.

**0.7's knobs()**: for each SAMPLE voice v and knob k (word i = 42 + 101 v + k), frame word = raw + (output word −
rounded state), clipped to 0..0x7fff.
- With no modulation it is the raw knob, as before, so SAMP and STRT still jump.
- With an LFO, it is the raw knob moved by exactly what the OS's modulation added. That covers every source:
  LFOs, velocity and the rest.
- It reads only the OS's own tables, so nothing of ours feeds back.
- During a glide the output and the state can be one smoothing step apart (the frame interrupt may fall inside
  the smoothing loop): an error of 3 % of the remaining glide, for one block [I].

## 3. PROF: where the ColdFire's time goes

At every frame (the frame interrupt, about 1,500 a second), sample-store 0.7 notes:
- the priority of the task the interrupt stopped (the current-task word 0x4664bcdc; TCB+8 is its ready list
  0x4664bc9c + 4 prio, SMP8 5; 15 when it isn't a known one);
- whether the +Drive driver's lock 0x4667bd00 {owner, first waiter, last} is held, by whose priority;
- whose priority waits for it first.

PROF (command 14) answers 136 bytes: frames, 16 priority counts, the frames held, 16 waiter counts, 16 holder
counts. PROF 1 starts again from zero.

The page resets PROF before a send, reads it after the last piece (starting again), and reads it after the load.
It writes both in its end line, for example: "While receiving, the main processor ran MIDI and USB 50 %, idle
30 %, …; the +Drive busy 25 % of the time, waited for by the screen and keys 2 %."

This is a sampling profile. An interrupt's own time counts for the task it stopped.

## 4. Built (2026-12-17)

- sample-store 0.7 (elekloader fork, examples/sample-store-dn2): version 7; no new kernel calls; mod.json names
  the OS words it reads.
- scripts/sm9_build.py: sample-machine 0.2 and sample-store 0.7 linked on stock 1.12 (out/SM9).
- pack_build.py SM07: SM6A, the base's mods and SM9's.
- The page: smpimage.js and samples.js version 10, samples.html (the pause row, "SM01 to SM07").

| check | result |
|---|---|
| scripts/sm9_unit.py (0.7's code in digikit's ColdFire emulator, SM6A in sharcvm, SM8's stand-ins) | PASS, nine cases. **usb**: version 7; each WRITE answered at once with the writing flag and the received count unchanged, nothing on the card before the task ran; the same piece again and an END meanwhile answered busy with no write; after the task, STATUS shows the piece taken and the flag clear; the card equals the pool, header 'DWS3', the directory in RAM. **error**: a refused piece not taken (the +Drive error 255 in the answer), the same piece again taken. **load**: DONE, the pool word for word, a SAMPLE note bit for bit. **boot, guard, verify, stall**: SM8's, on the card this send left. **prof**: 55 frames split 40/10/5 by the current task's priority (6, 7, not known), the lock held 40 by priority 2 and waited for 40 by 7; PROF 1 back to zero. **knobs**: raw + modulation for eight cases (none; a glide with +1000; stock's clip at 0; saturation at 0 and 0x7fff; the state rounding up and down); another machine's words untouched. |
| test_samples.mjs | all pass; seven new for version 7: one WRITE a piece, the next only after the flag; the pause; PROF before the send, before END and after the load; profText; a refused piece sent again; a write that never ends stops the send; the parser's two flags; earlier versions ask no PROF |
| pack_build.py SM07 | every check ok; section 7 is SM6A's byte for byte (eeaf07b6…) |
| quick brick check | 7 PASS, 0 FAIL, 5 SKIP (as SM06) |
| digikit, cold boot with DIGIKIT_UNBLOCK_EXCEPT=0x47e105ec (SM07's ld_sem) | both snapshots reached; scripts/sm6-page.script opens MACHINE SEL, SAMPLE's page with its seven knobs, each knob turned, a note held |

out/device-tests/features/sm07/01-SM07.syx, sha256 65f6210435831e2423dcf1233ceee01008bf170ad93b9e4e55bbfee2ef3b814d, with TESTS.md.

**Only the unit can show:**
- whether the lag during a send is gone, and what PROF says about it;
- whether the LFO on a SAMPLE knob is heard;
- the send's rate with the asking.

## 5. On the unit (2026-12-21)

The owner: "lfo tune works", "transfer doesnt slow down the device anymore". Then readings over USB
(read-only; saved in out/sm07-unit/, git-ignored).

| reading | result |
|---|---|
| the build | SM07 in the header cache; no DSP fault; lookup entry 5 = 5; the engine armed, 726 notes started, 0 refused |
| the owner's send | 93.9 MB, all received; the load after it DONE and checked in 19.9 s (+Drive 13.1 MB/s, link 10.5 MB/s) |
| the frame rate | PROF counted 15,010 frames in 10 s: 1,501 a second [V] |
| the processor at rest (PROF, 10 s, nothing asked) | idle 92 %, the UI 8 %, the 120 Hz tasks 0.2 %; the +Drive lock never held |
| the LFO on TUNE | the raw knob held at 30226; the OS's output less the rounded state (the share) moved between −6672 and +2286; the frame word moved between 23558 and 32512, which is raw + share at both ends [V] |
| the other seven knobs | share 0; frame word = raw knob |

**Both fixes hold** [V by the owner's ear and hands; the LFO also by the readings].

**What is not measured.** The profile of a send. The first readings were taken while the owner's send was still
open (the unit said: receiving, 77.8 MB of 93.9 MB), and they started PROF again from zero. So the page's "While
receiving" sentence for that send covers only its last part, mixed with these readings. The reading script now stops if
a send or a load is open.

**A pause seen in that send.** For 10 s in the middle of it, PROF showed no MIDI task time and no +Drive write at
all; the send went on later and ended well. The likely cause is the page [I]: version 7 slept 2 ms on a browser
timer between its STATUS questions, and a browser slows a hidden tab's timers to one a second or less. The page
(module version 11) now asks again without a timer: the question's round trip, about a millisecond, paces it.
