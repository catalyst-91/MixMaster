# MixMaster operator manual

## Prepare a library

Import unprotected WAV, MP3, FLAC, Ogg or M4A files from **Library**. You can also copy them to the data directory's `inbox` folder. The watcher waits for the file to stabilise, copies it into the library and moves the inbox copy into `imported`. Set `MIXMASTER_INBOX` to a mounted network directory if the process has read and write access. Duplicate detection compares file contents. Some RC2 entries predate hashing and may need reimporting to participate.

Wait for tempo and key results. Use **Creative Lab → Edit beat grid** to enter a corrected BPM, timestamp list and key. Time values are in seconds from the original file start. Save a BPM range under **Smart Playlists**. The same range drives the browser's next-track search and the main Live Station.

## Mix with the decks

Select a track in Creative Lab and use **Load selected paused** on Deck A or B. Start or pause each deck with its transport. The jog buttons move the playhead by a quarter second. Adjust per-deck Low, Mid and High EQ and use the equal-power crossfader to balance the decks. On each deck, click a cue pad to save or recall its playhead position. Shift-click overwrites a saved cue. The browser stores these cues locally. Use **Fullscreen** for a larger performance view.

For browser Auto DJ, start a track from the library, enable Auto advance or trigger **Smart Mix Next**. **Quick Mix** uses a shorter transition. Centre the manual crossfader before switching to browser Auto DJ. Browser decks and the streaming station produce separate outputs.

## Run Live Station and independent channels

Select a profile and BPM range. Start the station and select **Listen live**. **Smart skip** requests a transition around the estimated phrase boundary. Quick mix requests a shorter transition. The browser's transition readout shows the selected technique and candidate shared words. Connected listeners continue hearing the station when the control browser is closed and the service remains running.

Use **Broadcast & performance** to name and start another channel, listen, or stop it. Main station effects operate on short audio blocks. To record the main station, select **Record WAV**, then **Finish recording**. Recordings are available under **Show recordings** and in the data directory. Monitor local speaker or headphone levels before enabling recording or other live outputs.

## Prepare offline lyrics and stems

On Windows run `install-lyrics.bat` and `install-stems.bat`. On macOS and Linux run `./install-models.sh`. Initial model and dependency acquisition requires internet. Set the same `MIXMASTER_DATA_DIR` for setup and runtime. Prepare a stem set while online so Demucs can obtain its initial model weights. Keep those cached weights for offline operation.

Use **Local lyrics** on a library item and **Separate stems** in Creative Lab. **Stem status** shows progress and allows auditioning generated vocals, drums, bass and other audio. Set `MIXMASTER_PREPARE_IMPORTS=1` before starting the service to attempt preparation automatically after import. Lyrics use a local CPU model. Sung lyrics and word timings may require correction or independent review.

## Apple Music metadata

A MusicKit developer token and an authorised Music User Token are required. Set `APPLE_MUSIC_DEVELOPER_TOKEN` and `APPLE_MUSIC_USER_TOKEN` in the environment and run `python apple_library.py` in the same data environment as MixMaster. This retrieves playlists and songs into a local snapshot. **Show synced playlists** displays playlist metadata. Use rights-cleared local files to mix, separate stems, sample or record. Apple Music metadata entries cannot be loaded into the decks.

## Back up and restore

MixMaster takes a database snapshot daily while running and retains up to seven daily copies. **Download library database backup** makes a separate SQLite copy on demand. Database snapshots contain metadata. Back up the music, stems, models, recordings and Apple Music snapshot separately. To restore, stop MixMaster, preserve the current data directory and copy the chosen snapshot to `library.db` in a restored directory. Start MixMaster and verify at least one local audio file and playlist before resuming.

The default listener is loopback. For a trusted network use the LAN launch option with a configured password and an appropriately protected network. HTTP Basic authentication sends credentials over the network. Use HTTPS through a correctly configured reverse proxy for connections outside a private test network.


