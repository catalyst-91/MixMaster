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
    canvas.width = 720;
    canvas.height = 92;
    canvas.setAttribute('aria-label', `Deck ${index + 1} waveform`);
    panel.append(canvas);
    const controls = document.createElement('div');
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
    let trackId, beats = [], dirty = false, start = 0, bands = [], request;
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
      const context = canvas.getContext('2d');
      const {width, height} = canvas;
      const x = time => (time - start) / seconds * width;
      context.fillStyle = '#090e1a';
      context.fillRect(0, 0, width, height);
      bands.forEach((band, color) => {
        context.fillStyle = ['#fa648a', '#50e0ad', '#55a8ff'][color];
        for (let index = 0; index < band.length; index++) {
          const level = Math.min(1, band[index] * 3) * height / 3;
          context.fillRect(index * width / band.length, height * (color + .5) / 3 - level / 2,
                           width / band.length + .5, level);
        }
      });
      context.fillStyle = '#ffffff60';
      for (const beat of beats) if (beat >= start && beat <= start + seconds) context.fillRect(x(beat), 0, 1, height);
      if (trackId) {
        context.fillStyle = '#ffce76';
        for (const slot of [1, 2, 3, 4]) {
          const value = localStorage.getItem(`mixmaster-cue-${trackId}-${slot}`);
          if (value !== null) {
            context.fillRect(x(Number(value)), 0, 2, height);
            context.fillText('Cue ' + slot, x(Number(value)) + 4, 12);
          }
        }
      }
      context.fillStyle = '#fff';
      context.fillRect(x(deck.currentTime), 0, 2, height);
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
      bands = [];
      paint();
      try {
        const response = await fetch(`/tracks/${encodeURIComponent(track.id)}/waveform-window?start=${start}&seconds=${seconds}`, {signal});
        if (!response.ok) throw new Error('Waveform unavailable.');
        const data = await response.json();
        if (signal.aborted) return;
        bands = data.bands;
        paint();
      } catch (error) {
        if (!signal.aborted) status(error.message);
      }
    }
    deck.addEventListener('loadedmetadata', () => syncWaveform(true));
    deck.addEventListener('timeupdate', () => syncWaveform());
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

  const pads = $('sample-pads');
  for (let index = 1; index <= 4; index++) {
    const label = document.createElement('label');
    label.textContent = 'Load sample ' + index + ' ';
    const file = document.createElement('input');
    file.type = 'file';
    file.accept = 'audio/*';
    label.append(file);
    const pad = document.createElement('button');
    pad.textContent = 'Play sample ' + index;
    pad.disabled = true;
    const player = new Audio();
    let source;
    file.addEventListener('change', () => {
      player.pause();
      if (source) URL.revokeObjectURL(source);
      source = file.files[0] && URL.createObjectURL(file.files[0]);
      player.src = source || '';
      pad.disabled = !source;
    });
    pad.onclick = () => {
      player.currentTime = 0;
      player.play().catch(error => status(error.message));
    };
    pads.append(label, pad);
  }
})();
