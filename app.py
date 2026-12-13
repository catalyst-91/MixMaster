import sqlite3, pathlib, uuid, shutil, json, re, os, math, subprocess
from contextlib import closing, contextmanager
from fastapi import FastAPI, UploadFile, BackgroundTasks, HTTPException, Request
from starlette.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel
from paths import DATA as ROOT, SOURCE
from creative import detect_phrase_starts, estimate_downbeat, selection_cost
from recovery import rotate_snapshot
from durable_jobs import DurableJobs
from genre import classify
from track_metadata import from_filename, match_request, read_metadata
from track_prep import read_preparation, suggest_markers, validate_preparation
from track_rules import matches, valid_range
from apple_library import favourite_song_ids, match_local_track

MUSIC=ROOT/'music'; MUSIC.mkdir(exist_ok=True)
durable = DurableJobs(ROOT / 'library.db')
RENDERS = ROOT / 'arrangements'
RENDERS.mkdir(exist_ok=True)
@contextmanager
def db():
 c=sqlite3.connect(ROOT/'library.db',timeout=15)
 c.row_factory=sqlite3.Row
 try:
  with c:
   yield c
 finally:
  c.close()
with db() as c:
 c.execute('CREATE TABLE IF NOT EXISTS tracks(id TEXT PRIMARY KEY,name TEXT,path TEXT,bpm REAL,beats TEXT,status TEXT,lyrics TEXT DEFAULT "")')
 c.execute("CREATE TABLE IF NOT EXISTS creative_jobs(track_id TEXT PRIMARY KEY, status TEXT NOT NULL)")
 c.execute("CREATE TABLE IF NOT EXISTS watched_folders(path TEXT PRIMARY KEY, enabled INTEGER NOT NULL)")
 c.execute('CREATE TABLE IF NOT EXISTS station_audio_settings(id INTEGER PRIMARY KEY, gain_db REAL NOT NULL, limiter INTEGER NOT NULL)')
 c.execute('CREATE TABLE IF NOT EXISTS guest_config(id INTEGER PRIMARY KEY, code TEXT NOT NULL)')
 c.execute('CREATE TABLE IF NOT EXISTS guest_requests(id TEXT PRIMARY KEY, query TEXT NOT NULL, candidates TEXT NOT NULL, status TEXT NOT NULL, submitted REAL NOT NULL)')
 c.execute("CREATE TABLE IF NOT EXISTS running_channels(name TEXT PRIMARY KEY)")
 c.execute('CREATE TABLE IF NOT EXISTS channel_settings(name TEXT PRIMARY KEY, settings TEXT NOT NULL)')
 c.execute('CREATE TABLE IF NOT EXISTS playlists(name TEXT PRIMARY KEY,low REAL,high REAL)')
 c.execute('INSERT OR IGNORE INTO playlists(name,low,high) VALUES ("Dance",120,139)')
with db() as c:
 for name,typ in [('musical_key','TEXT'),('energy','REAL'),('genre','TEXT'),('downbeat_index','INTEGER'),('phrase_starts','TEXT'),('audio_profile','TEXT'),('genre_source','TEXT'),('preparation','TEXT'),('title','TEXT'),('artist','TEXT'),('remix','TEXT'),('metadata_manual','INTEGER')]:
  if name not in [r[1] for r in c.execute('PRAGMA table_info(tracks)')]:c.execute(f'ALTER TABLE tracks ADD COLUMN {name} {typ}')
with db() as c:
 columns = {row['name'] for row in c.execute('PRAGMA table_info(playlists)')}
 for name, sql_type in [('genre', 'TEXT'), ('musical_key', 'TEXT'),
                        ('min_energy', 'REAL'), ('lyric', 'TEXT')]:
  if name not in columns:
   c.execute(f'ALTER TABLE playlists ADD COLUMN {name} {sql_type}')
app=FastAPI()
def embedded_genre(path):
 try:
  result = subprocess.run(
   ['ffprobe', '-v', 'error', '-show_entries', 'format_tags=genre', '-of', 'json', str(path)],
   capture_output=True, check=True, timeout=10,
  )
  tags = json.loads(result.stdout).get('format', {}).get('tags', {})
  return next((str(value).strip() for key, value in tags.items()
               if key.casefold() == 'genre' and str(value).strip()), None)
 except (OSError, ValueError, subprocess.SubprocessError):
  return None


def populate_metadata(ident, path, name):
 metadata = read_metadata(path, name)
 with db() as c:
  c.execute('UPDATE tracks SET title=?,artist=?,remix=? WHERE id=? AND COALESCE(metadata_manual,0)=0',
            (metadata['title'], metadata['artist'], metadata['remix'], ident))


def analyze(i, p):
 with db() as c:
  metadata_row = c.execute('SELECT name,title FROM tracks WHERE id=?', (i,)).fetchone()
 if metadata_row and metadata_row['title'] is None:
  populate_metadata(i, p, metadata_row['name'])
 downbeat, phrases, profile, source = None, [], None, None
 try:
  import librosa
  import numpy as np
  from performance import audio_profile, features

  y, sr = librosa.load(p, mono=True)
  onset = librosa.onset.onset_strength(y=y, sr=sr)
  tempo, frames = librosa.beat.beat_track(onset_envelope=onset, sr=sr)
  bpm = float(np.asarray(tempo).ravel()[0])
  beats = librosa.frames_to_time(frames, sr=sr).tolist()
  accents = [float(max(onset[max(0, frame - 2):frame + 3], default=0))
             for frame in frames]
  downbeat = estimate_downbeat(accents)
  phrases = detect_phrase_starts(beats, accents, downbeat)
  status = 'ready' if bpm > 0 else 'review'
  key, energy = features(y, sr)
  genre = embedded_genre(p)
  source = 'metadata' if genre else None
  if bpm > 0:
   profile, harmony_cues = audio_profile(y, sr, bpm, frames, downbeat)
   phrases = sorted(set(phrases + harmony_cues))
   if not genre:
    with db() as c:
     examples = c.execute("SELECT genre,audio_profile FROM tracks WHERE id<>? AND genre<>'' "
                          "AND audio_profile IS NOT NULL AND COALESCE(genre_source,'manual') IN ('manual','metadata')", (i,)).fetchall()
    genre = classify(profile, examples)
    source = 'audio' if genre else None
 except Exception:
  bpm, beats, status, key, energy, downbeat, genre = None, [], 'error', None, None, None, None
 with db() as c:
  updated = c.execute(
   "UPDATE tracks SET bpm=?,beats=?,status=?,musical_key=?,energy=?,downbeat_index=?,phrase_starts=?,audio_profile=?,"
   "genre=CASE WHEN genre IS NULL OR genre_source='audio' THEN ? ELSE genre END,"
   "genre_source=CASE WHEN genre IS NULL OR genre_source='audio' THEN ? ELSE genre_source END "
   "WHERE id=? AND status='analysing'",
   (bpm, json.dumps(beats), status, key, energy, downbeat, json.dumps(phrases), json.dumps(profile) if profile else None, genre, source, i),
  )
 if updated.rowcount and status in ('ready', 'review') and os.environ.get('MIXMASTER_PREPARE_IMPORTS') == '1':
  prepare_import(i)

@app.post('/upload')
def upload(file: UploadFile):
 ext=pathlib.Path(file.filename or '').suffix.lower()
 if ext not in ['.wav','.mp3','.flac','.ogg','.m4a']: raise HTTPException(400,'Unsupported format')
 i=uuid.uuid4().hex;p=MUSIC/(i+ext)
 try:
  with p.open('xb') as f: shutil.copyfileobj(file.file,f)
  existing=register_import(i, file.filename, p)
 except Exception:
  p.unlink(missing_ok=True)
  raise
 if existing:
  p.unlink()
  return {'id':existing,'duplicate':True}
 analysis_pending.set()
 return {'id': i}
