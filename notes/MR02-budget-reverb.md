# MR02: MRB, the morphing reverb on a budget (step 1: C, cost, renders)

2026-11-09. The owner, after MR01's cost (87k-158k): "we should aim to build a reverb that is around the stock
reverb in cpu use." Marks: **[verified]** = run here (Mac build, sharcvm), file named; **[inferred]** = reasoned.
Nothing flashed, committed or pushed. Evidence: `out/morph/mrbcheck_v2.json` (39 cases), `out/morph/ab/`
(renders, `compare.json`, `impcmp.json`, the A/B page `index.html`), version 1 kept in `out/morph/mrb_v1.c`.

## 1. Design (`fx/mrb.c`, `fx/mrb.h`)

The same idea and page as MRPH (A PRE, B DEC, C CHAR room-hall-spring, D SIZE, E HPF, F TONE; the three
character end points are MRPH's, lines 0-3 of its eight), redesigned for selcc's cost:

- the tank at 24 kHz (16 samples a block), the spring's half-bands down (one allpass a branch) and up (two);
- mono in (L + R), stereo out; 4 lines, two levels of rotations; 4 diffusers; 3 early taps a side;
- the spring's dispersion on lines 0 and 1, 6 stretched allpasses (z^-4) each;
- TONE's low-pass on the input (a linear tank: the same as on the output, one filter instead of two);
- every delay read once a block, linear, the fraction ramped; delays move at most a sample a block (a knob
  turn bends the pitch at most about a semitone instead of clicking);
- coefficients only when a knob moves, a quarter a block; the absorption pole squared (the corner of
  MRPH's 48 kHz filter at 24 kHz).

## 2. Cost [verified: mrphcheck `--src mrb`, 39 cases x 2 s, every one bit-identical SHARC = Mac, state too]

| | instructions a block | DSP load |
|---|---:|---:|
| stock reverb | 14,563 | 2.9 % |
| **MRB, knobs still (every CHAR)** | **19,016** | 3.8 % |
| MRB, knobs moving (mean) | 20,570-20,880 | 4.1-4.2 % |
| MRB with 4 dispersion stages (`-DMB_STAGES=4`), still | 17,922 | 3.6 % |
| the spring (SPNG) | 22,108 | 4.4 % |
| MRPH, the full port | 87,000-158,000 | 17-32 % |

Load = instructions / 499k (the block at 1,500 blocks/s). Where it goes (spring end, still): early taps +
pre-delay + diffusers 5.3k, tank 4.0k, dispersion 3.3k, up-sampler 1.9k, input 1.9k, control 1.2k, line reads
1.0k. Version 1 (separate loops, everything every block) was 30.3k. Code 22,536 B (selcc -O1, before any
compiler-fix pass), stack 592 B, state 104 KB of the stock reverb's 364 KB.

## 3. Against the original [verified: `out/morph/ab/`]

- Decay per band (impulse, against the float port, which matches the original to rounding): 250 Hz and 1 kHz
  within 2-7 %, 4 kHz 10-15 % shorter (hall 2.55 -> 2.25 s).
- Loudness (RMS, same knobs): within about +-2 dB on clave, pad, chords and drums, except room on pad and chords
  (-5 dB) and small on drums (-5 dB): mostly the mono input (a wide stereo source loses up to 3 dB) [inferred].
- Echo density (normalised, 50-500 ms): the same (1.07-1.18 against 1.12-1.16); room denser (1.39).
- The tail stops at about 11 kHz (the 24 kHz tank).

## 4. Three more selcc miscompiles [verified, each fixed and checked bit-identical]

- **A float passed on the stack, used in a loop**: `mb_diff`'s fifth argument was kept in R1, and R1 was reused
  for `g * u` inside the loop: the coefficient was 0 after the first sample. Kernels now take at most three
  arguments, or copy a stack argument to a local.
- **`p + a + (b & m)`**: the last term was not scaled to floats (`s->mem + s->pseg + (s->t & MASK)` wrote the
  pre-delay 12 samples off). Offsets are summed as integers, then added to a local pointer once.
- **A void function ending in a `switch` gets no return**: `mrb_set` (and MRPH's `morph_set`, and the harness's
  `mrphdrv`) ran on into the next function; on the SHARC every knob set also snapped. This was MR01's open
  moving-knob mismatch: `morph_set` fixed the same way, its moving case is now bit-identical. A scan of every
  selcc `.s` under `out/` found the pattern in no code that ran on the unit (the DC builds' shared epilogues and
  the test drivers only).

## 5. Open

- The owner's ear (the A/B page). Trims if wanted, each measured or from the profile: 4 dispersion stages
  -1.1k (weaker drip), the up-sampler with one allpass a branch about -1k (images at 13-14 kHz -8 to -14 dB),
  2 early taps a side about -0.7k, 3 diffusers about -0.4k [inferred for the last three].
- Code size: 22.5 KB, more than the spring's 13.6 KB in code2; fitting it in the proven code space is the
  build step's work.
- Like the spring, MRB's output reaches exact 0 in silence (the flushes); see SP02 section 8 before a unit build.

## MRB 0.2: CHAR is character only (DW02, 2026-12-08)

The owner, after a few days with DWK1: "it seems like character also changes the size and that's what I feel like I'm
hearing ... size needs to be one parameter and nothing else changes size. same goes for decay time. CHAR really needs
to be confined to its character and nothing else." Right: each end point carried its own line lengths (room mean
14.25 ms, hall 55.5, spring 67), pre-delay (2, 28, 18 ms), early-tap span (35, 70, 40 ms) and decay scale (0.35, 1,
0.9), so CHAR moved the size, the pre-delay and the decay time with the character.

The change (`fx/mrb.c`, tables only; the shipped tables kept in `out/morph/mrb_v2.c`):
- every end point's lines at the hall's mean, 55.5 ms, their own ratios kept: room 31.2 / 44.8 / 60.4 / 85.7, spring
  45.6 / 52.2 / 58.8 / 65.4 (hall unchanged);
- the same built-in pre-delay (16 ms) and early-tap span (48 ms) everywhere, both still scaled gently by SIZE; PRE adds
  on top as before;
- decay scale 1 everywhere: T60 = 0.3 s x 2^(6.907 DEC) at every CHAR (the absorption is worked out per line from T60
  and the line's own length, so the lines' lengths do not move it);
- the output gain re-balanced (room 0.8 -> 1.41, spring 1.45 -> 1.42) so the characters are equally loud: the pad at
  SIZE/DEC 64, TONE 70 measures -11.0, -11.4, -10.9, -12.3, -10.9 dB at CHAR 0, 32, 64, 96, 127 (before: -15.7,
  -11.3, -11.0, -9.8, -12.5) [verified: the Mac build, renders through out/morph/ab/mrbr.c, measured with its compare.py].
- CHAR keeps: the lines' ratios, the early taps' level, the coupling, the spring's dispersion, the line modulation,
  the input band, the diffusion and the output gain.

A small room is now CHAR 0 with SIZE low (SIZE 0 gives the old room's line lengths, 0.25 x 55.5 = 14 ms mean).

Checked: mrphcheck `--src mrb` (39 cases, 1 s): every case and the state bit-identical SHARC = Mac, cost unchanged
(19.0k still, 20.4-20.9k moving) [verified: `out/morph/mrbcheck_v3.json`]. EFEM and SF1F's DSP rebuilt with it;
verify_sf1 SF1F PASS (SPRD 0 bit-exact against the new EFEM, the spread exact, worst block 59.6 %). Before/after
renders (chords, drums, pluck; room, hall, spring; SIZE/DEC 64, TONE 70, dry + 0.6 wet): `out/morph/char-only/`.

## The owner finds it tinny: measured, and a change of six numbers (27 Dec 2026, not built)

The owner: "I feel its sound is tinny on many configurations". Impulse responses on the Mac (MRB from fx/mrb.c, Elektron's reverb from its own code in sharcvm), 48 kHz, TONE 70; `out/morph/tone/tone.c`. [verified offline; what the owner
hears on the unit is a separate question: the listening page `out/morph/tone/listen.html`]

**1. Bass is missing at both ends of CHAR.** The characters' own low cut (one-pole, room 90 Hz, hall 25, spring 160) sits under HPF, so HPF 0 does not remove it. Level at 40 / 63 Hz against 1 kHz, SIZE and DEC 64:

| | now | T2 | Elektron's |
|---|---|---|---|
| CHAR 0 | -8.3 / -6.9 | -2.8 / -3.7 | -0.6 / -0.5 |
| CHAR 64 | -2.9 / -3.3 | -2.5 / -3.5 | |
| CHAR 127 | -12.8 / -9.2 (125 Hz: -3.6) | -4.9 / -3.0 (125 Hz: -0.2) | |

**2. It rings.** Four lines where Elektron's has eight: fewer resonances, further apart. Spread of the spectrum in 2 Hz steps, 125 Hz to 1 kHz (smooth = low): Elektron's 4.3 dB; MRB now 7.0 (CHAR 0), 6.3 (CHAR 64), 5.5 (CHAR 127); T2 5.3, 5.4, 5.5. At small
sizes (SIZE 20) T2 hardly helps: 6.5 -> 6.0. An allpass in lines 2 and 3 made it worse. A real cure is more lines: a redesign, not studied.

**T2**, tables only, `out/morph/tone/mrb_t2.c`: room low cut 90 -> 25 Hz, movement 0.08 -> 0.60 ms at 0.35 -> 0.45 Hz; hall 25 -> 20 Hz, 0.45 -> 0.80 ms; spring 160 -> 50 Hz. The compiled program differs in six constants and nothing else; mrphcheck, 37 cases
of 0.5 s: bit-identical SHARC = Mac, cost unchanged (19.0k still, 20.4-20.9k moving). No code room needed (RC7A has 14 to 132 bytes left a region, so nothing that adds code fits).

**To hear:** the deeper movement on held pads (a slight wobble), and kicks in the reverb, whose lows now stay in the tail (HPF takes them out). The output gains were not balanced again: T2 is 0 to 0.7 dB louder at 1 kHz. A kit that uses
MRB will sound different: for the release notes. **Dropped the same day:** the owner wants a bigger rework in 0.6.1 (notes/MR04).
