// SPDX-License-Identifier: GPL-2.0-or-later
// tour.js - what the page says about Digiwerk's one build, chapter by chapter, and where each part comes from.
// Plain data (build.mjs reads it too, to check every screen named here is in screens.json). A frame is
// { s: 'RUN/NAME' (out/BUILD/emu/RUN/NAME.png, scripts/RUN.script), ms (how long it shows), k (the knob being
// turned, A-H), say (the caption) }. The texts follow the manual entries (tools/patcher/catalog.json) and the notes
// named in each chapter; CREDITS.md and VENDOR.md for the sources.

const seq = (run, names, ms, k, say) => names.map(n => ({ s: `${run}/${n}`, ms, k, say }));

export const CHAPTERS = [
    {
        id: 'multi', n: '01', icon: 'mult', star: true, short: 'MULTI', title: 'MULTI, many recordings on one keyboard',
        one: 'A piano, a drum kit, a choir: one sound made of many files.',
        kicker: 'Machine Sel', keys: ['FUNC', '+', 'SYN'],
        text: ['A machine for synth tracks that plays a multi-sample: many recordings spread over the keyboard, one for soft notes and ' +
               'another for hard ones where the pack has them. It runs through the filter, overdrive, envelopes, LFOs and sends of the ' +
               'track, like any other machine.',
               'Its page shows the recordings as a map: low keys at the left, soft notes at the bottom. The ones that sound light up.'],
        blocks: [
            { title: 'Make one in the browser', text: [
                "The Sample Library page takes an SFZ pack's folder, or a folder of plain sound files, and shows them on a keyboard. Or build " +
                'your own there: drop a sound on a key, pull its edge over more keys, put a soft and a hard one on the same key. Then send ' +
                'it over USB.'],
              link: ['Sample Library', 'library.html'] },
            { title: 'Room for many', text: [
                'Every project has 127 slots for multi-samples, beside its slots for samples. One holds up to 512 recordings, with velocity ' +
                'layers, round robin, choice by chance, and loops.'] },
        ],
        knobs: [['A', 'TUNE', 'The pitch.'],
                ['B', 'PLAY', 'AUTO plays each recording as its pack says: once, or with its loop. FWD, FLOOP, RLOOP and REV play all of them that way.'],
                ['D', 'MULT', 'The multi-sample. Turning it opens the list: YES selects one, NO closes it.'],
                ['E', 'STRT', 'Where every recording starts.'], ['H', 'LEV', 'The level.']],
        notes: ["Of an SFZ file it uses the keys, velocities, roots, tuning, volume, loops, round robin and random ranges. Its envelopes, filters " +
                "and effects are left out: the Digitone's own shape the sound.",
                'Recordings are mixed to mono, 16-bit at their own sample rate.'],
        frames: [
            { s: 'web-multi/u00-machine', ms: 1800, say: 'FUNC + SYN: MACHINE SEL, with MULTI after SAMPLER.' },
            { s: 'web-multi/u01-playing', ms: 1500, say: 'SYN: the map. Low keys left, soft notes at the bottom.' },
            ...seq('web-multi', ['u02-playing', 'u03-playing', 'u04-playing', 'u05-playing'], 900, null, 'What sounds lights up.'),
            { s: 'web-multi/u10-list', ms: 1700, k: 'D', say: "D, MULT: the list of the project's multi-samples. YES selects one, NO closes the list." },
            ...seq('web-multi', ['u12-kit', 'u13-kit'], 1000, null, 'A drum kit: a sound on each key.'),
            { s: 'web-multi/u21-drive', ms: 1500, say: 'FUNC + YES in the list: the folders on the +Drive.' },
        ],
        from: 'Our code.',
    },
    {
        id: 'sampler', n: '02', icon: 'smpl', short: 'SAMPLER', title: 'SAMPLER, with a library on the +Drive',
        one: 'Your own samples, 1,016 for every project.',
        kicker: 'Machine Sel', keys: ['FUNC', '+', 'SYN'],
        text: ['A machine for synth tracks that plays one mono sample per sound, through the filter, overdrive, ' +
               'envelopes, LFOs and sends of the track. Its page shows the waveform with the start, the end and the ' +
               'loop point, and a playhead for each voice that plays.'],
        blocks: [
            { title: 'The library, new in 0.7', text: [
                'Your samples lie on the +Drive, in folders, up to 16,255 of them. Every project has its own 1,016 slots for them, in the ' +
                'banks A to H. A sample sent once can be used in any project.',
                'The Sample Library page sends your sound files over USB: drop them on it, and it mixes them to mono, 16-bit at their own ' +
                'sample rate. It says which knob brings a sound up. Chrome, Edge or Brave on a computer.'],
              link: ['Sample Library', 'library.html'] },
            { title: 'Browse the +Drive on the Digitone', keys: ['SAMP', ',', 'FUNC', '+', 'YES'], text: [
                "In SAMP's list, FUNC + YES opens the +Drive. Go through its folders, play the track to hear the sample under the bar, and YES " +
                'puts it into the slot.'] },
            { title: 'Another sample on a step', keys: ['TRIG', '+', 'SAMP'], text: [
                'Hold a trig and turn SAMP: that step plays another sample. Every knob takes p-locks and LFOs.'] },
        ],
        knobs: [['A', 'TUNE', 'The pitch.'],
                ['B', 'PLAY', 'Forward, reverse, forward loop or reverse loop.'],
                ['D', 'SAMP', 'The sample. Turning it opens the list: YES selects one, NO closes it.'],
                ['E', 'STRT', 'Where it starts.'], ['F', 'LEN', 'How much of it plays.'],
                ['G', 'LOOP', 'Where a loop jumps back to.'], ['H', 'LEV', 'The level.']],
        notes: ['The samples of a 0.6 library stay: they are in the folder FROM 0.6, and projects made on 0.6 find them in the same slots.',
                "A backup made with Transfer doesn't hold the library: keep your sound files.",
                "After power-on, SAMPLER and MULTI tracks stay silent until the project's sounds have loaded."],
        frames: [
            { s: 'web-sampler7/s00-machine', ms: 1600, say: 'FUNC + SYN: MACHINE SEL.' },
            ...seq('web-sampler7', ['s01-page', 's02-page', 's03-page', 's04-page'], 700, null, 'SYN: the waveform, with a playhead for each voice.'),
            ...seq('web-sampler7', ['s10-strt', 's11-strt'], 1000, 'E', 'E, STRT: where the sample starts.'),
            { s: 'web-sampler7/s20-list', ms: 1500, k: 'D', say: "D, SAMP: the list of the project's samples." },
            { s: 'web-sampler7/s21-list', ms: 1200, k: 'D', say: 'YES selects one, NO closes the list. FUNC + LEFT or RIGHT goes a bank on.' },
            { s: 'web-sampler7/s32-drive', ms: 1500, say: 'FUNC + YES: the +Drive with its folders.' },
            ...seq('web-sampler7', ['s30-folder', 's31-folder'], 1100, null, "In a folder: hear one with the track's notes. YES puts it into the slot."),
            { s: 'web-sampler7/s34-selected', ms: 1600, say: 'And it is on the track.' },
        ],
        from: 'Our code.',
    },
    {
        id: 'reverb', n: '03', icon: 'mrb', star: true, title: 'MRB, a room, a hall and a spring', short: 'MRB, three reverbs',
        one: 'A room, a hall and a spring, all new in 0.7.',
        kicker: 'Reverb slot', keys: ['FUNC', '+', 'FX', ',', 'DOWN'], diagram: 'char',
        text: ['Three reverbs of ours in the reverb slot, and CHAR picks one: ROOM, HALL or SPRING.',
               'On ROOM and HALL, SIZE is the size of the space, whatever the decay time. On SPRING it is the spring: from short and taut to long ' +
               'and slack.'],
        knobs: [['A', 'PRE', 'Pre-delay, up to 120 ms.'], ['B', 'DEC', 'The decay time, 0.3 s to 36 s.'],
                ['C', 'CHAR', 'ROOM, HALL or SPRING.'], ['D', 'SIZE', 'The size of the space, or the length of the spring.'],
                ['E', 'HPF', 'Keeps the lows out of the tail.'], ['F', 'TONE', 'From dark to bright.']],
        notes: ['Kits from before 0.7 sound different: the reverb is a new one. Their CHAR opens as the nearest of the three.',
                'Turning CHAR ends the tail and starts the other reverb.'],
        frames: [
            { s: 'web-reverb/r02-hall', ms: 1800, say: 'FUNC + FX, then DOWN: the Reverb page.' },
            { s: 'web-reverb/r00-room', ms: 1500, k: 'C', say: 'C, CHAR: ROOM.' },
            { s: 'web-reverb/r01-hall', ms: 1500, k: 'C', say: 'C, CHAR: HALL.' },
            { s: 'web-reverb/r03-spring', ms: 1500, k: 'C', say: 'C, CHAR: SPRING.' },
            { s: 'web-reverb/r10-size', ms: 1300, k: 'D', say: 'D, SIZE: the size of the space, or the length of the spring.' },
            { s: 'web-reverb/r11-dec', ms: 1300, k: 'B', say: 'B, DEC: the decay time.' },
            { s: 'web-reverb/r12-pre', ms: 1300, k: 'A', say: 'A, PRE: the pre-delay.' },
            { s: 'web-reverb/r13-hpf', ms: 1300, k: 'E', say: 'E, HPF: keeps the lows out of the tail.' },
            { s: 'web-reverb/r14-tone', ms: 1300, k: 'F', say: 'F, TONE: dark to bright.' },
        ],
        from: 'Our code.',
    },
    {
        id: 'overdrive', n: '04', icon: 'odrv', title: 'The track overdrive: TUBE and FOLD', short: 'TUBE and FOLD',
        one: 'Two overdrives for every track.',
        kicker: 'FX page', keys: ['FX'],
        text: ["OD.TY picks the track overdrive's type, in place of Elektron's OD.RT, and OVER is the amount. TUBE is " +
               "ours. FOLD is Elektron's own FM Drum wavefolder, for any track. Both run before the filter."],
        knobs: [['B', 'OVER', 'The amount. At 0 the overdrive is off.'], ['H', 'OD.TY', 'TUBE or FOLD.']],
        notes: ['There is no overdrive after the filter: an intentional choice.'],
        frames: [
            { s: 'web-drive/d00-tube', ms: 2000, say: "FX: the track's FX page, OD.TY on TUBE." },
            { s: 'web-drive/d01-fold', ms: 2200, k: 'H', say: 'H, OD.TY: FOLD.' },
        ],
        from: "TUBE is our code; FOLD runs Elektron's own FM Drum wavefolder.",
    },
    {
        id: 'compressor', n: '05', icon: 'cmp3', short: '3-band compressor', title: '3-band compressor',
        one: 'Elektron\'s master compressor, in three bands.',
        kicker: 'Mixer · Compressor Low, Mid, High', keys: ['FUNC', '+', 'MOD'], diagram: 'xover',
        text: ["Elektron's master compressor, split into three bands at two crossovers. Each band follows the stock " +
               "compressor's design: its detector, curve, attack and release, makeup. The MIXER has a page per band, " +
               'each with a meter for its band\'s gain reduction.'],
        blocks: [
            { title: 'The two crossovers', text: [
                'Two crossover points split the sound into LOW, MID and HIGH. F on the LOW page sets where LOW ends and ' +
                'MID starts, from 30 Hz to 1 kHz. F on the MID page sets where MID ends and HIGH starts, from 1 kHz ' +
                'to 16 kHz. So the two can meet at 1 kHz but never cross, and the HIGH page has no F.',
                'Each band then has its own threshold, attack, release, makeup, ratio and mix. The sidechain source is ' +
                'shared.'] },
            { title: 'Where to start', steps: [
                'A new kit starts with every MIX at 0: you hear no compression until you raise one.',
                'Set the split first: F on the LOW page, then F on the MID page.',
                'Then one band at a time: raise its MIX, then THR and RAT. RAT 1.00 turns that band off.',
            ] },
        ],
        knobs: [['A', 'THR', 'Threshold.'], ['B', 'ATK', 'Attack.'], ['C', 'REL', 'Release.'], ['D', 'MUP', 'Makeup.'],
                ['E', 'RAT', 'Ratio: 1.00 turns the band off, then the stock ratios 1.50 to 20.00.'],
                ['F', 'XOVR', 'The crossover: Low/Mid on the LOW page, Mid/High on the MID page.'],
                ['G', 'SCS', 'The sidechain source, shared by the bands.'], ['H', 'MIX', "The band's dry/wet."]],
        notes: ['Saved with the kit. A kit from Elektron\'s OS opens as one full-band compressor with its old settings.',
                "The band knobs can't be p-locked (the stock compressor's can't either) and have no MIDI CC."],
        frames: [
            { s: 'web-comp/c00-low', ms: 1800, say: 'FUNC + MOD opens the MIXER on Compressor Low.' },
            ...seq('web-comp', ['c10-low-x000', 'c11-low-x016', 'c12-low-x032', 'c13-low-x048', 'c14-low-x064',
                                'c15-low-x080', 'c16-low-x096', 'c17-low-x112'], 420, 'F',
                   'LOW page, F: the Low/Mid crossover, 30 Hz to 1 kHz.'),
            { s: 'web-comp/c19-low-x068', ms: 1200, k: 'F', say: 'LOW page, F: the Low/Mid crossover, 30 Hz to 1 kHz.' },
            { s: 'web-comp/c20-mid', ms: 1600, say: 'DOWN: Compressor Mid.' },
            ...seq('web-comp', ['c30-mid-x000', 'c31-mid-x016', 'c32-mid-x032', 'c33-mid-x048', 'c34-mid-x064',
                                'c35-mid-x080', 'c36-mid-x096'], 420, 'F',
                   'MID page, F: the Mid/High crossover, 1 to 16 kHz.'),
            { s: 'web-comp/c39-mid-x044', ms: 1200, k: 'F', say: 'MID page, F: the Mid/High crossover, 1 to 16 kHz.' },
            { s: 'web-comp/c40-high', ms: 1800, say: 'DOWN: Compressor High. No F here: its band starts at the Mid/High crossover.' },
            { s: 'web-comp/c41-high-thr', ms: 1600, k: 'A', say: 'Each band has its own THR, ATK, REL, MUP, RAT and MIX.' },
        ],
        from: 'Our code. The bands follow Elektron\'s master compressor, as we measured it in their code.',
    },
    {
        id: 'wow', n: '06', icon: 'wow', title: "WOW on Elektron's delay", short: 'Delay WOW',
        one: 'A slow tape wobble on the stock delay.',
        kicker: 'Delay slot', keys: ['FUNC', '+', 'FX'], diagram: 'wow',
        text: ["Elektron's own delay, with a slow, tape-like wobble in pitch on knob G. At 0 the delay is exactly " +
               "Elektron's. Turned up, the repeats drift in pitch, up to about 2 % at 127, at any tempo.",
               'Up to 64 the wobble is two slow waves, 0.55 Hz with 0.13 Hz under it. From 64 up it turns random, all of ' +
               'it at 127. It runs on the main processor and adds nothing to the DSP.'],
        knobs: [['G', 'WOW', '0 off, 64 the two waves at about 0.6 % of pitch, 127 random at about 2 %.']],
        frames: [
            { s: 'web-wow/w00-page', ms: 1800, say: 'FUNC + FX: the Delay page. G was free; now it is WOW.' },
            ...seq('web-wow', ['w01-wow024', 'w02-wow048', 'w03-wow064'], 1600, 'G', 'G, WOW: the repeats start to drift.'),
            { s: 'web-wow/w05-wow096', ms: 2600, k: 'G', say: 'G, WOW at 127: random, about 2 % of pitch.' },
            { s: 'web-wow/w20-wow000', ms: 1800, k: 'G', say: "G, WOW at 0: Elektron's delay as it is." },
        ],
        from: 'Our code.',
    },
    {
        id: 'flanger', n: '07', icon: 'flng', title: 'Flanger', short: 'Flanger',
        one: 'From a phaser-like sweep to a chorus.',
        kicker: 'Chorus slot', keys: ['FUNC', '+', 'FX', ',', 'DOWN', 'DOWN'],
        text: ['A flanger in the chorus slot that reaches from a phaser-like sweep to a chorus. TIME sets the ' +
               "character: near 0 a subtle, phaser-like sweep, around 32 the classic flanger (a new kit's default), and " +
               'from 64 up the feedback fades out and the sweep narrows until, by 100 to 127, it is a chorus.'],
        knobs: [['A', 'DPTH', 'Sweep depth.'],
                ['B', 'SPD', 'Sweep speed. FUNC + turn steps through speeds in time with the tempo.'],
                ['C', 'TIME', 'The delay the sweep moves around: the character.'],
                ['D', 'WDTH', 'The angle between the left and right sweeps, 0 to 180 degrees.']],
        notes: ['Starting points (DPTH, SPD, TIME, WDTH): flanger 96, 30, 32, 48; jet 100, 30, 20, 48; chorus 50, 70, 110, 127.'],
        frames: [
            { s: 'web-flanger/f00-page', ms: 1800, say: 'FUNC + FX, then DOWN twice: the Flanger page.' },
            ...seq('web-flanger', ['f10-time000', 'f11-time016', 'f12-time032', 'f13-time048', 'f14-time064',
                                   'f15-time080', 'f16-time096', 'f17-time112'], 520, 'C',
                   'C, TIME: phaser-like near 0, flanger around 32, chorus from 100.'),
            { s: 'web-flanger/f20-dpth', ms: 1300, k: 'A', say: 'A, DPTH: the sweep depth.' },
            { s: 'web-flanger/f30-wdth', ms: 1300, k: 'D', say: 'D, WDTH: the angle between left and right.' },
        ],
        from: 'Our code.',
    },
    {
        id: 'stereo-filter', n: '08', icon: 'sprd', title: 'The stereo filter', short: 'Stereo filter',
        one: 'The Multimode filter in stereo, on every track.',
        kicker: 'Filter page 2', keys: ['FLTR', ',', 'FLTR'], diagram: 'sprd',
        text: ['The MULTI-MODE filter runs in stereo on every voice. SPRD, knob B on the second filter page, moves ' +
               "the left channel's cutoff up and the right channel's down, each by half of SPRD in FREQ steps: at " +
               'SPRD 32 the left side filters as at FREQ + 16 and the right as at FREQ - 16. At 0 the filter is ' +
               "Elektron's.",
               'The knob draws the two peaks drifting apart.'],
        knobs: [['B', 'SPRD', 'Stereo spread: 0 as stock, up to 127.']],
        notes: ['Saved with the sound, and it takes p-locks.',
                'MULTI-MODE only: on the other filters SPRD shows but does nothing. A track whose BW.RT is on POST ' +
                'stays mono.'],
        frames: [
            { s: 'sf2-glyph/00-sprd0', ms: 1800, k: 'B', say: 'FLTR twice: the second filter page. SPRD at 0.' },
            ...seq('sf2-glyph', ['01-sprd8', '02-sprd32', '03-sprd64'], 1100, 'B', 'B, SPRD: the two peaks drift apart.'),
            { s: 'sf2-glyph/04-sprd127', ms: 1800, k: 'B', say: 'B, SPRD at 127.' },
        ],
        from: "Our code, running Elektron's own filter code a second time for the right channel.",
    },
    {
        id: 'arp', n: '09', icon: 'arp', title: 'Arp: SHUF, RAND and TM', short: 'Arp modes',
        one: 'Three arp modes, offsets in scale, the arp on MIDI tracks.',
        kicker: 'Arpeggiator', keys: ['ARP'],
        text: ['Three more arpeggiator modes after CYCL. SHUF plays every held note, in every octave of RANGE, once per ' +
               'cycle, in a new order each time. RAND plays a random one at each step.',
               'TM is a Turing Machine loop: hold one note and the arp plays a melody from it, one note per step of ARP ' +
               "LENGTH, from the notes of the track's scale (KEYBOARD SETUP) over the octaves of RANGE. LOOP CHANGE sets " +
               'how often a step takes a new note when the loop comes round to it; only that step changes. The step ' +
               "graph shows the loop's notes."],
        knobs: [['A', 'MODE', 'SHUF, RAND, then TM, after CYCL.'],
                ['E', 'LOOP CHANGE', 'In TM: 0 locks the melody, 100 gives every step a new note every time round.'],
                ['H', 'ARP LENGTH', "In TM, the loop's length: 1 to 16 steps."]],
        blocks: [
            { title: 'Offsets in the scale', keys: ['SETTINGS', '>', 'PERSONALIZE', '>', 'ARP OFS IN SCALE'], text: [
                "With ARP OFS IN SCALE on, the arp's step offsets count in steps of the track's scale instead of " +
                'semitones. In C major, an offset of +2 on C E G plays E G B, where Elektron\'s OS plays D F# A. With ' +
                'SCALE CHROMATIC the offsets are semitones, as stock. It stays set after a power cycle.'] },
            { title: 'The arp on MIDI tracks', keys: ['ARP', ',', 'FUNC', '+', 'ARP'], text: [
                "The arpeggiator works on MIDI-machine tracks, its notes out on the track's MIDI channel. The ARP key " +
                'and menu open there as on a synth track; FUNC + ARP turns it on and off. SHUF, RAND and TM work there ' +
                'too.',
                "While a MIDI track's arp is on, its trigs' MIDI p-locks (CC, pitch bend, aftertouch, program change) " +
                "aren't sent. With the arp off they are."] },
        ],
        notes: ["A kit saved with SHUF, RAND or TM opens on Elektron's OS with its arp off. The shuffle order and TM's " +
                'loop aren\'t saved: a power-on makes new ones.'],
        frames: [
            { s: 'web-arp/a00', ms: 1400, say: 'ARP: the arpeggiator menu.' },
            ...seq('web-arp', ['a01', 'a02', 'a03', 'a04'], 500, 'A', "A, MODE: Elektron's modes."),
            ...seq('web-arp', ['a05', 'a06'], 1300, 'A', 'A, MODE: SHUF, then RAND.'),
            { s: 'web-arp/a07', ms: 1500, k: 'A', say: 'A, MODE: TM. The step graph shows the loop\'s notes.' },
            { s: 'web-arp/a10-len8', ms: 1500, k: 'H', say: 'H, ARP LENGTH: a loop of 8 steps.' },
            ...seq('web-arp', ['a33-tm-change', 'a38-tm-change'], 1400, 'E', 'E, LOOP CHANGE: how often a step changes.'),
            ...seq('pt1-ui', ['01-settings-personalize', '02-personalize'], 1300, null, 'SETTINGS > PERSONALIZE.'),
            { s: 'pt1-ui/03-last-row', ms: 1400, say: 'The last row: ARP OFS IN SCALE, OFF as Elektron\'s.' },
            { s: 'pt1-ui/04-on', ms: 1800, say: 'ARP OFS IN SCALE on: offsets count in scale steps.' },
            { s: 'ba05-midi/1-midi-track', ms: 1400, say: 'A MIDI track.' },
            { s: 'ba05-midi/2-arp-menu', ms: 1400, say: 'ARP opens the arpeggiator here too.' },
            { s: 'ba05-midi/3-arp-set', ms: 1600, say: 'Its notes go out on the track\'s MIDI channel.' },
        ],
        from: "Our code. TM takes its name and idea from Tom Whitwell's Turing Machine. The PERSONALIZE row follows " +
              "elekloader's value rows.",
    },
    {
        id: 'lfo', n: '10', icon: 'djvu', title: 'Déjà vu LFO, KEY, ONE and HALF', short: 'Déjà vu LFO',
        one: 'Nine looping LFO waves, one in the key, ONE and HALF fixed.',
        kicker: 'LFO pages', keys: ['MOD'], diagram: 'onehalf',
        text: ['Nine new LFO waves after RAND. DV-F is a loop of random values. DV-T is the same loop, started again ' +
               'from its first value by every trig with LFO.T on. PMAJ, PMIN, HIRA, WTON, DORI, LYDI and OCTA play the ' +
               "DV-F loop, and when DEST is the machine's tuning they snap it to a scale.",
               "KEY, after OCTA, is the DV-F loop in the track's own key (KEYBOARD SETUP): whatever note the trig plays, " +
               'the note you hear stays in the key.',
               'An LFO in MODE ONE runs one whole cycle from where SPH starts it, then holds where it ended. HALF runs ' +
               "half a cycle. Elektron's OS 1.12 cuts them short."],
        knobs: [['E', 'WAVE', 'Past RAND: DV-F, DV-T, PMAJ, PMIN, HIRA, WTON, DORI, LYDI, OCTA, then KEY.'],
                ['F', 'SPH', 'How much the loop changes: 0 a new value at every step, 64 the same loop exactly.'],
                ['G', 'MODE', "The loop's length: FREE 2, TRIG 4, HOLD 8, ONE 16, HALF 32 values."]],
        notes: ["The loops aren't saved: each power-on makes a new melody. WAVE, MODE and SPH are saved with the kit.",
                "On Elektron's OS a Déjà vu wave plays as RAND and shows ERR; back on Digiwerk the wave comes back."],
        frames: [
            { s: 'dj01-lfo/00-lfo1', ms: 1500, say: 'MOD: the LFO page.' },
            ...seq('dj01-lfo', ['l3w05', 'l3w06', 'l3w07', 'l3w08', 'l3w09', 'l3w10', 'l3w11', 'l3w12', 'l3w13'],
                   650, 'E', 'E, WAVE: past RAND, the nine Déjà vu waves...'),
            { s: 'dj01-lfo/l3w14', ms: 1800, k: 'E', say: "E, WAVE: ...then KEY, the loop in the track's key." },
            { s: 'dj01-lfo/s064', ms: 1500, k: 'F', say: 'F, SPH: on a Déjà vu wave, how much the loop changes. 64 repeats it exactly.' },
            { s: 'dj01-lfo/m4', ms: 1500, k: 'G', say: "G, MODE: on a Déjà vu wave, the loop's length. HALF is 32 values." },
        ],
        from: "Our code. The Déjà vu LFO is Kári Garðarsson's design from the Digitakt II: the waves, their names and " +
              "how they behave. DV-F and DV-T follow the original, Bezronczek's on the Syntakt. The idea goes back to " +
              "the déjà vu of Émilie Gillet's Marbles.",
    },
    {
        id: 'usb', n: '11', icon: 'usb', title: 'Multitrack USB audio', short: 'Multitrack USB',
        one: '42 inputs on the computer, no driver.',
        kicker: 'Settings · System · USB config', keys: ['SETTINGS', '>', 'SYSTEM', '>', 'USB CONFIG'], diagram: 'usb',
        text: ['A fourth USB CONFIG choice, USB MULTI/MIDI. With it the Digitone shows up as a class-compliant USB audio ' +
               'device (USB Audio Class 2.0) with 42 inputs, 48 kHz, 24-bit, no driver needed.',
               'Inputs 1-32 carry the 16 tracks as stereo pairs: track 1 on 1-2, track 2 on 3-4, and so on. 33-34 carry ' +
               'the main mix; 35-36, 37-38 and 39-40 the returns of the delay, reverb and chorus slots; 41-42 the ' +
               "Digitone's audio inputs."],
        notes: ["USB AUDIO/MIDI stays Elektron's stereo mode. OVERBRIDGE and USB MIDI are unchanged.",
                'Switching between USB AUDIO/MIDI and USB MULTI/MIDI restarts USB: the computer sees the Digitone leave ' +
                'and come back.',
                "Elektron's OS reads a saved USB MULTI/MIDI as USB MIDI. Before going back to it, pick one of " +
                "Elektron's three choices."],
        frames: [
            { s: 'um03-usb/00-settings-system', ms: 1400, say: 'SETTINGS > SYSTEM.' },
            { s: 'um03-usb/01-system', ms: 1400, say: 'SYSTEM > USB CONFIG.' },
            { s: 'um03-usb/02-usbcfg', ms: 1600, say: "USB CONFIG: Elektron's three choices, and a fourth." },
            { s: 'um03-usb/03-usbcfg-row4', ms: 2200, say: 'USB MULTI/MIDI: 42 inputs on the computer.' },
        ],
        from: 'Our code.',
    },
    {
        id: 'vitel2', n: '12', glyph: 'blocks', title: 'BLOCKS, POOL and MIDI LFO3', short: 'BLOCKS · POOL · LFO3',
        one: "vitel2's three mods, as they are.",
        kicker: "vitel2's mods",
        text: ['Three mods by vitel2, in Digiwerk as they are.',
               "BLOCKS: a BLOCKS page in TRACK LAYERING (FUNC + FLTR, SETUP), past WILL TRIGGER and CHOKES. Light a " +
               "track's key there and the current track blocks it: when the current track plays a trig, the blocked " +
               "track's trig on the same step is dropped. Saved with the pattern's kit.",
               'POOL: a synth-track LFO destination, PRST > Preset Pool. With DEP above 0, each trig plays a slot of ' +
               "the preset pool, chosen by the LFO's wave; DEP sets how many of the filled slots are used.",
               'MIDI LFO3: a third LFO on MIDI tracks, LFO (3/3), with the same controls as the other two.'],
        notes: ['In the LFO DEST list the highlight skips the POOL row; YES still picks it.'],
        frames: [
            { s: 'vt1-ui3/40-menu', ms: 1500, say: 'FUNC + FLTR: SETUP, then TRACK LAYERING.' },
            ...seq('vt1-ui3', ['41-layer', '42-layer-d1'], 1100, null, 'TRACK LAYERING: WILL TRIGGER, CHOKES...'),
            { s: 'vt1-ui3/44-blocks-t2', ms: 1900, say: '...and BLOCKS: here track 1 blocks track 2.' },
            { s: 'vt1-ui2/5x-dest09', ms: 2000, k: 'D', say: 'An LFO\'s DEST list: PRST, Preset Pool.' },
            { s: 'vt1-ui/00-midi', ms: 1200, say: 'A MIDI track.' },
            { s: 'vt1-ui/03-lfo3', ms: 1900, say: 'MOD on a MIDI track: LFO (3/3).' },
        ],
        from: "vitel2's code (github.com/vitel2/digitone2-mods, GPL-2.0-or-later).",
    },
    {
        id: 'screensaver', n: '13', glyph: 'fold', title: 'The screensaver', short: 'Screensaver',
        one: 'A sine that folds and unfolds, and the name in its calm.',
        kicker: 'After 15 minutes without input',
        text: ['After 15 minutes without a key or knob, a sine wave folds and unfolds on the screen, and DIGIWERK shows in the calm between ' +
               "two rounds. Any key or knob brings the page back. After an hour without input the screen goes dark, as on Elektron's OS."],
        frames: [
            { s: 'saver/opening', ms: 700, say: 'It opens from a flat line.' },
            { s: 'saver/sine', ms: 900, say: 'The sine.' },
            ...seq('saver', ['fold1', 'fold2', 'fold3', 'fold4', 'fold5'], 420, null, 'It folds, and the fold moves.'),
            { s: 'saver/calm', ms: 700, say: 'It comes to rest.' },
            { s: 'saver/name', ms: 2200, say: 'DIGIWERK, in the calm between two rounds.' },
        ],
        from: 'Our code.',
    },
    {
        id: 'stability', n: '14', glyph: 'shield', title: 'The stability pack', short: 'Stability pack',
        one: 'Fixes you don\'t see.',
        kicker: 'Under the hood', diagram: 'frames',
        text: ['A song whose row count is damaged makes Elektron\'s OS fault when it loads the project. Digiwerk reads ' +
               'such a count as 0.',
               "The main processor sends each block's parameters to the DSP in 3,377 instructions instead of 9,412.",
               "MIDI-track LFOs keep running after a new project (vitel2's fix)."],
        frames: [],
        from: "Our code, from research findings of dn2_firmware_explore; the LFO fix is vitel2's.",
    },
];