@app.get('/tracks')
def tracks():
 with db() as c:return [dict(r) for r in c.execute('SELECT id,name,bpm,beats,status,lyrics,musical_key,energy,genre,downbeat_index,phrase_starts,title,artist,remix FROM tracks')]
@app.get('/audio/{i}')
def audio(i:str):
 with db() as c:r=c.execute('SELECT path FROM tracks WHERE id=?',(i,)).fetchone()
 if not r:raise HTTPException(404)
 return FileResponse(track_path(i))
class Lyrics(BaseModel): lyrics:str
@app.put('/lyrics/{i}')
def lyrics(i:str,v:Lyrics):
 with db() as c:c.execute('UPDATE tracks SET lyrics=? WHERE id=?',(v.lyrics,i))
 return {'ok':True}
class TrackRules(BaseModel):
 low: float = 1
 high: float = 300
 genre: str = ''
 musical_key: str = ''
 min_energy: float | None = None
 lyric: str = ''

 def criteria(self):
  return (self.low, self.high, self.genre.strip(), self.musical_key.strip(),
          self.min_energy, self.lyric.strip())

class Playlist(TrackRules):
 name: str

@app.put('/playlist')
def playlist(v: Playlist):
 if not v.name.strip() or not valid_range(v.low, v.high, v.min_energy):
  raise HTTPException(400, 'Invalid playlist name or range')
 with db() as c:
  c.execute(
   'INSERT OR REPLACE INTO playlists(name,low,high,genre,musical_key,min_energy,lyric) VALUES(?,?,?,?,?,?,?)',
   (v.name.strip(), *v.criteria()),
  )
 return {'ok': True}

@app.put('/tracks/{i}/genre')
def track_genre(i: str, v: dict[str, str]):
 with db() as c:
  result = c.execute("UPDATE tracks SET genre=?,genre_source='manual' WHERE id=?", (v.get('genre', '').strip(), i))
  if not result.rowcount:
   raise HTTPException(404, 'Track not found')
 return {'ok': True}
@app.get('/playlists')
def playlists():
 with db() as c:return [dict(r) for r in c.execute('SELECT * FROM playlists')]
STOP=set('the a an i you it is to and of in on my your we me be for that this'.split())
def words(s):return set(re.findall(r"[a-z]{3,}",s.lower()))-STOP
@app.get('/next/{i}')
def next_track(i: str, low: float = 1, high: float = 300, creative: bool = True,
               genre: str = '', musical_key: str = '', min_energy: float | None = None,
               lyric: str = ''):
 if not valid_range(low, high, min_energy):
  raise HTTPException(400, 'Invalid selection range')
 rows=tracks();old=next((r for r in rows if r['id']==i),None)
 if not old or not old['bpm']:raise HTTPException(404)
 pool=[r for r in rows if r['id']!=i and matches(r, low, high, genre.strip(), musical_key.strip(), min_energy, lyric.strip())]
 if not pool:raise HTTPException(404,'No eligible tracks')
 def score(r):return selection_cost(old,r,creative)
 r=min(pool,key=score);return {'track':r,'shared_words':sorted(words(old['lyrics'])&words(r['lyrics'])) if creative else []}
@app.get('/')
def home():return FileResponse(SOURCE/'index.html')

from fastapi.responses import StreamingResponse
from engine import Station
from live_queue import LiveQueue
import random

def station_candidates(target):
 with db() as c:
  rows = [dict(row) for row in c.execute("SELECT * FROM tracks WHERE status='ready' AND bpm > 0")]
 return [row for row in rows if target.low <= row['bpm'] <= target.high
         and (not target.rules or matches(row, *target.rules))]


def station_select(old, target):
 if target.live_queue:
  revision, queued, autofill, _ = target.live_queue.snapshot()
  if queued:
   ident = queued[0]
   with db() as c:
    row = c.execute("SELECT * FROM tracks WHERE id=? AND status='ready' AND bpm > 0", (ident,)).fetchone()
   if row:
    path = track_path(ident)
    if path.is_file() and target.track_available(ident):
     return dict(row, path=str(path))
   if target.live_queue.commit(ident, revision, drop_unavailable=True):
    target.recovery_notice = 'Skipped a queued track whose audio is unavailable.'
   return None
  if not autofill:
   return None
 rows = station_candidates(target)
 available = []
 for track in rows:
  path = track_path(track['id'])
  if path.is_file() and target.track_available(track['id']):
   available.append(dict(track, path=str(path)))
 if not available:
  target.error = 'Waiting for available analysed tracks in the station range.'
  return None
 target.error = ''
 if not old:
  return random.choice(available)
 pool = [track for track in available if track['id'] != old['id']] or available
 fresh = [track for track in pool if track['id'] not in target.recent]
 return min(fresh or pool, key=lambda track: selection_cost(old, track, target.creative))


station = Station(station_select)
station.live_queue = LiveQueue()


def track_summary(track):
 return {key: track[key] for key in ('id', 'name', 'bpm', 'musical_key')}


@app.get('/station/queue')
def get_live_queue():
 revision, queued, autofill, locked = station.live_queue.snapshot()
 with db() as c:
  ready = {row['id']: dict(row) for row in c.execute("SELECT * FROM tracks WHERE status='ready' AND bpm > 0")}
 active = next((deck for deck in station.decks if deck and deck['state'] in ('playing', 'mixing')), None)
 anchor = ready.get(queued[-1]) if queued else ready.get(active['id']) if active else None
 blocked = set(queued) | set(station.recent)
 if active:
  blocked.add(active['id'])
 suggestions = []
 if autofill:
  # Keep the cued automatic track visible while projecting later choices.
  first = ready.get(station.next_track_id) if not queued else None
  pool = [track for track in station_candidates(station) if track['id'] not in blocked]
  if first and first['id'] not in blocked:
   suggestions.append(first)
   anchor = first
   pool = [track for track in pool if track['id'] != first['id']]
  for _ in range(min(4 - len(suggestions), len(pool))):
   choice = min(pool, key=lambda track: selection_cost(anchor, track, station.creative)) if anchor else pool[0]
   pool.remove(choice)
   suggestions.append(choice)
   anchor = choice
 return {
  'revision': revision, 'autofill': autofill, 'locked': locked, 'active': active,
  'next_id': station.next_track_id, 'transition': station.transition, 'profile': station.profile,
  'creative': station.creative,
  'items': [track_summary(ready[ident]) if ident in ready else
            {'id': ident, 'name': 'Unavailable track', 'bpm': None, 'musical_key': None}
            for ident in queued],
  'suggestions': [track_summary(track) for track in suggestions],
 }


class QueueChange(BaseModel):
 revision: int
 action: str
 track: str | None = None
 index: int | None = None
 enabled: bool | None = None


@app.put('/station/queue')
def update_live_queue(change: QueueChange):
 if change.action in ('append', 'next', 'lock'):
  with db() as c:
   playable = c.execute("SELECT 1 FROM tracks WHERE id=? AND status='ready' AND bpm > 0",
                        (change.track,)).fetchone()
  if not playable:
   raise HTTPException(422, 'Choose an analysed track.')
 if change.action == 'lock':
  if station.next_track_id != change.track or not station.transition:
   raise HTTPException(409, 'Wait for Auto DJ to cue this transition before locking it.')
  if any(deck and deck['state'] == 'mixing' for deck in station.decks):
   raise HTTPException(409, 'The transition is already in progress.')
 try:
  with station.live_queue.guard:
   station.live_queue.update(change.revision, change.action, change.track, change.index, change.enabled)
   if change.action == 'unlock':
    station.transition_edit = None
 except ValueError as error:
  raise HTTPException(409, str(error)) from error
 return get_live_queue()


