(() => {
  const decks = [document.getElementById('a0'), document.getElementById('a1')];
  let context, outputs, bus, target, bridge, masterGain, limiter, limiterPath, bypassPath;
  let masterInput, masterOutput, meterFrame;
  const meterUI = window.mixmasterMeters;
  const masterMeter = meterUI.create($('manual-master-meter'));
  const trim = [];
  const deckMeters = [];
  const toGain = db => 10 ** (db / 20);
  const masterTrim = $('manual-master-gain');
  const useLimiter = $('manual-limiter');

  function stereoTap(node) {
    const splitter = context.createChannelSplitter(2);
    node.connect(splitter);
    return [0, 1].map(index => {
      const analyser = context.createAnalyser();
      analyser.fftSize = 2048;
      splitter.connect(analyser, index);
      return { analyser, buffer:new Float32Array(analyser.fftSize) };
    });
  }

  function peaks(taps) {
    return taps.map(({analyser, buffer}) => {
      analyser.getFloatTimeDomainData(buffer);
      let peak = 0;
      for (const value of buffer) peak = Math.max(peak, Math.abs(value));
      return peak;
    });
  }

  function showMeters() {
    meterFrame = null;
    if (!context || context.state !== 'running') return;
    const input = peaks(masterInput);
    masterMeter(peaks(masterOutput), input.map(level => level >= 1));
    const limited = useLimiter.checked ? Math.max(0, -limiter.reduction) : 0;
    $('manual-limiter-status').textContent = limited >= .1 ? 'Limiter reduction · ' + limited.toFixed(1) + ' dB' : '';
    outputs.forEach(({tap}, i) => {
      const level = peaks(tap);
      deckMeters[i](level, level.map(peak => peak >= 1));
    });
    if (decks.some(deck => !deck.paused)) meterFrame = requestAnimationFrame(showMeters);
  }
  function scheduleMeters() {
    if (meterFrame == null) meterFrame = requestAnimationFrame(showMeters);
  }
  function updateMaster() {
    if (!context) return;
    masterGain.gain.setTargetAtTime(toGain(Number(masterTrim.value)), context.currentTime, .01);
    limiterPath.gain.setTargetAtTime(useLimiter.checked ? 1 : 0, context.currentTime, .01);
    bypassPath.gain.setTargetAtTime(useLimiter.checked ? 0 : 1, context.currentTime, .01);
    scheduleMeters();
  }

  let masterSink = '';
  const monitor = $('master-monitor');

  async function connectBus(id) {
    // Route the media element before feeding any mixer audio to it.
    const previous = target;
    const next = id ? (bridge ??= context.createMediaStreamDestination()) : context.destination;
    if (id) {
      await monitor.setSinkId(id);
      monitor.srcObject = bridge.stream;
    }
    if (target !== next) {
      if (target) bus.disconnect(target);
      bus.connect(next);
      target = next;
    }
    try {
      if (id) await monitor.play();
      else monitor.pause();
    } catch (error) {
      monitor.pause();
      if (previous !== target) {
        bus.disconnect(target);
        if (previous) bus.connect(previous);
        target = previous;
      }
      throw error;
    }
  }

  let routing = Promise.resolve();
  function setMixerOutput(id) {
    const job = routing.catch(() => {}).then(async () => {
      if (context) {
        if (context.state !== 'running') await context.resume();
        await connectBus(id);
      } else if (typeof decks[0].setSinkId === 'function') {
        await Promise.all(decks.map(deck => deck.setSinkId(id)));
      } else if (id) {
        throw new Error('This browser does not support a separate master output.');
      }
      masterSink = id;
    });
    routing = job;
    return job;
  }
  window.mixmasterMixer = {setOutput: setMixerOutput, start: audioGraph};

  function audioGraph() {
    if (!context) {
      context = new AudioContext();
      bus = context.createGain();
      masterGain = context.createGain();
      masterGain.channelCount = 2;
      masterGain.channelCountMode = 'explicit';
      masterGain.gain.value = toGain(Number(masterTrim.value));
      limiter = context.createDynamicsCompressor();
      limiter.threshold.value = -3;
      limiter.knee.value = 0;
      limiter.ratio.value = 20;
      limiter.attack.value = .003;
      limiter.release.value = .12;
      const ceiling = toGain(-1);
      const safety = context.createWaveShaper();
      safety.curve = Float32Array.from({length:4097}, (_, index) =>
        Math.max(-ceiling, Math.min(ceiling, index / 2048 - 1)));
      limiterPath = context.createGain();
      bypassPath = context.createGain();
      limiterPath.gain.value = useLimiter.checked ? 1 : 0;
      bypassPath.gain.value = useLimiter.checked ? 0 : 1;
      masterGain.connect(limiter).connect(safety).connect(limiterPath).connect(bus);
      masterGain.connect(bypassPath).connect(bus);
      masterInput = stereoTap(masterGain);
      masterOutput = stereoTap(bus);
      outputs = decks.map((deck, index) => {
        const source = context.createMediaElementSource(deck);
        const filters = [['lowshelf', 180], ['peaking', 1000], ['highshelf', 3500]].map(([type, hz]) => {
          const filter = context.createBiquadFilter();
          filter.type = type;
          filter.frequency.value = hz;
          return filter;
        });
        const gain = context.createGain();
        const channel = context.createGain();
        const input = context.createGain();
        input.channelCount = 2;
        input.channelCountMode = 'explicit';
        input.gain.value = toGain(Number(trim[index].value));
        const tap = stereoTap(filters[2]);
        source.connect(input).connect(filters[0]).connect(filters[1]).connect(filters[2]).connect(channel).connect(gain).connect(masterGain);
        return {filters, gain, channel, input, tap};
      });
    }
    context.resume().then(scheduleMeters).catch(console.error);
    if (!target) setMixerOutput(masterSink).catch(error => msg(error.message));
  }
  function control(tag, parent, label, action) {
    const element = document.createElement(tag);
    element.setAttribute('aria-label', label);
    parent.append(element);
    if (tag === 'button') {
      element.textContent = label;
      element.addEventListener('click', action);
    } else {
      element.type = 'range';
      element.addEventListener('input', () => action(Number(element.value)));
    }
    return element;
  }
  function rotary(input, neutral = 0) {
    const label = input.closest('label');
    label.classList.add('rotary-control');
    const dial = document.createElement('span');
    dial.className = 'eq-dial';
    dial.setAttribute('aria-hidden', 'true');
    label.insertBefore(dial, input);
    const min = Number(input.min);
    const max = Number(input.max);
    const step = Number(input.step) || 1;
    let drag;
    const reflect = () => {
      const value = Number(input.value);
      const span = value < neutral ? neutral - min : max - neutral;
      dial.style.setProperty('--turn', ((value - neutral) / span * 135) + 'deg');
      input.setAttribute('aria-valuetext', value + ' dB');
    };
    const update = value => {
      input.value = Math.min(max, Math.max(min, Math.round(value / step) * step));
      input.dispatchEvent(new Event('input', {bubbles:true}));
    };
    input.addEventListener('input', reflect);
    input.addEventListener('mixmaster-control-sync', reflect);
    input.addEventListener('pointerdown', event => {
      if (event.button !== 0 || !event.isPrimary) return;
      event.preventDefault();
      input.focus({preventScroll:true});
      input.setPointerCapture(event.pointerId);
      drag = {id:event.pointerId, startY:event.clientY, value:Number(input.value)};
    });
    input.addEventListener('pointermove', event => {
      if (drag?.id === event.pointerId) update(drag.value + (drag.startY - event.clientY) * (max - min) / 130);
    });
    const finish = event => {
      if (drag?.id !== event.pointerId) return;
      const changed = drag.value !== Number(input.value);
      drag = null;
      if (changed) input.dispatchEvent(new Event('change', {bubbles:true}));
    };
    input.addEventListener('pointerup', finish);
    input.addEventListener('pointercancel', finish);
    input.addEventListener('lostpointercapture', finish);
    input.addEventListener('dblclick', () => {
      update(neutral);
      input.dispatchEvent(new Event('change', {bubbles:true}));
    });
    input.title = 'Drag up or down · Double-click to reset';
    reflect();
  }

  const mixer = document.getElementById('mixer');
  masterTrim.oninput = () => {
    $('manual-master-value').textContent = masterTrim.value + ' dB';
    updateMaster();
  };
  useLimiter.onchange = updateMaster;
  rotary(masterTrim);
  rotary($('station-master-gain'));
  $('mixer-output-settings').onclick = () => document.querySelector('[data-page=settings]').click();

  const crossfader = control('input', $('mixer-cross'), 'Crossfader', value => {
    audioGraph();
    outputs.forEach(({gain}, i) => gain.gain.setTargetAtTime(
      Math.SQRT2 * (i ? Math.sin(value * Math.PI / 2) : Math.cos(value * Math.PI / 2)),
      context.currentTime, .02));
  });
  Object.assign(crossfader, {min: 0, max: 1, value: .5, step: .01});
  control('button', mixer, 'Fullscreen', () => {
    (document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen())
      .catch(error => msg(error.message));
  });
  decks.forEach((deck, i) => {
    const panel = deck.closest('section');
    const strip = $('channel-strip-' + i);
    const trimLabel = document.createElement('label');
    const valueLabel = document.createElement('output');
    trimLabel.append('Trim ');
    trim[i] = control('input', trimLabel, 'Deck ' + (i ? 'B' : 'A') + ' trim', value => {
      audioGraph();
      outputs[i].input.gain.setTargetAtTime(toGain(value), context.currentTime, .01);
      valueLabel.textContent = value + ' dB';
    });
    Object.assign(trim[i], {min:-18,max:12,step:.5,value:0});
    valueLabel.textContent = '0 dB';
    trimLabel.append(valueLabel);
    strip.append(trimLabel);
    rotary(trim[i]);
    const meter = document.createElement('div');
    strip.append(meter);
    deckMeters[i] = meterUI.create(meter);
    deck.addEventListener('play', audioGraph);
    deck.addEventListener('pause', () => deckMeters[i]([0,0],[false,false]));

    const meta = document.createElement('div');
    meta.className = 'deck-meta';
    const artist = document.createElement('span');
    const bpm = document.createElement('strong');
    bpm.textContent = '— BPM';
    meta.append(artist, bpm);
    deck.before(meta);
    const transport = document.createElement('div');
    transport.className = 'deck-transport';
    panel.append(transport);
    const playButton = control('button', transport, 'Play', () => {
      if (!loaded[i]) return;
      if (!deck.paused) return deck.pause();
      audioGraph();
      deck.play().catch(error => msg(error.message));
    });
    playButton.className = 'deck-play';
    playButton.disabled = true;
    const clock = document.createElement('output');
    clock.textContent = '0:00';
    transport.append(clock);
    deck.addEventListener('timeupdate', () => {
      const seconds = Math.floor(deck.currentTime);
      clock.textContent = Math.floor(seconds / 60) + ':' + String(seconds % 60).padStart(2, '0');
    });
    for (const event of ['play', 'pause', 'ended']) {
      deck.addEventListener(event, () => {
        playButton.textContent = deck.paused || deck.ended ? 'Play' : 'Pause';
        playButton.setAttribute('aria-label', playButton.textContent + ' Deck ' + (i ? 'B' : 'A'));
      });
    }
    document.addEventListener('deck-loaded', ({detail}) => {
      if (detail.index !== i) return;
      const {track} = detail;
      artist.textContent = [track.artist, track.remix, track.musical_key].filter(Boolean).join(' · ');
      bpm.textContent = (Number.isFinite(track.bpm) ? track.bpm.toFixed(1) : '—') + ' BPM';
      playButton.disabled = false;
    });
    control('button', transport, 'Load selected paused', () => {
      const track = rows.find(row => row.id === labId());
      if (!track) return;
      deck.pause();
      load(i, track);
      deck.volume = 1;
    });
    const deckHardware = document.createElement('div');
    deckHardware.className = 'deck-hardware';
    transport.before(deckHardware);
    const jog = control('button', deckHardware, 'Jog +¼ s', () => {
      if (Number.isFinite(deck.duration)) deck.currentTime = Math.min(deck.duration, deck.currentTime + .25);
    });
    jog.className = 'jog';
    jog.textContent = '';
    jog.title = 'Nudge forward ¼ second';
    const spindle = document.createElement('span');
    spindle.className = 'jog-spindle';
    jog.append(spindle);
    const position = document.createElement('progress');
    position.max = 1;
    position.value = 0;
    position.setAttribute('aria-label', 'Track position');
    const positionPanel = document.createElement('div');
    positionPanel.className = 'deck-position';
    const remaining = document.createElement('output');
    remaining.textContent = '–:–– remaining';
    positionPanel.append(position, remaining);
    deckHardware.append(positionPanel);
    deck.addEventListener('timeupdate', () => {
      jog.style.setProperty('--angle', deck.currentTime * 180 + 'deg');
      if (!Number.isFinite(deck.duration) || deck.duration <= 0) return;
      position.value = deck.currentTime / deck.duration;
      const seconds = Math.ceil(Math.max(0, deck.duration - deck.currentTime));
      remaining.textContent = Math.floor(seconds / 60) + ':' + String(seconds % 60).padStart(2, '0') + ' remaining';
    });
    control('button', transport, 'Jog −¼ s', () => {
      if (Number.isFinite(deck.duration)) deck.currentTime = Math.max(0, deck.currentTime - .25);
    });
    const eq = document.createElement('div');
    eq.className = 'rotary-bank';
    strip.append(eq);
    ['Low', 'Mid', 'High'].forEach((name, band) => {
      const label = document.createElement('label');
      label.textContent = name;
      eq.append(label);
      const knob = control('input', label, 'Deck ' + (i ? 'B' : 'A') + ' ' + name + ' EQ', value => {
        audioGraph();
        outputs[i].filters[band].gain.setTargetAtTime(value, context.currentTime, .02);
      });
      Object.assign(knob, {min: -24, max: 12, value: 0});
      rotary(knob);
    });
    const faderRow = document.createElement('div');
    faderRow.className = 'channel-fader';
    const scale = document.createElement('div');
    scale.className = 'fader-scale';
    scale.setAttribute('aria-hidden', 'true');
    for (const marking of ['100', '75', '50', '25', '0']) {
      const tick = document.createElement('span');
      tick.textContent = marking;
      scale.append(tick);
    }
    faderRow.append(scale);
    const fader = control('input', faderRow, 'Deck ' + (i ? 'B' : 'A') + ' channel volume', value => {
      audioGraph();
      outputs[i].channel.gain.setTargetAtTime(value, context.currentTime, .02);
    });
    Object.assign(fader, {min:0,max:1,step:.01,value:1});
    const showFaderValue = () => fader.setAttribute('aria-valuetext', Math.round(Number(fader.value) * 100) + '%');
    fader.addEventListener('input', showFaderValue);
    showFaderValue();
    strip.append(faderRow);
    control('button', strip, 'PFL', () => $('cue-deck-' + (i ? 'b' : 'a')).click())
      .setAttribute('aria-label', 'Headphone cue Deck ' + (i ? 'B' : 'A'));
    const hotCues = document.createElement('div');
    hotCues.className = 'hot-cues';
    panel.append(hotCues);
    for (let pad = 1; pad <= 4; pad++) {
      const key = () => loaded[i] && 'mixmaster-cue-' + loaded[i].id + '-' + pad;
      const button = control('button', hotCues, 'Cue ' + pad, event => {
        if (!key() || !Number.isFinite(deck.duration)) return;
        const value = localStorage.getItem(key());
        if (event.shiftKey || value === null) localStorage.setItem(key(), String(deck.currentTime));
        else deck.currentTime = Math.min(deck.duration, Number(value));
        document.dispatchEvent(new Event('deck-cue-updated'));
      });
      button.title = 'Click to set or jump. Shift-click overwrites.';
    }
  });
})();

