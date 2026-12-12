"""Offline transition planning. Beat grids are estimates, not verified downbeats."""
import json,re,math
from track_prep import mix_out_time, prepared_marker
STOP=set('the and you your that this with from have are was for not but all can just like'.split())
def tokens(s):return set(re.findall(r'[a-z]{3,}',s.lower()))-STOP
def grid(track):
    try:return sorted(float(x) for x in json.loads(track.get('beats') or '[]') if math.isfinite(float(x)) and float(x)>=0)
    except (ValueError,TypeError):return []
def estimate_downbeat(accents):
    """Estimate the four-beat phase only when repeated accents distinguish it."""
    bars = len(accents) // 4
    if bars < 4:
        return None
    averages = [sum(accents[phase:bars * 4:4]) / bars for phase in range(4)]
    strongest, runner_up = sorted(range(4), key=averages.__getitem__, reverse=True)[:2]
    if averages[strongest] <= 0 or averages[strongest] - averages[runner_up] < .15 * averages[strongest]:
        return None
    return strongest


def phrase_grid(track, count=16, *, offset=0):
    """Keep phrase phase when a decoded deck starts partway through its grid."""
    downbeat = track.get('downbeat_index')
    phase = downbeat if isinstance(downbeat, int) and 0 <= downbeat < 4 else 0
    points = grid(track)[phase::count]
    if count == 16 and track.get('phrase_starts'):
        try:
            detected = json.loads(track['phrase_starts'])
            if detected:
                points = detected
        except (TypeError, ValueError):
            pass
    return [beat - offset for beat in points if beat >= offset]


def plan(old,new,pos,duration,rate=1,quick=False,creative=True, *, outgoing_cue=0):
    beat=60/(old['bpm']*rate); count=4 if quick else 16
    ratio=old['bpm']*rate/new['bpm']; sync=.92<=ratio<=1.08
    incoming_rate=ratio if sync else 1
    a=phrase_grid(old, count, offset=outgoing_cue); b=phrase_grid(new); fade=beat*count if sync else (3 if quick else 6)
    limit=max(pos,duration-fade)
    candidates=[x/rate for x in a if pos<=x/rate<=limit]
    start=candidates[0] if candidates else min(limit,pos+beat)
    if not quick:
        prepared = mix_out_time(old, pos, duration, rate, outgoing_cue)
        if prepared is not None:
            start = prepared
    cue = prepared_marker(new, 'mix_in')
    if cue is None:
        cue = b[0] if b else 0
    shared=sorted(tokens(old.get('lyrics') or '')&tokens(new.get('lyrics') or '')) if creative else []
    technique='Beat-grid blend' if sync and a and b else 'Smooth crossfade'
    return dict(start=start,cue=cue,rate=incoming_rate,fade=min(fade,max(0,duration-start)),technique=technique,shared_words=shared)

# Circle-of-fifths wheel, indexed by chromatic pitch class.
_MAJOR = (8, 3, 10, 5, 12, 7, 2, 9, 4, 11, 6, 1)
_MINOR = (5, 12, 7, 2, 9, 4, 11, 6, 1, 8, 3, 10)
_NOTES = 'C C# D D# E F F# G G# A A# B'.split()


def harmonic_cost(a, b):
    """Rank identical, relative and adjacent keys before distant modulations."""
    def wheel(key):
        note, mode = (key or '').split(':')
        return {'maj': _MAJOR, 'min': _MINOR}[mode][_NOTES.index(note)], mode

    try:
        left, left_mode = wheel(a)
        right, right_mode = wheel(b)
    except (KeyError, ValueError):
        return 1.25
    distance = min((left - right) % 12, (right - left) % 12)
    if distance == 0:
        return 0 if left_mode == right_mode else .2
    return .55 if distance == 1 and left_mode == right_mode else 2.5


def selection_cost(old, new, creative=True):
    tempo = abs(100 * math.log(new['bpm'] / old['bpm']))
    harmony = harmonic_cost(old.get('musical_key'), new.get('musical_key'))
    energy = abs((old.get('energy') or 0) - (new.get('energy') or 0))
    shared = tokens(old.get('lyrics') or '') & tokens(new.get('lyrics') or '')
    return tempo + 2 * harmony + 10 * energy - (min(len(shared), 3) if creative else 0)