/** where each part comes from: [who, what, link]; 'Digiwerk' is ours (CREDITS.md, VENDOR.md, NOTICE) */
const DW = 'Digiwerk', DNFW = 'https://github.com/angellinares/dn2_firmware_explore';
const ELK = 'https://github.com/irpina/elekloader', VIT = 'https://github.com/vitel2/digitone2-mods';
export const SOURCES = [
    { id: 'multi', icon: 'mult', title: 'MULTI, the multi-samples', code: [[DW, '']],
      ideas: [['Elektron', "'s Tonverk: which parts of SFZ to read"]] },
    { id: 'sampler', icon: 'smpl', title: 'SAMPLER and its library', code: [[DW, ''], ['elekloader', ': how a machine is added', ELK]],
      ideas: [['Elektron', "'s Digitakt II: the page's layout"],
              ['dn2mk2', ': how a machine plays samples', 'https://github.com/De-Pattern/dn2mk2-firmware'],
              ['lalzart', ': the fast link', 'https://github.com/lalzart/digitakt-ii-firmware-research-public']] },
    { id: 'overdrive', title: 'TUBE and FOLD', code: [[DW, ''], ['Elektron', "'s FM Drum wavefolder"]], ideas: [] },
    { id: 'compressor', icon: 'cmp3', title: '3-band compressor', code: [[DW, '']],
      ideas: [['Elektron', "'s master compressor, measured"], ['dn2_firmware_explore', ': the parameter table', DNFW],
              ['syxgrid-digitone-ii', ': the kit record', 'https://github.com/xrcstrecords/syxgrid-digitone-ii'],
              ['digirta', ': band meters', 'https://github.com/Alez22/digirta']] },
    { id: 'reverb', icon: 'mrb', title: 'MRB, room, hall and spring', code: [[DW, '']], ideas: [] },
    { id: 'wow', icon: 'wow', title: 'WOW on the delay', code: [[DW, '']], ideas: [] },
    { id: 'flanger', icon: 'flng', title: 'Flanger', code: [[DW, '']], ideas: [] },
    { id: 'stereo-filter', icon: 'sprd', title: 'Stereo filter', code: [[DW, ''], ['Elektron', "'s filter, run twice"]],
      ideas: [] },
    { id: 'arp', icon: 'arp', title: 'Arp modes, offsets in scale', code: [[DW, ''], ['elekloader', ': the menu row', ELK]],
      ideas: [['Tom Whitwell', ': the Turing Machine', 'https://www.musicthing.co.uk/Turing-Machine/'],
              ['dn2_firmware_explore', ': the arp step, scales', DNFW]] },
    { id: 'arp', icon: 'arp', title: 'Arp on MIDI tracks', code: [[DW, '']],
      ideas: [['dn2_firmware_explore', ': did it first, on 1.11', DNFW]] },
    { id: 'lfo', icon: 'djvu', title: 'Déjà vu LFO, KEY', code: [[DW, '']],
      ideas: [['Kári Garðarsson', ': the design', 'https://github.com/karigardarsson/digitakt-ii-research'],
              ['Bezronczek', ': DV-F and DV-T', 'https://github.com/Bezronczek/syntakt-firmware-workbench'],
              ['Émilie Gillet', ": Marbles' déjà vu", 'https://github.com/pichenettes/eurorack'],
              ['dn2_firmware_explore', ': the LFO facts', DNFW]] },
    { id: 'lfo', icon: 'djvu', title: 'LFO ONE and HALF', code: [[DW, '']],
      ideas: [['dn2_firmware_explore', ': where they stop', DNFW]] },
    { id: 'usb', icon: 'usb', title: 'Multitrack USB audio', code: [[DW, '']], ideas: [] },
    { id: 'vitel2', title: 'BLOCKS, POOL, MIDI LFO3', code: [['vitel2', '', VIT]], ideas: [] },
    { id: 'stability', title: 'Stability pack', code: [[DW, ''], ['vitel2', ': the MIDI LFO fix', VIT]],
      ideas: [['dn2_firmware_explore', ': song guard, frame send', DNFW]] },
    { id: 'top', title: 'Start-up animation', code: [[DW, '']],
      ideas: [['dn2_firmware_explore', ': its structure', DNFW]] },
];

