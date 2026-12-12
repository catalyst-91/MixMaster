"""Bounded creative renders on a shared tempo grid."""
import io
import wave

import numpy as np

MODES = {
    'vocal-mashup': 'Vocal mashup',
    'call-response': 'Vocal call and response',
    'tone-play': 'Tone play',
    'drop-swap': 'Drop swap',
    'double-drop': 'Double drop',
    'beat-juggle': 'Beat juggle',
    'smart-sample': 'Intelligent sampling',
}
VOCAL_MODES = {'vocal-mashup', 'call-response'}


def audio_window(audio, start, frames):
    result = np.zeros((frames, 2), dtype=np.float32)
    clip = audio[start:start + frames]
    result[:len(clip)] = clip
    return result


def edge_fade(audio, frames):
    audio = audio.copy()
    frames = min(frames, len(audio) // 2)
    if frames:
        ramp = np.linspace(0, 1, frames, dtype=np.float32)[:, None]
        audio[:frames] *= ramp
        audio[-frames:] *= ramp[::-1]
    return audio


def drop_position(audio, bar):
    """Find the bar with the largest positive energy change."""
    count = len(audio) // bar
    if count < 2:
        return 0
    bars = audio[:count * bar].reshape(count, bar, 2)
    energy = np.mean(bars ** 2, axis=(1, 2))
    change = np.diff(energy)
    return (int(np.argmax(change)) + 1) * bar if np.max(change) > 0 else 0


def arrange(mode, left, right, beat, rate, pitched=()):
    bar = 4 * beat
    fade = max(1, rate // 200)
    take = audio_window
    if mode == 'vocal-mashup':
        mix = take(left, 0, 4 * bar) * .62 + take(right, 0, 4 * bar) * .48
    elif mode == 'call-response':
        mix = np.concatenate([
            edge_fade(take(source, index * bar, bar), fade)
            for index, source in enumerate((left, right, left, right))
        ])
    elif mode == 'tone-play':
        mix = np.concatenate([edge_fade(take(note, 0, beat), fade) for note in pitched])
    elif mode in ('drop-swap', 'double-drop'):
        a, b = drop_position(left, bar), drop_position(right, bar)
        drop = take(right, b, 2 * bar)
        if mode == 'double-drop':
            drop = (take(left, a, 2 * bar) + drop) * .55
        mix = np.concatenate((edge_fade(take(left, max(0, a - bar), bar), fade),
                              edge_fade(drop, fade)))
    elif mode == 'beat-juggle':
        mix = np.concatenate([
            edge_fade(take(left, index * beat, beat), fade)
            for index in (0, 1, 0, 2, 1, 3, 2, 3)
        ])
    elif mode == 'smart-sample':
        count = len(right) // beat
        if not count:
            raise ValueError('The incoming track is too short to select a beat.')
        blocks = right[:count * beat].reshape(count, beat, 2)
        energy = np.mean(blocks ** 2, axis=(1, 2))
        attack = np.mean(np.diff(blocks, axis=1) ** 2, axis=(1, 2))
        score = np.sqrt(energy * attack)
        sample = edge_fade(blocks[int(np.argmax(score))], fade)
        mix = take(left, 0, 2 * bar) * .75
        for offset in range(0, len(mix), 2 * beat):
            mix[offset:offset + beat] += sample * .4
    else:
        raise ValueError('Unknown creative technique')
    return np.clip(edge_fade(mix, fade), -.98, .98)


def wave_bytes(pcm, rate):
    buffer = io.BytesIO()
    with wave.open(buffer, 'wb') as output:
        output.setparams((2, 2, rate, 0, 'NONE', 'not compressed'))
        output.writeframes((np.clip(pcm, -1, 1) * 32767).astype('<i2').tobytes())
    return buffer.getvalue()
