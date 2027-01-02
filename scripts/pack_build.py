#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The packs of Digiwerk 0.3.0 (notes/R1.12-packs-0.2.md; 0.2.0's in git at v0.2.0): base 0.3 (BA05's main OS without
its effects' mods, plus usb-multi 0.4, UM04's: USB MULTI/MIDI, the fourth USB CONFIG choice) with each combination of
our four effects that fits. A pack is named by the four FX slots in order, compressor, chorus, delay,
reverb: C, F, T, S where ours runs, E where Elektron's does (EEEE: the base alone).

    venv/bin/python tools/dspsplice/build.py NAME         first, for the ten new DSP sections (build.py PACKS)
    venv/bin/python scripts/pack_build.py NAME [NAME ...] | --all

The DSP: EEEE Elektron's section 7; CFEE DC02's (BA05's, on the unit), CFTE TE01's, each as built; the other eleven
from build.py's pack recipes (since 0.3.0 CFES too, the spring's code without the peephole pass). The main OS: base
0.3's mods (core, os-version, lfo-dejavu 0.2, arp-modes 0.3, boot-mark 0.2, arp-midi 0.1, usb-multi 0.4) and each
effect's own (C: param-grow, param-rows, comp-ui, comp-link; F: flanger-names, flanger-sync; T: echo-names; S:
spring-names), every .elemod file sha256-pinned to the build that made it (BA05, TE01, SP02, UM04), in BA05's order,
then echo-names, then spring-names, then usb-multi; elekloader.patch --version NAME.