class StationSettings(TrackRules):
 creative: bool = True
 profile: str = 'club'
@app.post('/station/start')
def station_start(v: StationSettings):
 return channel_create('main', v)

@app.post('/station/automix')
def station_automix(v: StationSettings):
 # Use the complete analysed library while preserving the live play order.
 settings = StationSettings(profile=v.profile, creative=v.creative, low=1e-9, high=1e308)
 with db() as c:
  ready = c.execute("SELECT id FROM tracks WHERE status='ready' AND bpm > 0").fetchall()
 if not any(track_path(row['id']).is_file() for row in ready):
  raise HTTPException(422, 'Import a track and wait for analysis before starting AutoMix.')
 result = channel_create('main', settings)
 with station.live_queue.guard:
  revision, _, autofill, _ = station.live_queue.snapshot()
  if not autofill:
   station.live_queue.update(revision, 'autofill', enabled=True)
 return result


@app.post('/station/stop')
def station_stop():return channel_stop('main')
@app.post('/station/skip')
def station_skip(quick: bool = False):
 if station.live_queue.snapshot()[3]:
  raise HTTPException(409, 'Unlock the next transition before skipping.')
 with station.live_queue.guard:
  station.quick = quick
  station.transition_hold.clear()
  station.skip.set()
 return {'ok': True}
class TransitionEdit(BaseModel):
 revision: int
 outgoing: str
 incoming: str
 cue: float
 fade: float


def station_is_running():
 return bool(station.thread and station.thread.is_alive() and not station.stop.is_set())


@app.put('/station/transition/hold')
def hold_station_transition(enabled: bool):
 if not station_is_running():
  raise HTTPException(409, 'Start Main Radio first.')
 with station.live_queue.guard:
  if enabled:
   station.transition_hold.set()
  else:
   station.transition_hold.clear()
 return {'held': enabled}


@app.post('/station/transition/mix-now')
def mix_station_transition_now():
 with station.live_queue.guard:
  if (not station_is_running() or not station.next_track_id
      or any(deck and deck['state'] == 'mixing' for deck in station.decks)):
   raise HTTPException(409, 'Wait for AutoMix to cue the next track.')
  station.transition_hold.clear()
  station.mix_now.set()
 return {'ok': True}


@app.put('/station/transition')
def apply_station_transition(edit: TransitionEdit):
 if not (0 <= edit.cue <= 86400 and .25 <= edit.fade <= 12):
  raise HTTPException(422, 'Choose a valid cue and a fade from 0.25 to 12 seconds.')
 duration = preparation_duration(track_path(edit.incoming))
 if duration is None or edit.cue >= duration:
  raise HTTPException(422, 'Choose a cue within the incoming track.')
 with station.live_queue.guard:
  playing = next((deck for deck in station.decks if deck and deck['state'] == 'playing'), None)
  if (not playing or playing['id'] != edit.outgoing or station.next_track_id != edit.incoming
      or not station.transition):
   raise HTTPException(409, 'The queued transition changed. Preview the new plan and try again.')
  try:
   station.live_queue.update(edit.revision, 'lock', edit.incoming)
  except ValueError as error:
   raise HTTPException(409, str(error)) from error
  station.transition_edit = (edit.outgoing, edit.incoming, edit.cue, edit.fade)
 return get_live_queue()


@app.put('/station/samples/{token}')
async def start_station_sample(token: str, request: Request, volume: float = .65, loop: bool = False):
 import tempfile
 if not re.fullmatch(r'[0-9a-f-]{36}', token) or not 0 <= volume <= 1:
  raise HTTPException(422, 'Invalid sample controls.')
 if not station_is_running():
  raise HTTPException(409, 'Start Main Radio before triggering an on-air sample.')
 thread = station.thread
 if not sample_decode_slots.acquire(blocking=False):
  raise HTTPException(429, 'The sampler is busy. Try again.')
 try:
  with tempfile.TemporaryDirectory() as directory:
   path = pathlib.Path(directory) / 'sample'
   size = 0
   with path.open('wb') as sample:
    async for chunk in request.stream():
     size += len(chunk)
     if size > 8 * 1024 * 1024:
      raise HTTPException(413, 'On-air samples must be under 8 MiB.')
     sample.write(chunk)
   try:
    pcm = await run_in_threadpool(decode, path, duration=61, timeout=12)
   except (OSError, ValueError, subprocess.SubprocessError) as error:
    raise HTTPException(422, 'Unable to decode this sample.') from error
   if len(pcm) > 60 * RATE:
    raise HTTPException(422, 'On-air samples must be 60 seconds or shorter.')
 finally:
  sample_decode_slots.release()
 if not len(pcm):
  raise HTTPException(422, 'The sample has no audio.')
 with station.sample_lock:
  if not station_is_running() or station.thread is not thread:
   raise HTTPException(409, 'Main Radio stopped while loading the sample.')
  if len(station.samples) >= 8 and token not in station.samples:
   raise HTTPException(409, 'All eight on-air sampler voices are in use.')
  station.samples[token] = (pcm, 0, volume, loop, time.monotonic() + 900)
 return {'duration': len(pcm) / RATE}


@app.delete('/station/samples/{token}')
def stop_station_sample(token: str):
 with station.sample_lock:
  station.samples.pop(token, None)
 return {'ok': True}


class StationAudioSettings(BaseModel):
 gain_db: float = 0.
 limiter: bool = True


with db() as c:
 saved_audio = c.execute('SELECT gain_db,limiter FROM station_audio_settings WHERE id=1').fetchone()
 if saved_audio:
  station.audio_settings = (saved_audio['gain_db'], bool(saved_audio['limiter']))


@app.get('/station/audio-settings')
def station_audio_settings():
 gain, limiter = station.audio_settings
 return {'gain_db': gain, 'limiter': limiter}


@app.put('/station/audio-settings')
def save_station_audio(settings: StationAudioSettings):
 if not -24 <= settings.gain_db <= 12:
  raise HTTPException(422, 'Station master gain must be between −24 and +12 dB.')
 with db() as c:
  c.execute('INSERT OR REPLACE INTO station_audio_settings VALUES (1,?,?)',
            (settings.gain_db, settings.limiter))
 station.audio_settings = (settings.gain_db, settings.limiter)
 return station_audio_settings()


@app.get('/station/status')
def station_status():
 return {'transition': station.transition, 'decks': station.decks, 'current': station.current,
         'next': station.next_name, 'error': station.error,
         'running': bool(station.thread and station.thread.is_alive()), 'levels': station.audio_levels,
         'recovery': station.recovery_notice, 'held': station.transition_hold.is_set()}
@app.get('/station/listen')
def station_listen(quality: str = 'mp3'):
 return station_audio(station, quality)


def station_audio(target, quality):
 if quality not in ('mp3', 'flac'):
  raise HTTPException(422, 'Select MP3 or FLAC audio.')
 return StreamingResponse(target.stream(quality), media_type='audio/flac' if quality == 'flac' else 'audio/mpeg',
                          headers={'Cache-Control': 'no-store'})

from threading import Lock
PREPARATION_LOCK = Lock()

def recognize(i, path, model):
 with PREPARATION_LOCK:
  try:
   from faster_whisper import WhisperModel
   device = os.getenv('MIXMASTER_WHISPER_DEVICE', 'cpu').lower()
   if device not in ('cpu', 'cuda'):
    raise ValueError('Whisper device must be cpu or cuda')
   recognizer = WhisperModel(
    str(model), device=device, compute_type='float16' if device == 'cuda' else 'int8',
    local_files_only=True,
   )
   segments,_ = recognizer.transcribe(str(path),word_timestamps=True)
   data = [{'start': segment.start, 'end': segment.end, 'text': segment.text,
            'words': [{'start': w.start, 'end': w.end, 'word': w.word} for w in segment.words or []]}
           for segment in segments]
   destination = MUSIC/(i+'.lyrics.json')
   temp = MUSIC/(i+'.'+uuid.uuid4().hex+'.tmp')
   try:
    temp.write_text(json.dumps(data),encoding='utf-8')
    temp.replace(destination)
   finally:
    temp.unlink(missing_ok=True)
   with db() as c:
    c.execute('UPDATE tracks SET lyrics=? WHERE id=?',(' '.join(x['text'] for x in data),i))
   (MUSIC/(i+'.lyrics.error')).unlink(missing_ok=True)
  except Exception as error:
   (MUSIC/(i+'.lyrics.error')).write_text(str(error),encoding='utf-8')
   raise

