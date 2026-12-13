"""Server-side continuous PCM mixer; independent of browser playback."""
import subprocess, threading, queue, time, shutil, tempfile
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import pathlib, wave, uuid
from creative_render import wave_bytes
from extras import LiveEffect, lyric_matches
from paths import DATA
from creative import plan, phrase_grid, aligned_wordplay, lyric_phrase_matches, transition_effect
from remix import wordplay_cut
from track_prep import mix_out_time
from signal_levels import PeakLimiter, gain_from_db, stereo_peak
import json
from performance import transition
RATE=44100
BLOCK=4096

def decode(path, tempo=1.0, start=0, *, duration=None, timeout=None, pitch=0, disk_backed=False):
    factor = 2 ** (pitch / 12)
    filters = f'atempo={tempo / factor:.6f},loudnorm=I=-16:TP=-2:LRA=11'
    if pitch:
        filters = f'aresample={RATE},asetrate={round(RATE * factor)},aresample={RATE},' + filters
    cmd=['ffmpeg','-nostdin','-v','error','-ss',str(start),'-i',str(path),'-vn','-af',filters,'-f','f32le','-ac','2','-ar',str(RATE),'-']
    if duration is not None:
        cmd[-1:-1] = ['-t', str(duration)]
    if disk_backed:
        # Let FFmpeg write directly to a temporary file. Only slices enter the
        # working set while the station plays or mixes the two decks.
        with tempfile.TemporaryFile() as pcm:
            subprocess.run(cmd, stdout=pcm, check=True, timeout=timeout)
            frames = pcm.tell() // 8
            if not frames:
                raise ValueError('Track did not decode to audio')
            return np.memmap(pcm, dtype='<f4', mode='r', shape=(frames, 2))
    return np.frombuffer(subprocess.check_output(cmd, timeout=timeout),dtype='<f4').reshape(-1,2).copy()

def blend(a,b):
    n=min(len(a),len(b)); x=np.linspace(0,np.pi/2,n,dtype=np.float32)[:,None]
    return np.clip(a[-n:]*np.cos(x)+b[:n]*np.sin(x),-1,1) if n else np.empty((0,2),np.float32)

def timed_transition(old, new, a, b, outgoing_cue, rate, position, cue, incoming_rate):
    def read_words(track):
        try:
            return (DATA / 'music' / (track['id'] + '.lyrics.json')).read_text(encoding='utf-8')
        except OSError:
            return '[]'

    try:
        left, right = json.loads(read_words(old)), json.loads(read_words(new))
        matches = lyric_matches(left, right, related=True) + lyric_phrase_matches(left, right)
        hit = aligned_wordplay(matches, outgoing_cue, rate, position, len(a)/RATE, cue,
                             incoming_rate)
    except (ValueError, TypeError, KeyError):
        return None, None
    if not hit:
        return None, None
    outgoing, incoming, word = hit
    return wordplay_cut(a, b, outgoing, incoming, fade=.06), word


def mix_transition(outgoing, incoming, old, new, profile, creative):
    kind = transition_effect(old, new, profile) if creative else 'none'
    mixed = transition(outgoing, incoming, profile)
    if kind == 'none' or len(mixed) < 2:
        return mixed, kind
    processed = LiveEffect(kind, RATE, max(30, old['bpm'])).process(mixed)
    wet = (.25 * np.sin(np.linspace(0, np.pi, len(mixed))))[:, None]
    return (mixed + wet * (processed - mixed)).astype(np.float32), kind


def preview_transition(old, new, position, duration, rate, profile, creative, *, override=None):
    """Render a short preview using the station's planner and transition DSP."""
    decision = plan(old, new, position, duration, rate, creative=creative)
    start, fade = decision['start'], min(decision['fade'], 12)
    cue, incoming_rate = decision['cue'], decision['rate']
    if override:
        start, fade, cue, incoming_rate = override
    lead = min(start, 2)
    outgoing = decode(old['path'], rate, (start - lead) * rate,
                      duration=lead + fade, timeout=30)
    incoming = decode(new['path'], incoming_rate, cue, duration=fade + 2, timeout=30)
    lead_frames = min(round(lead * RATE), len(outgoing))
    frames = min(round(fade * RATE), len(outgoing) - lead_frames, len(incoming))
    if frames == 0:
        raise ValueError('Choose a position with audio remaining on both tracks.')
    outgoing_tail = outgoing[lead_frames:lead_frames + frames]
    incoming_head = incoming[:frames]
    mixed = None
    if creative and not override:
        mixed, _ = timed_transition(old, new, outgoing_tail, incoming_head,
                                    0, rate, start, cue, incoming_rate)
    if mixed is None:
        mixed, _ = mix_transition(outgoing_tail, incoming_head, old, new, profile, creative)
    pcm = np.concatenate((outgoing[:lead_frames], mixed, incoming[frames:frames + 2 * RATE]))
    return wave_bytes(pcm, RATE)


