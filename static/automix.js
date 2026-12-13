(() => {
  const radio = $('radio');
  const hold = $('automix-hold');
  const now = $('automix-now');
  const editor = $('automix-edit');
  const cue = $('automix-cue');
  const fade = $('automix-fade');
  const message = $('automix-live-message');
  let station, queue, editKey, dirty = false, busy = false, source, received = 0;

  function updateMonitor() {
    $('automix-monitor').textContent = radio.paused ? 'Local monitor off' : 'Local monitor on';
    $('automix-monitor').classList.toggle('lit', !radio.paused);
  }

  function updateClock() {
    const playing = queue?.active;
    const plan = queue?.transition;
    const position = playing?.position + (playing?.state === 'playing' ?
      Math.min(2.5, (performance.now() - received) / 1000) * (playing.rate || 1) : 0);
    $('automix-clock').textContent = station?.held ? 'Held' :
      station?.decks?.some(deck => deck?.state === 'mixing') ? 'Mixing now' :
      Number.isFinite(plan?.outgoing_cue - position) ?
        'In ' + Math.max(0, Math.ceil((plan.outgoing_cue - position) / (playing.rate || 1))) + ' s' : '—';
  }

  function render() {
    const playing = queue?.active;
    const plan = queue?.transition;
    const mixing = station?.decks?.some(deck => deck?.state === 'mixing');
    const editable = Boolean(station?.running && playing?.state === 'playing' && queue?.next_id && plan && !mixing);
    $('automix-air').textContent = station?.running ? 'On air' : 'Off air';
    $('automix-air').classList.toggle('lit', Boolean(station?.running));
    $('automix-playing').textContent = station?.current || '—';
    $('automix-next').textContent = station?.next || '—';
    hold.disabled = busy || !station?.running;
    hold.textContent = station?.held ? 'Resume' : 'Hold';
    hold.setAttribute('aria-pressed', String(Boolean(station?.held)));
    now.disabled = busy || !station?.running || !queue?.next_id || Boolean(mixing);
    $('automix-audition').disabled = busy || !editable;
    $('automix-lock').disabled = busy || !editable;
    $('automix-unlock').hidden = !queue?.locked;
    const nextKey = JSON.stringify([playing?.id, queue?.next_id, queue?.locked]);
    if (nextKey !== editKey) dirty = false;
    editKey = nextKey;
    if (!dirty && editable) {
      cue.value = Number(plan.cue || 0).toFixed(3);
      fade.value = Math.max(.25, Math.min(12, Number(plan.fade) || .25)).toFixed(2);
    }
    updateClock();
    updateMonitor();
  }

  async function request(url, options) {
    const response = await fetch(url, options);
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(typeof data.detail === 'string' ? data.detail : 'MixMaster could not complete the request.');
    }
    return response;
  }

  async function action(run) {
    if (busy) return;
    busy = true;
    render();
    try { await run(); }
    catch (error) { message.textContent = error.message; }
    finally { busy = false; render(); }
  }

  hold.onclick = () => action(async () => {
    const enabled = !station.held;
    const response = await request('/station/transition/hold?enabled=' + enabled, {method:'PUT'});
    station.held = (await response.json()).held;
    message.textContent = enabled ? 'Current track continues. The next transition will wait.' : 'Transitions resumed.';
  });
  now.onclick = () => action(async () => {
    await request('/station/transition/mix-now', {method:'POST'});
    station.held = false;
    message.textContent = 'Mix requested.';
  });
  $('automix-choose').onclick = () => {
    $('track-search').focus();
    message.textContent = 'Use Play Next beside a library track, or drop it here.';
  };
  $('automix-unlock').onclick = () => window.mixmasterQueue.change('unlock');
  editor.addEventListener('input', () => { dirty = true; });
  editor.addEventListener('submit', event => {
    event.preventDefault();
    action(async () => {
      const active = queue.active;
      const incoming = queue.next_id;
      const edit = {revision:queue.revision, outgoing:active.id, incoming,
        cue:Number(cue.value), fade:Number(fade.value)};
      if (event.submitter.id === 'automix-lock') {
        await request('/station/transition', {method:'PUT', headers:{'Content-Type':'application/json'},
          body:JSON.stringify(edit)});
        message.textContent = 'Transition locked with your cue and fade.';
        await window.mixmasterQueue.refresh();
        return;
      }
      message.textContent = 'Rendering headphone preview…';
      const plan = queue.transition;
      const params = new URLSearchParams({
        position:Math.min(active.duration - .01, Math.max(active.position, plan.outgoing_cue)),
        duration:active.duration, rate:active.rate || 1, profile:queue.profile,
        creative:queue.creative, cue:edit.cue, fade:edit.fade, incoming_rate:plan.rate || 1
      });
      const path = '/tracks/' + encodeURIComponent(active.id) + '/transition-preview/' + encodeURIComponent(incoming);
      const response = await request(path + '?' + params);
      if (source) URL.revokeObjectURL(source);
      source = URL.createObjectURL(await response.blob());
      await window.mixmasterHeadphones.audition(source, 0, 'transition preview', message);
    });
  });
  document.addEventListener('station-state', ({detail}) => { station = detail; render(); });
  document.addEventListener('queue-state', ({detail}) => { queue = detail; received = performance.now(); render(); });
  ['playing','pause','ended'].forEach(event => radio.addEventListener(event, updateMonitor));
  setInterval(updateClock, 500);
  render();
})();
