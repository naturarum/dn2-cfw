#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Three multi-sample packs for playing MS02 (notes/MSM1 section 11), everything in them made here, so that what sounds can be judged at once:

  TALKING KEYS     an SFZ pack that says which zone plays: "C five, soft", "C five, loud"; four that take turns; two by chance; a looped tone
  STRUCK STRINGS   an SFZ pack to play: 25 roots (C1 to C7, every third key), three velocity layers, 75 zones
  KIT              eight drum sounds as plain files without notes in their names

    python3 scripts/ms2_packs.py OUT_DIR          (numpy; the voice is the Mac's `say`)
"""
import os
import subprocess
import sys
import tempfile
import wave

import numpy as np

R = 48000
rng = np.random.default_rng(7)


def write(path, x):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with wave.open(path, 'wb') as w:
        w.setparams((1, 2, R, 0, 'NONE', ''))
        w.writeframes(np.round(np.clip(x, -1, 1) * 32767).astype('<i2').tobytes())


def say(text, peak):
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, 'x.wav')
        subprocess.run(['say', '-v', 'Samantha', '-r', '210', '-o', p, '--file-format=WAVE', '--data-format=LEI16@%d' % R, text], check=True)
        with wave.open(p) as w:
            x = np.frombuffer(w.readframes(w.getnframes()), '<i2') / 32768.0
    on = np.flatnonzero(np.abs(x) > 0.01)
    x = x[max(0, on[0] - 200):on[-1] + 1500]
    x[-480:] *= np.linspace(1, 0, 480)
    return x * peak / np.abs(x).max()


def talking(d):
    word = {2: 'two', 3: 'three', 4: 'four', 5: 'five', 6: 'six', 7: 'seven', 8: 'eight'}
    sfz = ['// Digiwerk, scripts/ms2_packs.py. Notes as the Digitone names them: C5 is MIDI note 60', '<control> default_path=Samples/']
    for o in range(3, 8):
        for layer, lo, hi, peak in (('soft', 1, 63, 0.35), ('loud', 64, 127, 0.9)):
            f = 'C%d %s.wav' % (o, layer)
            write(os.path.join(d, 'Samples', f), say('C %s, %s' % (word[o], layer), peak))
            sfz.append('<region> sample=%s pitch_keycenter=%d lokey=%d hikey=%d lovel=%d hivel=%d' % (f, 12 * o, 12 * o - 6, 12 * o + 5, lo, hi))
    sfz.append('// four that take turns, on C2 to F2')
    for i, t in enumerate(('one', 'two', 'three', 'four')):
        write(os.path.join(d, 'Samples', 'Turn %d.wav' % (i + 1)), say(t, 0.8))
        sfz.append('<region> sample=Turn %d.wav pitch_keycenter=24 pitch_keytrack=0 lokey=24 hikey=29 seq_length=4 seq_position=%d' % (i + 1, i + 1))
    sfz.append('// heads or tails, by chance, on F#1 to B1')
    for i, t in enumerate(('heads', 'tails')):
        write(os.path.join(d, 'Samples', t.capitalize() + '.wav'), say(t, 0.8))
        sfz.append('<region> sample=%s.wav pitch_keycenter=20 pitch_keytrack=0 lokey=18 hikey=23 lorand=%s hirand=%s' % (t.capitalize(), i / 2, (i + 1) / 2))
    sfz.append('// a tone that sounds as long as the key is held, from F#7 up (its middle goes round)')
    f0 = R / 100.0                                       # 480 Hz, 49 cents below B5: a cycle is 100 frames
    n = np.arange(R)
    x = sum(a * np.sin(2 * np.pi * f0 * k * n / R) for k, a in ((1, 0.5), (2, 0.2), (3, 0.12), (5, 0.05)))
    x[:480] *= np.linspace(0, 1, 480)
    write(os.path.join(d, 'Samples', 'Held tone.wav'), x * 0.7)
    sfz.append('<region> sample=Held tone.wav pitch_keycenter=71 tune=49 lokey=90 hikey=107 loop_mode=loop_continuous loop_start=%d loop_end=%d' % (R // 2, R // 2 + 9999))
    open(os.path.join(d, 'Talking Keys.sfz'), 'w').write('\n'.join(sfz) + '\n')


def struck(d):
    sfz = ['// Digiwerk, scripts/ms2_packs.py', '<global> ampeg_release=0.4', '<control> default_path=Samples/']
    names = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']
    for r in range(24, 97, 3):
        f = 440.0 * 2 ** ((r - 69) / 12)
        secs = 6.0 * 2 ** (-(r - 24) / 40)
        t = np.arange(int(R * secs)) / R
        B = 0.00015 * 2 ** ((r - 24) / 18)                # a stiff string: its partials lie a little wide
        for layer, lo, hi, bright, peak in (('soft', 0, 49, 0.55, 0.30), ('mid', 50, 99, 0.80, 0.55), ('hard', 100, 127, 1.05, 0.92)):
            x = np.zeros(len(t))
            for k in range(1, 60):
                fk = f * k * np.sqrt(1 + B * k * k)
                if fk > 15000:
                    break
                a = np.sin(np.pi * k / 7.7) * k ** (-1.6 / bright) * np.exp(-fk / (5200 * bright))
                tau = (3.2 * 2 ** (-(r - 24) / 26)) / (1 + 0.10 * k)
                p = rng.uniform(0, 2 * np.pi)
                x += a * (0.75 * np.exp(-t / tau) * np.sin(2 * np.pi * fk * t + p) + 0.25 * np.exp(-t / (2.6 * tau)) * np.sin(2 * np.pi * fk * 1.0004 * t + p))
            m = int(0.012 * R)                            # the hammer
            x[:m] += rng.normal(0, 0.12 * bright, m) * np.exp(-np.arange(m) / (0.0025 * R)) * np.abs(x).max()
            x[:60] *= np.linspace(0, 1, 60)
            x[-2400:] *= np.linspace(1, 0, 2400)
            name = '%s%d %s.wav' % (names[r % 12], r // 12, layer)
            write(os.path.join(d, 'Samples', name), x * peak / np.abs(x).max())
            sfz.append('<region> sample=%s pitch_keycenter=%d lokey=%d hikey=%d lovel=%d hivel=%d' % (name, r, 0 if r == 24 else r - 1, 127 if r == 96 else r + 1, lo, hi))
    open(os.path.join(d, 'Struck Strings.sfz'), 'w').write('\n'.join(sfz) + '\n')


def kit(d):
    t = lambda s: np.arange(int(R * s)) / R
    nz = lambda a: rng.uniform(-1, 1, len(a))
    hp = lambda x: np.diff(x, prepend=0)
    k, s, c, h, o, l, u, b = t(0.5), t(0.3), t(0.35), t(0.07), t(0.5), t(0.45), t(0.35), t(0.4)
    clap = sum((c > d) * np.exp(-(c - d) * (60 if d < 0.03 else 14)) for d in (0, 0.011, 0.022, 0.033)) * hp(nz(c))
    metal = lambda a: sum(np.sign(np.sin(2 * np.pi * f * a)) for f in (2050, 3075, 3680, 4140, 5290, 6210))
    sq = lambda f: np.sign(np.sin(2 * np.pi * f * b))
    for n, x in (('1 Kick', np.sin(2 * np.pi * (48 * k + 5.5 * (1 - np.exp(-k * 38)))) * np.exp(-k * 7.5)),
                 ('2 Snare', (0.6 * np.sin(2 * np.pi * 188 * s) * np.exp(-s * 26) + 0.55 * hp(nz(s)) * np.exp(-s * 17))),
                 ('3 Clap', clap), ('4 Hat closed', hp(hp(metal(h))) * np.exp(-h * 75)), ('5 Hat open', hp(hp(metal(o))) * np.exp(-o * 9)),
                 ('6 Tom low', np.sin(2 * np.pi * (92 * l + 2.2 * (1 - np.exp(-l * 22)))) * np.exp(-l * 8)),
                 ('7 Tom high', np.sin(2 * np.pi * (165 * u + 2.6 * (1 - np.exp(-u * 24)))) * np.exp(-u * 10)),
                 ('8 Cowbell', (sq(540) + sq(800)) * np.exp(-b * 12))):
        x = x.copy()
        x[-240:] *= np.linspace(1, 0, 240)
        write(os.path.join(d, n + '.wav'), 0.9 * x / np.abs(x).max())


if __name__ == '__main__':
    out = sys.argv[1]
    talking(os.path.join(out, 'TALKING KEYS'))
    struck(os.path.join(out, 'STRUCK STRINGS'))
    kit(os.path.join(out, 'KIT'))
