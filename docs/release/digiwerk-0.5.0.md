# Digiwerk 0.5.0

Digiwerk is custom firmware for the Elektron Digitone II on OS 1.12. **Not made or supported by Elektron.**

**One build.** Up to 0.3.0, Digiwerk was a menu: in each FX slot you picked Elektron's effect or ours, and the
patcher made one of eight builds. Carrying all those combinations in the patcher had become too complex, so 0.5.0 is
one build, **DW01**, with everything in it: the build I play every day.

**A new patcher.** [Digiwerk Patcher](https://naturarum.github.io/dn2-cfw/) is now one page: a tour of every feature
on the Digitone's own screens, then the same three steps as before. Nothing to pick, nothing to install, and nothing
is uploaded. The Mac app is gone; the web page is the only patcher.

You make DW01 yourself, from Elektron's own OS 1.12 file. No Elektron firmware is in this release.

Digiwerk is a separate project from [Modwerk](https://modwerk.app), the community hub for Elektron firmware mods, and
a contributor to it.

## What's new since 0.3.0

- **MRB, a morphing reverb**, in the reverb slot. **CHAR** goes from a room through a hall to a spring; **SIZE**,
  **DEC**, **PRE**, **HPF** and **TONE** each do one thing.
- **WOW on Elektron's delay**: knob G on the delay page, a slow tape-like bend in the echoes' pitch. 0 leaves the delay
  exactly as Elektron's.
- **SPRD, the MULTI-MODE filter in stereo**: knob B on FLTR 2 moves the left cutoff up and the right one down. At 0
  it's Elektron's filter. Saved with the sound, and it takes p-locks.
- **vitel2's three**: **BLOCKS** (a track's trigs block another's on the same step), **POOL** (an LFO plays the
  preset pool) and **MIDI LFO3** (a third LFO on MIDI tracks).
- **ARP OFS IN SCALE** (SETTINGS > PERSONALIZE): the arp's step offsets move in the track's scale.
- **The stability pack**: MIDI-track LFOs in FRE and TRG run after a new project without waiting for a trig, a song
  whose stored row count is out of range no longer runs past its end, and the frame sent to the sound engine each
  block takes about a third of the time.
- **A new start-up animation.**

## What's in DW01

- **The effects:** CMP3, the 3-band master compressor; FLNG, the flanger; WOW on Elektron's delay; MRB; SPRD.
- **The base:** the Déjà vu LFO waves and KEY, LFO ONE and HALF, the arp's SHUF, RAND and TM, the arp on MIDI tracks,
  multitrack USB audio (USB MULTI/MIDI, 42 inputs), vitel2's three, ARP OFS IN SCALE, the stability pack and the
  start-up animation.
- **Gone:** TAPE, the tape echo (its code stays in the repository), and the eight-build menu.

Every feature is explained in the [README](../../README.md#whats-in-it) and on the patcher's page.

## The build

| build | brick check | played on a Digitone II | sha256 of the build |
|---|---|---|---|
| **DW01** | 12 of 12 | 10 Dec 2026 | `e28a3515d89479486b9330ee1341cbc3f43bee23654f9cda747afb056456cac4` |

## Install

Back up your projects with Elektron Transfer first. Then open [Digiwerk Patcher](https://naturarum.github.io/dn2-cfw/),
drop Elektron's OS 1.12 file on it, and send the result to the Digitone with Transfer. The README has the
[step-by-step guide](../../README.md#install) and [how to go back](../../README.md#going-back-and-recovery).

## Credits

Digiwerk builds on other people's work: see the README's [credits](../../README.md#credits) and
[CREDITS.md](../../CREDITS.md).
