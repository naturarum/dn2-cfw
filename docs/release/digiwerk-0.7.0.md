# Digiwerk 0.7.0

**The Digitone II now plays multi-samples.** **MULTI** is a machine for any synth track: many recordings spread over the
keyboard, one for soft notes and another for hard ones. A piano, a drum kit, a choir. Use an SFZ pack, or build your own
in the browser: **[Sample Library](https://naturarum.github.io/dn2-cfw/library.html)** puts your sound files on the keys
and sends them to the Digitone over USB.

Also new: a sample library on the +Drive, with folders and 1,016 slots for every project, and three new reverbs in
**MRB**: a room, a hall and a spring.

Digiwerk is custom firmware for the Elektron Digitone II on OS 1.12. It's one build, **DW70**, and you make it yourself
with [Digiwerk Patcher](https://naturarum.github.io/dn2-cfw/), from Elektron's own OS 1.12 file. No Elektron firmware is
in this release. **Not made or supported by Elektron.**

## What's new since 0.6.0

**MULTI**

- Added **MULTI** to MACHINE SEL, a multi-sample player for any synth track.
- Added velocity layers, round robin, choice by chance and loops, up to 512 recordings in one multi-sample.
- Added 127 multi-sample slots to every project.
- Added a SYN page with a map of the recordings, where the ones that sound light up.

**SAMPLER**

- Added a library on the +Drive with folders, for up to 16,255 samples and multi-samples.
- Added 1,016 sample slots to every project, in eight banks, in place of one list of 64.
- Added the +Drive to the sample list: FUNC + YES opens it, with folders and listening.
- Fixed short loops playing out of tune.
- Fixed SAMPLER staying silent with LEN at 0.

**[Sample Library](https://naturarum.github.io/dn2-cfw/library.html)**

- Added multi-samples, from SFZ packs or folders of sound files.
- Added an editor for building and changing multi-samples on a keyboard.
- Added a map of the project's slots.
- Added the knob and the value that bring a sound up on the Digitone.

**Effects**

- Added three reverbs to **MRB**, chosen with CHAR: **ROOM**, **HALL** and **SPRING**.
- Removed the old MRB reverb and the morph between its characters.

**Screen**

- Added the name DIGIWERK to the screensaver, in the calm between two rounds of the wave.

## What changes for sounds made on 0.6.0

Until Digiwerk reaches 1.0, sounds can change from one version to the next. From 1.0 on, a sound made on one
version will sound the same on the next.

In 0.7.0:

- Changed every kit that uses the reverb: MRB is new.
- Changed CHAR to a choice: 0 to 42 opens as ROOM, 43 to 84 as HALL, 85 to 127 as SPRING.
- Changed SAMPLER's loops: they are one or two frames longer, which puts short ones in tune.

Your samples stay. They are in the folder FROM 0.6 on the +Drive, and projects made on 0.6 find them in the same slots.

## Good to know about MULTI and SAMPLER

- A backup made with Elektron Transfer doesn't hold the library. Keep the sound files.
- dn2mk2, RIFT and Wishes keep samples in the same part of the +Drive. Past about 800 MB, theirs and Digiwerk's overwrite each other.
- Of an SFZ file, MULTI uses the keys, velocities, roots, tuning, volume, loops, round robin and random ranges.
- Sample Library needs Chrome, Edge or Brave on a computer, and Digiwerk 0.7. It links to the page for 0.6.
- On Elektron's OS a SAMPLER sound opens as FM TONE. MULTI sounds need Digiwerk 0.7 or later.

## The build

| build | brick check | played on a Digitone II | sha256 of the build |
|---|---|---|---|
| **DW70** | 12 of 12 | 29 Dec 2026 | `58115bf9135ec6b2fce8544e44a61b7a4b36d49f524c8210ef87038ff5bbd87e` |

## Install

Back up your projects with Elektron Transfer first. Then open [Digiwerk Patcher](https://naturarum.github.io/dn2-cfw/),
drop Elektron's OS 1.12 file on it, and send the result to the Digitone with Transfer. The README has the
[step-by-step guide](../../README.md#install) and [how to go back](../../README.md#going-back-and-recovery).

## Credits

Digiwerk builds on other people's work: see the README's [credits](../../README.md#credits) and
[CREDITS.md](../../CREDITS.md).
