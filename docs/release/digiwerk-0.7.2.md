# Digiwerk 0.7.2

**[Digiwerk Patcher](https://naturarum.github.io/dn2-cfw/) now sends Digiwerk to the Digitone itself**, over USB, in
Chrome, Edge or Brave on a computer. Elektron Transfer still works too.

The machines, the effects and their sound are those of [0.7.1](digiwerk-0.7.1.md). If 0.7.1 runs on your Digitone and you
don't use Multitone, you don't need this update.

Digiwerk is custom firmware for the Elektron Digitone II on OS 1.12. It's one build, **DW72**, and you make it yourself
with the patcher, from Elektron's own OS 1.12 file. No Elektron firmware is in this release. **Not made or supported by
Elektron.**

## What's new since 0.7.1

- Added sending over USB to Digiwerk Patcher, for Digiwerk and for Elektron's own OS.
- Changed the power-on screen, which shows Elektron's OS number again: 1.12.
- Changed the start-up animation, which is now the place for Digiwerk's version.
- Changed where Digiwerk keeps its data in memory, out of the part that Multitone needs.

Your samples, slots, projects and sounds stay as they are.

## Good to know

- **Sending over USB** has been tried with Brave on a Mac. If it doesn't work for you, Elektron Transfer does the same job.
- **Multitone:** DW72 follows its description of what it asks of a firmware in a slot, and reports a good start to it. It
  hasn't run in a slot yet.

## The build

| build | brick check | played on a Digitone II | sha256 of the build |
|---|---|---|---|
| **DW72** | 12 of 12 | 30 Dec 2026 | `431f45e1426399ec80191200c5a071e7f9133517258bc956d6e2e1a61c3ad565` |

## Install

Back up your projects with Elektron Transfer first, then close Transfer. Open
[Digiwerk Patcher](https://naturarum.github.io/dn2-cfw/), drop Elektron's OS 1.12 file on it and click **SEND OVER USB**.
The README has the [step-by-step guide](../../README.md#install) and
[how to go back](../../README.md#going-back-and-recovery).

## Credits

The report of a good start comes from [Multitone](https://github.com/w0ts/multitone)'s firmware kit. Digiwerk builds on
other people's work: see the README's [credits](../../README.md#credits) and [CREDITS.md](../../CREDITS.md).
