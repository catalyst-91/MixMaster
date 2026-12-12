(() => {
  const panel = $('preparation');
  const picker = $('prep-track');
  const player = $('prep-player');
  const canvas = $('prep-wave');
  const ctx = canvas.getContext('2d');
  const state = $('prep-status');
  const names = {intro:'Intro', vocal:'Vocal entry', drop:'Drop', outro:'Outro', mix_in:'Mix in', mix_out:'Mix out'};
  const colors = ['#63d5f5','#d495ff','#ffae77','#b4c0d4','#81f0b9','#ffd369'];
  let current, markers = {}, suggested = {}, loops = [], beats = [];
  let start = 0, span = 8, wave = [], waveKey, waveRequest, trackRequest, suggestionRequest, activeLoop, frame;

  const seconds = value => Number(value).toFixed(3) + ' s';
  const time = () => Math.round(player.currentTime * 1000) / 1000;
  const named = name => { try { return decodeURIComponent(name); } catch { return name; } };
  async function json(url, options) {
    const response = await fetch(url, options);
    const data = await response.json();
    if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Unable to complete that change.');
    return data;
  }
  function route(suffix) { return '/tracks/' + encodeURIComponent(current.id) + '/' + suffix; }
  function button(row, label, click, disabled = false) {
    const control = document.createElement('button');
    control.type = 'button';
    control.textContent = label;
    control.disabled = disabled;
    control.onclick = click;
    row.append(control);
  }
  function seek(value) {
    if (!current || !Number.isFinite(player.duration)) return;
    player.currentTime = Math.max(0, Math.min(value, player.duration));
    if (value < start || value >= start + span) scrollTo(value - span / 4);
    paint();
  }
  function paint() {
    const {width, height} = canvas;
    const x = second => (second - start) / span * width;
    const visible = point => point >= start && point <= start + span;
    ctx.fillStyle = '#09111b';
    ctx.fillRect(0, 0, width, height);
    if (activeLoop) {
      ctx.fillStyle = '#63d5f525';
      ctx.fillRect(x(activeLoop.start), 0, x(activeLoop.end) - x(activeLoop.start), height);
    }
    const playable = Math.min(span, Math.max(0, player.duration - start)) || span;
    wave.forEach((band, channel) => {
      ctx.fillStyle = ['#4389bb','#73c5db','#b197fa'][channel];
      band.forEach((value, index) => {
        const length = Math.min(1, value * 4) * height / 3;
        const sampleWidth = playable / span * width / band.length;
        ctx.fillRect(index * sampleWidth, (channel + .5) * height / 3 - length / 2, sampleWidth + .4, length);
      });
    });
    const downbeat = Number($('prep-downbeat').value || 0);
    beats.forEach((point, index) => {
      if (!visible(point)) return;
      ctx.fillStyle = index % 4 === downbeat ? '#ffffff70' : '#ffffff30';
      ctx.fillRect(x(point), 0, 1, height);
    });
    ctx.font = '15px system-ui';
    Object.keys(names).forEach((key, index) => {
      const point = markers[key] ?? suggested[key];
      if (point === undefined || !visible(point)) return;
      ctx.fillStyle = colors[index];
      ctx.fillRect(x(point), 0, markers[key] === undefined ? 1 : 3, height);
      ctx.fillText(names[key], x(point) + 5, 19 + (index % 3) * 18);
    });
    if (visible(player.currentTime)) {
      ctx.fillStyle = '#fff';
      ctx.fillRect(x(player.currentTime), 0, 2, height);
    }
  }
  async function scrollTo(position) {
    if (!current || !Number.isFinite(player.duration)) return;
    span = Number($('prep-zoom').value);
    start = Math.round(Math.max(0, Math.min(position, player.duration - span)) * 100) / 100;
    const key = [current.id, start, span].join(':');
    if (waveKey === key) return;
    waveKey = key;
    wave = [];
    waveRequest?.abort();
    const request = new AbortController();
    waveRequest = request;
    paint();
    try {
      const data = await json(route('waveform-window') + '?' + new URLSearchParams({start, seconds:span}), {signal:request.signal});
      if (!request.signal.aborted) { wave = data.bands; paint(); }
    } catch (error) {
      if (!request.signal.aborted) { state.textContent = error.message; waveKey = null; }
    }
  }
  function renderDetails() {
    const cueList = $('prep-markers');
    const loopList = $('prep-loops');
    cueList.replaceChildren();
    loopList.replaceChildren();
    Object.entries(names).forEach(([key, label], index) => {
      const row = document.createElement('li');
      row.style.setProperty('--cue-color', colors[index]);
      const text = document.createElement('strong');
      text.textContent = label + (key in markers ? ' · ' + seconds(markers[key]) : '');
      row.append(text);
      button(row, 'Set at playhead', () => {
        if (!current || !Number.isFinite(player.duration) || time() >= player.duration) return;
        markers[key] = time();
        delete suggested[key];
        renderDetails();
      }, !current);
      button(row, 'Go', () => seek(markers[key]), !(key in markers));
      if (key in markers) button(row, 'Clear', () => { delete markers[key]; renderDetails(); });
      if (key in suggested) button(row, 'Use suggestion · ' + seconds(suggested[key]), () => {
        markers[key] = suggested[key];
        delete suggested[key];
        renderDetails();
      });
      cueList.append(row);
    });
    loops.forEach(loop => {
      const row = document.createElement('li');
      const text = document.createElement('strong');
      text.textContent = loop.name + ' · ' + seconds(loop.start) + '–' + seconds(loop.end);
      row.append(text);
      button(row, 'Audition', async () => {
        activeLoop = loop;
        seek(loop.start);
        try { await player.play(); } catch (error) { state.textContent = error.message; }
      });
      button(row, 'Remove', () => {
        if (activeLoop === loop) activeLoop = null;
        loops = loops.filter(item => item !== loop);
        renderDetails();
      });
      loopList.append(row);
    });
    paint();
  }
  async function loadPreparation(id) {
    if (!id) return;
    player.pause();
    player.removeAttribute('src');
    player.load();
    trackRequest?.abort();
    waveRequest?.abort();
    suggestionRequest?.abort();
    const request = new AbortController();
    trackRequest = request;
    current = undefined;
    waveKey = null;
    wave = [];
    activeLoop = null;
    markers = {};
    suggested = {};
    loops = [];
    beats = [];
    start = 0;
    $('prep-loop-in').value = '';
    $('prep-loop-out').value = '';
    $('prep-loop-name').value = '';
    $('prep-bpm').value = '';
    $('prep-downbeat').value = '';
    renderDetails();
    state.textContent = 'Loading track…';
    try {
      const data = await json('/tracks/' + encodeURIComponent(id) + '/preparation', {signal:request.signal});
      if (request.signal.aborted) return;
      current = data.track;
      picker.value = id;
      markers = data.preparation.markers || {};
      loops = data.preparation.loops || [];
      beats = JSON.parse(current.beats || '[]');
      $('prep-bpm').value = current.bpm ?? '';
      $('prep-downbeat').value = current.downbeat_index ?? '';
      player.src = '/audio/' + encodeURIComponent(id);
      state.textContent = '';
      renderDetails();
      if (!Object.keys(markers).length) suggestCues();
    } catch (error) {
      if (!request.signal.aborted) state.textContent = error.message;
    }
  }
  function fillPicker() {
    const id = current?.id || picker.value;
    picker.replaceChildren(new Option('Select a track', ''), ...rows.map(item => new Option(named(item.name), item.id)));
    picker.value = id;
  }
  picker.onchange = () => {
    if (picker.value) loadPreparation(picker.value);
    else if (current) picker.value = current.id;
  };
  document.addEventListener('library-updated', fillPicker);
  document.addEventListener('prepare-track', event => loadPreparation(event.detail));
  $('prep-back').onclick = () => scrollTo(start - span * .75);
  $('prep-forward').onclick = () => scrollTo(start + span * .75);
  $('prep-zoom').onchange = () => scrollTo(player.currentTime - Number($('prep-zoom').value) / 4);
  $('prep-downbeat').onchange = paint;
  canvas.onclick = event => {
    if (!current || !Number.isFinite(player.duration)) return;
    const bounds = canvas.getBoundingClientRect();
    const point = Math.min(player.duration, start + (event.clientX - bounds.left) / bounds.width * span);
    if ($('prep-action').value === 'seek') { seek(point); return; }
    const tolerance = span * 7 / bounds.width;
    const existing = beats.findIndex(beat => Math.abs(beat - point) < tolerance);
    if (existing >= 0) beats.splice(existing, 1);
    else beats.push(Math.round(point * 1000) / 1000);
    beats.sort((a,b) => a-b);
    paint();
  };
  $('prep-loop-start').onclick = () => { if (current) $('prep-loop-in').value = time(); };
  $('prep-loop-end').onclick = () => { if (current) $('prep-loop-out').value = time(); };
  $('prep-add-loop').onclick = () => {
    const label = $('prep-loop-name').value.trim();
    const begin = $('prep-loop-in').value, finish = $('prep-loop-out').value;
    if (!current || !label || begin === '' || finish === '' || !Number.isFinite(player.duration) ||
        Number(begin) < 0 || Number(finish) > player.duration || Number(finish) - Number(begin) < .1 ||
        loops.length >= 8 || loops.some(loop => loop.name.toLowerCase() === label.toLowerCase())) {
      state.textContent = 'Choose a unique name and a valid start and end. Up to eight loops can be saved.';
      return;
    }
    loops.push({name:label, start:Number(begin), end:Number(finish)});
    $('prep-loop-name').value = '';
    renderDetails();
  };
  $('prep-stop-loop').onclick = () => { activeLoop = null; paint(); };
  $('prep-save').onclick = async () => {
    if (!current) return;
    const id = current.id;
    try {
      const data = await json(route('preparation'), {method:'PUT',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({markers,loops})});
      if (current?.id === id) state.textContent = 'Saved cues and loops. Auto DJ uses your saved Mix in and Mix out.';
    } catch (error) {
      if (current?.id === id) state.textContent = error.message;
    }
  };
  $('prep-save-grid').onclick = async () => {
    if (!current) return;
    const id = current.id;
    const choice = $('prep-downbeat').value;
    try {
      await json(route('correction'), {method:'PUT',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({beats,bpm:Number($('prep-bpm').value),musical_key:current.musical_key || '',
          downbeat_index:choice === '' ? null : Number(choice)})});
      if (current?.id === id) state.textContent = 'Beat grid saved.';
      refresh();
    } catch (error) {
      if (current?.id === id) state.textContent = error.message;
    }
  };
  async function suggestCues() {
    if (!current) return;
    suggestionRequest?.abort();
    const request = new AbortController();
    suggestionRequest = request;
    const control = $('prep-suggest');
    control.disabled = true;
    state.textContent = 'Analysing the track for cue suggestions…';
    try {
      const data = await json(route('preparation/suggestions'), {signal:request.signal});
      if (!request.signal.aborted) {
        suggested = data.markers;
        renderDetails();
        state.textContent = 'Review the suggestions, then save the ones you want to keep.';
      }
    } catch (error) {
      if (!request.signal.aborted) state.textContent = error.message;
    } finally {
      if (suggestionRequest === request) control.disabled = false;
    }
  }
  $('prep-suggest').onclick = suggestCues;
  function clock() {
    if (player.paused || panel.hidden) return;
    if (activeLoop && player.currentTime >= activeLoop.end) seek(activeLoop.start);
    if (player.currentTime >= start + span - span * .15) scrollTo(player.currentTime - span / 4);
    paint();
    frame = requestAnimationFrame(clock);
  }
  player.addEventListener('loadedmetadata', () => scrollTo(0));
  player.addEventListener('play', () => {
    $('radio').pause();
    a.forEach(deck => deck.pause());
    cancelAnimationFrame(frame);
    clock();
  });
  $('radio').addEventListener('play', () => player.pause());
  a.forEach(deck => deck.addEventListener('play', () => player.pause()));
  player.addEventListener('pause', () => cancelAnimationFrame(frame));
  player.addEventListener('ended', () => {
    if (!activeLoop || panel.hidden) return;
    seek(activeLoop.start);
    player.play().catch(error => { state.textContent = error.message; });
  });
  player.addEventListener('seeked', paint);
  fillPicker();
  renderDetails();
})();
