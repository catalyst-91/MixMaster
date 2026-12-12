"""Validation and timing helpers for saved DJ preparation."""
import json
import math

MARKERS = {'intro', 'vocal', 'drop', 'outro', 'mix_in', 'mix_out'}


def read_preparation(track):
    try:
        data = json.loads(track.get('preparation') or '{}')
    except (TypeError, ValueError):
        data = None
    return data if isinstance(data, dict) else {}


def prepared_marker(track, marker):
    markers = read_preparation(track).get('markers')
    point = markers.get(marker) if isinstance(markers, dict) else None
    return point if isinstance(point, (int, float)) and math.isfinite(point) and point >= 0 else None


def mix_out_time(track, position, duration, rate, offset):
    point = prepared_marker(track, 'mix_out')
    if point is None:
        return None
    when = (point - offset) / rate
    return when if position <= when < duration else None


def validate_preparation(markers, loops, duration=None):
    limit = min(duration, 86400) if duration else 86400
    if set(markers) - MARKERS:
        raise ValueError('Unknown cue marker.')
    if any(not math.isfinite(value) or not 0 <= value < limit for value in markers.values()):
        raise ValueError('Cue markers must be within the track.')
    if len(loops) > 8:
        raise ValueError('Save up to eight loops per track.')
    titles = set()
    for loop in loops:
        label = loop['name'].strip()
        start, end = loop['start'], loop['end']
        if not label or len(label) > 32 or label.casefold() in titles:
            raise ValueError('Give each loop a distinct name of up to 32 characters.')
        if not (math.isfinite(start) and math.isfinite(end) and 0 <= start < end <= limit
                and end - start >= .1):
            raise ValueError('Loops must be within the track and at least 0.1 seconds long.')
        loop['name'] = label
        titles.add(label.casefold())


def suggest_markers(duration, beat_points, phrases, energy, vocal=None):
    """Propose cues from phrase positions and a half-second RMS envelope."""
    fallback = min(duration / 2, 2)
    beats = [point for point in beat_points if 0 <= point < duration]
    sections = [point for point in phrases if 0 <= point < duration]
    peak = max(energy, default=0)
    audible = next((index * .5 for index, value in enumerate(energy)
                    if peak and value >= .06 * peak), 0)
    intro = next((point for point in beats if point >= audible), min(audible, fallback))
    safe_out = max(intro, duration - min(8, duration / 3))
    outro = max((point for point in sections if intro < point <= safe_out), default=safe_out)
    result = {'intro': intro, 'mix_in': intro, 'outro': outro, 'mix_out': outro}
    possible = sections or beats[::16]
    rises = []
    for point in possible:
        at = round(point * 2)
        if at < 4 or at + 4 > len(energy):
            continue
        before = sum(energy[at - 4:at])
        after = sum(energy[at:at + 4])
        if before >= peak * .15 and after >= before * 1.35 and after >= peak * .9:
            rises.append((after - before, point))
    if rises:
        result['drop'] = max(rises)[1]
    if vocal is not None and 0 <= vocal < duration:
        result['vocal'] = vocal
    return {key: round(point, 3) for key, point in result.items() if 0 <= point < duration}