@app.post('/transcribe/{i}')
def transcribe(i: str):
 track_path(i)
 if not (ROOT / 'models' / 'whisper').is_dir():
  raise HTTPException(400, 'Install local Whisper model first')
 ident = durable.enqueue('transcription', {'track': i})
 return {'queued': True, 'job_id': ident}

@app.get('/transcribe/{i}')
def transcript_status(i:str):
 track_path(i)
 error = MUSIC/(i+'.lyrics.error')
 if error.exists():
  return {'status':'error','detail':error.read_text(encoding='utf-8')}
 return {'status':'ready' if (MUSIC/(i+'.lyrics.json')).exists() else 'pending'}

@app.post('/reanalyze/{i}')
def reanalyze(i: str):
 with db() as c:
  r=c.execute('SELECT path FROM tracks WHERE id=?',(i,)).fetchone()
  if not r:raise HTTPException(404)
  c.execute("UPDATE tracks SET status='queued' WHERE id=?",(i,))
 analysis_pending.set()
 return {'queued': True}
@app.get('/backup')
def backup():
 import tempfile
 from starlette.background import BackgroundTask
 f=tempfile.NamedTemporaryFile(suffix='.db',delete=False);f.close()
 with db() as src, closing(sqlite3.connect(f.name)) as dst:src.backup(dst)
 return FileResponse(f.name,filename='mixmaster-library.db',background=BackgroundTask(pathlib.Path(f.name).unlink))

from extras import digest, lyric_matches
import threading, time
sample_decode_slots = threading.BoundedSemaphore(2)
from fastapi.responses import JSONResponse
import os, secrets
TOKEN=os.environ.get('MIXMASTER_TOKEN','')
@app.middleware('http')
async def network_guard(request:Request,call_next):
 if request.client and request.client.host not in ('127.0.0.1','::1','testclient'):
  import base64
  expected='Basic '+base64.b64encode(('dj:'+TOKEN).encode()).decode()
  if not TOKEN or not secrets.compare_digest(request.headers.get('authorization',''),expected):return JSONResponse({'error':'Authentication required'},401,headers={'WWW-Authenticate':'Basic realm="MixMaster"'})
 return await call_next(request)

stations = {'main': station}
channel_lock = threading.Lock()
channel_profiles = {}

def configure_station(target, settings):
 target.low, target.high = settings.low, settings.high
 target.creative, target.profile = settings.creative, settings.profile
 target.rules = settings.criteria()

with db() as c:
 for row in c.execute('SELECT name, settings FROM channel_settings'):
  settings = StationSettings.model_validate_json(row['settings'])
  target = stations.setdefault(row['name'], Station(station_select))
  configure_station(target, settings)
  channel_profiles[row['name']] = settings

@app.put('/channels/{name}')
def channel_create(name: str, v: StationSettings):
 if not re.fullmatch(r'[a-zA-Z0-9_-]{1,32}', name) or not valid_range(v.low, v.high, v.min_energy):
  raise HTTPException(400, 'Invalid channel')
 if v.profile not in ('club', 'background', 'workout', 'festival'):
  raise HTTPException(400, 'Invalid mix profile')
 if not shutil.which('ffmpeg'):
  raise HTTPException(503, 'FFmpeg is required on PATH')
 with channel_lock:
  if name not in stations and len(stations) >= 8:
   raise HTTPException(400, 'Channel limit reached')
  with db() as c:
   c.execute('INSERT OR REPLACE INTO channel_settings VALUES (?, ?)', (name, v.model_dump_json()))
   c.execute('INSERT OR IGNORE INTO running_channels VALUES (?)', (name,))
  target = stations.setdefault(name, Station(station_select))
  configure_station(target, v)
  channel_profiles[name] = v
  target.start()
 return {'ok': True}

@app.get('/channels')
def channels():
 with channel_lock:
  return {
   name: {
    'current': target.current, 'next': target.next_name, 'error': target.error,
    'running': bool(target.thread and target.thread.is_alive()),
    'meter': getattr(target, 'meter', 0),
    'settings': channel_profiles.get(name, StationSettings()).model_dump(),
   }
   for name, target in stations.items()
  }

@app.post('/channels/{name}/resume')
def channel_resume(name: str):
 with channel_lock:
  target = stations.get(name)
  if target is None:
   raise HTTPException(404, 'Channel not found')
  try:
   target.start()
   with db() as c:
    c.execute('INSERT OR IGNORE INTO running_channels VALUES (?)', (name,))
  except RuntimeError as error:
   raise HTTPException(503, str(error)) from error
 return {'ok': True}

@app.get('/channels/{name}/listen')
def channel_listen(name: str, quality: str = 'mp3'):
 if name not in stations:raise HTTPException(404)
 return station_audio(stations[name], quality)
@app.post('/channels/{name}/stop')
def channel_stop(name: str):
 with channel_lock:
  target = stations.get(name)
  if target is None:
   raise HTTPException(404, 'Channel not found')
  with db() as c:
   c.execute('DELETE FROM running_channels WHERE name=?', (name,))
  target.stop.set()
 return {'ok': True}
@app.post('/channels/{name}/effect/{kind}')
def channel_effect(name:str,kind:str):
 if name not in stations or kind not in ('echo','reverb','filter','roll','loop','none'):raise HTTPException(400)
 stations[name].effect=kind;return {'ok':True}
@app.post('/channels/{name}/record')
def record(name:str,enabled:bool=True):
 if name not in stations:raise HTTPException(404)
 s=stations[name];s.recording=enabled;return {'ok':True}
@app.get('/recordings')
def recordings():return [p.name for p in (ROOT/'recordings').glob('*.wav')]
@app.get('/recordings/{name}')
def recording(name:str):
 p=ROOT/'recordings'/name
 if p.suffix!='.wav' or not p.is_file():raise HTTPException(404)
 return FileResponse(p,filename=name)
@app.get('/wordplay/{a}/{b}')
def wordplay(a:str,b:str):
 if not all(re.fullmatch('[a-f0-9]{32}',i) for i in (a,b)):raise HTTPException(400)
 def read(i):
  p=MUSIC/(i+'.lyrics.json');return json.loads(p.read_text(encoding='utf-8')) if p.exists() else []
 return lyric_matches(read(a),read(b))
class Correction(BaseModel):
 bpm: float
 beats: list[float]
 musical_key: str = ''
 downbeat_index: int | None = None

@app.put('/tracks/{i}/correction')
def correction(i:str,v:Correction):
 if not 30<=v.bpm<=300 or any(not math.isfinite(x) or x<0 for x in v.beats):raise HTTPException(400)
 beats = sorted(set(v.beats))
 if v.downbeat_index is not None and not 0 <= v.downbeat_index < min(4, len(beats)):
  raise HTTPException(400, 'Choose a downbeat among the first four grid beats')
 with db() as c:
  if v.downbeat_index is None and 'downbeat_index' not in v.model_fields_set:
   result = c.execute(
    "UPDATE tracks SET bpm=?,beats=?,musical_key=?,status='ready',"
    "downbeat_index=CASE WHEN beats=? THEN downbeat_index ELSE NULL END, phrase_starts=NULL WHERE id=?",
    (v.bpm, json.dumps(beats), v.musical_key, json.dumps(beats), i),
   )
  else:
   result = c.execute(
    "UPDATE tracks SET bpm=?,beats=?,musical_key=?,downbeat_index=?,phrase_starts=NULL,status='ready' WHERE id=?",
    (v.bpm, json.dumps(beats), v.musical_key, v.downbeat_index, i),
   )
  if not result.rowcount:
   raise HTTPException(404, 'Track not found')
 return {'ok':True}
