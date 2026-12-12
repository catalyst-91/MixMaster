"""Shared selection rules for saved playlists and Auto DJ."""
import math


def matches(track, low, high, genre="", musical_key="", min_energy=None, lyric=""):
    bpm = track.get("bpm") or 0
    energy = track.get("energy")
    return (
        track.get("status") == "ready"
        and low <= bpm <= high
        and (not genre or (track.get("genre") or "").casefold() == genre.casefold())
        and (not musical_key or (track.get("musical_key") or "").casefold() == musical_key.casefold())
        and (min_energy is None or (energy is not None and energy >= min_energy))
        and (not lyric or lyric.casefold() in (track.get("lyrics") or "").casefold())
    )


def valid_range(low, high, min_energy):
    return math.isfinite(high) and 0 < low <= high and (
        min_energy is None or 0 <= min_energy <= 1
    )