document.getElementById('apple-open').addEventListener('click', async () => {
  const list = document.getElementById('apple-list');
  list.replaceChildren();
  try {
    const response = await fetch('/apple-library?favourites_only=' + $('apple-favourites').checked);
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail);
    function songRow(track) {
      const row = document.createElement('div');
      row.textContent = [track.attributes?.name, track.attributes?.artistName].filter(Boolean).join(' · ');
      const local = rows.find(item => item.id === track.local_track_id);
      if (local) {
        const button = document.createElement('button');
        button.textContent = 'Play local file';
        button.onclick = () => play(local);
        row.append(button);
      }
      return row;
    }
    for (const entry of data.playlists) {
      if (!entry.tracks.length) continue;
      const details = document.createElement('details');
      const summary = document.createElement('summary');
      summary.textContent = entry.attributes?.name || entry.id;
      details.append(summary, ...entry.tracks.map(songRow));
      list.append(details);
    }
    if (data.songs.length) {
      const songs = document.createElement('details');
      const summary = document.createElement('summary');
      summary.textContent = `${data.songs.length} synced songs`;
      songs.append(summary);
      songs.addEventListener('toggle', () => {
        if (songs.open && songs.childElementCount === 1) {
          for (const song of data.songs) songs.append(songRow(song));
        }
      });
      list.prepend(songs);
    }
    if (!list.childElementCount) list.textContent = 'No songs match this view.';
  } catch (error) {
    list.textContent = error.message;
  }
});