class Station:
    def __init__(self,select):
        self.rules=None; self.select=select; self.lock=threading.Lock(); self.clients=[]; self.stop=threading.Event(); self.skip=threading.Event(); self.thread=None; self.current=None; self.error=''; self.low=1; self.high=300; self.creative=True; self.quick=False; self.profile='club'; self.next_name=None; self.transition=None; self.recent=[]
        self.decks = (None, None)
        self.live_queue = None
        self.next_track_id = None
        self.audio_settings = (0., True)
        self.peak_limiter = PeakLimiter(RATE)
        self.clip_until = (0., 0.)
        self.audio_levels = {}
        self.failed_tracks = {}
        self.recovery_notice = ''
        self.transition_hold = threading.Event()
        self.mix_now = threading.Event()
        self.transition_edit = None
        self.samples = {}
        self.sample_lock = threading.Lock()
    def update_decks(self, slot, playing, incoming=None):
        decks = [None, None]
        decks[slot] = playing
        decks[1 - slot] = incoming
        self.decks = tuple(decks)

    @staticmethod
    def deck_track(track, position, duration, state, rate=1.):
        return {'id': track['id'], 'name': track.get('title') or track['name'], 'bpm': track['bpm'],
                'artist': track.get('artist'), 'remix': track.get('remix'), 'rate': rate,
                'key': track.get('musical_key'), 'position': position,
                'duration': duration, 'state': state}

    def start(self):
        if not shutil.which('ffmpeg'): raise RuntimeError('FFmpeg is required on PATH')
        if self.thread and self.thread.is_alive(): return
        self.stop.clear(); self.skip.clear(); self.thread=threading.Thread(target=self.run,daemon=True); self.thread.start()
    def publish(self,data):
        kind=getattr(self,'effect','none')
        if kind == 'none':
            self.live_effect = None
        else:
            bpm = self.mix_bpm
            processor = getattr(self, 'live_effect', None)
            if processor is None or (processor.kind, processor.bpm) != (kind, bpm):
                processor = self.live_effect = LiveEffect(kind, RATE, bpm)
            data = processor.process(data)
        data = self.overlay_samples(data)
        gain_db, limit_enabled = self.audio_settings
        if gain_db:
            data = data * gain_from_db(gain_db)
        source_peak = stereo_peak(data)
        now = time.monotonic()
        self.clip_until = tuple(now + 3 if peak >= 1 else until
                                for peak, until in zip(source_peak, self.clip_until))
        data = self.peak_limiter.process(data, float(max(source_peak)), limit_enabled)
        self.audio_levels = {'peaks': stereo_peak(data).tolist(),
                             'clipped': [now < until for until in self.clip_until],
                             'limit_db': self.peak_limiter.reduction_db}
        self.meter = float(np.sqrt(np.mean(data**2))) if len(data) else 0.
        raw=np.clip(data*32767,-32768,32767).astype('<i2').tobytes()
        if getattr(self,'recording',False):
            if not getattr(self,'writer',None):
                folder=DATA/'recordings';folder.mkdir(exist_ok=True)
                self.writer=wave.open(str(folder/(uuid.uuid4().hex+'.wav')),'wb');self.writer.setparams((2,2,RATE,0,'NONE','not compressed'))
            self.writer.writeframes(raw)
        elif getattr(self,'writer',None):self.writer.close();self.writer=None
        with self.lock:
            for q in self.clients[:]:
                try:q.put_nowait(raw)
                except queue.Full:
                    try:q.get_nowait();q.put_nowait(raw)
                    except queue.Empty:pass
        self.deadline = max(self.deadline, time.monotonic() - BLOCK/RATE) + len(data)/RATE
        self.stop.wait(max(0, self.deadline-time.monotonic()))
    def overlay_samples(self, data):
        with self.sample_lock:
            if not self.samples or not len(data):
                return data
            output = data.copy()
            for token, (pcm, offset, volume, loop, expires) in list(self.samples.items()):
                if time.monotonic() >= expires:
                    del self.samples[token]
                    continue
                frames = len(output) if loop else min(len(output), len(pcm) - offset)
                indices = (np.arange(frames) + offset) % len(pcm)
                output[:frames] += pcm[indices] * volume
                if loop or offset + frames < len(pcm):
                    self.samples[token] = (pcm, (offset + frames) % len(pcm), volume, loop, expires)
                else:
                    del self.samples[token]
            return output

    def transition_changed(self, selection, edit):
        return self.queue_changed(selection) or self.transition_edit is not edit

    def queue_selection(self):
        return self.live_queue.selection() if self.live_queue else None

    def queue_changed(self, selection):
        return self.queue_selection() != selection


    def track_available(self, ident):
        return self.failed_tracks.get(ident, 0) <= time.monotonic()

    def skip_bad_track(self, track, selection):
        self.failed_tracks[track['id']] = time.monotonic() + 60
        self.recovery_notice = f"Skipped {track['name']}: audio could not be decoded."
        if self.live_queue:
            self.live_queue.commit_selection(track['id'], selection, drop_unavailable=True)


    def run(self):
        self.live_effect = None
        self.peak_limiter = PeakLimiter(RATE)
        self.clip_until = (0., 0.)
        decoder = ThreadPoolExecutor(max_workers=2, thread_name_prefix='mixmaster-decode')
        try:
            self.cue = 0
            while not self.stop.is_set():
                selection = self.queue_selection()
                old = self.select(None, self)
                if old is None:
                    self.stop.wait(.2)
                    continue
                try:
                    audio = decode(old['path'], timeout=30, disk_backed=True)
                except (OSError, ValueError, subprocess.SubprocessError):
                    self.skip_bad_track(old, selection)
                    continue
                if not self.live_queue or self.live_queue.commit_selection(old['id'], selection):
                    break
            if self.stop.is_set():
                return
            rate = 1.
            self.deadline = time.monotonic()
            pos = 0
            self.current = old['name']
            self.recent = [old['id']]
            self.mix_bpm = max(30, old['bpm'] * rate)
            slot = 0
            self.update_decks(slot, self.deck_track(old, 0, len(audio) / RATE, 'playing'))
            while not self.stop.is_set():
                selection = self.queue_selection()
                new = self.select(old, self)
                edit = self.transition_edit
                if new is None:
                    self.next_name = self.next_track_id = None
                    self.transition = None
                    duration = self.cue + len(audio) * rate / RATE
                    self.update_decks(slot, self.deck_track(
                        old, self.cue + pos * rate / RATE, duration, 'playing' if pos < len(audio) else 'waiting', rate))
                    if pos < len(audio):
                        end = min(len(audio), pos + BLOCK)
                        self.publish(audio[pos:end])
                        pos = end
                    else:
                        self.publish(np.zeros((BLOCK, 2), np.float32))
                    continue
                initial=plan(old,new,pos/RATE,len(audio)/RATE,rate,creative=self.creative,outgoing_cue=self.cue); nr=initial['rate']; cue=initial['cue']; self.transition=initial
                adjusted = edit and edit[:2] == (old['id'], new['id'])
                if adjusted:
                    cue = edit[2]
                    initial.update(cue=cue, technique='Custom blend')
                # Decode ahead in a worker so outgoing playback continues.
                upcoming = decoder.submit(decode, new['path'], nr, cue, timeout=30, disk_backed=True)
                self.next_name = new['name']
                self.next_track_id = new['id']
                queued = self.deck_track(new, cue, None, 'queued', nr)

                def show_playhead():
                    duration = self.cue + len(audio) * rate / RATE
                    self.update_decks(slot, self.deck_track(
                        old, self.cue + pos * rate / RATE, duration, 'playing', rate), queued)

                show_playhead()
                fade_seconds=initial['fade'] if initial['technique']=='Beat-grid blend' else {'background':12,'workout':5,'club':8,'festival':4}.get(self.profile,8)
                target=max(pos,len(audio)-int(fade_seconds*RATE)); requested=False
                # Align automatic transition to the last available estimated phrase.
                offset=getattr(self,'cue',0)
                points=[int(x/rate*RATE) for x in phrase_grid(old, offset=offset) if pos <= x/rate*RATE <= target]
                if points:target=points[-1]
                prepared = mix_out_time(old, pos / RATE, len(audio) / RATE, rate, offset)
                if prepared is not None:
                    target = int(prepared * RATE)
                    fade_seconds = min(fade_seconds, max(0, (len(audio) - target) / RATE))
                if adjusted:
                    fade_seconds = edit[3]
                    target = min(target, max(pos, len(audio) - int(fade_seconds * RATE)))
                self.transition.update(start=target/RATE, fade=fade_seconds, outgoing_cue=offset + target * rate / RATE, outgoing_rate=rate)
                while pos<target and not self.stop.is_set() and not self.transition_changed(selection, edit):
                    if self.mix_now.is_set():
                        self.mix_now.clear()
                        requested = True
                        target = pos
                        self.transition.update(start=pos/RATE, outgoing_cue=offset + pos * rate / RATE)
                        break
                    if self.skip.is_set() and not requested and not (self.live_queue and self.live_queue.snapshot()[3]):
                        self.skip.clear(); requested=True
                        decision=plan(old,new,pos/RATE,len(audio)/RATE,rate,self.quick,self.creative,
                                      outgoing_cue=offset)
                        target=min(target,max(pos,int(decision['start']*RATE))); fade_seconds=decision['fade']; self.transition.update(decision, start=target/RATE, outgoing_cue=offset + target * rate / RATE)
                    if upcoming.done() and upcoming.exception() is not None:
                        break
                    end=min(target,pos+BLOCK); show_playhead(); self.publish(audio[pos:end]);pos=end
                while self.transition_hold.is_set() and not self.stop.is_set() and not self.transition_changed(selection, edit):
                    end = min(len(audio), pos + BLOCK)
                    show_playhead()
                    self.publish(audio[pos:end] if end > pos else np.zeros((BLOCK, 2), np.float32))
                    pos = end
                if self.stop.is_set():break
                while not upcoming.done() and pos<len(audio) and not self.stop.is_set() and not self.transition_changed(selection, edit):
                    end=min(len(audio),pos+BLOCK);show_playhead();self.publish(audio[pos:end]);pos=end
                while not upcoming.done() and not self.stop.is_set() and not self.transition_changed(selection, edit):self.publish(np.zeros((BLOCK,2),np.float32))
                if self.stop.is_set():break
                if self.transition_changed(selection, edit):
                    upcoming.cancel()
                    continue
                try:
                    incoming = upcoming.result()
                except (OSError, ValueError, subprocess.SubprocessError):
                    self.skip_bad_track(new, selection)
                    continue
                if self.live_queue:
                    with self.live_queue.guard:
                        if self.transition_hold.is_set() or self.transition_changed(selection, edit):
                            continue
                        if not self.live_queue.commit_selection(new['id'], selection):
                            continue
                        self.transition_edit = None
                        self.mix_now.clear()
                        self.update_decks(slot, self.deck_track(
                            old, offset + pos * rate / RATE, offset + len(audio) * rate / RATE, 'mixing', rate),
                            self.deck_track(new, cue, None, 'mixing', nr))
                n=min(int(fade_seconds*RATE),len(audio)-pos,len(incoming))
                outgoing, entry = audio[pos:pos+n], incoming[:n]
                mixed, word = (None, None)
                if self.creative and not adjusted and not requested and n:
                    mixed, word = timed_transition(old, new, outgoing, entry, offset, rate,
                                                   pos/RATE, cue, nr)
                if mixed is None:
                    mixed, kind = mix_transition(outgoing, entry, old, new, self.profile, self.creative)
                    self.transition.update(effect=kind)
                else:
                    self.transition.update(technique='Timed word cut', matched_word=word)
                for j in range(0,len(mixed),BLOCK):
                    if self.stop.is_set():break
                    self.update_decks(slot, self.deck_track(
                        old, offset + min(pos + j, len(audio)) * rate / RATE,
                        offset + len(audio) * rate / RATE, 'mixing', rate), self.deck_track(
                        new, cue + min(j, n) * nr / RATE, cue + len(incoming) * nr / RATE, 'mixing', nr))
                    self.publish(mixed[j:j+BLOCK])
                old,audio,rate,pos=new,incoming,nr,n;self.current=old['name'];self.error='';self.cue=cue;self.recent=(self.recent+[old['id']])[-10:]
                self.mix_bpm = max(30, old['bpm'] * rate)
                slot = 1 - slot
                self.update_decks(slot, self.deck_track(
                    old, cue + pos * rate / RATE, cue + len(audio) * rate / RATE, 'playing', rate))
        except Exception as e:self.error=str(e)
        finally:
            decoder.shutdown(wait=False, cancel_futures=True)
            if getattr(self,"writer",None):self.writer.close();self.writer=None
            self.current=None;self.next_name=None;self.next_track_id=None;self.decks=(None,None)
            self.audio_levels = {}
            self.transition = self.transition_edit = None
            self.transition_hold.clear()
            self.mix_now.clear()
            with self.sample_lock:
                self.samples.clear()
            self.meter = 0.
    def stream(self, audio_format='mp3'):
        encoding = (['-c:a', 'flac', '-compression_level', '0', '-f', 'flac']
                    if audio_format == 'flac' else
                    ['-c:a', 'libmp3lame', '-b:a', '320k', '-f', 'mp3'])
        q=queue.Queue(64)
        with self.lock:self.clients.append(q)
        p=subprocess.Popen(['ffmpeg','-nostdin','-v','error','-f','s16le','-ar',str(RATE),'-ac','2','-i','-',*encoding,'-'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
        done=threading.Event()
        def feed():
            try:
                while not done.is_set():
                    try:data=q.get(timeout=1)
                    except queue.Empty:data=bytes(BLOCK*4)
                    p.stdin.write(data);p.stdin.flush()
            except (BrokenPipeError,OSError):pass
        threading.Thread(target=feed,daemon=True).start()
        try:
            while True:
                data=p.stdout.read(4096)
                if not data:break
                yield data
        finally:
            done.set();p.kill();p.wait()
            with self.lock:self.clients.remove(q)
