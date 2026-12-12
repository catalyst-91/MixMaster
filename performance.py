import numpy as np
from scipy.signal import butter, sosfilt

def transition(a,b,style='club',rate=44100):
    n=min(len(a),len(b))
    if not n:return np.empty((0,2),np.float32)
    a=a[-n:]; b=b[:n]; x=np.linspace(0,1,n,dtype=np.float32)[:,None]
    if style in ('club','festival') and n>100:
        sos=butter(2,180,fs=rate,output='sos'); al=sosfilt(sos,a,axis=0); bl=sosfilt(sos,b,axis=0)
        # Swap bass progressively around the midpoint; blend upper frequencies.
        w=np.clip((x-.35)/.30,0,1)
        out=(a-al)*np.cos(x*np.pi/2)+(b-bl)*np.sin(x*np.pi/2)+al*(1-w)+bl*w
    else:out=a*np.cos(x*np.pi/2)+b*np.sin(x*np.pi/2)
    return np.clip(out,-.98,.98).astype(np.float32)

def features(y,sr):
    import librosa
    chroma=librosa.feature.chroma_stft(y=y,sr=sr).mean(axis=1)
    names='C C# D D# E F F# G G# A A# B'.split()
    major=np.array([6.35,2.23,3.48,2.33,4.38,4.09,2.52,5.19,2.39,3.66,2.29,2.88]); minor=np.array([6.33,2.68,3.52,5.38,2.60,3.53,2.54,4.75,3.98,2.69,3.34,3.17])
    scores=[(float(np.corrcoef(chroma,np.roll(p,k))[0,1]),k,m) for p,m in [(major,'maj'),(minor,'min')] for k in range(12)]
    score,k,m=max(scores); energy=float(np.sqrt(np.mean(y*y)))
    return names[k]+':'+m,energy


def audio_profile(y, sr, bpm, frames, downbeat):
    """Summarise timbre and find bar boundaries with sustained harmonic changes."""
    import librosa

    mel = librosa.feature.melspectrogram(y=y, sr=sr, n_mels=24)
    level = mel.sum(axis=0)
    total = max(float(mel.sum()), 1e-10)
    timbre = [float(part.sum() / total) for part in np.array_split(mel, 6, axis=0)]
    timbre += [min(bpm, 300) / 150, float(np.std(level) / max(np.mean(level), 1e-8))]
    chroma = librosa.feature.chroma_stft(y=y, sr=sr)
    bars = list(frames[downbeat or 0::4])
    if len(bars) < 5:
        return timbre, []
    signatures = []
    for start, end in zip(bars, bars[1:]):
        signature = chroma[:, start:end].sum(axis=1)
        signatures.append(signature / max(np.linalg.norm(signature), 1e-8))
    changes = []
    for index in range(2, len(signatures) - 1):
        before = signatures[index - 2] + signatures[index - 1]
        after = signatures[index] + signatures[index + 1]
        scale = np.linalg.norm(before) * np.linalg.norm(after)
        if scale > 1e-8:
            novelty = 1 - float(before @ after / scale)
            if novelty >= .25:
                changes.append((novelty, index))
    selected = []
    for _, index in sorted(changes, reverse=True):
        if all(abs(index - current) >= 4 for current in selected):
            selected.append(index)
    return timbre, librosa.frames_to_time([bars[index] for index in selected], sr=sr).tolist()