document.getElementById('grid-edit').addEventListener('click', async () => {
  const current = rows.find(row => row.id === labId());
  if (!current) return;
  const bpm = prompt('Track BPM', current.bpm || '');
  if (bpm === null) return;
  const beats = prompt('Beat positions in seconds, separated by commas', JSON.parse(current.beats || '[]').join(', '));
  if (beats === null) return;
  const key = prompt('Key, e.g. C:maj or A:min', current.musical_key || '');
  if (key === null) return;
  const downbeat = prompt('Which of the first four grid beats is beat one? Enter 1–4, or leave blank to clear.', current.downbeat_index == null ? '' : current.downbeat_index + 1);
  if (downbeat === null) return;
  const response = await fetch('/tracks/' + current.id + '/correction', {
    method: 'PUT', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({bpm: Number(bpm), beats: beats.trim() ? beats.split(',').map(Number) : [], musical_key: key, downbeat_index: downbeat.trim() ? Number(downbeat) - 1 : null})
  });
  document.getElementById('labmsg').textContent = response.ok ? 'Beat grid saved.' : 'Invalid or incomplete beat grid.';
  if (response.ok) refresh();
});


document.getElementById('preview-next').addEventListener('click', async event => {
  const button = event.currentTarget;
  const player = document.getElementById('preview-audio');
  const status = document.getElementById('preview-status');
  const track = loaded[active];
  const deck = a[active];
  if (!track || !Number.isFinite(deck.duration) || deck.currentTime >= deck.duration) {
    status.textContent = 'Load an analysed track and choose a preview position.';
    return;
  }
  const settings = selectionQuery();
  const timing = new URLSearchParams({
    position: deck.currentTime,
    duration: deck.duration,
    rate: deck.playbackRate,
    profile: $('profile').value,
    creative: $('creative').checked
  });
  button.disabled = true;
  player.pause();
  status.textContent = 'Rendering the next transition…';
  try {
    const response = await fetch(`/next/${encodeURIComponent(track.id)}?${settings}`);
    if (!response.ok) throw new Error((await response.json()).detail || 'Choose an analysed track.');
    const { track: next } = await response.json();
    const preview = await fetch(
      `/tracks/${encodeURIComponent(track.id)}/transition-preview/${encodeURIComponent(next.id)}?${timing}`
    );
    if (!preview.ok) throw new Error((await preview.json()).detail || 'Preview failed.');
    const source = URL.createObjectURL(await preview.blob());
    if (player.src.startsWith('blob:')) URL.revokeObjectURL(player.src);
    player.src = source;
    player.hidden = false;
    status.textContent = `${track.name} → ${next.name}. Press play to audition.`;
  } catch (error) {
    status.textContent = error.message;
  } finally {
    button.disabled = false;
  }
});


