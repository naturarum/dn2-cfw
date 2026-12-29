# Digiwerk 0.7.1

**Digiwerk's samples now lie in the same library as those of dn2mk2, RIFT and Wishes.** None of them writes over another
any more, and they share the +Drive's space. If one of those firmwares has samples on your Digitone, use 0.7.1 and not 0.6.0
or 0.7.0.

Everything else is [0.7.0](digiwerk-0.7.0.md): **MULTI**, the multi-sample machine, the sample library with
[its page](https://naturarum.github.io/dn2-cfw/library.html), and three reverbs in **MRB**.

Digiwerk is custom firmware for the Elektron Digitone II on OS 1.12. It's one build, **DW71**, and you make it yourself
with [Digiwerk Patcher](https://naturarum.github.io/dn2-cfw/), from Elektron's own OS 1.12 file. No Elektron firmware is
in this release. **Not made or supported by Elektron.**

## What's new since 0.7.0

- Fixed Digiwerk and dn2mk2, RIFT or Wishes overwriting each other's samples on the +Drive.
- Fixed a step's sample lock keeping the track's sample after a single click in the list.
- Fixed the KEY LFO wave using the wrong root when only SCALE or only ROOT was set per track.
- Added Digiwerk's samples to the library of those firmwares, in the folder DIGIWERK.

Your samples, slots and projects stay as they are. The first start enters every sample into the shared library.

## Good to know with dn2mk2, RIFT or Wishes on the same Digitone

- Delete Digiwerk's samples in Digiwerk. One that you delete over there comes back, as long as nothing else was stored in
  its place.
- Don't delete the entry "DIGIWERK LIBRARY - DO NOT DELETE". It keeps the place of Digiwerk's own list.
- A multi-sample shows up over there as one long sample.
- Their samples don't show up in Digiwerk.
- Erasing the mod data in dn2mk2 or RIFT, or the samples in Multitone, erases Digiwerk's library too.
- A project belongs to the firmware it was made with: SAMPLER and MULTI tracks become other machines over there.

## The build

| build | brick check | played on a Digitone II | sha256 of the build |
|---|---|---|---|
| **DW71** | 12 of 12 | 29 Dec 2026 | `1f2f9220250c1dd7ad22be2ed4e06eff8767ea0ac9655d44c6c78cf10072a5b1` |

## Install

Back up your projects with Elektron Transfer first. Then open [Digiwerk Patcher](https://naturarum.github.io/dn2-cfw/),
drop Elektron's OS 1.12 file on it, and send the result to the Digitone with Transfer. The README has the
[step-by-step guide](../../README.md#install) and [how to go back](../../README.md#going-back-and-recovery).

## Credits

The KEY fix was found in the port of the wave to [Wishes](https://github.com/w0ts/dn2-wishes). Digiwerk builds on other
people's work: see the README's [credits](../../README.md#credits) and [CREDITS.md](../../CREDITS.md).
