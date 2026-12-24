# SF02: SPRD press-to-flip, a study (2026-12-21)

**Decision, 2026-12-22: the owner dropped the idea.** SPRD stays as in 0.5.0. This note is kept as the record of what
was found.

The owner's idea: SPRD (FLTR 2, knob B) keeps its range and clockwise always widens; **a press on knob B swaps which
side's cutoff goes up**. No range change (the owner uses it up to 90-100). Nothing is built for a unit. Everything
below ran in the ColdFire emulator on `out/SFN/` (a copy of filter-spread 0.2 with row 0x3d's minimum at -64, linked on
stock 1.12, stock DSP) or was read in `out/decomp/main_os/`.

Marks: **[verified]** = seen in a run or in the bytes; **[inferred]** = reasoned.

## 1. What Elektron's code does [verified]

- **Key event** (`Brain::key` 0x4002c5c8, core's `ev_key`): `{vtable 0x401d9fac, 0, time, key id, flags, 0x7f}`.
  Encoder B's push is key id **0x2a** (42); flags 1 = pressed, 9 = held (repeat), 0x10 = released.
- **Encoder event** (`Brain::enc` 0x4002c55c, core's `ev_enc`): `{vtable 0x401d9c34, 0, time, encoder, delta, 0x7f}`;
  encoder B = **2**, delta +1 / -1 a detent. Built by 0x4011332c.
- **Track-level set:** every turn of a sound knob with no trig held ends in `FUN_40037326(set, row, value, track, f1,
  f2, f3)` (from 0x4006407e, flags 1 1 1): it clamps the absolute new value to the row's minimum and maximum (signed
  compares, 0x400dc154), asks `vslot09`, then `SoundParameterSet::vslot31` writes the s16 at sound + 0x14 + 2k and
  hands it on (0x4002585a, sign-extended). `vslot10` reads it back sign-extended.
- **Lock set:** with a trig held, the first turn creates the lock at the track's value
  (`SoundParameterSet::vslot17(set, row, value, step)` from 0x40064d64), later turns pass the new lock value (from
  0x40036450). vslot17 ends in 0x4004f8fe -> **0x4003ceee, which refuses a negative value** (`tst.l d6; blt` ->
  return 0). In the run a lock taken from +3 down six detents stopped at 0 (`trace2`: 768, 512, 256, 0, -256 refused
  twice; the working image holds 0x0000 for that step). A lock is a u16 with 0xffff = none.
- A hold needs about 1.5 s in the emulator before the turns count as lock edits (the known late-hold behaviour).

## 2. The rule, tried from outside [verified]

`out/SFN/sfn_trace.py` with `SFN_PROTO=1` changes the value argument at `FUN_40037326`'s entry for row 0x3d, as a mod's
hook there would (`out/SFN/emu/proto/sfn_trace.json`): up 5 -> 5; press and release B, then the flip: **-5**; clockwise
three: **-6, -7, -8**; counter-clockwise: back to **0 and no further**; clockwise again: +1, +2. Elektron's code
after the hook took every value; the screen prints the negative number with the stock number formatter.
(In this trial the flip rode on the next turn: a hook in Python cannot send an event. A mod would send it itself.)

## 3. Not established

- **Project save and load with a negative value:** the emulator has no writable +Drive (SAVE PROJECT AS answers SAVE
  ERROR), so only a unit can show it.
- **The way to the DSP:** the smoother 0x400db28e is EMAC code whose sign mode was not read, and this emulator set-up
  leaves the smoothed rows and the frame at 0. Unit or a closer read.
- **The DSP:** `sf_sprd_word` (sf_glue.c) masks the word to 16 bits unsigned and `sf_cuts` (sf_loops.s) limits each
  cutoff on one side only. A swap needs the sign read and both limits on both cutoffs: a change inside our own
  routine, new DSP bytes, a unit round.

## 4. Two routes

**A. The flip is the sign of SPRD.** Per sound. Pieces: row minimum -127; a hook at `FUN_40037326`'s entry (the turn
rule, the flip); `ev_key` / `ev_enc` handlers for the press-and-release gesture, and a way to make the set from a
press (the parameter set's address, or an encoder event of our own); `vslot17` hooked so a flipped sound can still
take SPRD locks (as amounts); the side put back on locked steps before the frame (the frame's smoother site is
delay-wow's); the DSP change. **A lock cannot carry the side** (section 1), so the swap is never per step. Unit-only
unknowns: save/load, the smoother.

**B. The flip is its own on/off sound parameter.** Sound slot **k 65** is sent to the DSP in every voice's frame row
(+0x50) and the stock DSP never reads it (notes/T6.0c: flip-tested; beyond the tested machines and filters
[inferred]); no descriptor row has it and the sound map gives it stored id 0, so stock does not save it. With a row
and a stored id of its own (as vitel2's BLOCKS did for k 100, id 107, per our notes; not re-read today) the flip
would be an ordinary 0/1 parameter: saved, **lockable per step**, never negative, and its smoothed value could fade
the swap through mono in the DSP (`w x (1 - 2 f)`). Pieces: a new sound row (table growth for a sound row), a stored
id, the press toggling that row through `FUN_40037326` / the lock path, the DSP reading a second word. To check
first: that nothing of ours uses k 65 (the sampler builds), that a new stored id loads and saves, and what Elektron's
OS does with such a sound.

Neither route is small, and both end in a new DSP image and unit rounds. B gives the per-step swap and avoids every
negative-value question; A is fewer new tables but more hooks around Elektron's lock code.

## 5. Files

`out/SFN/`: `probe_build.py` (the emulator build), `sfn_trace.py` (the trace driver: key, encoder, set and lock calls;
`SFN_PROTO=1` the rule), `trace1/2.script`, `proto.script`, `saveload.script`, runs in `emu/`. Git-ignored.