WATCH=pathlib.Path(os.environ.get('MIXMASTER_INBOX', ROOT/'inbox')).expanduser()
WATCH.mkdir(parents=True,exist_ok=True)

def register_import(ident,name,path):
 backfill_legacy_hashes()
 checksum=digest(path)
 with db() as c:
  c.execute('BEGIN IMMEDIATE')
  existing=c.execute('SELECT id FROM tracks WHERE sha256=?',(checksum,)).fetchone()
  if existing:
   return existing['id']
  c.execute('INSERT INTO tracks(id,name,path,status,sha256) VALUES(?,?,?,?,?)',
            (ident,name,str(path),'queued',checksum))
 return None

AUDIO_SUFFIXES = {'.mp3', '.wav', '.flac', '.ogg', '.m4a'}
folder_status = {}


class WatchedFolder(BaseModel):
 path: str
 enabled: bool = True


def local_folder_settings(request):
 if request.client is None or request.client.host not in ('127.0.0.1', '::1', 'testclient'):
  raise HTTPException(403, 'Manage watched folders from MixMaster on this computer.')


@app.get('/settings/watched-folders')
def watched_folders(request: Request):
 local_folder_settings(request)
 with db() as c:
  rows = [dict(row) for row in c.execute('SELECT * FROM watched_folders ORDER BY path')]
 return {'inbox': str(WATCH), 'folders': [
  {**row, 'enabled': bool(row['enabled']), 'status': folder_status.get(row['path'], 'Waiting to scan')}
  for row in rows
 ]}


@app.put('/settings/watched-folders')
def save_watched_folder(folder: WatchedFolder, request: Request):
 local_folder_settings(request)
 candidate = pathlib.Path(folder.path.strip()).expanduser()
 if not candidate.is_absolute():
  raise HTTPException(422, 'Enter the full folder path.')
 try:
  candidate = candidate.resolve()
  internal = ROOT.resolve()
  if candidate == WATCH.resolve() or candidate == internal or internal in candidate.parents:
   raise HTTPException(422, 'Choose a folder outside the MixMaster data directory.')
  if folder.enabled and not candidate.is_dir():
   raise HTTPException(422, 'The folder must exist and be accessible to MixMaster.')
 except (OSError, RuntimeError) as error:
  raise HTTPException(422, 'Unable to open the folder.') from error
 with db() as c:
  c.execute('INSERT OR REPLACE INTO watched_folders VALUES (?,?)', (str(candidate), folder.enabled))
 return watched_folders(request)


@app.delete('/settings/watched-folders')
def remove_watched_folder(path: str, request: Request):
 local_folder_settings(request)
 with db() as c:
  c.execute('DELETE FROM watched_folders WHERE path=?', (path,))
 folder_status.pop(path, None)
 return watched_folders(request)


def watch():
 observed, imported = {}, {}
 while True:
  with db() as c:
   folders = [pathlib.Path(row['path']) for row in
              c.execute('SELECT path FROM watched_folders WHERE enabled=1')]
  visited = set()
  for folder, archive_inbox in [(WATCH, True), *((path, False) for path in folders)]:
   try:
    entries = list(folder.iterdir())
    folder_status[str(folder)] = 'Watching'
   except OSError:
    folder_status[str(folder)] = 'Folder unavailable'
    continue
   for path in entries:
    if path.suffix.lower() not in AUDIO_SUFFIXES:
     continue
    try:
     if path.is_symlink() or not path.is_file():
      continue
     stat = path.stat()
     sig = (stat.st_size, stat.st_mtime_ns)
     visited.add(path)
     if not sig[0] or observed.get(path) != sig:
      observed[path] = sig
      continue
     if imported.get(path) == sig:
      continue
     ident = uuid.uuid4().hex
     dest = MUSIC / (ident + path.suffix.lower())
     try:
      shutil.copy2(path, dest)
      after = path.stat()
      if (after.st_size, after.st_mtime_ns) != sig:
       dest.unlink(missing_ok=True)
       continue
      existing = register_import(ident, path.name, dest)
     except Exception:
      dest.unlink(missing_ok=True)
      raise
     if existing:
      dest.unlink()
     else:
      analysis_pending.set()
     if archive_inbox:
      archive = WATCH / 'imported'
      archive.mkdir(exist_ok=True)
      path.rename(archive / (uuid.uuid4().hex[:8] + '-' + path.name))
     imported[path] = sig
    except (OSError, sqlite3.Error) as error:
     folder_status[str(folder)] = 'Import error: ' + str(error)
  observed = {path: sig for path, sig in observed.items() if path in visited}
  imported = {path: sig for path, sig in imported.items() if path in visited}
  time.sleep(5)

with db() as c:
 if 'sha256' not in [r[1] for r in c.execute('PRAGMA table_info(tracks)')]:c.execute('ALTER TABLE tracks ADD COLUMN sha256 TEXT')
 c.execute('CREATE INDEX IF NOT EXISTS tracks_sha256 ON tracks(sha256)')

analysis_pending = threading.Event()
legacy_hash_lock = threading.Lock()
legacy_hash_ready = False

def backfill_legacy_hashes():
 global legacy_hash_ready
 with legacy_hash_lock:
  if legacy_hash_ready:
   return
  with db() as c:
   pending = c.execute('SELECT id FROM tracks WHERE sha256 IS NULL').fetchall()
  missing = False
  for row in pending:
   try:
    checksum = digest(track_path(row['id']))
   except OSError:
    missing = True
    continue
   with db() as c:
    c.execute('UPDATE tracks SET sha256=? WHERE id=? AND sha256 IS NULL',
              (checksum, row['id']))
  legacy_hash_ready = not missing

@app.on_event('startup')
def start_watch():
 def scheduled_backup():
  while True:
   try:
    rotate_snapshot(ROOT/'library.db',ROOT/'backups')
   except (OSError, sqlite3.Error) as error:
    print('Backup:',error)
   time.sleep(3600)
 threading.Thread(target=scheduled_backup,daemon=True).start()
 threading.Thread(target=backfill_legacy_hashes,daemon=True).start()
 threading.Thread(target=watch,daemon=True).start()
 threading.Thread(target=backfill_metadata,daemon=True).start()
 def analyse_queue():
  with db() as c:
   c.execute("UPDATE tracks SET status='queued' WHERE status='analysing'")
  while True:
   analysis_pending.clear()
   with db() as c:
    c.execute('BEGIN IMMEDIATE')
    row = c.execute("SELECT id FROM tracks WHERE status='queued' ORDER BY rowid LIMIT 1").fetchone()
    if row:
     c.execute("UPDATE tracks SET status='analysing' WHERE id=?", (row['id'],))
   if row is None:
    analysis_pending.wait(10)
    continue
   try:
    analyze(row['id'], track_path(row['id']))
   except Exception as error:
    print('Analysis:', error)
    with db() as c:
     c.execute("UPDATE tracks SET status='error' WHERE id=? AND status='analysing'", (row['id'],))

 threading.Thread(target=analyse_queue, daemon=True).start()
 with db() as c:
  jobs = c.execute("SELECT track_id FROM creative_jobs WHERE status IN ('queued', 'running')").fetchall()
  active = c.execute("SELECT name FROM running_channels").fetchall()
 for row in active:
  if row['name'] in stations and shutil.which('ffmpeg'):
   stations[row['name']].start()

 def recover_creative_jobs():
  for row in jobs:
   ident = row['track_id']
   try:
    prepare_stems(ident, track_path(ident))
   except HTTPException:
    set_stem_job(ident, 'error: track unavailable')

 threading.Thread(target=recover_creative_jobs, daemon=True).start()
 durable.recover()
 threading.Thread(target=process_durable_jobs, daemon=True).start()
 manifest_url = os.environ.get('MIXMASTER_UPDATE_MANIFEST')
 trusted_key = os.environ.get('MIXMASTER_UPDATE_PUBLIC_KEY')
 if manifest_url and trusted_key:
  def check_updates():
   from updates import stage_release
   while True:
    try:
     staged = stage_release(manifest_url, trusted_key, '1.0.0', ROOT / 'updates')
     if staged:
      print('Verified update available:', staged)
    except (OSError, ValueError, TypeError, KeyError) as error:
     print('Update check:', error)
    time.sleep(86400)
  threading.Thread(target=check_updates, daemon=True).start()


