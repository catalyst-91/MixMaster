(() => {
  const status = message => { $('performance-status').textContent = message; };
  const mobile = $('mobile-performance');
  mobile.addEventListener('click', () => {
    const on = document.body.classList.toggle('performance-only');
    mobile.setAttribute('aria-pressed', String(on));
    mobile.textContent = on ? 'Full workspace' : 'Performance view';
  });

  a.forEach((deck, index) => {
    const panel = deck.closest('.deck');
    const canvas = document.createElement('canvas');
    canvas.className = 'deck-waveform';
    canvas.width = 1440;
    canvas.height = 92;
    canvas.setAttribute('aria-label', `Deck ${index + 1} waveform`);
    $('manual-wave-' + index).append(canvas);
    const controls = document.createElement('div');
    controls.className = 'deck-edit-controls';
    panel.append(controls);
    function button(label, action) {
      const element = document.createElement('button');
      element.type = 'button';
      element.textContent = label;
      element.onclick = action;
      controls.append(element);
      return element;
    }
    const editing = button('Edit beats', () => {
      const next = editing.getAttribute('aria-pressed') !== 'true';
      editing.setAttribute('aria-pressed', String(next));
      status(next ? 'Tap the waveform to add or remove a beat. Save grid when finished.' : 'Waveform seeks to the selected point.');
    });
    editing.setAttribute('aria-pressed', 'false');
    const cue = document.createElement('select');
    cue.setAttribute('aria-label', 'Cue slot');
    cue.replaceChildren(...[1, 2, 3, 4].map(number => new Option('Cue ' + number, number)));
    controls.append(cue);
    const cueKey = () => `mixmaster-cue-${loaded[index]?.id}-${cue.value}`;
    button('Set cue at playhead', () => {
      if (loaded[index] && Number.isFinite(deck.duration)) {
        localStorage.setItem(cueKey(), String(deck.currentTime));
        paint();
      }
    });
    button('Clear cue', () => {
      if (loaded[index]) localStorage.removeItem(cueKey());
      paint();
    });
    const scratch = button('Drag to scratch', () => {});
    scratch.className = 'scratch-control';
    let gesture, scratchAudio;
    scratch.addEventListener('pointerdown', async event => {
      if (!loaded[index] || !Number.isFinite(deck.duration) || gesture) return;
      scratch.setPointerCapture(event.pointerId);
      const anchor = Math.max(0, deck.currentTime - 2);
      const current = {
        id: loaded[index].id, anchor, startX: event.clientX, origin: deck.currentTime,
        position: deck.currentTime, resume: !deck.paused, previousX: event.clientX
      };
      gesture = current;
      deck.pause();
      try {
        scratchAudio ??= new AudioContext();
        await scratchAudio.resume();
        const response = await fetch(`/tracks/${encodeURIComponent(current.id)}/scratch-buffer?start=${anchor}`);
        if (!response.ok) throw new Error('Scratch buffer unavailable.');
        const decoded = await scratchAudio.decodeAudioData(await response.arrayBuffer());
        if (gesture !== current) return;
        const reverse = scratchAudio.createBuffer(decoded.numberOfChannels, decoded.length, decoded.sampleRate);
        for (let channel = 0; channel < decoded.numberOfChannels; channel++) {
          reverse.getChannelData(channel).set(decoded.getChannelData(channel).slice().reverse());
        }
        current.forward = decoded;
        current.reverse = reverse;
      } catch (error) {
        if (gesture === current) status(error.message);
      }
    });
    scratch.addEventListener('pointermove', event => {
      const current = gesture;
      if (!current || !current.forward || current.id !== loaded[index]?.id) return;
      const delta = event.clientX - current.previousX;
      if (!delta) return;
      current.previousX = event.clientX;
      current.position = Math.min(deck.duration, current.anchor + current.forward.duration,
        Math.max(current.anchor, current.origin + (event.clientX - current.startX) / 120));
      const relative = current.position - current.anchor;
      const source = scratchAudio.createBufferSource();
      const gain = scratchAudio.createGain();
      source.buffer = delta > 0 ? current.forward : current.reverse;
      source.playbackRate.value = Math.min(3, Math.max(.35, Math.abs(delta) / 6));
      source.connect(gain).connect(scratchAudio.destination);
      const offset = delta > 0 ? relative : source.buffer.duration - relative;
      const now = scratchAudio.currentTime;
      if (current.source) current.source.stop(now);
      current.source = source;
      gain.gain.setValueAtTime(.55, now);
      gain.gain.linearRampToValueAtTime(0, now + .045);
      source.start(now, Math.min(source.buffer.duration, offset));
      source.stop(now + .045);
    });
    function releaseScratch() {
      const current = gesture;
      gesture = null;
      if (!current || current.id !== loaded[index]?.id) return;
      deck.currentTime = current.position;
      if (current.resume) deck.play().catch(error => status(error.message));
    }
    scratch.addEventListener('pointerup', releaseScratch);
    scratch.addEventListener('lostpointercapture', releaseScratch);
    scratch.addEventListener('pointercancel', releaseScratch);
    let trackId, beats = [], dirty = false, start = 0, wave, request;
    const seconds = 12;
    button('Save grid', async () => {
      const track = loaded[index];
      if (!track || !dirty) return;
      try {
        const response = await fetch(`/tracks/${encodeURIComponent(track.id)}/correction`, {
          method: 'PUT',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({bpm: track.bpm, musical_key: track.musical_key || '', beats})
        });
        if (!response.ok) throw new Error('Unable to save the beat grid.');
        if (loaded[index]?.id === track.id) {
          track.beats = JSON.stringify(beats);
          track.downbeat_index = null;
          track.phrase_starts = null;
          dirty = false;
        }
        status('Beat grid saved.');
      } catch (error) {
        status(error.message);
      }
    });
    function paint() {
      const track = loaded[index];
      const cues = [];
      if (trackId) {
        for (const slot of [1, 2, 3, 4]) {
          const value = localStorage.getItem(`mixmaster-cue-${trackId}-${slot}`);
          if (value !== null && Number.isFinite(Number(value))) cues.push({slot, time:Number(value)});
        }
      }
      window.mixmasterWaveforms.paint(canvas, {
        index, start, span:seconds, position:track ? deck.currentTime : null,
        beats, downbeat:track?.downbeat_index ?? 0,
        wave:wave ? {...wave, seconds:Math.min(wave.seconds,
          Number.isFinite(deck.duration) ? Math.max(0, deck.duration - wave.start) : wave.seconds)} : undefined,
        cues
      });
    }
    async function syncWaveform(force = false) {
      const track = loaded[index];
      if (!track) return;
      const nextStart = Math.max(0, Math.floor((deck.currentTime - 3) / 6) * 6);
      if (!force && trackId === track.id && nextStart === start) {
        paint();
        return;
      }
      if (track.id !== trackId) {
        trackId = track.id;
        beats = JSON.parse(track.beats || '[]');
        dirty = false;
      }
      request?.abort();
      request = new AbortController();
      const signal = request.signal;
      start = nextStart;
      if (wave?.id !== track.id) wave = undefined;
      paint();
      try {
        const response = await fetch(`/tracks/${encodeURIComponent(track.id)}/waveform-window?start=${start}&seconds=${seconds}`, {signal});
        if (!response.ok) throw new Error('Waveform unavailable.');
        const data = await response.json();
        if (signal.aborted) return;
        wave = {...data, id:track.id};
        paint();
      } catch (error) {
        if (!signal.aborted) status(error.message);
      }
    }
    paint();
    document.addEventListener('deck-loaded', ({detail}) => {
      if (detail.index === index) syncWaveform(true);
    });
    deck.addEventListener('timeupdate', () => syncWaveform());
    deck.addEventListener('durationchange', paint);
    document.addEventListener('deck-cue-updated', paint);
    canvas.addEventListener('click', event => {
      if (!trackId || !Number.isFinite(deck.duration)) return;
      const rect = canvas.getBoundingClientRect();
      const time = Math.min(deck.duration, start + seconds * (event.clientX - rect.left) / rect.width);
      if (editing.getAttribute('aria-pressed') === 'true') {
        const near = beats.findIndex(beat => Math.abs(beat - time) <= .06);
        if (near >= 0) beats.splice(near, 1);
        else beats.push(Number(time.toFixed(3)));
        beats.sort((first, second) => first - second);
        dirty = true;
        paint();
      } else deck.currentTime = time;
    });
  });

  const bank = $('sample-bank');
  const stopAll = $('sample-stop');
  const players = [];
  const refreshStop = () => { stopAll.disabled = players.every(player => player.paused); };
  stopAll.onclick = () => players.forEach(player => player.pause());

  for (let index = 1; index <= 8; index++) {
    const slot = document.createElement('div');
    slot.className = 'sampler-slot';
    slot.dataset.color = String((index - 1) % 4);
    const file = document.createElement('input');
    file.type = 'file';
    file.accept = 'audio/*';
    file.hidden = true;
    const pad = document.createElement('button');
    pad.type = 'button';
    pad.className = 'sampler-trigger';
    const number = document.createElement('span');
    number.className = 'sampler-number';
    number.textContent = String(index).padStart(2, '0');
    const icon = document.createElement('span');
    icon.className = 'sampler-icon';
    icon.setAttribute('aria-hidden', 'true');
    icon.textContent = '+';
    const name = document.createElement('span');
    name.textContent = 'Load sample';
    pad.append(number, icon, name);
    const browse = document.createElement('button');
    browse.type = 'button';
    browse.className = 'sampler-replace';
    browse.textContent = '↥';
    browse.title = 'Replace sample ' + index;
    browse.setAttribute('aria-label', browse.title);
    browse.hidden = true;
    browse.onclick = () => file.click();

    const player = new Audio();
    players.push(player);
    let source, filename;
    function showState() {
      if (source) {
        const playing = !player.paused && !player.ended;
        pad.setAttribute('aria-pressed', String(playing));
        pad.setAttribute('aria-label', `Pad ${index}: ${playing ? 'Stop' : 'Play'} ${filename}`);
        icon.textContent = playing ? '■' : '▶';
      } else pad.setAttribute('aria-label', 'Load sample into pad ' + index);
      refreshStop();
    }
    ['play', 'pause', 'ended'].forEach(event => player.addEventListener(event, showState));
    file.addEventListener('change', () => {
      const sample = file.files[0];
      if (!sample) return;
      player.pause();
      if (source) URL.revokeObjectURL(source);
      source = URL.createObjectURL(sample);
      player.src = source;
      filename = sample.name;
      name.textContent = filename.replace(/\.[^.]+$/, '');
      name.title = filename;
      browse.hidden = false;
      file.value = '';
      showState();
    });
    pad.onclick = async () => {
      if (!source) return file.click();
      if (!player.paused) return player.pause();
      try {
        player.currentTime = 0;
        await player.play();
      } catch (error) {
        status('Sample could not play: ' + error.message);
        showState();
      }
    };
    slot.append(pad, browse, file);
    bank.append(slot);
    showState();
  }
})();
