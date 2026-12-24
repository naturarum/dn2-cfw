# DRV7: our own TUBE for the track drive, and the knob's picture (recipe DRTP, build T014)

2026-12-15. The owner, while testing T013: "i think i prefer the 2nd folder shape already. can we keep that?" and "for
T014 I want you to also rewrite the tube drive. Find something that sounds more analog and that has a bit more
range ... lean ... without taking any more memory or DSP like within a couple percentage points". Marks:
**[verified]** ran in sharcvm, the ColdFire emulator or a listing; **[inferred]** not checked. Nothing here ran on
the unit.

## 1. What "lean and more analog" can mean here

- The stock tube (DRV1): `u = clip(g x)`, three stages `p(u) = u (2 - |u|)`, `g <= 1`. An odd curve, so odd harmonics
  only; slope 8 g at 0 (7.9 at OVER 127); it reaches exactly +-1 and stays there.
- What the usual cheap "tube" recipes add (a web search on 12-15 found no ready lean algorithm, only the pieces): a
  **bias before the curve**, so the two half-waves saturate at different levels (even harmonics, a duty-cycle shift
  when driven hard), a DC blocker after it, and optionally a bias that follows the signal's level. Antialiased
  shapers (ADAA) need a divide and a sample of state.
- Left out, and why: anything with a divide or `RECIPS` (sharcvm's seed table is not the processor's, so no
  bit-for-bit check, and the stock listings we have never use it), a table, a filter or a level follower (new
  per-voice state: the owner asked for no more memory).
- The voice chain already has a DC blocker right after the pre-filter drive (0xb80c39, DRV1 1.1), so a biased curve
  needs none of its own.

## 2. The law built ("warm"), `tools/dspsplice/src/drv_tube.s`

```
gv = G (2 + K2 G)          G = the stock's ramped gain (0.1534 .. 0.9868 over OVER); K2 = 3.10771
u  = clip(gv x + B, 1)     B = 0.06
s  = p(p(u)) - SB          SB = p(p(B)) = 0.219251
y  = (s - x) w + x         the stock's wet: OVER 0 is the input bit for bit, OVER 1-16 fades in
```

- Two stages in place of three: a rounder knee (1 - (1 - |u|)^4).
- The gain map is 0 at G = 0 (no polarity flip in a voice's first block, unlike the folder's linear map), close to
  the stock's drive at low OVER, and about twice the stock's at the top.
- State: read, ramped and written as the stock tube does (the same six words). No new word.

Host model (`out/DRV7/ab_tube.py`, 0.8 sine at 442 Hz, 48 kHz, no oversampling; dB against the fundamental):

| | OVER | slope at 0 | 2nd | 3rd | aliasing | peak |
|---|---:|---:|---:|---:|---:|---:|
| stock | 16 | 1.33 | none | -22.1 | -91.9 | 0.68 |
| new | 16 | 1.39 | -22.4 | -21.5 | -91.0 | 0.85 |
| stock | 64 | 2.92 | none | -15.9 | -81.7 | 0.94 |
| new | 64 | 3.80 | -24.6 | -12.6 | -76.6 | 1.06 |
| stock | 127 | 7.89 | none | -10.8 | -66.1 | 1.04 |
| new | 127 | 16.61 | -36.5 | -9.7 | -52.0 | 1.07 |

So: even harmonics at every setting, strongest at low drive; more drive from the middle of the knob up; **more
aliasing at the top** (-52 dB against -66), which is what the extra gain costs without oversampling; a little louder
at low OVER. Renders: `out/DRV7/ab/` (`*_stock.wav`, `*_tube_T014.wav`; `*_bias.wav`, `*_warm.wav`, `*_knee.wav`,
`*_both.wav` are the first candidates, with a linear gain map).

Another candidate rendered, not built: "bias" (three stages, B = 0.04). At these levels its numbers are within a dB
or two of "warm"; it costs three more operations a sample.

## 3. Cost and room [verified]

- **526 instructions a call, the stock tube's own count.** 15 a sample.
- 266 bytes of code. It does not fit code2's tail (102 B, 72 kept), so it is linked in **L1 block 1 after code4,
  0x2e4f48-0x2e5052**: the room where SM1C's SAMPLE voice ran on the owner's unit (SM01, 12-15). Nothing of this
  build follows it before the data at 0x2e6000.
- **A build with both the SAMPLE voice and this tube needs another home for one of them** (the SAMPLE voice fills
  that room to within 14 bytes). The sample-machine work already needs a new code home (notes/SMP2).
- The stock tube 0x1cdb56 is no longer called from the voice path.

## 4. Checks [verified]

- **Standalone** (`out/DRV7/run_drv7.py`): output equals the float32 reference bit for bit over 40 knob-stepping
  blocks (ramp and sine); state words equal the stock tube's; w = 0 returns the input; kept registers unchanged.
- **Build DRTP**: no layout problem, 0 shift immediates, audit with no findings (19,674 instructions of ours).
- **Image** (`out/DRV7/verify_drv7.py`, every entry into drv_pre tapped): see `out/DRV7/verify_DRTP.txt`.
- **Pack T014**: every check ok (18). Quick brick check 7 PASS, 0 FAIL, 5 SKIP.

## 5. The knob's picture (drive-type 0.2, link record DT2)

- Row 0x131's display entry (RAM table 0x4243425c + 0x44 x row) holds the picture as a std::function; BW.RT, SR.RT
  and OD.RT share the invoker 0x400bc6e0 (PRE FLTR / POST FLTR). On the first tick after the table is built, row
  0x131's invoker becomes `drvt_glyph`; the other two rows keep stock's.
- The picture: the word TUBE or FOLD (3 x 7 font) and a small transfer curve (flat, ramp, flat; a zigzag), at the
  very place stock's two text lines sit (rows y + 1 .. y + 15, columns x + 2 .. x + 16), measured on the emulated
  screen against stock's. [verified] `out/DT2/emu/dt2-ui/02-fold.png`, `03-tube.png` (core + drive-type on stock).

## 6. Open

- OVER's range for both types is by ear from here.
- The new tube's level at low OVER is about 1.5 dB above the stock's.
- A sound made with the stock tube sounds different on this build at every OVER above 0.
- The branch predictor is on in this code (it runs every block, the benign case so far).
