(() => {
  const decks = [document.getElementById('a0'), document.getElementById('a1')];
  let context, outputs, bus, target, bridge;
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
  window.mixmasterMixer = {setOutput: setMixerOutput};

  function audioGraph() {
    if (!context) {
      context = new AudioContext();
      bus = context.createGain();
      outputs = decks.map(deck => {
        const source = context.createMediaElementSource(deck);
        const filters = [['lowshelf', 180], ['peaking', 1000], ['highshelf', 3500]].map(([type, hz]) => {
          const filter = context.createBiquadFilter();
          filter.type = type;
          filter.frequency.value = hz;
          return filter;
        });
        const gain = context.createGain();
        source.connect(filters[0]).connect(filters[1]).connect(filters[2]).connect(gain).connect(bus);
        return {filters, gain};
      });
    }
    context.resume().catch(console.error);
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
  const mixer = document.getElementById('mixer');
  const crossfader = control('input', mixer, 'Crossfader', value => {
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
    control('button', panel, 'Load selected paused', () => {
      const track = rows.find(row => row.id === labId());
      if (!track) return;
      deck.pause();
      load(i, track);
      deck.volume = 1;
    });
    const jog = control('button', panel, 'Jog +¼ s', () => {
      if (Number.isFinite(deck.duration)) deck.currentTime = Math.min(deck.duration, deck.currentTime + .25);
    });
    jog.className = 'jog';
    deck.addEventListener('timeupdate', () => jog.style.setProperty('--angle', deck.currentTime * 180 + 'deg'));
    control('button', panel, 'Jog −¼ s', () => {
      if (Number.isFinite(deck.duration)) deck.currentTime = Math.max(0, deck.currentTime - .25);
    });
    ['Low', 'Mid', 'High'].forEach((name, band) => {
      const label = document.createElement('label');
      label.textContent = name;
      panel.append(label);
      const knob = control('input', label, name + ' EQ', value => {
        audioGraph();
        outputs[i].filters[band].gain.setTargetAtTime(value, context.currentTime, .02);
      });
      Object.assign(knob, {min: -24, max: 12, value: 0});
    });
    for (let pad = 1; pad <= 4; pad++) {
      const key = () => loaded[i] && 'mixmaster-cue-' + loaded[i].id + '-' + pad;
      const button = control('button', panel, 'Cue ' + pad, event => {
        if (!key() || !Number.isFinite(deck.duration)) return;
        const value = localStorage.getItem(key());
        if (event.shiftKey || value === null) localStorage.setItem(key(), String(deck.currentTime));
        else deck.currentTime = Math.min(deck.duration, Number(value));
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
