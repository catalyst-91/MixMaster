import hashlib, pathlib, threading, time, uuid, json, wave
import numpy as np
from scipy.signal import butter,sosfilt

def digest(path):
 h=hashlib.sha256()
 with open(path,'rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()

def effect(a,kind,rate=44100,bpm=128):
 a=np.asarray(a,dtype=np.float32).copy()
 if kind=='filter':return sosfilt(butter(2,900,fs=rate,output='sos'),a,axis=0).astype(np.float32)
 if kind in ('echo','reverb'):
  for fraction,gain in ([(.75,.35), (1.5,.15)] if kind=='echo' else [(.09,.2),(.17,.15),(.31,.1)]):
   d=int(rate*60/bpm*fraction)
   if 0<d<len(a):a[d:]+=a[:-d].copy()*gain
 if kind in ('roll','loop') and len(a):
  n=max(1,min(len(a),int(rate*60/bpm*(.5 if kind=='roll' else 4))))
  a=np.tile(a[:n],(int(np.ceil(len(a)/n)),1))[:len(a)]
 return np.clip(a,-.98,.98)


class LiveEffect:
    """Keep filter state and dry delay history across station audio blocks."""

    def __init__(self, kind, rate, bpm):
        self.kind = kind
        self.rate = rate
        self.bpm = bpm
        self.history = None
        self.filter_state = None
        self.sos = butter(2, 900, fs=rate, output='sos') if kind == 'filter' else None
        taps = {'echo': ((.75, .35), (1.5, .15)),
                'reverb': ((.09, .2), (.17, .15), (.31, .1))}
        self.taps = [(max(1, round(rate * 60 / bpm * beat)), gain)
                     for beat, gain in taps.get(kind, ())]

    def process(self, block):
        if not len(block):
            return block
        if self.sos is not None:
            if self.filter_state is None:
                self.filter_state = np.zeros((len(self.sos), 2, block.shape[1]))
            out, self.filter_state = sosfilt(self.sos, block, axis=0, zi=self.filter_state)
            return out.astype(np.float32)
        if not self.taps:
            return effect(block, self.kind, self.rate, self.bpm)
        delay = max(length for length, _ in self.taps)
        if self.history is None:
            self.history = np.zeros((delay, block.shape[1]), dtype=block.dtype)
        extended = np.concatenate((self.history, block))
        out = block.copy()
        for length, gain in self.taps:
            start = delay - length
            out += gain * extended[start:start + len(block)]
        self.history = extended[-delay:].copy()
        return np.clip(out, -.98, .98)

def lyric_matches(a,b, *, related=False):
 import re
 def words(data):
  return [(re.sub('[^a-z]','',w['word'].lower()),float(w['start'])) for s in data for w in s.get('words',[]) if w.get('start') is not None]
 stop={'that','this','with','your','have','from','what','there','they','when','will','just'}
 from creative import WORD_CONCEPT
 indexed = {}
 for word, onset in words(b):
  if len(word) >= 4 and word not in stop:
   key = WORD_CONCEPT.get(word, word) if related else word
   indexed.setdefault(key, []).append((word, onset))
 hits = []
 for word, onset in words(a):
  if len(word) < 4 or word in stop:
   continue
  key = WORD_CONCEPT.get(word, word) if related else word
  for other, incoming in indexed.get(key, ()):
   hit = {'word': word, 'out': onset, 'in': incoming}
   if word != other:
    hit.update(word=f'{word} → {other}', related=True)
   hits.append(hit)
   if len(hits) == 500:
    return hits
 return hits
