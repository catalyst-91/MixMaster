# MixMaster v1.0 feature compliance

Scope comes from the RC2 archive and the shared [DJ mixing app feasibility conversation](https://chatgpt.com/share/6b1c8a95-7ac0-83ec-8614-69acfcba61ba). Entries below describe implementation evidence; end-to-end signoff is pending.

| Requirement | Source status and acceptance gap |
|---|---|
| BPM, beat grid, key, energy | RC2 local librosa analysis retained. Editing is available in UI. Validate variable tempo, key and half/double tempo on annotated recordings. |
| Phrase and downbeat alignment | Four-beat downbeat estimate from repeating onset accents, manual phase override and cue-aware phrase scheduling. Bar-level onset and harmonic changes inform phrase cues. Annotated-track acceptance remains open. |
| Pitch preservation and harmonic mixing | FFmpeg atempo retained; new circle-of-fifths and energy ranking. Listening and synchronization tests pending. |
| Smart Mix Skip | Browser and server skip retained. Stage quality and late-decode recovery are unverified. |
| Automatic DJ effects and bass swap | Bass swap retained in club/festival transition. Live filter, echo and reverb carry state across blocks. Automatic filter, echo and reverb selection uses profile, BPM difference and relative energy. |
| Timing-aware wordplay | Server can align related or identical words by cutting at separate onsets. Related-word and phrase-context matching uses a limited local concept vocabulary. |
| Vocal mashups and lyrical call-and-response | Creative Lab renders a tempo-matched vocal overlay and alternating vocal bars from prepared stems. Phrase-aware vocal placement and listening acceptance remain open. |
| Tone play, drop swaps, double drops, beat juggling and intelligent sampling | Creative Lab renders all five techniques. Tone play uses pitch-shifted beat clips, drop selection uses energy changes, and sampling uses beat energy and attack. Real-track acceptance remains open. |
| Lyrics recognition | Existing offline Whisper inference retained. Added status and optional automatic preparation. Model inference unverified. |
| Stems, automatic separation | Existing Demucs runner retained with automatic preparation option. Device compatibility and real inference unverified. |
| Genre classification | Analysis ingests embedded genre tags and preserves manual labels. Audio classification learns from labelled local examples and abstains on uncertain matches. Accuracy on real libraries remains unverified. |
| Decks, jog wheels, central mixer, EQ and crossfader | Implemented browser controls, with quarter-second jog buttons and animated indicator. Drag scratching with local forward and reverse audio is implemented. Controller mapping and latency acceptance remain open. |
| RGB waveforms | RC2 frequency overview retained. Deck waveforms follow playback and support seeking and beat editing. Browser acceptance remains open. |
| Hot cues and pads | Four browser-local cue pads plus server effects. Suggested grid cue API implemented. Visual cue markers and controls plus four file-loaded sample pads are implemented. Browser acceptance remains open. |
| Transition preview and audition | Stem audition retained. A separate Auto DJ player renders the planned handoff with the server mixer. HTTP and browser acceptance pending. |
| Club fullscreen and mobile | Fullscreen control and responsive layout. Touch-oriented performance view is available. Mobile device verification remains open. |
| Bulk uploads, watches and duplicates | RC2 retained with transactional duplicate detection. Legacy hash backfill and a persistent single-worker analysis queue are implemented. Large-volume testing remains open. |
| Smart playlists | Saved combined rules for BPM, genre, key, energy and lyric text. Browser Auto DJ, preview and streaming station use these rules. |
| Network library | Configurable mounted inbox. NAS permissions, disconnect recovery and remote library operations unverified. |
| Apple Music | CLI performs read-only snapshot sync of songs and playlist tracks. Playlist browser implemented. Favourites filtering uses snapshot flags or the Favourite Songs playlist. Local matching uses title and artist name where available. Live token-auth testing remains open. Protected audio cannot enter the DSP engine through this integration. |
| Channels, profiles and independent streaming | RC2 streams and profiles retained. Channel profiles persist and previously active channels restart automatically. Station decoding uses disk-backed PCM. Fan-out, resource limits, stability and 72-hour soak remain open. |
| Recording | RC2 WAV recording retained. Validate recording close, recovery and disk pressure. |
| Native Windows, Intel/Apple Silicon macOS and Linux | Architecture-specific local setup scripts and CI recipes. Host-specific bundle, Windows installer, macOS package and Linux AppImage build recipes are present. Build artifacts, signing and platform acceptance are outstanding. |
| Docker | Optional headless Compose build, persistent volume and loopback port mapping. Clean image build and operational testing outstanding. |
| Startup, background service, tray and updates | RC2 experimental Windows task retained. macOS launch agent, Linux user service, optional tray UI and detached package signature verification are present. Optional signed-manifest polling downloads newer packages to a local update directory for manual installation. The live release endpoint, signing and platform acceptance remain open. |
| Backups and crash recovery | Daily database snapshots plus restart of queued analysis. Offline ZIP backs up the database and managed media. Stem jobs and running channel state survive service restarts. Transcription and arrangement jobs persist through restarts. Linked media is included and readdressed in offline backups. Process-crash and real-library testing remain open. |
| CPU/GPU resource controls | Preparation is serialized. Station decoding is disk-backed. CUDA options for Whisper and Demucs and a Metal option for Demucs are available. Hardware acceptance and global resource controls remain open. |
| Integrated automation | CI definitions and isolated HTTP smoke test added. Full suite and platform jobs have not passed in this environment. |

## External dependencies and licensing

- Apple Music access requires authorised Apple credentials. MusicKit and the Apple Music API expose playback and library functionality. Treat subscription audio as outside the supported local-file mixing workflow. [MusicKit](https://developer.apple.com/musickit/) and [Music User Token authentication](https://developer.apple.com/documentation/applemusicapi/user-authentication-for-musickit)
- System-provided FFmpeg is required. A bundled binary or distributed image needs a review of its precise FFmpeg configuration and corresponding redistribution obligations. [FFmpeg licensing](https://ffmpeg.org/legal.html)
- Model weights, runtime packages, platform signing credentials and music for real-world QA are external. Verify third-party weight terms before bundling any model. The source archive contains no music, model weights, tokens or signing keys.