def timed_wordplay(matches, outgoing_cue, outgoing_rate, start, fade, incoming_cue,
                   incoming_rate, tolerance=.15):
    """Find a shared onset where both decoded decks already coincide."""
    candidates = []
    for match in matches:
        outgoing = (match['out'] - outgoing_cue) / outgoing_rate - start
        incoming = (match['in'] - incoming_cue) / incoming_rate
        gap = abs(outgoing - incoming)
        if .1 < min(outgoing, incoming) and max(outgoing, incoming) < fade - .1 and gap <= tolerance:
            candidates.append((gap, abs(outgoing - fade / 2), incoming, match['word']))
    if not candidates:
        return None
    _, _, onset, word = min(candidates)
    return onset, word


def transition_effect(old, new, profile):
    """Choose a transition effect from the profile and analysis metadata."""
    if profile == 'background':
        return 'none'
    old_energy, new_energy = old.get('energy'), new.get('energy')
    if old_energy is not None and new_energy is not None and new_energy > old_energy * 1.3:
        return 'filter'
    if abs(old['bpm'] - new['bpm']) > 8:
        return 'echo'
    return 'reverb' if profile == 'festival' else 'none'


def detect_phrase_starts(beats, accents, downbeat):
    """Identify sustained changes in onset intensity at bar boundaries."""
    phase = downbeat or 0
    bars = [sum(accents[index:index + 4]) / 4
            for index in range(phase, len(accents) - 3, 4)]
    changes = []
    for index in range(2, len(bars) - 1):
        before = sum(bars[index - 2:index]) / 2
        after = sum(bars[index:index + 2]) / 2
        if max(before, after) > 0 and abs(after - before) / max(before, after) >= .4:
            changes.append((abs(after - before), index))
    selected = []
    for _, index in sorted(changes, reverse=True):
        if all(abs(index - other) >= 4 for other in selected):
            selected.append(index)
    return [beats[phase + index * 4] for index in sorted({0, *selected})
            if phase + index * 4 < len(beats)]


CONCEPTS = (
    ('dance', 'dancing', 'move', 'moving', 'groove'),
    ('party', 'celebrate', 'celebration'),
    ('love', 'loving', 'adore', 'heart'),
    ('night', 'tonight', 'midnight', 'dark'),
    ('fire', 'burn', 'burning', 'flame'),
    ('rise', 'higher', 'lift', 'ascend'),
    ('stop', 'halt', 'freeze'),
    ('run', 'running', 'race', 'racing'),
)
WORD_CONCEPT = {word: group[0] for group in CONCEPTS for word in group}



def lyric_phrase_matches(left, right):
    """Compare themes across transcript lines and keep their timed first words."""
    def phrases(segments):
        for segment in segments:
            words = segment.get('words', [])
            text = segment.get('text') or ' '.join(word.get('word', '') for word in words)
            themes = {WORD_CONCEPT.get(word, word) for word in tokens(text)}
            onset = next((word['start'] for word in words if word.get('start') is not None),
                         segment.get('start'))
            if onset is not None and len(themes) >= 2:
                yield str(text).strip(), float(onset), themes

    targets = list(phrases(right))
    hits = []
    for text, onset, themes in phrases(left):
        for other, incoming, other_themes in targets:
            shared = len(themes & other_themes)
            if shared >= 2 and shared / len(themes | other_themes) >= .5:
                hits.append({'out': onset, 'in': incoming, 'word': f'{text[:80]} → {other[:80]}',
                             'related': True, 'context': shared})
                if len(hits) == 250:
                    return hits
    return hits


def aligned_wordplay(matches, outgoing_cue, outgoing_rate, start, fade,
                     incoming_cue, incoming_rate, max_shift=.45):
    candidates = []
    for match in matches:
        outgoing = (match['out'] - outgoing_cue) / outgoing_rate - start
        incoming = (match['in'] - incoming_cue) / incoming_rate
        gap = abs(outgoing - incoming)
        if .12 < min(outgoing, incoming) and max(outgoing, incoming) < fade - .12 and gap <= max_shift:
            candidates.append((bool(match.get('related')), -match.get('context', 0), gap,
                               abs(outgoing - fade / 2), outgoing, incoming, match['word']))
    if not candidates:
        return None
    return min(candidates)[-3:]