from remix import waveform, separate, wordplay_cut, layer
from engine import decode, RATE, preview_transition
from fastapi.staticfiles import StaticFiles
app.mount('/static', StaticFiles(directory=SOURCE/'static'), name='static')
STEMS=ROOT/'stems';STEMS.mkdir(exist_ok=True)
def track_path(i):
 with db() as c:r=c.execute('SELECT path FROM tracks WHERE id=?',(i,)).fetchone()
 if not r:raise HTTPException(404,'Track not found')
 stored = pathlib.Path(r['path'])
 if len(stored.parts) == 3 and stored.parts[:2] == ('linked', i):
  return ROOT / stored
 local = MUSIC / stored.name.replace(chr(92), '/').rsplit('/', 1)[-1]
 return local if local.is_file() else stored
@app.get('/tracks/{i}/waveform')
def track_waveform(i:str):
 return waveform(decode(track_path(i)))
def set_stem_job(ident, status):
 with db() as c:
  c.execute('INSERT OR REPLACE INTO creative_jobs VALUES (?, ?)', (ident, status))

def prepare_stems(i, path):
 with PREPARATION_LOCK:
  set_stem_job(i, 'running')
  try:
   separate(path, STEMS)
   status = 'ready'
  except Exception as error:
   status = 'error: ' + str(error)
  set_stem_job(i, status)

def prepare_import(i):
 path=track_path(i)
 model=ROOT/'models'/'whisper'
 if model.is_dir() and not (MUSIC/(i+'.lyrics.json')).is_file():
  durable.enqueue('transcription', {'track': i})
 if not (STEMS/'htdemucs'/path.stem/'vocals.wav').is_file():
  prepare_stems(i,path)

@app.post('/tracks/{i}/stems')
def stems_start(i: str, tasks: BackgroundTasks):
 path = track_path(i)
 with db() as c:
  c.execute('BEGIN IMMEDIATE')
  job = c.execute('SELECT status FROM creative_jobs WHERE track_id=?', (i,)).fetchone()
  if job and job['status'] in ('queued', 'running'):
   return {'status': job['status']}
  c.execute('INSERT OR REPLACE INTO creative_jobs VALUES (?, ?)', (i, 'queued'))
 tasks.add_task(prepare_stems, i, path)
 return {'status': 'queued'}

@app.get('/tracks/{i}/stems')
def stems_status(i: str):
 folder = STEMS / 'htdemucs' / track_path(i).stem
 with db() as c:
  job = c.execute('SELECT status FROM creative_jobs WHERE track_id=?', (i,)).fetchone()
 status = job['status'] if job else 'ready' if (folder / 'vocals.wav').exists() else 'not started'
 return {'status': status, 'available': [path.stem for path in folder.glob('*.wav')]}
@app.get('/tracks/{i}/stems/{kind}')
def stem_audio(i:str,kind:str):
 if kind not in ('vocals','drums','bass','other'):raise HTTPException(400)
 p=STEMS/'htdemucs'/track_path(i).stem/(kind+'.wav')
 if not p.is_file():raise HTTPException(404)
 return FileResponse(p,media_type='audio/wav')
@app.post('/channels/{name}/skip')
def channel_skip(name:str,quick:bool=False):
 if name not in stations:raise HTTPException(404)
 stations[name].quick=quick;stations[name].skip.set();return {'ok':True}


@app.get('/health')
def health():
 return {'status': 'ready', 'ffmpeg': bool(shutil.which('ffmpeg'))}


@app.get('/apple-library')
def apple_library(favourites_only: bool = False):
 snapshot = ROOT / 'apple-library.json'
 if not snapshot.is_file():
  raise HTTPException(404, 'Run Apple Music metadata sync first.')
 try:
  data = json.loads(snapshot.read_text(encoding='utf-8'))
 except (OSError, ValueError) as error:
  raise HTTPException(503, 'Apple Music snapshot could not be read.') from error
 favourite_ids = favourite_song_ids(data)
 local = tracks()

 def enrich(song):
  return {**song, 'local_track_id': match_local_track(song, local)}

 def include(song):
  return not favourites_only or str(song.get('id')) in favourite_ids

 data['songs'] = [enrich(song) for song in data.get('songs', []) if include(song)]
 for playlist in data.get('playlists', []):
  playlist['tracks'] = [enrich(song) for song in playlist.get('tracks', []) if include(song)]
 return data

@app.get('/tracks/{i}/cues')
def suggested_cues(i:str):
 from creative import phrase_grid
 with db() as c:
  row=c.execute('SELECT beats, downbeat_index, phrase_starts FROM tracks WHERE id=?',(i,)).fetchone()
 if not row: raise HTTPException(404)
 return {'cues':phrase_grid(dict(row))[:8]}


@app.get('/tracks/{i}/transition-preview/{incoming}')
def transition_preview(i: str, incoming: str, position: float, duration: float,
                       rate: float = 1, profile: str = 'club', creative: bool = True,
                       cue: float | None = None, fade: float | None = None,
                       incoming_rate: float = 1):
    if not (0 <= position < duration and math.isfinite(duration) and .5 <= rate <= 2):
        raise HTTPException(422, 'Invalid deck timing')
    if profile not in ('club', 'background', 'workout', 'festival'):
        raise HTTPException(422, 'Invalid mix profile')
    with db() as connection:
        rows = {row['id']: dict(row) for row in connection.execute(
            'SELECT * FROM tracks WHERE id IN (?, ?)', (i, incoming))}
    if i not in rows or incoming not in rows:
        raise HTTPException(404, 'Track not found')
    old, new = rows[i], rows[incoming]
    for track in (old, new):
        bpm = track['bpm']
        if not bpm or not math.isfinite(bpm) or bpm <= 0:
            raise HTTPException(409, 'Analyse both tracks before previewing')
        track['path'] = track_path(track['id'])
    override = None
    if cue is not None or fade is not None:
        if (cue is None or fade is None or not 0 <= cue <= 86400
                or not .25 <= fade <= 12 or not .5 <= incoming_rate <= 2):
            raise HTTPException(422, 'Invalid transition settings')
        override = (position / rate, fade, cue, incoming_rate)
    try:
        wav = preview_transition(old, new, position / rate, duration / rate,
                                 rate, profile, creative, override=override)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    except (OSError, subprocess.SubprocessError) as error:
        raise HTTPException(503, 'Unable to decode preview audio') from error
    return Response(wav, media_type='audio/wav', headers={'Cache-Control': 'no-store'})


from creative import phrase_grid
from creative_render import MODES, VOCAL_MODES, arrange, wave_bytes

creative_render_slots = threading.BoundedSemaphore(2)