Writes out/NAME/NAME.syx (+ .sha256), NAME.main.bin, build-NAME.json, build/. Checks (all must hold, or no .syx is
written):
  - the pins: stock 1.12, BA05.syx and its build record, each mod file, the DSP section and its build record (for a
    new one: no layout problem, every code section where our code ran on the unit, every function reached, the
    hooks of the effects it has, every other slot's hooks stock);
  - the mods: exactly the base's and the pack's effects', in that order; elekloader's lint;
  - the container: the ELE3 header BA05's but the version field; sections 2, 4, 5, 8 stored byte for byte as in
    BA05.syx (stock); section 7 stored as in the DSP's .syx (EEEE: stock) and depacking to the intended section;
    section 3 as elekloader packed it; the main OS depacks to the patcher's image and rebuilds from its .elemod files,
    layout and map byte for byte;
  - the stock part of the main OS: every byte that differs from Elektron's lies in one of the linked mods' sites;
  - CFTE: the main OS UM04's byte for byte (they differ in the version field only).
"""
import argparse
import hashlib
import json
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
sys.dont_write_bytecode = True
import t65_build as T  # noqa: E402
import ob01_build as OB  # noqa: E402

TOOL, STOCK, STOCK_SHA, EL, ELPY = T.TOOL, T.STOCK, T.STOCK_SHA, T.EL, T.ELPY
LOAD, STOCK_END = T.LOAD, T.STOCK_END
OUT = os.path.join(ROOT, 'out')
BA05_SYX_SHA = '1a345a94270797bf3e6e43f4b52bdf1b2303294b3f62e0b60714cae8a968eaf8'
PACKS = ('EEEE', 'CEEE', 'EFEE', 'EETE', 'EEES', 'CFEE', 'CETE', 'CEES', 'EFTE', 'EFES', 'EETS', 'CFTE', 'CFES', 'EFTS',
         'EEEM', 'CFEM', 'CEEM', 'EFEM', 'EETM', 'EFTM')   # 0.4.0: MRB in every combination that fits
BASE = ['core', 'os-version', 'lfo-dejavu', 'arp-modes', 'boot-mark', 'arp-midi', 'usb-multi']
FX_MODS = {'C': ['param-grow', 'param-rows', 'comp-ui', 'comp-link'], 'F': ['flanger-names', 'flanger-sync'],
           'T': ['echo-names'], 'S': ['spring-names'], 'M': ['morph-names']}
# MR03 (notes/MR03-eeem.md): the 4th letter M is MRB, the morphing reverb (the reverb slot, as S), with morph-names,
# pinned by MR03's link record (scripts/mr03_names_build.py), and the DSP's fault tones (two park patches)
# the DSP sections built before the packs, as built (the build that made them and its record)
REUSED = {'CFEE': ('DC02', '9fd315f922f4ea71952d3e0074132ac3df50ae532ba058da39bf032e677b1026'),
          'CFTE': ('TE01', '48993b82e1b6eccfaba02ca1dc4929ab69ced0646e2299527fe31b62b80ba458')}
SAME_MAIN = {'CFTE': 'UM04'}
# SF01 stage 2 (2026-11-18): the stereo Multimode probes: a pack's main OS (the base's mods and its effects') with a DSP
# section of build.py's SF recipes (the pack's DSP plus the stereo filter's 12 hooks, src/sf_glue.c)
# SF01 stage 3: SF1E and SF1M, the stereo filter with its SPRD knob (filter-spread, FLTR 2 knob B, pinned by SF1's link
# record, scripts/sf1_names_build.py); the stage-2 probes SFP1 and SFPM were built from the stage-2 DSP recipes (removed)
PROBES = {'SF1E': 'EEEE', 'SF1M': 'EEEM', 'SF1F': 'EFEM', 'SF2F': 'EFEM', 'SF3C': 'CFEM', 'SF4C': 'CFEM', 'SF5C': 'CFEM', 'SF6C': 'CFEM', 'SF7C': 'CFEM', 'SF8C': 'CFEM', 'SF9C': 'CFEM', 'SFGC': 'CFEM',
          'SM1C': 'CFEM', 'DRVN': 'CFEM', 'DRVP': 'CFEM', 'DRQN': 'CFEM', 'DRQP': 'CFEM'}    # SF1F (12-03): the stereo filter on EFEM; SF2F (12-08) its BW.RT fix
# ST1, the stability pack (notes/CS02-community-sweep.md, 2026-11-30): a pack's build with lfo-dejavu 0.3 (0.2 + the
# MIDI LFO freeze fix) for 0.2 and stability 0.1 (song guard, the faster frame send) before usb-multi, both pinned by
# ST1's link record (scripts/st1_build.py); the DSP is the named pack's. VT1 (12-03): the same plus vitel2's BLOCKS,
# POOL (lfo-preset-shuffle) and MIDI LFO3 (1.0-dc1), pinned by VT1's link record (scripts/vt1_build.py).
VT_MODS = ['blocks', 'lfo-preset-shuffle', 'midi-lfo3']
# PT1 (12-03, the performance tools): arp-modes 0.4 (ARP OFS IN SCALE) for 0.3, pinned by PT1's link record
# (scripts/pt1_build.py). The third field: link records read first, so their mods win over the same ids.
STAB = {'STEM': ('EEEM', [], []), 'VTEM': ('EEEM', VT_MODS, []), 'PTEM': ('EEEM', VT_MODS, ['PT1'])}
# BM1 (12-03, notes/BM01-boot-animation.md): boot-mark 0.3 (Digiwerk's own start-up animation, scan and wave) for 0.2,
# pinned by BM1's link record (scripts/bm1_build.py), on VTEM's mods
STAB['BMEM'] = ('EEEM', VT_MODS, ['BM1'])
# D04A (12-03): the daily build's first candidate: EFEM (the flanger, Elektron's delay, MRB) with PTEM's mods and
# delay-wow 0.1 (WOW on the delay page's G, notes/WOW01), pinned by DW1's link record (scripts/dw1_build.py)
STAB['D04A'] = ('EFEM', VT_MODS + ['delay-wow'], ['PT1', 'DW1'])
# DWK1 (12-03): the single daily build (built first as D04B, renamed by the owner before handover): D04A with the
# stereo filter (SF1F's DSP: EFEM + SF, SfSlot and the filter's code moved to code3, tools/dspsplice/build.py) and its
# SPRD knob (filter-spread)
STAB['DWK1'] = ('SF1F', VT_MODS + ['delay-wow'], ['PT1', 'DW1'])
# DW02 (12-08, the owner: builds are DW + two digits from now on, DWK1 counting as DW01): DWK1 with boot-mark 0.3
# (BM1, the scan-and-wave start-up) and filter-spread 0.2 (SF2: SPRD's picture, the two peaks)
STAB['DW02'] = ('SF1F', VT_MODS + ['delay-wow'], ['PT1', 'DW1', 'BM1', 'SF2'])
# DW03 (12-08): DW02 on SF2F's DSP (tools/dspsplice: a voice whose base-width filter runs after the filter, BW.RT on
# POST, stays mono alone; in SF1F it made every voice mono, the owner's report on DWK1)
STAB['DW03'] = ('SF2F', VT_MODS + ['delay-wow'], ['PT1', 'DW1', 'BM1', 'SF2'])
# DW04 (12-08, the owner: "the base firmware needs to have the multi-band compressor"): DW03 on SF3C, CFEM's DSP (the
# 3-band compressor, the flanger, Elektron's delay, MRB) with the stereo filter, its code in code2, its state in DDR
STAB['DW04'] = ('SF3C', VT_MODS + ['delay-wow'], ['PT1', 'DW1', 'BM1', 'SF2'])
# Test builds are T + three digits from 12-08 (the owner: DW numbers only for daily builds). T001 (12-08): DW04 crashed at
# boot on the unit with a fault tone; T001 is DW04 without the stereo filter (CFEM's DSP; SPRD shows but does nothing),
# to tell CFEM itself from SfSlot in DDR (built first as DW05, renamed before handover)
STAB['T001'] = ('CFEM', VT_MODS + ['delay-wow'], ['PT1', 'DW1', 'BM1'])
# T002 (12-08): T001 ran on the unit, so DW04's fault was SF3C's state in DDR; T002 is DW04 on SF4C (the stereo filter's
# state scattered over L1 gaps where ours ran, build.py SF4), the same main OS as DW04
STAB['T002'] = ('SF4C', VT_MODS + ['delay-wow'], ['PT1', 'DW1', 'BM1', 'SF2'])
# T003 (12-08): T002 stopped the DSP on a project change, T001 (no filter) did not; T003 is T002 on SF5C (sf_post's plane-B
# write guarded: only voices whose split ran, only into their own plane B)
STAB['T003'] = ('SF5C', VT_MODS + ['delay-wow'], ['PT1', 'DW1', 'BM1', 'SF2'])
# T004 (12-09): T003 still stopped at a project change (one tone, at the load); T004 is T003 on SF6C (no C on the voice
# set-up path: the reset hooks dropped, the init hook one store)
STAB['T004'] = ('SF6C', VT_MODS + ['delay-wow'], ['PT1', 'DW1', 'BM1', 'SF2'])
# T005 (12-09): T004 still stopped at a project change; T005 is T004 with the fault shown on the screen (SF7C's
# faulttone_rep.s fills reply half-words 8..11; dsp-fault 0.1, pinned by DX1's link record, draws them)
STAB['T005'] = ('SF7C', VT_MODS + ['delay-wow', 'dsp-fault'], ['PT1', 'DW1', 'BM1', 'SF2', 'DX1'])
# T006 (12-09): T005's fault (0x507) named a C frame (mrb_set, knob 4), not a PC; T006 is T005 with the core's state
# at the fault (SF8C's ft_capture.s, after MRB in code2, nothing else moved; dsp-fault 0.2, pinned by DX2's link
# record, shows it on two pages)
STAB['T006'] = ('SF8C', VT_MODS + ['delay-wow', 'dsp-fault'], ['PT1', 'DW1', 'BM1', 'SF2', 'DX2'])
# T007 (12-09): T006's screen ran its last two rows together and never turned the page (the DN2 draws on request);
# T007 is T006 (the same DSP, SF8C) with dsp-fault 0.3 (DX3): four rows with gaps, three pages every 3 s by ev_tick
STAB['T007'] = ('SF8C', VT_MODS + ['delay-wow', 'dsp-fault'], ['PT1', 'DW1', 'BM1', 'SF2', 'DX3'])
# T008 (12-09): T007 stopped in mrb_set (a jump to vector slot 0, no interrupt, no breakpoint) when several reverb
# knobs changed in one block; T008 is T007 with the branch predictor off while MRB applies its knobs (SF9C)
STAB['T008'] = ('SF9C', VT_MODS + ['delay-wow', 'dsp-fault'], ['PT1', 'DW1', 'BM1', 'SF2', 'DX3'])
# DW01 (12-09): the first daily build for release 0.5 (the owner: the first published one is DW01): T008's DSP (the
# branch predictor off while MRB runs) without the test-only fault capture (SFGC), T004's mods (no dsp-fault screen)
STAB['DW01'] = ('SFGC', VT_MODS + ['delay-wow'], ['PT1', 'DW1', 'BM1', 'SF2'])
# T009 (12-10, for 0.6): DW01 with delay-wow 0.2 (DW2: WOW in two halves, the waves up to 64, a slewed random source
# taking over from 64 to 127); the DSP is DW01's
STAB['T009'] = ('SFGC', VT_MODS + ['delay-wow'], ['PT1', 'DW2', 'BM1', 'SF2'])
# T010, T011 (12-11, for 0.6): T009 with the track drive as tube / wavefolder on OD.RT (notes/DRV2, DRV5): the DSP is
# DW01's with a Buchla 259-style folder where the stock overdrive runs after the filter (DRVN: the shape the owner
# picked by ear; DRVP: the paper's circuit values); drive-type 0.1 (DT1) names the knob OD.TY, TUBE / FOLD
STAB['T010'] = ('DRVN', VT_MODS + ['delay-wow', 'drive-type'], ['PT1', 'DW2', 'BM1', 'SF2', 'DT1'])
STAB['T011'] = ('DRVP', VT_MODS + ['delay-wow', 'drive-type'], ['PT1', 'DW2', 'BM1', 'SF2', 'DT1'])
# T012, T013 (12-15, for 0.6; the owner: "I want it to be pre-filter"): T010 and T011 with tube and folder both at the
# pre-filter drive call and no post-filter drive (notes/DRV6; DSP DRQN, DRQP: the shorter folder drv_b259p.s, code2
# ending 100 bytes before the voice data after it); the main OS is T010's
STAB['T012'] = ('DRQN', VT_MODS + ['delay-wow', 'drive-type'], ['PT1', 'DW2', 'BM1', 'SF2', 'DT1'])
STAB['T013'] = ('DRQP', VT_MODS + ['delay-wow', 'drive-type'], ['PT1', 'DW2', 'BM1', 'SF2', 'DT1'])
# T014 (12-15, the owner: "i think i prefer the 2nd folder shape already. can we keep that?", then "for T014 I want you
# to also rewrite the tube drive"): T013 (the paper's folder shape) with our own tube (DSP DRTP: drv_tube.s,
# notes/DRV7-tube.md) and drive-type 0.2 (DT2, scripts/dt2_build.py): the knob's own picture, TUBE / FOLD with a small
# transfer curve
PROBES['DRTP'] = 'CFEM'
STAB['T014'] = ('DRTP', VT_MODS + ['delay-wow', 'drive-type'], ['PT1', 'DW2', 'BM1', 'SF2', 'DT2'])
# T015 (12-17, the owner after T014 on the unit: the folder harsh in the last fifth of OVER, the tube's level to
# match the stock tube's, aliasing on high notes in both, FOLD's picture a triangle wave; "With 2x"): DSP DR2P (each
# drive type run twice a sample, the tube trimmed, the folder's top drive 6.5 V; notes/DRV8-drive-2x.md) and
# drive-type 0.3 (DT3, scripts/dt3_build.py): FOLD's picture a wave with folded crest and trough
PROBES['DR2P'] = 'CFEM'
STAB['T015'] = ('DR2P', VT_MODS + ['delay-wow', 'drive-type'], ['PT1', 'DW2', 'BM1', 'SF2', 'DT3'])
# T016 (12-17, the owner after T015 on the unit: the folder "doesn't really sound as good as the one on the FM drum
# machine ... let's use Elektron's folder routine for the folder and keep the drive like I just tested"): DSP DRFM
# (T015's tube; FOLD = a call of FM Drum's stock fold 0x1c8832, notes/DRV9-fm-drum-fold.md), main OS as T015's
PROBES['DRFM'] = 'CFEM'
STAB['T016'] = ('DRFM', VT_MODS + ['delay-wow', 'drive-type'], ['PT1', 'DW2', 'BM1', 'SF2', 'DT3'])
# DW06 (12-21, the owner after T016 on the unit: FOLD and TUBE as wanted, eight tracks on full FOLD for minutes with
# p-locks on the type and the amount, "Do we have a Release candidate then?"): the 0.6 release candidate, T016 under
# its release name (DW02-DW05 are taken by the daily builds before 0.5.0). The same DSP section and the same mods.
STAB['DW06'] = ('DRFM', VT_MODS + ['delay-wow', 'drive-type'], ['PT1', 'DW2', 'BM1', 'SF2', 'DT3'])
# SM01 (12-14, notes/SMP1-sample-machine-plan.md step 6): DW01 with the SAMPLE machine: the DSP SM1C (DW01's with the
# SAMPLE voice, its link and the branch-predictor guard round them), sample-machine 0.1 (SAMPLE in MACHINE SEL) and
# sample-store 0.1 (USB, the +Drive, the feed), both pinned by SM2's link record (scripts/sm2_build.py). The third
# field's pair: only those two mods are taken from SM2's record (its core and POOL are DW01's own files anyway).
SM_MODS = ('sample-machine', 'sample-store')
STAB['SM01'] = ('SM1C', VT_MODS + ['delay-wow'] + list(SM_MODS), ['PT1', 'DW1', 'BM1', 'SF2', ('SM2', SM_MODS)])
# SM02 (12-15, notes/SMP2-large-pool-probe.md): the large-pool probe: SM01 with the DSP SM2A (the pool at 0x84000000,
# the link's reach and read frames) and sample-store 0.2 (the memory check), pinned by SM4's link record
# (scripts/sm4_build.py)
PROBES['SM2A'] = 'CFEM'
STAB['SM02'] = ('SM2A', VT_MODS + ['delay-wow'] + list(SM_MODS), ['PT1', 'DW1', 'BM1', 'SF2', ('SM4', SM_MODS)])
# SM03 (12-16, notes/SMP2-large-pool-probe.md 8): the code-place probe: the DSP SM3A (DW01's with the link's peek and
# call frames, a probe routine in six code places, the candidate memory zeroed at boot; no SAMPLE voice) and
# sample-store 0.3 (X: the Samples page's relay), pinned by SM5's link record (scripts/sm5_build.py)
PROBES['SM3A'] = 'CFEM'
STAB['SM03'] = ('SM3A', VT_MODS + ['delay-wow'] + list(SM_MODS), ['PT1', 'DW1', 'BM1', 'SF2', ('SM5', SM_MODS)])
# SM04 (12-16, notes/SMP6-sample-page-and-one-build.md): one build for every open question: the DSP SM4A (the link
# with peek, call and arm, the pool in the upper DDR, a probe routine in six code places and the SAMPLE engine in
# three of them, armed from the Samples page), sample-machine 0.2 (SAMPLE's own SYN page) and sample-store 0.4 (the
# 'DWS2' image, unsmoothed knobs, arm), pinned by SM6's link record (scripts/sm6_build.py). For the owner's unit only
PROBES['SM4A'] = 'CFEM'
STAB['SM04'] = ('SM4A', VT_MODS + ['delay-wow'] + list(SM_MODS), ['PT1', 'DW1', 'BM1', 'SF2', ('SM6', SM_MODS)])
# SM05 (12-16, notes/SMP7-engine-home-and-fast-link.md): the DSP SM5A (the SAMPLE engine in place C from power-on, no
# call or arm frames, the page-link test commands), sample-machine 0.2 and sample-store 0.5 (no call or arm, the LP
# sender on the Rapid GPIO lines, WRITEs of 7,000 words), pinned by SM7's link record (scripts/sm7_build.py). For the
# owner's unit only
PROBES['SM5A'] = 'CFEM'
STAB['SM05'] = ('SM5A', VT_MODS + ['delay-wow'] + list(SM_MODS), ['PT1', 'DW1', 'BM1', 'SF2', ('SM7', SM_MODS)])
# SM06 (12-17, notes/SMP8-400mb-streaming-design.md): the DSP SM6A (the DM cache written back and invalidated round the
# page link's DMA, the verify), sample-machine 0.2 and sample-store 0.6 (the 'DWS3' image streamed to the +Drive, up
# to 400 MB, and loaded over the page link by its own task, with the boot guard), pinned by SM8's link record
# (scripts/sm8_build.py). For the owner's unit only
PROBES['SM6A'] = 'CFEM'
STAB['SM06'] = ('SM6A', VT_MODS + ['delay-wow'] + list(SM_MODS), ['PT1', 'DW1', 'BM1', 'SF2', ('SM8', SM_MODS)])
# SM07 (12-17, notes/SMP9-send-and-lfo.md): SM06's DSP SM6A unchanged; sample-machine 0.2 and sample-store 0.7 (a send's
# +Drive writes on the loader task, so a send gives way to the UI; PROF; SAMPLE's knobs with their LFOs), pinned by
# SM9's link record (scripts/sm9_build.py). For the owner's unit only
STAB['SM07'] = ('SM6A', VT_MODS + ['delay-wow'] + list(SM_MODS), ['PT1', 'DW1', 'BM1', 'SF2', ('SM9', SM_MODS)])
# SM08 (12-21, notes/SMP10-sampler-library-design.md): the sampler as a product. The DSP SM8A (SM6A playing from the
# whole pool, not its first 16 MB), sample-machine 0.3 (the waveform page) and sample-store 0.8 (the sample library:
# 64 slots, the 'DWS4' catalog, one sample at a time), pinned by SMA's link record (scripts/sma_build.py). For the
# owner's unit only
PROBES['SM8A'] = 'CFEM'
STAB['SM08'] = ('SM8A', VT_MODS + ['delay-wow'] + list(SM_MODS), ['PT1', 'DW1', 'BM1', 'SF2', ('SMA', SM_MODS)])
# SM09 (12-22, notes/SMP11-one-page.md): SM08 with sample-machine 0.4: SAMPLE's one SYN page, laid out as the Digitakt
# II's waveform view; the DSP and sample-store are SM08's. Pinned by SMB's link record (scripts/smb_build.py)
STAB['SM09'] = ('SM8A', VT_MODS + ['delay-wow'] + list(SM_MODS), ['PT1', 'DW1', 'BM1', 'SF2', ('SMB', SM_MODS)])
# SM10 (12-22, notes/SMP12-digitakt-parity.md): the rest of the Digitakt's Oneshot page: the DSP SM9A (the voices'
# positions in the SPI reply), sample-machine 0.5 (STRT, LEN and LOOP in hundredths, playheads, the sample list) and
# sample-store 0.9, pinned by SMC's link record (scripts/smc_build.py)
PROBES['SM9A'] = 'CFEM'
STAB['SM10'] = ('SM9A', VT_MODS + ['delay-wow'] + list(SM_MODS), ['PT1', 'DW1', 'BM1', 'SF2', ('SMC', SM_MODS)])
# SM11, SM1T (12-22, notes/SMP13-sampler-release.md): SM10 with the release's sampler mods (sample-machine 1.0: the name
# SAMPLER; sample-store 1.0: no test commands), and its twin with them, for measurements. For the emulator's checks of
# the mods before the joined 0.6 build takes them; the DSP is SM10's
STAB['SM11'] = ('SM9A', VT_MODS + ['delay-wow'] + list(SM_MODS), ['PT1', 'DW1', 'BM1', 'SF2', ('SMD', SM_MODS)])
STAB['SM1T'] = ('SM9A', VT_MODS + ['delay-wow'] + list(SM_MODS), ['PT1', 'DW1', 'BM1', 'SF2', ('SMDT', SM_MODS)])
# JN3A (12-22, notes/JN1-one-build-study.md): the 0.6 join in the shared scripts, before the sampler's release version:
# the DSP RC6A (SM9A with DRFM's drive), SM10's mods with DW06's delay-wow 0.2 and drive-type 0.3. Emulators only
PROBES['RC6A'] = 'CFEM'
STAB['JN3A'] = ('RC6A', VT_MODS + ['delay-wow', 'drive-type'] + list(SM_MODS), ['PT1', 'DW2', 'BM1', 'SF2', 'DT3', ('SMC', SM_MODS)])
# JN4A (12-22, notes/SCR1-screensaver-study.md): JN3A with the folding-sine screensaver, pinned by SS1's link record
# (scripts/ss1_build.py). Emulators only
STAB['JN4A'] = ('RC6A', VT_MODS + ['delay-wow', 'drive-type', 'screensaver'] + list(SM_MODS),
                ['PT1', 'DW2', 'BM1', 'SF2', 'DT3', 'SS1', ('SMC', SM_MODS)])
# DW07 (12-22, notes/JN1-one-build-study.md section 9): the 0.6 release candidate: the DSP RC6A, DW06's delay-wow 0.2 and
# drive-type 0.3, the screensaver, boot-mark 0.4 (its version line says 0.6), and the sampler's release mods (SMD: no test commands). DW7T: its twin with the
# sampler's test commands (SMDT), for measurements on the owner's unit; never published
DW7_MODS = VT_MODS + ['delay-wow', 'drive-type', 'screensaver'] + list(SM_MODS)
STAB['DW07'] = ('RC6A', DW7_MODS, ['PT1', 'DW2', 'BM2', 'SF2', 'DT3', 'SS1', ('SMD', SM_MODS)])
STAB['DW7T'] = ('RC6A', DW7_MODS, ['PT1', 'DW2', 'BM2', 'SF2', 'DT3', 'SS1', ('SMDT', SM_MODS)])
# MS01 (12-24, notes/MSM1-multi-sample-study.md; for 0.7): DW7T with the multi-sample machine, MULTI, machine type 6: the DSP
# MS1A (RC6A with the machine in the sample engine) and the sampler's two mods at 1.1-ms1 (SAMPLER as it is, MULTI beside it;
# the library with 20 multi-sample slots and the zone choice), with the test commands, pinned by MSAT's link record
# (scripts/msa_build.py). For the owner's unit only, never published
PROBES['MS1A'] = 'CFEM'
STAB['MS01'] = ('MS1A', DW7_MODS, ['PT1', 'DW2', 'BM2', 'SF2', 'DT3', 'SS1', ('MSAT', SM_MODS)])
# SM12 (12-25, notes/SMP16-library-format-and-design.md; for 0.6.1): DW7T with samples stored on the +Drive, 1,016 slots for every project, and
# presets and kits that bring their sample: the DSP RC7A (RC6A with a directory of 1,024 samples) and the sampler's two mods at
# 1.1, with the test commands, pinned by SMET's link record (scripts/sme_build.py). For the owner's unit only, never published
PROBES['RC7A'] = 'CFEM'
STAB['SM12'] = ('RC7A', DW7_MODS, ['PT1', 'DW2', 'BM2', 'SF2', 'DT3', 'SS1', ('SMET', SM_MODS)])
# DW08 (12-27, notes/SMP16-library-format-and-design.md section 12; the owner after SM12's two rounds: "Build DW08"): the 0.6.1 release
# candidate: SM12's DSP and mods without the test commands (SMF: sample-store 1.2, which keeps library entries of kinds it does not know)
# and boot-mark 0.5 (its version line says 0.6.1)
# The second DW08 (12-27, evening, section 13; the owner: "build it"): loops of their full length and never less than 32 frames to play (RC8A;
# SMG: sample-machine 1.2). The first one, sha256 c2e13fb2..., was ('RC7A', the same mods, ('SMF', SM_MODS)); its files: out/DW08/first
PROBES['RC8A'] = 'CFEM'
STAB['DW08'] = ('RC8A', DW7_MODS, ['PT1', 'DW2', 'BM3', 'SF2', 'DT3', 'SS1', ('SMG', SM_MODS)])
# RV01 (12-27, night, notes/MR04-new-mrb.md; the owner: "i want a big reverb change IN 0.6.1"): the second DW08 with MRB 2, the multi-reverb: the DSP
# RC9A (RC8A with it) and morph-names 0.2 (MN2: CHAR a switch, ROOM, HALL, SPRING), and with the test commands (SMGT), so that the
# load can be read. For the owner's unit only, never published; its public twin will be DW08's next file
PROBES['RC9A'] = 'CFEM'
# RV01 was never flashed. RV02 (12-27) had RC9A with its loops mended (notes/MR04 section 8) and stopped at start-up on the unit all the same (12-28).
# RV03 (12-28, notes/MR04 section 9): the same with RC9B: everything but the reverb is RC8A's at RC8A's addresses, the reverb sets itself up in the
# first audio blocks, and it leaves marks of how far it got that can be read over USB
# RV03 started on the unit and stopped in the reverb's first loop with an illegal instruction (12-28). RV04 (section 10): the same with RC9C, the
# hand-written loops of the type that Elektron's assembler gives them
PROBES['RC9C'] = 'CFEM'
# RV04 ran 39 blocks of the reverb on the unit and stopped with the same alarm at a place it had passed 39 times (12-28). RV05 (section 11): the same with
# RC9D: the interrupts wait while the reverb runs (not with PRE at 126 and up), and the alarm is logged and survived
PROBES['RC9D'] = 'CFEM'
STAB['RV05'] = ('RC9D', DW7_MODS, [('MN2', 'morph-names'), 'PT1', 'DW2', 'BM3', 'SF2', 'DT3', 'SS1', ('SMGT', SM_MODS)])
# RV05 ran on the unit (12-28) and logged every alarm at an access to the reverb's working data in external memory. RV06 (section 13): the same with RC9E:
# that data lies in L1, only the delay lines outside; the alarm is still logged and survived, the interrupts come through again
PROBES['RC9E'] = 'CFEM'
STAB['RV06'] = ('RC9E', DW7_MODS, [('MN2', 'morph-names'), 'PT1', 'DW2', 'BM3', 'SF2', 'DT3', 'SS1', ('SMGT', SM_MODS)])
# MS02 (12-28; the owner: "Build MULTI"; notes/MSM1 section 11): RV06 with MULTI, the multi-sample machine, for 0.7: DSP MS2A (RC9E with MULTI), sample-machine
# and sample-store 1.3 with the test commands (SMHT), and "0.7" in the start-up animation's version line (BM4)
PROBES['MS2A'] = 'CFEM'
STAB['MS02'] = ('MS2A', DW7_MODS, [('MN2', 'morph-names'), 'PT1', 'DW2', 'BM4', 'SF2', 'DT3', 'SS1', ('SMHT', SM_MODS)])
# MS03 (12-28, evening): MS02 stopped on the unit in the new reverb, before MULTI had played (notes/MR04 section 14). The same with DW08's sound engine and
# its reverb: DSP MS3A (RC8A with MULTI), without the new reverb's names on CHAR
PROBES['MS3A'] = 'CFEM'
STAB['MS03'] = ('MS3A', DW7_MODS, ['PT1', 'DW2', 'BM4', 'SF2', 'DT3', 'SS1', ('SMHT', SM_MODS)])
# MS04 (12-28, night; the owner: "I want the reverb in 0.7 bro"; notes/MR04 section 15): MS02 with the false alarm switched off while the new reverb
# runs, and with the twin that provokes it while PRE stands at 127: DSP MS4P. For the owner's unit only, never published; its public twin is MS4A
PROBES['MS4P'] = 'CFEM'
PROBES['MS4A'] = 'CFEM'
STAB['MS04'] = ('MS4P', DW7_MODS, [('MN2', 'morph-names'), 'PT1', 'DW2', 'BM4', 'SF2', 'DT3', 'SS1', ('SMHT', SM_MODS)])
# MS05 (12-29; notes/MR04 section 16): MS04 crackled: an instruction lost behind a read of outer memory, because the reverb's loops lay in an L1 block that
# holds a data cache, which the manual forbids. The same with the loops in L2: DSP MS5P. For the owner's unit only; its public twin is MS5A
PROBES['MS5P'] = 'CFEM'
PROBES['MS5A'] = 'CFEM'
STAB['MS05'] = ('MS5P', DW7_MODS, [('MN2', 'morph-names'), 'PT1', 'DW2', 'BM4', 'SF2', 'DT3', 'SS1', ('SMHT', SM_MODS)])
# DW70 (12-29; the owner: "we might be getting to a release candidate hehe"): the release candidate for 0.7.0: MS05 without the second reverb (MS5A) and
# without the test messages (SMH), and the screensaver 0.2 with DIGIWERK (SS2; "Love the calm one"). The name is the version, 0.7.0 -> 70,
# one code a candidate as the owner asked on 22 Dec; a second file of the same candidate keeps it
STAB['DW70'] = ('MS5A', DW7_MODS, [('MN2', 'morph-names'), 'PT1', 'DW2', 'BM4', 'SF2', 'DT3', 'SS2', ('SMH', SM_MODS)])
# DW71 (12-29, notes/SMP17-the-shared-part-of-the-drive.md): 0.7.1. DW70 with sample-store 1.4 (SMJ: Digiwerk's samples in the library that dn2mk2, RIFT and
# Wishes share) and sample-machine 1.4 (a sample lock's first move), and HF1: lfo-dejavu 0.4 (KEY's root) and boot-mark 0.7 ("0.7.1")
STAB['DW71'] = ('MS5A', DW7_MODS, [('HF1', ('lfo-dejavu', 'boot-mark')), ('MN2', 'morph-names'), 'PT1', 'DW2', 'SF2', 'DT3', 'SS2', ('SMJ', SM_MODS)])
# DW72 (12-30, notes/FB01-foundation-build.md): 0.7.2. 0.7.1 linked below 0x47800000 and with 1.12 in the container's version field, as Multitone asks of a
# firmware in one of its slots; the build's name and release come from build-name, which is written here for each such build; guest-ok reports a good start
LOW = {'DW72': '0.7.2', 'FU01': '0.7.2', 'MT01': '0.7.2', 'RM01': '0.7.2', 'WT01': '0.7.2', 'AL02': '0.7.2', 'WT02': '0.7.2'}      # builds linked in the low window -> what the start-up animation says before the name
STAB['DW72'] = ('MS5A', DW7_MODS + ['guest-ok', 'build-name'],
                [('FB1', ('param-grow', 'boot-mark', 'guest-ok', 'build-name') + SM_MODS), ('HF1', 'lfo-dejavu'), ('MN2', 'morph-names'), 'PT1', 'DW2', 'SF2', 'DT3', 'SS2'])
# FU01: DW72 with fast-usb (samples as raw USB blocks when the browser has WebUSB; elekloader's examples/fast-usb-dn2/README.md) and the sample-store that
# takes them, by scripts/fu_build.py. A test build, not played yet. The next build has it by taking this line's list
STAB['FU01'] = ('MS5A', DW7_MODS + ['guest-ok', 'build-name', 'fast-usb'],
                [('FU1', ('param-grow', 'boot-mark', 'guest-ok', 'build-name', 'fast-usb') + SM_MODS), ('HF1', 'lfo-dejavu'), ('MN2', 'morph-names'), 'PT1', 'DW2', 'SF2', 'DT3', 'SS2'])
# MT01: DW72 with multitone, for a slot of Multitone (elekloader's examples/multitone-dn2/README.md), by scripts/mt_build.py. A test build, not played yet.
# It runs flashed too. The next build has it by taking this line's list
STAB['MT01'] = ('MS5A', DW7_MODS + ['guest-ok', 'build-name', 'multitone'],
                [('MT1', ('param-grow', 'boot-mark', 'guest-ok', 'build-name', 'multitone') + SM_MODS), ('HF1', 'lfo-dejavu'), ('MN2', 'morph-names'), 'PT1', 'DW2', 'SF2', 'DT3', 'SS2'])
# RM01: DW72 with remote, the screen and the keys over USB (elekloader's examples/remote-dn2/README.md), by scripts/rm_build.py. A test build, not played yet
STAB['RM01'] = ('MS5A', DW7_MODS + ['guest-ok', 'build-name', 'remote'],
                [('RM1', ('param-grow', 'boot-mark', 'guest-ok', 'build-name', 'remote') + SM_MODS), ('HF1', 'lfo-dejavu'), ('MN2', 'morph-names'), 'PT1', 'DW2', 'SF2', 'DT3', 'SS2'])
# WT01: DW72 with wide-types (SAMPLER and MULTI read under the numbers firmwares agreed on; elekloader's examples/wide-types-dn2/README.md), by
# scripts/wt_build.py. A test build, not played yet. The next build has it by taking this line's list
STAB['WT01'] = ('MS5A', DW7_MODS + ['guest-ok', 'build-name', 'wide-types'],
                [('WT1', ('param-grow', 'boot-mark', 'guest-ok', 'build-name', 'wide-types') + SM_MODS), ('HF1', 'lfo-dejavu'), ('MN2', 'morph-names'), 'PT1', 'DW2', 'SF2', 'DT3', 'SS2'])
# AL02: DW72 with fast-usb, multitone, remote and wide-types 0.2 (AL01 had its 0.1, which only reads), by scripts/all_build.py. The build to play all of it in, and the list for the next release
STAB['AL02'] = ('MS5A', DW7_MODS + ['guest-ok', 'build-name', 'fast-usb', 'multitone', 'remote', 'wide-types'],
                [('AL1', ('param-grow', 'boot-mark', 'guest-ok', 'build-name', 'fast-usb', 'multitone', 'remote', 'wide-types') + SM_MODS),
                 ('HF1', 'lfo-dejavu'), ('MN2', 'morph-names'), 'PT1', 'DW2', 'SF2', 'DT3', 'SS2'])
# WT02: DW72 with wide-types 0.2 (SAMPLER and MULTI stored under the numbers firmwares agreed on; elekloader's examples/wide-types-dn2/README.md), by
# scripts/wt_build.py. A test build, not played yet. No release may write these numbers before one that reads them (wide-types 0.1) is out
STAB['WT02'] = ('MS5A', DW7_MODS + ['guest-ok', 'build-name', 'wide-types'],
                [('WT2', ('param-grow', 'boot-mark', 'guest-ok', 'build-name', 'wide-types') + SM_MODS), ('HF1', 'lfo-dejavu'), ('MN2', 'morph-names'), 'PT1', 'DW2', 'SF2', 'DT3', 'SS2'])
# DSPs that stopped on the unit: never packed again
DEAD = {'RC9A': 'no sound and no frames on the unit, twice (DW09 12-27, RV02 12-28; notes/MR04 section 9)',
        'RC9B': 'stops in the reverb\'s first loop on the unit (RV03 12-28; notes/MR04 section 10)',
        'RC9C': 'stops after 39 blocks of the reverb on the unit (RV04 12-28; notes/MR04 section 11)'}
# DW09 (12-27, night; the owner: "build dw09 with the reverb and latest fixes"; notes/SMP16 section 14, notes/MR04 section 6): the 0.6.1 release
# candidate: 02-DW08 with MRB 2, which is RV01 without the test commands (SMG)
STAB['DW09'] = ('RC9A', DW7_MODS, [('MN2', 'morph-names'), 'PT1', 'DW2', 'BM3', 'SF2', 'DT3', 'SS1', ('SMG', SM_MODS)])
SF_KNOB = 'filter-spread'
# where each mod file comes from: the build whose manifest pins it, and the folders that hold the files
MOD_SRC = [('BA05', None), ('TE01', 'echo-names'), ('SP02', 'spring-names'), ('UM04', 'usb-multi'),
           ('MR03', 'morph-names'), ('SF1', SF_KNOB)]
WHERE = [os.path.join(OUT, d, 'mods') for d in ('BA05', 'TE01', 'SP02', 'UM04', 'DJ01', 'FL02', 'FL01', 'OB01', 'MR03', 'SF1',
                                                 'ST1', 'VT1', 'PT1', 'BM1', 'BM2', 'BM3', 'DW1', 'DW2', 'SF2', 'DX1', 'DX2', 'DX3', 'DT1', 'DT2', 'DT3', 'SS1', 'SS2', 'SM2')] + [
    os.path.join(OUT, 'CMP4', 'main', 'mods')]
WHERE.append(os.path.join(OUT, 'SM4', 'mods'))      # SM02's sample-store 0.2
WHERE.append(os.path.join(OUT, 'SM5', 'mods'))      # SM03's sample-store 0.3
WHERE.append(os.path.join(OUT, 'SM6', 'mods'))      # SM04's sample-machine 0.2 and sample-store 0.4
WHERE.append(os.path.join(OUT, 'SM7', 'mods'))      # SM05's sample-store 0.5
WHERE.append(os.path.join(OUT, 'SM8', 'mods'))      # SM06's sample-store 0.6
WHERE.append(os.path.join(OUT, 'SM9', 'mods'))      # SM07's sample-store 0.7
WHERE.append(os.path.join(OUT, 'SMA', 'mods'))      # SM08's sample-machine 0.3 and sample-store 0.8
WHERE.append(os.path.join(OUT, 'SMB', 'mods'))      # SM09's sample-machine 0.4 and sample-store 0.8
WHERE.append(os.path.join(OUT, 'SMC', 'mods'))      # SM10's sample-machine 0.5 and sample-store 0.9
WHERE.append(os.path.join(OUT, 'SMD', 'mods'))      # sample-machine 1.0 and sample-store 1.0
WHERE.append(os.path.join(OUT, 'SMDT', 'mods'))     # the same with SMP_TEST
WHERE.append(os.path.join(OUT, 'MSA', 'mods'))      # MS01's sample-machine and sample-store 1.1-ms1 (with MULTI)
WHERE.append(os.path.join(OUT, 'MSAT', 'mods'))     # the same with SMP_TEST
WHERE.append(os.path.join(OUT, 'SME', 'mods'))      # sample-machine 1.1 and sample-store 1.1 (0.6.1)
WHERE.append(os.path.join(OUT, 'SMET', 'mods'))     # the same with SMP_TEST
WHERE.append(os.path.join(OUT, 'SMF', 'mods'))      # sample-machine 1.1 and sample-store 1.2 (DW08)
WHERE.append(os.path.join(OUT, 'SMFT', 'mods'))     # the same with SMP_TEST
WHERE.append(os.path.join(OUT, 'SMG', 'mods'))      # sample-machine 1.2 and sample-store 1.2 (the second DW08)
WHERE.append(os.path.join(OUT, 'SMGT', 'mods'))     # the same with SMP_TEST
WHERE.append(os.path.join(OUT, 'BM4', 'mods'))      # boot-mark 0.6 ("0.7")
WHERE.append(os.path.join(OUT, 'SMH', 'mods'))      # sample-machine 1.3 and sample-store 1.3 (with MULTI)
WHERE.append(os.path.join(OUT, 'SMHT', 'mods'))     # the same with SMP_TEST
WHERE.append(os.path.join(OUT, 'MN2', 'mods'))      # morph-names 0.2 (MRB 2's page)
WHERE.append(os.path.join(OUT, 'HF1', 'mods'))      # lfo-dejavu 0.4 and boot-mark 0.7 (0.7.1)
WHERE.append(os.path.join(OUT, 'SMJ', 'mods'))      # sample-store 1.4 (the shared library), sample-machine 1.4 (a sample lock's first move)
WHERE.append(os.path.join(OUT, 'SMJT', 'mods'))     # the same with SMP_TEST
WHERE.append(os.path.join(OUT, 'FB1', 'mods'))      # 0.7.2's mods (scripts/fb_build.py)
WHERE.append(os.path.join(OUT, 'FU1', 'mods'))      # the same with fast-usb 0.1 and the sample-store for it (scripts/fu_build.py)
WHERE.append(os.path.join(OUT, 'MT1', 'mods'))      # the same with multitone 0.2 (scripts/mt_build.py)
WHERE.append(os.path.join(OUT, 'RM1', 'mods'))      # the same with remote 0.1 (scripts/rm_build.py)
WHERE.append(os.path.join(OUT, 'WT1', 'mods'))      # the same with wide-types 0.1 (scripts/wt_build.py)
WHERE.append(os.path.join(OUT, 'AL1', 'mods'))      # the same with all four (scripts/all_build.py)
WHERE.append(os.path.join(OUT, 'WT2', 'mods'))      # the same with wide-types 0.2 (scripts/wt_build.py)
log = T.log


def sha(b):
    return hashlib.sha256(b).hexdigest()


def mod_files(checks, stab=False, first=()):
    """{id: (version, file, sha256)} for every mod a pack can have, each file found by its pinned sha256; stab: ST1's
    first (lfo-dejavu 0.3, stability), then VT1's (vitel2's three)"""
    out = {}
    for build, only in [(b, None) if isinstance(b, str) else b for b in first] + (
            [('ST1', None), ('VT1', None)] if stab else []) + MOD_SRC:
        man = json.load(open(os.path.join(OUT, build, 'build', build + '-main.syx.json')))
        for m in man['mods']:
            if (only and m['id'] not in ((only,) if isinstance(only, str) else only)) or m['id'] in out:
                continue
            hit = [os.path.join(d, m['file']) for d in WHERE if os.path.exists(os.path.join(d, m['file']))
                   and sha(open(os.path.join(d, m['file']), 'rb').read()) == m['sha256']]
            if not hit:
                raise SystemExit('%s %s: no file with %s\'s sha256' % (m['id'], m['version'], build))
            out[m['id']] = (m['version'], hit[0], m['sha256'])
    checks['mod files: %s, each with the sha256 its build\'s manifest pins' % ', '.join(
        '%s %s (%s)' % (k, v[0], os.path.relpath(v[1], ROOT)) for k, v in out.items())] = (
        set(out) == set(BASE) | {m for v in FX_MODS.values() for m in v} | {SF_KNOB} | ({'stability'} | set(VT_MODS) if stab else set()) | (
            {'delay-wow'} if {'DW1', 'DW2'} & set(first) else set()) | ({'dsp-fault'} if {'DX1', 'DX2', 'DX3'} & set(first) else set()) | (
            {'drive-type'} if {'DT1', 'DT2', 'DT3'} & set(first) else set()) | ({'screensaver'} if {'SS1', 'SS2'} & set(first) else set()) | (set(SM_MODS) if {('SM2', SM_MODS), ('SM4', SM_MODS), ('SM5', SM_MODS), ('SM6', SM_MODS), ('SM7', SM_MODS), ('SM8', SM_MODS), ('SM9', SM_MODS), ('SMA', SM_MODS), ('SMB', SM_MODS), ('SMC', SM_MODS), ('SMD', SM_MODS), ('SMDT', SM_MODS), ('TTM', SM_MODS), ('TTMT', SM_MODS), ('MSA', SM_MODS), ('MSAT', SM_MODS), ('SME', SM_MODS), ('SMET', SM_MODS), ('SMF', SM_MODS), ('SMFT', SM_MODS), ('SMG', SM_MODS), ('SMGT', SM_MODS), ('SMH', SM_MODS), ('SMHT', SM_MODS), ('SMJ', SM_MODS), ('SMJT', SM_MODS)} & set(first) else set()) | {m for r in first if not isinstance(r, str) for m in ((r[1],) if isinstance(r[1], str) else r[1])})
    return out


def name_mod(name, release, build_dir, env):
    """build-name with this build's texts -> (version, file, sha256). The sources are the fork's, the words come in by defsym"""
    src, out = os.path.join(build_dir, 'build-name-dn2'), os.path.join(build_dir, 'mods')
    shutil.rmtree(src, ignore_errors=True)
    shutil.copytree(os.path.join(EL, 'examples', 'build-name-dn2'), src)
    os.makedirs(out, exist_ok=True)
    t = release.encode().ljust(8, b'\0')
    if len(name) != 4 or len(t) != 8 or not (name + release).isascii():
        raise SystemExit('%s, %r: a name has four characters, a release up to eight' % (name, release))
    m = json.load(open(os.path.join(src, 'mod.json')))
    m['defsym'] = {k: '0x%s' % v.hex() for k, v in (('NAME0', name.encode()), ('REL0', t[:4]), ('REL1', t[4:]))}
    json.dump(m, open(os.path.join(src, 'mod.json'), 'w'), indent=1)
    T.run([ELPY, '-m', 'elekloader.sdk.build', src, '--stock', STOCK, '--out', out], cwd=EL, env=env)
    f = os.path.join(out, 'build-name-%s.elemod' % m['version'])
    return m['version'], f, sha(open(f, 'rb').read())


def dsp_of(name, checks):
    """(section7 path or None for Elektron's, the DSP .syx, its build record)"""
    import build as BD  # noqa: E402   (tools/dspsplice)
    src = STAB[name][0] if name in STAB else name          # a stability build has its pack's DSP
    if src in DEAD:
        raise SystemExit('%s: its DSP %s is dead: %s' % (name, src, DEAD[src]))
    if src == 'EEEE':
        return None, None, None
    base = PROBES.get(src, src)
    # the stereo filter's hooks: SF_HOOKS, or the recipe's own set (SF6C drops the four reset hooks)
    sf_set = {h[2] for h in BD.SF_HOOKS} | {'drv_pre'}     # DRQN, DRQP: and the drive's pre-filter call
    extra = (len([h for h in BD.RECIPES[src]['hooks'] if h[2] in sf_set]) if src in BD.RECIPES else len(BD.SF_HOOKS)) \
        if (name in PROBES or src in PROBES) else 0
    d = os.path.join(OUT, REUSED[src][0] if src in REUSED else src)
    sub = os.path.join(d, os.path.basename(d) + '-dsp')
    js = json.load(open(os.path.join(sub, 'build.json')))
    sec7 = os.path.join(sub, 'section7.bin')
    s7 = sha(open(sec7, 'rb').read())
    dsyx = os.path.join(ROOT, js['syx']['path'])
    checks['DSP %s: its record names section7.bin (%s...) and %s' % (
        os.path.relpath(sub, ROOT), s7[:8], js['syx']['path'])] = (
        js['section7']['sha256'] == s7 and js['syx']['sha256'] == sha(open(dsyx, 'rb').read())
        and (src not in REUSED or s7 == REUSED[src][1]))
    # the SHARC+ rules that selas and sharcvm let pass and the chip does not (tools/dspsplice/legal.py). DW09 (12-27) stopped at start-up with 13
    # loops that broke one of them, and nobody had run the checker
    import legal as LG
    broken, nloop, _ = LG.problems(os.path.basename(d))
    checks['DSP %s: the chip\'s own rules (legal.py): %d hardware loops, %d problem(s)' % (name, nloop, len(broken))] = not broken
    if src not in REUSED:
        on = {o for ch, o in zip(base, 'CFTS') if ch != 'E'}
        rec = BD.RECIPES[src]
        own = ('fault tone', 'JUMP at SW', 'word at')      # SM1C: the SAMPLE voice's entry jump and its lookup word
        hooks = {p['why'].split(':')[0] for p in js['patches'] if not p['why'].startswith(own)}
        if rec.get('jumps') or rec.get('words'):
            smp = [p for p in js['patches'] if p['why'].startswith(own[1:]) and ': always ->' not in p['why']]     # RC6A: the drive's two have their own check
            checks['DSP %s: the SAMPLE voice\'s patches: %d jump(s) over two stock instructions and %d data word(s), '
                   'as the recipe names them' % (name, len(rec.get('jumps', [])), len(rec.get('words', [])))] = (
                sorted(p['core'] for p in smp) == sorted(
                    ['%#x' % (2 * site) for site, _, _, _ in rec.get('jumps', [])]
                    + ['%#x' % a for a, _, _, _ in rec.get('words', [])])
                and all(p['old'] == old.hex() for p in smp for site, old, _, _ in rec.get('jumps', []) if p['core'] == '%#x' % (2 * site)))
        if rec.get('always'):
            # DRQN, DRQP (notes/DRV6): the two stock conditional JUMPs of the drive's routing made unconditional
            alw = [p for p in js['patches'] if p['why'].startswith('JUMP at SW') and ': always ->' in p['why']]
            checks['DSP %s: the drive at the pre-filter call: %d stock conditional JUMP(s) made unconditional, from '
                   'the stock bytes and as the recipe names them; the call 0x1c95c9 hooked to drv_pre' % (
                       name, len(rec['always']))] = (
                sorted((p['core'], p['old'], p['new']) for p in alw) == sorted(
                    ('%#x' % (2 * site), old.hex(), BD.jump_bytes(t).hex()) for site, old, t, _ in rec['always'])
                and (0x1c95c9, 0x1cdb56, 'drv_pre') in [tuple(h) for h in rec['hooks']])
        checks['DSP %s: no layout problem, every code section where our code ran on the unit (%s), every function '
               'reached (%d), %d hooks patched (the effects it has, and the stereo filter\'s in a probe), %d stock hooks '
               'kept (every other slot)' % (
                   name, ', '.join('%s %s' % (r['section'], r['core']) for r in js['proven_check']), len(js['reach']),
                   len(hooks), len(js['stock_hooks'] or []))] = (
            not js['layout_check']['problems'] and all(r['proven'] for r in js['proven_check'])
            and all(r['reached'] for r in js['reach']) and len(hooks) == 2 * len(on) + extra == len(rec['hooks'])
            and len(js['stock_hooks'] or []) == 2 * (4 - len(on))
            and all(h['stock_bytes_kept'] for h in js['stock_hooks'] or [])
            and not js['l2_patched'])
        if base[3] == 'M':
            # MR03: the fault tones: exactly the two park points patched (IDLE; JUMP self -> JUMP to our code; NOP),
            # each from the stock bytes to a JUMP at the symbol of its handler, both inside block 1's proven code
            # SF8C (T006): the recipe's own parks, the handlers' park to ft_capture (which goes on to ft_fault)
            sym = {k: int(v, 16) for k, v in js['symbols'].items()}
            parks = [p for p in js['patches'] if p['why'].startswith('fault tone')]
            if rec.get('ilopi'):
                # RC9D: the illegal-opcode handler's first 8 bytes to a JUMP to ours and a NOP, in proven code
                il = [p for p in parks if 'the ILOPI handler' in p['why']]
                parks = [p for p in parks if p not in il]
                checks['DSP %s: the illegal-opcode handler (SW 0xb8b560): the stock bytes to a JUMP to %s and a NOP, the routine in proven code (%#x)' % (
                    name, rec['ilopi'], sym[rec['ilopi']])] = (
                    [(p['core'], p['old'], p['new']) for p in il] == [('%#x' % BD.E.sw_to_byte(0xb8b560), '221400000010840f',
                                                                      (BD.jump_bytes(sym[rec['ilopi']]) + b'\x01\x00').hex())]
                    and any(lo <= BD.E.sw_to_byte(sym[rec['ilopi']]) < hi for lo, hi, _ in BD.PROVEN))
            rparks = rec.get('parks') or []
            want = [('fault tone at SW %#x' % site, (b'\x81\x00' + BD.jump_bytes(site)).hex(),
                     (BD.jump_bytes(sym[label]) + b'\x01\x00').hex()) for site, label, _ in rparks]
            got = [(p['why'].split(':')[0], p['old'], p['new']) for p in parks]
            inside = all(any(lo <= BD.E.sw_to_byte(sym[label]) < hi for lo, hi, _ in BD.PROVEN)
                         for _, label, _ in rparks)
            shape = ([(s_, w_) for s_, _, w_ in rparks] == [(s_, w_) for s_, _, w_ in BD.FAULT_PARKS]
                     and [l_ for _, l_, _ in rparks] in (['ft_fault', 'ft_abort'], ['ft_capture', 'ft_abort']))
            checks['DSP %s: the fault tones: the two park points (%s) patched from the stock IDLE; JUMP self to a JUMP '
                   'to %s and a NOP, the routine in proven code (%s)' % (
                       name, ', '.join('SW %#x' % s_ for s_, _, _ in rparks), ' / '.join(l_ for _, l_, _ in rparks),
                       ', '.join('%s %#x' % (l_, sym[l_]) for _, l_, _ in rparks))] = (
                sorted(got) == sorted(want) and len(parks) == 2 and inside and shape)
    return sec7, dsyx, js


def build(name, env):
    if name not in PACKS and name not in PROBES and name not in STAB:
        raise SystemExit('%s: not a pack' % name)
    base = PROBES.get(name, STAB[name][0] if name in STAB else name)
    base = PROBES.get(base, base)                       # D04B: a stability build on a probe's DSP (SF1F -> EFEM)
    out = os.path.join(OUT, name)
    build_dir = os.path.join(out, 'build')
    os.makedirs(build_dir, exist_ok=True)
    checks = {}
    ba = os.path.join(OUT, 'BA05', 'BA05.syx')
    if sha(open(STOCK, 'rb').read()) != STOCK_SHA or sha(open(ba, 'rb').read()) != BA05_SYX_SHA:
        raise SystemExit('stock or BA05.syx: sha256 is not the expected one')
    files = mod_files(checks, name in STAB, STAB[name][2] if name in STAB else ())
    if name in LOW:
        env = dict(env, ELEKLOADER_DN2_WINDOW='low')
        files['build-name'] = name_mod(name, LOW[name], build_dir, env)
    sec7, dsyx, js = dsp_of(name, checks)
    on = [k for k, ch in zip('CFT', base[:3]) if ch != 'E'] + ([base[3]] if base[3] != 'E' else [])
    want = [m for m in json.load(open(os.path.join(OUT, 'BA05', 'build', 'BA05-main.syx.json')))['mods']
            if m['id'] in BASE + sum((FX_MODS[k] for k in on), [])]
    ids = [m['id'] for m in want] + (['echo-names'] if 'T' in on else []) + (['spring-names'] if 'S' in on else []) + (
        ['morph-names'] if 'M' in on else []) + ([SF_KNOB] if (name in PROBES or (name in STAB and STAB[name][0] in PROBES)) else []) + (
        ['stability'] + STAB[name][1] if name in STAB else []) + ['usb-multi']
    paths = [files[i][1] for i in ids]
    T.run([ELPY, '-m', 'elekloader.lint'] + paths + ['--stock', STOCK], cwd=EL, env=env)
    mainsyx = os.path.join(build_dir, name + '-main.syx')
    cmd = [ELPY, '-m', 'elekloader.patch', '--stock', STOCK]
    for f in paths:
        cmd += ['--mod', f]
    T.run(cmd + ['--version', '1.12' if name in LOW else name, '--out', mainsyx], cwd=EL, env=env)
    man = json.load(open(mainsyx + '.json'))
    mp = json.load(open(mainsyx + '.map.json'))
    checks['mods: the base\'s and %s\'s, in BA05\'s order then echo-names, spring-names, morph-names, filter-spread, '
           'usb-multi (%s)' % (
        name, ', '.join('%s %s' % (m['id'], m['version']) for m in man['mods']))] = (
        [m['id'] for m in man['mods']] == ids
        and all(m['version'] == files[m['id']][0] and m['sha256'] == files[m['id']][2] for m in man['mods']))

    syx = os.path.join(out, name + '.syx')
    tmp = syx + '.tmp'
    if sec7:
        T.run([TOOL, '-i', mainsyx, '-c', '7', sec7, '-o', tmp])
    else:
        with open(mainsyx, 'rb') as f, open(tmp, 'wb') as g:
            g.write(f.read())
    try:
        bas, _ = T.sections(ba)
        fn, _ = T.sections(tmp)
        mn, _ = T.sections(mainsyx)
        st, _ = T.sections(STOCK)
        hdr, h2 = T.header(tmp), T.header(ba)
        if name in LOW:
            checks['ELE3 header: Elektron\'s own, all 32 bytes, 1.12 in its version field'] = hdr == T.header(STOCK) and hdr[0x13:0x18] == b' 1.12'
        else:
            checks['ELE3 header: version field %s, the rest as BA05\'s' % name] = (
                hdr[0x14:0x18] == name.encode() and hdr[:0x14] == h2[:0x14] and hdr[0x18:] == h2[0x18:])
        checks['section ids as BA05\'s'] = sorted(fn) == sorted(bas)
        for i in sorted(bas):
            if i not in (3, 7):
                checks['section %d stored byte for byte as in BA05.syx and stock' % i] = fn[i] == bas[i] == st[i]
        if sec7:
            d7, _ = T.sections(dsyx)
            checks['section 7 stored byte for byte as in %s' % os.path.relpath(dsyx, ROOT)] = fn[7] == d7[7]
            checks['section 7 depacks to %s (%s...)' % (os.path.relpath(sec7, ROOT), js['section7']['sha256'][:8])] = (
                T.depack7(tmp) == open(sec7, 'rb').read())
        else:
            checks['section 7 stored byte for byte as stock (Elektron\'s DSP)'] = fn[7] == st[7]
        checks['section 3 stored as elekloader packed it'] = fn[3] == mn[3]
        img = T.main_image(tmp)
        checks['the main OS depacks to the patcher\'s image (%s...)' % man['main_sha256'][:8]] = (
            sha(img) == man['main_sha256'])
        stock_img = open(T.STOCK_MAIN, 'rb').read()
        el = {m['id']: OB.load_elemod(f) for m, f in zip(man['mods'], paths)}
        checks['%s\'s main OS = its %d .elemod files relinked from its layout and map, byte for byte' % (
            name, len(paths))] = OB.reconstruct(stock_img, man, mp, el) == img
        if name in LOW:
            lay, at = man['link']['layout'], {k: int(v, 16) for k, v in mp.items() if isinstance(v, str)}
            in_ram = lambda a, n: img[lay['run_load'] - LOAD + a - lay['ddr'][0]:][:n]                           # noqa: E731
            ours = [v for v in at.values() if 0x46710000 <= v < 0x48000000]
            claims = [(int(r['lo'], 16), int(r['hi'], 16)) for d in el.values() for r in (d.get('resources') or {}).get('regions', [])]
            checks['the name for the animation and the computer: %s, %s' % (LOW[name], name)] = (
                in_ram(at['dw_build'], 8) == name.encode() + bytes(4) and in_ram(at['dw_release'], 12) == LOW[name].encode().ljust(12, b'\0'))
            checks['our memory is below 0x47800000: the link %#x to %#x, claims %s' % (min(ours), max(ours), ', '.join('%#x to %#x' % c for c in claims))] = (
                lay['ddr'][0] == 0x47700000 and max(ours) < 0x47800000 and all(hi <= 0x47700000 for _, hi in claims))
        rng = T.diff_ranges(stock_img[:STOCK_END - LOAD], img[:STOCK_END - LOAD])
        spans = [(int(s_['addr'], 16), s_['len']) for d in el.values() for s_ in d['sites']]
        outside = [(x, n) for x, n in rng if not all(any(a <= y < a + k for a, k in spans) for y in range(x, x + n))]
        checks['stock part: %d ranges (%d bytes) differ from Elektron\'s, every one inside a site of the %d mods' % (
            len(rng), sum(n for _, n in rng), len(el))] = not outside
        if name in SAME_MAIN:
            ref = SAME_MAIN[name]
            rj = json.load(open(os.path.join(OUT, ref, 'build-%s.json' % ref)))
            checks['the main OS %s\'s byte for byte (%s...)' % (ref, rj['main_sha256'][:8])] = (
                sha(img) == rj['main_sha256'] == sha(open(os.path.join(OUT, ref, ref + '.main.bin'), 'rb').read()))
        for k, v in checks.items():
            print('%-4s %s' % ('ok' if v else 'FAIL', k))
        if not all(checks.values()):
            print('  outside sites: %s' % outside[:20])
            print('\n'.join(log[-20:]))
            raise SystemExit('%s: a check failed, nothing written' % name)
        os.replace(tmp, syx)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    s = sha(open(syx, 'rb').read())
    open(syx + '.sha256', 'w').write('%s  %s\n' % (s, os.path.basename(syx)))
    open(os.path.join(out, name + '.main.bin'), 'wb').write(img)
    info = {'name': name, 'effects': [{'C': 'cmp3', 'F': 'flng', 'T': 'tape', 'S': 'spng', 'M': 'mrb'}[k] for k in on],
            'syx': {'path': os.path.relpath(syx, ROOT), 'sha256': s, 'bytes': os.path.getsize(syx)},
            'main_sha256': sha(img),
            'section7': ({'path': os.path.relpath(sec7, ROOT), 'sha256': js['section7']['sha256']} if sec7
                         else {'path': 'stock', 'sha256': sha(T.depack7(syx))}),
            'mods': man['mods'], 'stock_part_ranges': len(rng), 'checks': checks}
    json.dump(info, open(os.path.join(out, 'build-%s.json' % name), 'w'), indent=1)
    print('%s  %s' % (s, os.path.relpath(syx, ROOT)))
    return info


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('names', nargs='*')
    ap.add_argument('--all', action='store_true')
    a = ap.parse_args()
    sys.path.insert(1, os.path.join(ROOT, 'tools', 'dspsplice'))
    sys.path.insert(2, os.path.join(ROOT, 'tools', 'sharcvm'))
    env = dict(os.environ, ELEKLOADER_CROSS='m68k-elf-')
    for n in (PACKS if a.all else a.names):
        build(n, env)


if __name__ == '__main__':
    main()
