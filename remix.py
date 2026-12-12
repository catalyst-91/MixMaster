"""Offline remix primitives and optional Demucs integration."""
import numpy as np
from scipy.signal import butter,sosfilt
import os, pathlib, subprocess, sys, json
from extras import lyric_matches

def wordplay_cut(old,new,old_time,new_time,rate=44100,fade=.08):
    """Join two stereo clips at corresponding word onsets."""
    i=int(old_time*rate); j=int(new_time*rate)
    if not (0<=i<len(old) and 0<=j<len(new)):raise ValueError('Cue outside audio')
    n=min(int(fade*rate),i,len(new)-j)
    if not n:return np.concatenate((old[:i],new[j:]))
    w=np.linspace(0,1,n)[:,None]
    return np.concatenate((old[:i-n],old[i-n:i]*(1-w)+new[j:j+n]*w,new[j+n:])).astype(np.float32)

def layer(base,overlay,gain=.35):
    out=base.copy();n=min(len(base),len(overlay));out[:n]+=overlay[:n]*gain
    return np.clip(out,-.98,.98)

def waveform(audio,bins=256,rate=44100):
    mono=np.asarray(audio).mean(axis=1); bands=[sosfilt(butter(2,f,fs=rate,btype=t,output='sos'),mono) for f,t in [(180,'lowpass'),([180,2500],'bandpass'),(2500,'highpass')]]
    return [[float(np.max(np.abs(x))) if len(x) else 0 for x in np.array_split(b,bins)] for b in bands]

def separate(path,output):
    device = os.getenv('MIXMASTER_DEMUCS_DEVICE', 'cpu').lower()
    if device not in ('cpu', 'cuda', 'mps'):
        raise ValueError('Demucs device must be cpu, cuda or mps')
    if device != 'cpu':
        import torch
        available = torch.cuda.is_available() if device == 'cuda' else (
            hasattr(torch.backends, 'mps') and torch.backends.mps.is_available())
        if not available:
            raise RuntimeError(f'Model accelerator {device} is unavailable')
    subprocess.run(
        [sys.executable, '-m', 'demucs', '-n', 'htdemucs', '-d', device,
         '-o', str(output), str(path)],
        check=True,
    )
    return pathlib.Path(output)/'htdemucs'/pathlib.Path(path).stem