(() => {
  const mode = $('creative-mode');
  const incoming = $('creative-incoming');
  const output = $('creative-audio');
  const download = $('creative-download');
  const status = $('creative-result');
  const render = $('creative-run');
  const jobKey = 'mixmaster-arrangement-job';
  fetch('/creative/techniques').then(response => {
    if (!response.ok) throw new Error('Unable to load creative techniques.');
    return response.json();
  }).then(techniques => {
    mode.replaceChildren(...Object.entries(techniques).map(([id, label]) => new Option(label, id)));
  }).catch(error => { status.textContent = error.message; });
  function updateIncoming() {
    const value = incoming.value;
    incoming.replaceChildren(new Option('Choose track', ''), ...rows
      .filter(track => track.status === 'ready' && track.id !== labId())
      .map(track => new Option(track.name, track.id)));
    incoming.value = Array.from(incoming.options).some(option => option.value === value) ? value : '';
  }
  incoming.addEventListener('focus', updateIncoming);
  $('labtrack').addEventListener('change', updateIncoming);
  async function watchJob(id) {
    render.disabled = true;
    try {
      while (true) {
        const response = await fetch(`/jobs/${encodeURIComponent(id)}`);
        if (!response.ok) {
          if (response.status === 404) localStorage.removeItem(jobKey);
          throw new Error('Unable to read arrangement status.');
        }
        const job = await response.json();
        if (job.status === 'error') {
          localStorage.removeItem(jobKey);
          throw new Error(job.error || 'Render failed.');
        }
        if (job.status === 'ready') {
          output.pause();
          output.src = download.href = `/creative/jobs/${encodeURIComponent(id)}/audio`;
          output.hidden = download.hidden = false;
          status.textContent = 'Arrangement ready.';
          return;
        }
        status.textContent = job.status === 'running' ? 'Rendering arrangement…' : 'Arrangement queued…';
        await new Promise(resolve => setTimeout(resolve, 1500));
      }
    } catch (error) {
      status.textContent = error.message;
    } finally {
      render.disabled = false;
    }
  }

  const prior = localStorage.getItem(jobKey);
  if (prior) watchJob(prior);
  render.addEventListener('click', async () => {
    if (!labId() || !mode.value) {
      status.textContent = 'Select an analysed track and a technique.';
      return;
    }
    const request = {outgoing: labId(), mode: mode.value};
    if (incoming.value && !['tone-play', 'beat-juggle'].includes(mode.value)) {
      request.incoming = incoming.value;
    }
    render.disabled = true;
    try {
      const response = await fetch('/creative/jobs', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(request)
      });
      if (!response.ok) throw new Error((await response.json()).detail || 'Unable to queue render.');
      const {id} = await response.json();
      localStorage.setItem(jobKey, id);
      await watchJob(id);
    } catch (error) {
      status.textContent = error.message;
      render.disabled = false;
    }
  });
})();
