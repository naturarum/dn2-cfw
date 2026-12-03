# WOW01: wow on Elektron's own delay, from the main processor only (study, 2026-12-03)

The owner's idea: a simple WOW (and flutter) control on the stock delay, on the delay page's free knob G, no DSP cost,
for the builds that keep Elektron's delay; the tape delay stays as an option.

## How

The ColdFire sends the delay's TIME to the DSP as a frame word (knob << 8, a fractional low byte allowed) once per
32-sample block. The stock delay glides its read point to a new TIME (a tape-like pitch bend, T3.11). So a ColdFire
mod can add a slow wave to the TIME word every frame. Measured in sharcvm with Elektron's delay code
(`scripts/wow_study.py`, out/WOW01/): TIME 31 at 120 BPM (0.5 s), a 1 kHz tone, FDBK 0, the echo's pitch from zero
crossings in 20 ms windows, the glide's lag fitted.

## Results [verified in sharcvm]

| wobble rate | depth that comes through | lag |
|---|---|---|
| 0.25 Hz | 110 % | 165 ms |
| 0.55 Hz | 94 % | 155 ms |
| 1 Hz | 87 % | 130 ms |
| 1.5 Hz | 66 % | 110 ms |
| 2 Hz | 44 % | 85 ms |
| 4 Hz | 22 % | 55 ms |
| 8 Hz (flutter) | 0 % | - |

- **Wow works**: 0.2-1 Hz, up to about 2 % pitch, passes nearly whole; above 1 Hz the glide smooths it (a mod can
  pre-scale up to about 1.5 Hz). **Flutter (4-20 Hz) does not**: the glide removes it. Real flutter needs DSP code.
- The glide's speed moves in steps of about 0.11 % pitch (about 2 cents): a wow is a fine staircase of pitches,
  below what an ear separates; no added high-frequency energy (the renders' second-difference energy is the same as
  without wow, 4.5-5.1e-5).
- The frame word's 1/256 knob step (2.9 samples at 120 BPM) does not matter: quantised and unquantised renders are
  identical.
- Listening renders: out/WOW01/music_{1_dry, 2_wow0.4_slow, 3_wow0.8, 4_wow2_worn}.wav (plucks and a chord, FDBK 40,
  dry + wet at VOL 100).

## What a mod would be [proposal]

- ColdFire only, in every build with Elektron's delay. WOW on the delay page's knob G (row 0x7a, which echo-names puts
  AGE on in the tape builds; free in the others): 0 = off (stock, bit for bit), up to about 2 % at the top, a 0.3-0.7
  Hz wave plus a slow random drift (as tape speed wanders), on the ColdFire's frame hook after the smoother.
- Unknowns before a build: where to add the wobble (the smoothed FX word before the frame, or the frame itself), that
  the delay's TIME word is the one at 0x80005e60's FX part, saving the WOW value with the kit (row 0x7a is a stock
  hidden FX row: saved with the kit as stock saves it [to check]), and the unit's own glide matching sharcvm's.
- The tape echo (TE01) keeps its own WOW and FLUT.

## The mod: delay-wow 0.1 (built 2026-12-03)

`vendor/elekloader/examples/delay-wow-dn2` (dw.s, dw.c, mod.json), our code, GPL-2.0-or-later.
- Site 0x4002717e: the frame handler's only call of the FX smoother (`jsr 0x400db28e`) -> `jsr dw_smooth`, which calls
  it with the same argument, then dw_frame, and returns its d0. dw_frame adds the wave to the smoothed TIME (row 16 k 32,
  0x800068e4 + 0xcc2 + 64) for this frame only; the smoother's state (0x8000de60) and the kit are untouched. (The
  frame census on PT1: after 120 passes the frame's 0xa08, 0xa0e, 0xa16, 0xa18 equal the smoothed k 32, 35, 39, 40.)
  notes/T2.9's unshipped trig-slide also hooks 0x4002717e.
- The knob: row 0x7a (k 40, "Delay FX Routing", stored id 16, 1 in every kit, never read by the stock DSP) as echo-names'
  AGE: maximum 127, "Delay Wow" / "WOW", the plain number, the display entry from row 0x75, page 17's G. So never in a
  build with echo-names (the tape echo); the linker refuses the pair (same sites).
- The wave: 0.55 Hz + 0.45 x 0.13 Hz, integer only (a 256-step sine table), depth 2 % x (v / 127)^2 scaled by the
  frame's tempo word (0xd8 = 120 x BPM) and by 1 / 0.94; WOW word <= 0x100 (0 and 1) leaves TIME as it is.
- Checks: scripts/dw1_unit.py (dw_frame from DW1's warm snapshot, 9,000 frames per case): WOW 0 and 1 change nothing;
  WOW 64 +-36 words, 127 -146..+126 at 120 BPM, scaled at 81 and 160 BPM; registers kept; no other FX word touched.
  scripts/dw1_pitch.py (those words through Elektron's delay in sharcvm, a 1 kHz tone): peak pitch 0 / 0 / 0.58 % /
  2.12 % (WOW 0 / 1 / 64 / 127 at 120 BPM), 2.09 % at 81 BPM, 2.05 % at 160 BPM with TIME 5. Renders out/DW1/wow*.wav.
  scripts/dw1-ui.script: WOW on G, "Delay Wow=..." while turning, dw_state 1, page 17's G = 0x7a.
- D04A = EFEM + PTEM's mods + delay-wow (pack_build STAB): every pack check ok.