## Audition the next transition

Load an analysed track, select a BPM range, and seek to the desired preview position. In Auto DJ, choose **Preview next mix**. The preview uses the selected station profile and plays in a separate audio control. Press play in that control to audition the handoff.


## Playlist rules, beat one and channel profiles

- Set genre on individual tracks from the library. In Smart Playlists, combine the BPM range with any optional genre, key, minimum energy and lyric phrase. Save the playlist and select it to reload those rules.
- To set beat one manually, select the track in Creative Lab and open **Edit beat grid**. Choose which of the first four grid beats is beat one. The station and transition preview use that phase.
- In Broadcast & performance, choose a channel name, the station profile and the desired playlist rules. **Save and start channel** stores the configuration. After a restart, enter the channel name and choose **Resume saved channel** to start it with those settings.


## Creative arrangements and performance view

Choose an analysed source in Creative Lab, select the incoming track when required, and pick an arrangement technique. For vocal mashups, generate stems for both tracks first. The result can be auditioned or downloaded as a stereo WAV. The sample pads on the performance view take audio files directly. Use the deck waveform to seek, show cue positions, or edit the beat grid. Hold and drag the scratch control after its audio loads.

## Background operation and archives

With MixMaster stopped, run `python recovery.py /path/to/new-backup.zip` to archive the database and managed media. Save the ZIP on a separate drive. To bring the archive into a fresh MixMaster data directory, extract it there before launching the service.

After installing dependencies, use `.venv/bin/python service.py install` on an interactive macOS or Linux session to enable a per-user background service. The same command supports `status` and `remove`. Use `enable-startup.bat` on Windows. Previously running channels are eligible to restart with the service. Use the channel stop control to leave a channel stopped.

To use the tray, install `pystray` and `Pillow` in the MixMaster environment and start with `--tray`. Model device options are `MIXMASTER_WHISPER_DEVICE=cpu|cuda` and `MIXMASTER_DEMUCS_DEVICE=cpu|cuda|mps`. The default is CPU. Built packages require platform-specific build tools. The source includes a detached package signature verifier for a trusted, independently distributed public key.


## Genre learning, queued renders and updates

Genre prediction uses analysed tracks with manually set or embedded genre labels. Analyse at least two labelled tracks in each of two genres, then analyse an unlabelled track. MixMaster leaves uncertain tracks unlabelled. Operator-entered tags take precedence.

Transcription and arrangement renders are written to a persistent queue. Interrupted jobs start again when MixMaster restarts. The latest arrangement remains attached to the browser’s Creative Lab view. Finished WAVs and queue state are included in the offline backup.

The backup command also archives externally linked recordings. If a linked file cannot be read, the command reports it and leaves the destination unwritten. The archive contains a copy of the database that points to the archived files. Extract the archive into a fresh MixMaster data directory before launching.

To enable release polling, set `MIXMASTER_UPDATE_MANIFEST` to the direct HTTPS manifest URL and `MIXMASTER_UPDATE_PUBLIC_KEY` to a trusted PEM public key. The manifest is signed with an adjacent `.sig` file and lists each platform artifact by OS and architecture with its filename, byte size and SHA-256 digest. Verified packages are staged under the data directory’s `updates` folder for manual installation.


## Guest requests, track metadata and MIDI

Open **Requests** and choose **Enable guest requests**. Share the LAN link and event code with guests connected to the same network. The listener serves only the request form and its submission endpoint. Requests go into the inbox with possible local matches. Select the correct track and choose **Add to Live Queue**. Close guest requests to stop the LAN listener.

The track library reads embedded tags with FFprobe and fills missing title, artist and remix fields from the filename. **Manage → Edit track info** lets you correct those values. Existing tracks are filled in during startup.

In **Settings → MIDI controller**, connect a controller, select an action, press **MIDI Learn**, then move or press the control. Mappings are stored in this browser per controller profile. Browser MIDI access and hardware support are required.
