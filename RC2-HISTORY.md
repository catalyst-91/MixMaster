# MixMaster — integrated development preview 0.4
Windows 10/11 x64. Install Python 3.11 and FFmpeg (on PATH), extract the whole folder and run install-windows.bat. First dependency installation needs internet. Open http://127.0.0.1:8765. Import at least two tracks, wait for analysis, choose BPM range and start Live Station, then Listen Live. The station continues while browser is closed as long as Python remains running. Stop station before changing profiles for predictable results. Optional install-lyrics.bat downloads a local Whisper model; thereafter transcription is offline. Use Local lyrics in library. Recognition of sung lyrics can be inaccurate. Shared lyric words affect selection, not timed vocal cuts. Timestamped segments are saved locally.

## Scope and limitations
This is a source package, not a compiled installer. Browser decks are separate from the live station; do not play both simultaneously. The server uses FFmpeg tempo adjustment and loudness normalization, equal-power blends and estimated phrase timing; it is not verified sample-accurate beatmatching. The station currently decodes full tracks into RAM and may insert silence if preparation is late. One station only, localhost only, no authentication. No actual stem mashups, tone play, sampling, EQ effects, true downbeat detection, recording, automatic startup, crash recovery or multiple channels yet. The lyrics model is optional and not bundled. Windows and real music playback have not been validated. Keep originals backed up. Do not expose this development server to the internet.

## Next milestones
1. Real downbeat/phrase and key detection, waveform caches and robust analysis queue.
2. Timestamped wordplay transition planner, vocal collision avoidance, local stem separation, effects and sample pads.
3. Bounded audio buffers, gapless recovery, authenticated LAN streaming, multiple independent channels, recording.
4. Windows service, signed installer, backups, real music and long-duration performance tests.

## v0.5 changes
Estimated beat-grid phrase planning on the server, incoming first-beat cue, recent-track avoidance, transition diagnostics, and word-level timestamps for new local transcriptions. Wordplay remains selection only; timestamps are stored but not used for vocal cuts. Beat grids are not verified downbeats. No stem separation or advanced effects yet. Tested planner with synthetic metadata; Windows and real audio transitions not verified. Existing library.db and music folder can be copied from a stopped previous installation; back them up first.

## v1.0 RC additions
- Inbox folder monitoring and SHA-256 duplicate detection for newly imported tracks.
- Independent channels (up to eight), WAV recording, basic effects controls and RMS meters.
- Timestamped word match API and manual BPM/beat-grid correction API.
- Optional LAN launcher with HTTP Basic authentication (user dj). Use only on a trusted private network; HTTP is not encrypted. Do not port-forward.
- Experimental startup task launcher; Windows validation outstanding.

Effects operate on short independent blocks, not a continuous-state professional DSP chain. Word timestamps are exposed but not used for actual lyrical cuts. Existing imported tracks lack hashes until reimported or migrated. Channels are not persisted. The Windows installer, Apple Music integration, stems, mashups, tone play, drop swapping, sample banks, RGB waveforms, full mixer, crash recovery and real-world playback validation remain outstanding. This is a release candidate development snapshot, not a complete production release.

## RC2 additions and limitations
Creative Lab provides static three-band waveforms, optional Demucs stem extraction and stem audition. Run install-stems.bat after base installation; the first Demucs run downloads model weights, subsequent processing is local. Demucs installation and inference are untested here. Word-onset cut and overlay DSP primitives are unit tested but not wired into the live station. Channel-specific skip API added. Nine unit tests passed on Linux; Windows and end-to-end audio remain untested. All previous RC limitations remain unless explicitly addressed. No Apple Music integration, full installer, crash recovery, live jog wheels, central mixer, automatic mashups, call-and-response, tone play, drop swaps or intelligent sampling yet.