@app.get('/creative/techniques')
def creative_techniques():
    return MODES


@app.get('/creative/render')
def creative_clip(mode: str, outgoing: str, incoming: str | None = None):
    if mode not in MODES:
        raise HTTPException(422, 'Unknown creative technique')
    if mode not in ('tone-play', 'beat-juggle') and not incoming:
        raise HTTPException(422, 'Select two analysed tracks')
    with db() as connection:
        rows = {row['id']: dict(row) for row in connection.execute(
            'SELECT * FROM tracks WHERE id IN (?, ?)', (outgoing, incoming or outgoing))}
    if outgoing not in rows or (incoming and incoming not in rows):
        raise HTTPException(404, 'Track not found')
    left, right = rows[outgoing], rows[incoming or outgoing]
    if any(not 30 <= (track['bpm'] or 0) <= 300 for track in (left, right)):
        raise HTTPException(409, 'Analyse the selected tracks first')
    target = left['bpm']
    tempo = target / right['bpm']
    while tempo > 2:
        tempo /= 2
    while tempo < .5:
        tempo *= 2
    beat = round(RATE * 60 / target)
    duration = beat * 32 / RATE

    def clip(track, speed, stem=None, semitones=0, length=duration):
        source = track_path(track['id'])
        if stem:
            source = STEMS / 'htdemucs' / source.stem / (stem + '.wav')
            if not source.is_file():
                raise HTTPException(409, f"Prepare the {stem} stem for {track['name']} first")
        cues = phrase_grid(track)
        rendered = decode(source, speed, cues[0] if cues else 0,
                          duration=length, timeout=40, pitch=semitones)
        if not len(rendered):
            raise ValueError('The analysed cue has no audio')
        return rendered

    if not creative_render_slots.acquire(blocking=False):
        raise HTTPException(503, 'Creative renderer is busy')
    try:
        pitched = ()
        if mode == 'tone-play':
            scale = (0, 3, 7, 3) if (left.get('musical_key') or '').endswith(':min') else (0, 4, 7, 4)
            pitched = [clip(left, 1, semitones=step, length=beat / RATE) for step in scale]
            a = b = pitched[0]
        else:
            left_stem = 'other' if mode == 'vocal-mashup' else 'vocals' if mode == 'call-response' else None
            a = clip(left, 1, left_stem)
            b = a if mode == 'beat-juggle' else clip(right, tempo, 'vocals' if mode in VOCAL_MODES else None)
        audio = arrange(mode, a, b, beat, RATE, pitched)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    except (OSError, subprocess.SubprocessError) as error:
        raise HTTPException(503, 'Creative audio render failed') from error
    finally:
        creative_render_slots.release()
    return Response(wave_bytes(audio, RATE), media_type='audio/wav', headers={'Cache-Control': 'no-store'})


@app.get('/tracks/{i}/waveform-window')
def waveform_window(i: str, start: float = 0, seconds: float = 12):
    if not 0 <= start < 86400 or not 1 <= seconds <= 30:
        raise HTTPException(422, 'Invalid waveform range')
    try:
        audio = decode(track_path(i), start=start, duration=seconds, timeout=20)
    except (OSError, subprocess.SubprocessError) as error:
        raise HTTPException(503, 'Unable to decode waveform') from error
    return {'bands': waveform(audio) if len(audio) else [], 'start': start, 'seconds': seconds}


@app.get('/tracks/{i}/scratch-buffer')
def scratch_buffer(i: str, start: float = 0):
    if not 0 <= start < 86400:
        raise HTTPException(422, 'Invalid scratch position')
    try:
        audio = decode(track_path(i), start=start, duration=4, timeout=15)
    except (OSError, subprocess.SubprocessError) as error:
        raise HTTPException(503, 'Unable to load scratch audio') from error
    return Response(wave_bytes(audio, RATE), media_type='audio/wav')


class ArrangementRequest(BaseModel):
    mode: str
    outgoing: str
    incoming: str | None = None


@app.post('/creative/jobs', status_code=202)
def queue_arrangement(request: ArrangementRequest):
    if request.mode not in MODES:
        raise HTTPException(422, 'Unknown creative technique')
    track_path(request.outgoing)
    if request.incoming:
        track_path(request.incoming)
    elif request.mode not in ('beat-juggle', 'tone-play'):
        raise HTTPException(422, 'Select two analysed tracks')
    return {'id': durable.enqueue('arrangement', request.model_dump())}


@app.get('/jobs/{ident}')
def job_status(ident: str):
    status = durable.status(ident)
    if status is None:
        raise HTTPException(404, 'Job not found')
    return status


@app.get('/creative/jobs/{ident}/audio')
def arrangement_audio(ident: str):
    status = job_status(ident)
    path = RENDERS / (status['id'] + '.wav')
    if status['kind'] != 'arrangement' or status['status'] != 'ready' or not path.is_file():
        raise HTTPException(404, 'Arrangement audio is unavailable')
    return FileResponse(path, media_type='audio/wav')


def process_durable_jobs():
    while True:
        try:
            job = durable.claim()
            if job is None:
                time.sleep(1)
                continue
            ident, kind, payload = job
            try:
                if kind == 'transcription':
                    track = payload['track']
                    recognize(track, track_path(track), ROOT / 'models' / 'whisper')
                elif kind == 'arrangement':
                    destination = RENDERS / (ident + '.wav')
                    temporary = destination.with_suffix('.partial')
                    try:
                        temporary.write_bytes(creative_clip(**payload).body)
                        temporary.replace(destination)
                    finally:
                        temporary.unlink(missing_ok=True)
                else:
                    raise ValueError('Unknown job type')
            except HTTPException as error:
                durable.finish(ident, str(error.detail))
            except Exception as error:
                durable.finish(ident, str(error) or type(error).__name__)
            else:
                durable.finish(ident)
        except sqlite3.Error as error:
            print('Durable job queue:', error)
            time.sleep(2)


class SavedLoop(BaseModel):
    name: str
    start: float
    end: float


class TrackPreparation(BaseModel):
    markers: dict[str, float]
    loops: list[SavedLoop]


def preparation_track(ident):
    with db() as c:
        row = c.execute('SELECT * FROM tracks WHERE id=?', (ident,)).fetchone()
    if row is None:
        raise HTTPException(404, 'Track not found.')
    return dict(row)


def preparation_duration(path):
    try:
        result = subprocess.check_output(
            ['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
             '-of', 'default=noprint_wrappers=1:nokey=1', str(path)], timeout=10)
        duration = float(result)
        return duration if math.isfinite(duration) and duration > 0 else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


@app.get('/tracks/{ident}/preparation')
def get_preparation(ident: str):
    track = preparation_track(ident)
    return {'track': {**track_summary(track), 'beats': track['beats'],
                      'downbeat_index': track['downbeat_index']},
            'preparation': read_preparation(track)}


@app.put('/tracks/{ident}/preparation')
def save_preparation(ident: str, data: TrackPreparation):
    path = track_path(ident)
    payload = data.model_dump()
    try:
        validate_preparation(payload['markers'], payload['loops'], preparation_duration(path))
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    with db() as c:
        c.execute('UPDATE tracks SET preparation=? WHERE id=?', (json.dumps(payload), ident))
    return get_preparation(ident)


cue_analysis_slots = threading.BoundedSemaphore(2)


