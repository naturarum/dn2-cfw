# SMP5: the sample engine on paper (2026-12-16, with the owner's answers of the same day)

What the sampler side of Digiwerk is to be, without sizes. It began as a proposal with six questions; the owner
answered all six on 2026-12-16 (section 6), and sections 1, 2 and 4 are rewritten to match. What is proven and what
is open is in section 5.

## 1. One engine, several machines

The engine is one sample voice in the DSP, used by every sample machine. SM01's voice is its first form: it reads
a sample from memory, plays it at the note's pitch, and hands the sound to the track, where the Digitone's own
filter, amp envelope, LFOs and effects take over. That last part already works and stays as it is: a sample track
is a Digitone track in every other respect.

What the engine itself must learn, in this order:

1. **Where to play:** start, length, loop point, direction (forward, reverse, each once or looped).
2. **Which sample, by name:** a list with the samples' names instead of WaveTone's table names.
3. **Many samples in one sound:** a multi-sample, its samples spread over the keyboard (and later over velocity).
4. **Time and pitch apart:** stretch, as a machine of its own, last.

## 2. The machines

**SAMPLE (one sample).** One sample across the keyboard, C4 as recorded. Its page is the Digitakt II's Oneshot
page (owner: "like on the Digitakt sampler"). From the Digitakt II manual, appendix A.2.1, the first edition (the
PDF is dated 2024-04-04):

| | | |
|---|---|---|
| TUNE | pitch | 0 leaves it as it is; +/- 5 octaves |
| PLAY | play mode | FORWARD, REVERSE, FORWARD LOOP, REVERSE LOOP |
| SAMP | which sample | a list by name; the first position, OFF, plays nothing; can be locked per step |
| STRT | start | where playback starts |
| LEN | length | start + length is the end of what plays |
| LOOP | loop position | where playback returns to from the end, in the two loop modes |
| LEV | level | level of the sample |

That is seven parameters, in the manual's order. Which of the eight knobs each sits on is in a picture the text
copy did not give: to be read off before the page is built. Page 2 on the Digitakt holds the same parameters over
a view of the sample's waveform, and holding the page key shows the sample's name. What a loop's length in time
depends on there (the trig's LEN, the amp envelope) is the Digitone's own trig length and amp envelope here.

Changed against the first sketch: no FINE, no ping-pong, PLAY's four modes as the Digitakt names them.

**MULTI (a multi-sample).** A multi-sample is one sound made of many samples: a piano sampled every few notes, a
drum set with one sample a key, each sample with its own key range, tuning and level. A multi-sample pack is its
files: an SFZ file and the audio files it names. Packs are made and converted only in the browser (a converter for
SFZ on the Samples page); nothing is put together on the Digitone, where a multi-sample is one named thing to
choose. Its page there follows SAMPLE's as far as the parameters make sense for many samples at once (TUNE, the
choice by name, STRT, LEV); the rest is open until the SFZ subset is fixed. There is no third machine for drum
sets: they are multi-samples.

**STRETCH.** Later, its own machine, as you said. Not sketched here.

## 3. What follows from the Digitone itself

- **Parameter locks come for free.** SAMP is a parameter like any other, so a different sample on every step of
  one track works as soon as SAMP is a real parameter. That is a drum track from one SAMPLE machine.
- **Voices.** The Digitone's 16 voices are shared by all tracks as now; a sample voice is one of them.
- **Room.** Mono at 48 kHz is 96 KB a second: 400 MB is about 70 minutes. Stereo would halve that and needs a
  second look at the voice path, which is mono per voice in the Digitone.
- **Names on the screen** and the pages above are work on the main processor's side, which the emulator can show
  before anything is flashed.

## 4. The Samples page becomes a library

One sample in or out at a time, names, multi-sample packs (an SFZ file and its audio files, converted in the
browser), how much room is left. The Digitone keeps them on the
+Drive; which of them are in the DSP's memory at a given moment depends on how fast the link turns out to be
(notes/SMP4).

## 5. Proven, and open

| | |
|---|---|
| a sample voice through the track's filter, amp and effects | proven on your unit (SM01) |
| samples on the +Drive, loaded at start | proven on your unit (SM01), small |
| the memory for a large pool | SM02, waiting for the unit |
| room for the engine's code | SM03, waiting for the unit |
| a fast way from the +Drive into the DSP | studied (notes/SMP4), not probed |
| pages, names, multi-samples | not started; mostly checkable in the emulator |
| the SFZ converter in the browser | not started; which part of SFZ it reads is open |

## 6. Decided by the owner (2026-12-16)

1. **The SAMPLE page:** like the Digitakt's sampler (section 2).
2. **Mono.** Stereo is not needed.
3. **Multi-samples are made in the browser only**, with an SFZ converter there ("I think", so the converter's form
   is still the owner's to confirm).
4. **A sample is chosen by name** on a knob, "at least for now". No browser screen with folders for now.
5. **No "kit", no "set":** the usual words. A multi-sample; an SFZ file with its audio files is a multi-sample pack.
   No third machine.
6. **The names stand:** SAMPLE, MULTI, STRETCH.
