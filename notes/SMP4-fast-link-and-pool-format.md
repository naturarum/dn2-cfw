# SMP4: the fast link and the full pool's format (study, 2026-12-16)

Step 2 of the sampler's road (the vault's "Digiwerk road to 1.0"), studied before the unit answers SM02 and SM03.
Read-only; nothing built. The question: how do 400 MB of samples get from a computer to the +Drive, and from the
+Drive into the DSP's memory at every start, in a time a musician accepts.

Marks: VERIFIED (read here, in our files or the stock image), INFERRED, THEIRS (another project's documents, not
our measurement). dn2mk2 is AGPL: facts and ideas from its docs, no code.

## 1. The three hops and what SM01 does today

| hop | SM01 | at that rate, 400 MB takes |
|---|---|---|
| computer to Digitone (USB SysEx) | one message of 235 bytes, then wait for its answer | not measured; SM03's `usb` line measures it |
| Digitone to +Drive | the stock block driver, 32 KiB a call | not a limit |
| +Drive to DSP (every start) | 24 bytes a frame in the SPI frame's tail, each piece answered | at best 36 KB/s (1,500 frames/s): over three hours |

The third hop is the one that decides the design: it happens at every power-on.

## 2. Ways into the DSP

| path | rate | state |
|---|---|---|
| the SPI frame's tail (SM01) | 24 B a frame; 36 KB/s if no frame waited | VERIFIED on the unit (SM01), slow by design |
| spare slots of the audio link (TDM slots 8-15, ColdFire to DSP) | 496 B a period, about 0.7 MB/s | THEIRS: dn2mk2 runs its pool over it on testers' units (docs/sampler.md, docs/link-research.md) |
| **the Digitakt's own page link** (Rapid GPIO to the DSP's link port 0) | not known; the Digitakt II loads its samples over it | see section 3 |

At 0.7 MB/s a full 400 MB pool takes about ten minutes. dn2mk2 lives with that by loading the samples of the
current kit first and the rest in the background (THEIRS).

## 3. The Digitakt's page link is half present in the Digitone

- The Digitone's main OS 1.12 holds a routine that sends one 4 KiB page with a header word over the Rapid-GPIO
  block: 0x400cfb0e (header, buffer, byte-order flag). It takes a lock (0x42441964), sends the header through
  0x400cf2dc, then 1,024 words through 0x400cf2dc or 0x400cf368, then waits and releases. VERIFIED (listing).
- The two word senders put each byte on RGPIO bits 15-8 with a strobe on bit 7 (0x8c000002), after waiting for
  bit 0 (ready). VERIFIED (0x400cf2dc-0x400cf366).
- **Nothing in the Digitone's OS calls 0x400cfb0e.** VERIFIED by a scan for absolute and relative calls and for
  pointers. It is the Digitakt's sender, carried along unused.
- The OS enables the Rapid-GPIO block at start-up (RGPIOBAR, our notes/prior-art-2026-10.md; dn2mk2's docs give
  the same). VERIFIED earlier, not re-read today.
- The DSP's end: on the Digitakt II a link-port receiver takes the pages under DMA (third-party research, cited
  in our prior-art note and in dn2mk2's docs). dn2mk2 reports that the Digitone's DSP has no such routine
  (THEIRS). Not checked here.
- **Not known: whether the Digitone's board connects those lines to the DSP at all.** The two instruments share
  the platform, which makes it likely; nothing proves it.

Why it matters: this is Elektron's own way of moving samples, the ColdFire's half is stock code that already
sits in the image, and it was built for exactly this job. If the lines are there, the DSP needs a receiver of
ours (link port 0, a DMA or an interrupt) and nothing else is in the way of a link several times faster than
the audio slots.

**How to find out, cheapest first:**