@app.get('/tracks/{ident}/preparation/suggestions')
def preparation_suggestions(ident: str):
    import numpy as np
    from creative import grid

    track = preparation_track(ident)
    path = track_path(ident)
    duration = preparation_duration(path)
    if duration is None or duration > 3600:
        raise HTTPException(422, 'Suggestions require a readable track up to one hour long.')
    if not cue_analysis_slots.acquire(blocking=False):
        raise HTTPException(503, 'Cue analysis is busy. Try Suggest cues again shortly.')
    try:
        raw = subprocess.check_output(
            ['ffmpeg', '-nostdin', '-v', 'error', '-i', str(path), '-vn', '-ac', '1',
             '-ar', '1000', '-t', str(duration), '-f', 'f32le', '-'], timeout=45)
    except (OSError, subprocess.SubprocessError) as error:
        raise HTTPException(503, 'Could not analyse audio for cue suggestions.') from error
    finally:
        cue_analysis_slots.release()
    samples = np.frombuffer(raw, dtype='<f4')
    full_windows = len(samples) // 500
    windows = samples[:full_windows * 500].reshape(-1, 500)
    energy = np.sqrt(np.mean(windows ** 2, axis=1)).tolist() if full_windows else []
    transcript = MUSIC / (ident + '.lyrics.json')
    vocal = None
    try:
        lines = json.loads(transcript.read_text(encoding='utf-8'))
        vocal = next(float(word['start']) for line in lines for word in line.get('words', [])
                     if word.get('start') is not None and word.get('word', '').strip())
    except (OSError, ValueError, StopIteration, TypeError, KeyError):
        pass
    return {'markers': suggest_markers(duration, grid(track), phrase_grid(track), energy, vocal)}


class TrackMetadata(BaseModel):
    title: str
    artist: str = ''
    remix: str = ''


@app.put('/tracks/{ident}/metadata')
def edit_metadata(ident: str, data: TrackMetadata):
    values = [value.strip() for value in (data.title, data.artist, data.remix)]
    if not values[0] or any(len(value) > 250 for value in values):
        raise HTTPException(422, 'Enter a title and keep fields under 250 characters.')
    with db() as c:
        updated = c.execute('UPDATE tracks SET title=?,artist=?,remix=?,metadata_manual=1 WHERE id=?',
                            (*values, ident))
        if not updated.rowcount:
            raise HTTPException(404, 'Track not found.')
    return {'ok': True}


def backfill_metadata():
    with db() as c:
        pending = c.execute('SELECT id,name FROM tracks WHERE title IS NULL').fetchall()
    for row in pending:
        populate_metadata(row['id'], track_path(row['id']), row['name'])


class GuestConfig(BaseModel):
    enabled: bool


@app.get('/guest-settings')
def guest_settings():
    with db() as c:
        row = c.execute('SELECT code FROM guest_config WHERE id=1').fetchone()
    return {'code': row['code'] if row else '', 'url': guest_listener_url}


@app.put('/guest-settings')
def change_guest_settings(data: GuestConfig):
    if data.enabled:
        start_guest_listener()
    with db() as c:
        if data.enabled:
            c.execute('INSERT OR IGNORE INTO guest_config VALUES (1, ?)', (secrets.token_urlsafe(9),))
        else:
            c.execute('DELETE FROM guest_config WHERE id=1')
    if not data.enabled:
        stop_guest_listener()
    return guest_settings()


@app.get('/request')
def guest_page():
    return FileResponse(SOURCE / 'guest.html', headers={'Cache-Control':'no-store'})


class GuestRequest(BaseModel):
    code: str
    query: str


@app.post('/guest-request')
def submit_guest_request(data: GuestRequest):
    with guest_attempt_lock:
        now = time.monotonic()
        while guest_attempts and guest_attempts[0] < now - 60:
            guest_attempts.popleft()
        if len(guest_attempts) >= 45:
            raise HTTPException(429, 'Requests are busy. Try again in a minute.')
        guest_attempts.append(now)
    code = guest_settings()['code']
    if not code or len(data.code) > 32 or not secrets.compare_digest(data.code.encode(), code.encode()):
        raise HTTPException(403, 'The request code is incorrect or requests are closed.')
    query = data.query.strip()
    if not 3 <= len(query) <= 120:
        raise HTTPException(422, 'Enter a track title, artist or remix (3–120 characters).')
    now = time.time()
    with db() as c:
        if c.execute('SELECT COUNT(*) FROM guest_requests WHERE submitted>?', (now - 60,)).fetchone()[0] >= 20:
            raise HTTPException(429, 'Requests are busy. Try again in a minute.')
        rows = c.execute("SELECT id,name,title,artist,remix FROM tracks WHERE status='ready' AND bpm>0").fetchall()
    found = match_request(query, map(dict, rows))
    if not found:
        raise HTTPException(404, 'No close match in the DJ’s library.')
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        if c.execute("SELECT COUNT(*) FROM guest_requests WHERE status='pending'").fetchone()[0] >= 100:
            raise HTTPException(429, 'The DJ’s request inbox is full.')
        if c.execute("SELECT 1 FROM guest_requests WHERE query=? COLLATE NOCASE AND status='pending'", (query,)).fetchone():
            return {'accepted': True}
        c.execute("INSERT INTO guest_requests VALUES (?,?,?,'pending',?)",
                  (uuid.uuid4().hex, query, json.dumps(found), now))
    return {'accepted': True}


@app.get('/guest-requests')
def guest_inbox():
    with db() as c:
        rows = c.execute("SELECT * FROM guest_requests WHERE status='pending' ORDER BY submitted").fetchall()
    return [{**dict(row), 'candidates':json.loads(row['candidates'])} for row in rows]


class GuestDecision(BaseModel):
    track: str | None = None


@app.put('/guest-requests/{ident}')
def resolve_guest_request(ident: str, decision: GuestDecision):
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        row = c.execute("SELECT * FROM guest_requests WHERE id=? AND status='pending'", (ident,)).fetchone()
        if row is None:
            raise HTTPException(404, 'Request was already reviewed.')
        if decision.track:
            allowed = {track['id'] for track in json.loads(row['candidates'])}
            if decision.track not in allowed or not c.execute(
                "SELECT 1 FROM tracks WHERE id=? AND status='ready'", (decision.track,)).fetchone():
                raise HTTPException(422, 'This track is no longer available.')
            try:
                station.live_queue.update(station.live_queue.snapshot()[0], 'append', decision.track)
            except ValueError as error:
                raise HTTPException(409, str(error)) from error
        c.execute('UPDATE guest_requests SET status=? WHERE id=?',
                  ('queued' if decision.track else 'dismissed', ident))
    return {'ok': True}



# The guest-only listener has no station, library or admin routes.
from collections import deque
import socket
import uvicorn

guest_http = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
guest_http.add_api_route('/request', guest_page, methods=['GET'])
guest_http.add_api_route('/guest-request', submit_guest_request, methods=['POST'])
guest_listener_guard = threading.Lock()
guest_listener_server = None
guest_listener_url = ''
guest_attempts = deque()
guest_attempt_lock = threading.Lock()


def start_guest_listener():
    global guest_listener_server, guest_listener_url
    with guest_listener_guard:
        if guest_listener_server and not guest_listener_server.should_exit:
            return
        listener = socket.socket()
        try:
            listener.bind(('0.0.0.0', 0))
            listener.listen(128)
        except OSError as error:
            listener.close()
            raise HTTPException(503, 'Could not open a LAN port for requests.') from error
        port = listener.getsockname()[1]
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
                probe.connect(('192.0.2.1', 9))
                address = probe.getsockname()[0]
        except OSError:
            address = socket.gethostname()
        server = uvicorn.Server(uvicorn.Config(guest_http, log_level='warning', proxy_headers=False))
        guest_listener_server = server
        guest_listener_url = f'http://{address}:{port}/request'
        threading.Thread(target=server.run, kwargs={'sockets':[listener]}, daemon=True).start()


def stop_guest_listener():
    global guest_listener_server, guest_listener_url
    with guest_listener_guard:
        if guest_listener_server:
            guest_listener_server.should_exit = True
        guest_listener_server = None
        guest_listener_url = ''


@app.on_event('shutdown')
def shut_guest_requests():
    stop_guest_listener()
