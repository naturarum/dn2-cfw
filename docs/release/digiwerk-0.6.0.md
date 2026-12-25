# Digiwerk 0.6.0

**The Digitone II now plays your own samples.** **SAMPLER** is a machine for any synth track, with a library of 64
samples on the +Drive. A sample runs through the track's filter, overdrive, envelopes, LFOs and sends like any other
machine, and with a p-lock any step can play a different one. Fill the library from your browser:
**[Sample Library](https://naturarum.github.io/dn2-cfw/library.html)** sends your sound files to the Digitone over USB.

Also new: two track overdrives, **TUBE** and **FOLD** (Elektron's FM Drum wavefolder, for any track), a delay **WOW**
that turns random in its upper half, and a screensaver.

Digiwerk is custom firmware for the Elektron Digitone II on OS 1.12. It's one build, **DW07**, and you make it yourself
with [Digiwerk Patcher](https://naturarum.github.io/dn2-cfw/), from Elektron's own OS 1.12 file. No Elektron firmware is
in this release. **Not made or supported by Elektron.**

## What's new since 0.5.0

**SAMPLER**

- Added **SAMPLER** to MACHINE SEL, a mono sample player for any synth track.
- Added a library of 64 samples on the +Drive.
- Added [Sample Library](https://naturarum.github.io/dn2-cfw/library.html), a web page that sends sound files
  to the Digitone over USB.
- Added a SYN page with the sample's waveform, its start, end and loop point, and a playhead for each voice.
- Added forward, reverse, forward loop and reverse loop playback.
- Added p-locks and LFOs on SAMPLER's knobs, the choice of sample included.

**Effects**

- Added **OD.TY**, the track overdrive's type, in place of OD.RT on the FX page: **TUBE** or **FOLD**.
- Added **TUBE**, a new overdrive, in place of Elektron's.
- Added **FOLD**, Elektron's FM Drum wavefolder, for any track.
- Added a random half to the delay's **WOW**, from 64 to 127.
- Removed the overdrive after the filter (POST): TUBE and FOLD both run before the filter. This is an intentional
  choice, made because I almost never use post-filter drive.

**Screen**

- Added a screensaver, a folding sine wave, after 15 minutes without input.

## What changes for sounds made on 0.5.0

Until Digiwerk reaches 1.0, sounds can change from one version to the next. From 1.0 on, a sound made on one
version will sound the same on the next.

In 0.6.0:

- Changed every sound with the overdrive set to PRE and OVER above 0: it plays through TUBE.
- Changed every sound with the overdrive set to POST and OVER above 0: it plays through FOLD, before the filter.
- Changed every kit with WOW above 64: the wobble is random.

Sounds with OVER at 0 and kits with WOW at 64 or below are as in 0.5.0.

## Good to know about SAMPLER

- The library belongs to the Digitone, not to a project. A sound keeps the number of its slot.
- A backup made with Elektron Transfer doesn't hold the samples. Keep the sound files.
- Sample Library needs Chrome, Edge or Brave on a computer.
- On Elektron's OS a SAMPLER sound opens as FM TONE.

## The build

| build | brick check | played on a Digitone II | sha256 of the build |
|---|---|---|---|
| **DW07** | 12 of 12 | 23 Dec 2026 | `7014b16e2652365d75dc62d97decb392934928dd0aa18c1982cf19fa73a055cc` |

## Install

Back up your projects with Elektron Transfer first. Then open [Digiwerk Patcher](https://naturarum.github.io/dn2-cfw/),
drop Elektron's OS 1.12 file on it, and send the result to the Digitone with Transfer. The README has the
[step-by-step guide](../../README.md#install) and [how to go back](../../README.md#going-back-and-recovery).

## Credits

Digiwerk builds on other people's work: see the README's [credits](../../README.md#credits) and
[CREDITS.md](../../CREDITS.md).
