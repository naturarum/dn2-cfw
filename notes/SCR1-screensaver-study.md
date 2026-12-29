# SCR1: a screensaver, a study (2026-12-22)

The owner: instead of turning the screen off, "a really cool animation ... some cool math thing", if it is possible
without bloat, instability or harm to the screen. Built since: 0.1 in 0.6.0, 0.2 with the name (section 6) in 0.7.0.

Marks: [verified] = read in the code or bytes; [inferred]; [unit].

## 1. What Elektron's OS does [verified unless marked]

`FUN_4002e322` (the UI's 30 Hz tick) counts ticks without input at +0xe4 of the Brain object. Limits set at boot in
0x4002cc90 (seconds): +0xec = 300, +0xf0 = 3600.

- **5 minutes:** panel command 0xb7 with 0: the lowest brightness (normal: 0xff, 0x7f or 0 by the brightness setting).
- **60 minutes**, only when the byte +0x48 of the transport object is 0 [inferred: the sequencer is not running]: a
  view of class `TimeoutView` goes on top, and panel command 0xbc with 0 is sent (its counterpart, 1, on waking)
  [inferred: the LEDs off]. The view fills the screen black; the panel itself is not switched off by the drawing code.
- Any key, encoder or the two events the view subscribes to reset the count and close the view; the key that wakes it
  is taken (`vslot02` returns 1).
- digiemu saw the same on the Digitakt II: TimeoutView at 59.8 emulated minutes, the panel black at 60.2.
- The owner remembers 15 to 20 minutes; the code says 5 (dim) and 60 (black).

## 2. How it could be done [inferred]

Two pointers in TimeoutView's vtable (0x40205c94): slot 4, the drawing (0x40205ca4, stock 0x4010e6d0), and slot 11,
the tick (0x40205cc0, stock 0x4010ebfc), which asks for a redraw. Counting, waking, keys and LEDs stay Elektron's. No
site of ours or of the sampler's is there. 974,868 B of mod room are free in the trial one-build (notes/JN1).

- The start time is one word (`movea.w #0xe10,A0` at 0x4002cd88). It also moves the LEDs' and the black's time, so our
  drawing would count on and go black itself at 60 minutes.
- **Wear.** The panel is an OLED [inferred: SSD1306-like format]: every lit pixel ages. Elektron's black after 60
  minutes protects it. An animation from, say, 15 to 60 minutes and then black lights the screen for no longer than
  today, and moves instead of holding one dimmed page. An animation without an end would wear it more than stock.
- **Open [unit]:** whether 0xbc 0 also switches the panel's light off. If it does, the call must be skipped while the
  animation runs.

## 3. The pictures (out/SCR1/screensavers.html, a model of the look at 128 x 64, one bit, one minute)

| | pixels lit, mean / most | busiest pixel lit | cost |
|---|---|---|---|
| Mandelbrot zoom (borders of the bands) | 31 % / 63 % | 76 % of the time | about 90 steps a pixel, 740,000 a picture: a picture a second at most, in slices |
| FM curve | 11 % / 16 % | 44 % | 300 points a frame |
| Tesseract | 5 % / 6 % | 43 % | 16 points, 32 lines a frame |
| Strange attractor | 9 % / 12 % | 51 % | 1,100 points a frame |

Our start-up animation draws up to 150,000 instructions a frame at the stock pace on the unit (notes/BM01); the last three
should be near that with a sine table [inferred, not written]. Mandelbrot at one bit is mostly noise once it zooms.

## 4. The owner's choice: a sine that folds (12-22)

"some kind of like wave folding action on a sine wave ... like we have on the boot screen. Folding and unfolding, maybe
changing the folding symmetry. Doesn't have to be long or ... complicated". Draft: **out/SCR1/wavefold.html** (the law in
out/SCR1/wavefold.js, whole numbers only, a 256-entry sine table as boot-mark's).

- One line across the whole screen. 11 s of folding (gain 1 to 4-6 and back, a raised cosine), 2 s as a plain sine,
  seven rounds with their own depth, bias (0 = even, + and - = the fold leans up or down) and width; 91 s, then again.
- The fold reflects at the edges (a triangle fold). It is not FM Drum's law, which FOLD uses.
- Lit pixels: 4.7 % on average, 10.8 % at most; the busiest pixel is lit 9 % of the time (the line drifts 3 rows up
  and down). Less than any candidate in section 3.
- 256 points a frame, one table read and one multiplication each. The C and its cost are not written or measured.
- **Settled 12-22**, the owner on this preview: "love the wavefolding sine! perfect".
- Part of 0.6 (the owner, 12-22: "Yes, in 0.6"), starting after 15 minutes, black at 60 as now.

## 5. Built (12-22): screensaver 0.1

elekloader fork, examples/screensaver-dn2 (ss.c, ss_art.h from scripts/ss1_art.py, mod.json), link record SS1
(scripts/ss1_build.py). Four sites: the limit 3600 -> 900 s (0x4002cd88), the lights-off call as the view opens (0x4002e43a), and
TimeoutView's draw and tick pointers. The view's own countdown word +0x7c counts the frames. After 45 minutes of drawing
the line goes flat, the screen is black, the lights go off with the OS's own command, and nothing is drawn any more:
60 minutes after the last input, as on the stock OS. While it draws, the lights stay on.

scripts/ss1_check.py on DW07's built code: 587 pictures over the 45 minutes equal the model, and the model equals the preview the
owner chose (267 pictures); 29,000 instructions a frame, a fifth of the start-up animation's worst; the lights go off
once, at the last frame. [verified] How it looks on the panel, and whether the lights-off command also cuts the panel: [unit].
On the unit, DW07, 23 Dec: "screensaver is good" (the owner). They found the screen dark after a long absence: the end at 60 minutes, as
intended. Start and end use one count: the idle count (0x4002e322) and the view's tick run in the same routine (0x4011d9ac to
0x4011d9e6), and the OS turns seconds into counts by 30. [verified]
Taking it out again: 'screensaver' and 'SS1' out of DW07's line in scripts/pack_build.py.

## 6. With DIGIWERK on it (28 December 2026)

The owner, after seeing the wordmark over the live wave in the jam's film: "for 0.7 can you also add some digiwerk branding to the
screensaver? ... i like the spirit of the folding sine but some branding would be even cooler". The model: out/SCR1/brand_model.py
(whole numbers only, as the C will be), the films beside it, at the unit's 30 pictures a second.

1. **The name in the calm** (`b`): the folding sine as it is; the calm between two rounds lasts 5.7 s instead of 2, the wave shrinks to a third and
   makes room, and the wordmark (43 x 7 cells, twice as large) comes and goes pixel by pixel, above and below by turns, seven places.
2. **The name folds** (`c`): the wordmark lies on the line; each of its columns moves with the wave, so it bends, folds and comes back.

| | pixels lit, mean / most | busiest pixel lit |
|---|---|---|
| 0.1 (0.6.0) | 4.7 % / 10.8 % | 9 % of the time |
| 1 | 5.2 % / 10.8 % | 18 % |
| 2 | 7.2 % / 11.3 % | 39 % (can drift further) |

Both far below a page that stands still. **Chosen: 1** (the owner, 28 Dec: "Love the calm one"). **Built as `screensaver-dn2` 0.2** (29 Dec; `scripts/ss2_build.py`, the numbers and the film in `scripts/ss1_art.py`): 697 pictures of the built code equal the film (`scripts/ss2_check.py DW70`),
68,192 instructions at most a picture (the start-up animation takes 150,110), the lights off once at the end. In DW70.
