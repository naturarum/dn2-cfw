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
PROBES = {'SF1E': 'EEEE', 'SF1M': 'EEEM', 'SF1F': 'EFEM', 'SF2F': 'EFEM', 'SF3C': 'CFEM', 'SF4C': 'CFEM', 'SF5C': 'CFEM', 'SF6C': 'CFEM', 'SF7C': 'CFEM', 'SF8C': 'CFEM', 'SF9C': 'CFEM', 'SFGC': 'CFEM'}    # SF1F (12-03): the stereo filter on EFEM; SF2F (12-08) its BW.RT fix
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
SF_KNOB = 'filter-spread'
# where each mod file comes from: the build whose manifest pins it, and the folders that hold the files
MOD_SRC = [('BA05', None), ('TE01', 'echo-names'), ('SP02', 'spring-names'), ('UM04', 'usb-multi'),
           ('MR03', 'morph-names'), ('SF1', SF_KNOB)]
WHERE = [os.path.join(OUT, d, 'mods') for d in ('BA05', 'TE01', 'SP02', 'UM04', 'DJ01', 'FL02', 'FL01', 'OB01', 'MR03', 'SF1',
                                                 'ST1', 'VT1', 'PT1', 'BM1', 'DW1', 'SF2', 'DX1', 'DX2', 'DX3')] + [
    os.path.join(OUT, 'CMP4', 'main', 'mods')]
log = T.log


def sha(b):
    return hashlib.sha256(b).hexdigest()


def mod_files(checks, stab=False, first=()):
    """{id: (version, file, sha256)} for every mod a pack can have, each file found by its pinned sha256; stab: ST1's
    first (lfo-dejavu 0.3, stability), then VT1's (vitel2's three)"""
    out = {}
    for build, only in [(b, None) for b in first] + ([('ST1', None), ('VT1', None)] if stab else []) + MOD_SRC:
        man = json.load(open(os.path.join(OUT, build, 'build', build + '-main.syx.json')))
        for m in man['mods']:
            if (only and m['id'] != only) or m['id'] in out:
                continue
            hit = [os.path.join(d, m['file']) for d in WHERE if os.path.exists(os.path.join(d, m['file']))
                   and sha(open(os.path.join(d, m['file']), 'rb').read()) == m['sha256']]
            if not hit:
                raise SystemExit('%s %s: no file with %s\'s sha256' % (m['id'], m['version'], build))
            out[m['id']] = (m['version'], hit[0], m['sha256'])
    checks['mod files: %s, each with the sha256 its build\'s manifest pins' % ', '.join(
        '%s %s (%s)' % (k, v[0], os.path.relpath(v[1], ROOT)) for k, v in out.items())] = (
        set(out) == set(BASE) | {m for v in FX_MODS.values() for m in v} | {SF_KNOB} | ({'stability'} | set(VT_MODS) if stab else set()) | (
            {'delay-wow'} if 'DW1' in first else set()) | ({'dsp-fault'} if {'DX1', 'DX2', 'DX3'} & set(first) else set()))
    return out


def dsp_of(name, checks):
    """(section7 path or None for Elektron's, the DSP .syx, its build record)"""
    import build as BD  # noqa: E402   (tools/dspsplice)
    src = STAB[name][0] if name in STAB else name          # a stability build has its pack's DSP
    if src == 'EEEE':
        return None, None, None
    base = PROBES.get(src, src)
    # the stereo filter's hooks: SF_HOOKS, or the recipe's own set (SF6C drops the four reset hooks)
    sf_set = {h[2] for h in BD.SF_HOOKS}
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
    if src not in REUSED:
        on = {o for ch, o in zip(base, 'CFTS') if ch != 'E'}
        rec = BD.RECIPES[src]
        hooks = {p['why'].split(':')[0] for p in js['patches'] if not p['why'].startswith('fault tone')}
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
    T.run(cmd + ['--version', name, '--out', mainsyx], cwd=EL, env=env)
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