1. Readings on SM03, no new build: the Rapid-GPIO registers on the ColdFire (`cf 0x8c000000 8 2`: direction,
   data, enable; is the ready line high or low?) and the DSP's pin and link-port registers (`dsp ...`; the
   register addresses must come from Analog Devices' hardware reference, not from memory: to look up).
2. A probe build: a small link-port receiver in the DSP (in a code place SM03 proves), the ColdFire calling the
   stock sender 0x400cfb0e with a page of known words, the DSP's count and sum read back through the link. It
   answers "are the lines there" and "how fast" in one run.

## 4. The computer to the Digitone

- SysEx over USB MIDI, seven data bits a byte. SM01 waits for an answer after every 235-byte message.
- Two things would raise the rate without new ground: longer messages (the longest the OS delivers to our hook
  is not known) and several messages before each wait. SM03's `usb` line measures both: the longest message
  answered, the rate one at a time, the rate eight at a time.
- THEIRS: dn2mk2 ships a browser import tool over the same kind of link; its docs give no rate.
- Whatever the rate, a full pool is sent once and kept. Slow here is an inconvenience; slow in section 2 is a
  wait at every start.

## 5. The +Drive (notes/SMP3-plus-drive-room.md, a study by a subagent; one of its tables spot-checked here)

- In normal use the stock OS writes or erases nothing at or above sector 0x458000; FORMAT +DRIVE and the factory
  reset erase three fixed ranges below it. Spot-checked: the format routine 0x4012f612 has three erase loops in
  2,048-sector steps, as the study says. The rest VERIFIED by the subagent, not by me.
- The card as the OS sees it: 48,340,992 sectors (23 GiB) in the part table; the count is kept at 0x4461c6b0
  (VERIFIED: the read routine compares against it at 0x4012c8f4). SM03's `cf 0x4461c6b0 1` reads it on the unit.
- Our area from 0x7C0000 is clear of stock, of the factory audio buffer (from 0x458000) and of the Digitakt II's
  sample store as dn2mk2 reads it (from 0x5D8000). dn2mk2's own library starts at 0x700000 and runs to the end
  (THEIRS): the two firmwares would overwrite each other's samples. A header with a check sum detects it.
- The driver's erase (TRIM) has no bounds check of its own: any erase of ours must check its range itself.

## 6. A format for the full pool

SM01's image is one block: a directory and all frames, rewritten whole. For hundreds of megabytes it has to
become a small store:

- a head (magic, version, the directory's place and size, a check sum), written last;
- a directory of fixed entries: name, first sector, length in frames, rate, loop points, root note, a check
  word; room for groups (the multi-sample machine's zones) by an entry naming its group and key range;
- each sample as one run of whole sectors, so one sample can be added, replaced or removed without touching
  the others, and read or loaded by itself;
- everything bounds-checked against the area before the block driver is called.

That is also what makes the Samples page feel like a folder: a list of what is on the unit, one sample in or
out at a time. dn2mk2's library is built the same way (THEIRS: a superblock, an index of fixed entries, each
sample a contiguous run), which is evidence that it works with this driver.

Which samples are in the DSP at a given moment is then a second question: with a fast link, all of them after a
minute; with a slow one, the current project's first.

## 7. What decides the design, and what answers it

| question | answered by |
|---|---|
| is the upper DSP memory there | SM02 (built, waiting for the unit) |
| where can the engine's code live | SM03 (built) |
| how fast is USB, how long a message | SM03's `usb` line |
| is the Rapid-GPIO link wired to the DSP | readings on SM03, then a probe build (section 3) |
| does the audio-slot link work for us as for dn2mk2 | a probe build; needed only if the page link is not there |

The next build should therefore be one probe of the page link, with the audio-slot link as its fallback in the
same build if code room allows, on top of whatever SM02 and SM03 report.

## 8. Not done here

- The DSP's side of the page link was not read (the stock DSP image for a link-port routine or its absence).
- Register addresses for the readings in section 3 are not given: they need the hardware reference.
- No rate on any path was measured by us.