export const INSPIRED = [
    ['dn2_firmware_explore', DNFW, "by angellinares: how new code gets into the Digitone II's DSP, the parameter " +
        'table, the FX pages, the kit storage, the LFOs, the arpeggiator, the start-up animation, and more. Our code ' +
        'and text are our own.'],
    ['DNX', 'https://github.com/NoiseAndMatter/DNX', 'by NoiseAndMatter: its kit captures.'],
    ['syxgrid-digitone-ii', 'https://github.com/xrcstrecords/syxgrid-digitone-ii', 'by xrcstrecords: where the ' +
        "compressor's settings sit in the kit."],
];

export const PLATFORM = [
    ['elekloader', ELK, 'by irpina and contributors: every change to the main OS is an elekloader mod.'],
    ['digikit', 'https://github.com/m-dwyer/digikit', 'by Em D: its emulator runs the brick checker and made the ' +
        'screens on this page.'],
    ['selache', 'https://github.com/js216/selache', 'by Jakob Kastelic: it compiles all of our DSP code.'],
    ['elektron-firmware-tool', 'https://github.com/mischa85/elektron-firmware-tool', 'by Marcel Bierling: the .syx ' +
        'format, and the DSP section of our builds.'],
    ['octabam', 'https://github.com/sambanks/octabam', 'by Sam Banks: the approach, a build made from your own OS ' +
        'file.'],
];
