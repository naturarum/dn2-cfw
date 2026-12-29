#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The engine's model (bit for bit the DSP's, verify_cycle.py) on the hand-over's own test sounds: pitch at notes 36 to 84, forward and in reverse"""
import os, sys, math, struct, wave
os.environ['SMP_DIR1K']='1'; os.environ['SMP_CYCLE']='1'
sys.path.insert(0,'tools/dspsplice')
import numpy as np, verify_smp4 as V
def wav(n):
    w=wave.open(f'out/device-tests/release/dw08/cycles/{n}.wav'); return list(struct.unpack('<%dh'%w.getnframes(),w.readframes(w.getnframes()))), w.getframerate()
def pitch(x,near):
    x=x[4096:]*np.blackman(len(x)-4096); n=1<<20; X=np.abs(np.fft.rfft(x,n)); f=np.arange(len(X))*48000/n; s=(f>near*.95)&(f<near*1.05); return f[s][np.argmax(X[s])]
worst=0
for name,kn in (('SINE CYCLE',{}),('SAW CYCLE',{}),('WAVES 16',dict(strt=7.5*3,length=7.5)),('WAVES 16',dict(strt=7.5*15,length=7.5))):
    fr,hz=wav(name)
    for note in (36,48,60,72,84):
        for play in (2,1):
            k=V.K(play=play,**kn); m=V.Model(V.pool_bytes([(fr,hz/48000,'X')])); x=np.array(sum((m.block(note<<8,k,b==0) for b in range(700)),[]))
            want=440*2**((note-69)/12); c=1200*math.log2(pitch(x,want)/want); worst=max(worst,abs(c))
            if note==60: print(name,kn,'PLAY',play,'%.2f cents'%c)
print('worst over notes 36 to 84: %.2f cents'%worst)
