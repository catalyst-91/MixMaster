(() => {
  const message = $('queue-message');
  const planned = $('queue-transition');
  const player = $('queue-preview');
  const autofill = $('queue-autofill');
  let state, signature, pending = false, source;

  function name(value) {
    try { return decodeURIComponent(value); } catch { return value; }
  }

  function timestamp(seconds) {
    if (!Number.isFinite(seconds)) return '—';
    const whole = Math.max(0, Math.floor(seconds));
    return Math.floor(whole / 60) + ':' + String(whole % 60).padStart(2, '0');
  }

  function control(row, label, run, disabled = false) {
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = label;
    button.disabled = disabled;
    button.onclick = run;
    row.append(button);
    return button;
  }

  function render(data) {
    state = data;
    document.dispatchEvent(new CustomEvent('queue-state', {detail:data}));
    autofill.checked = data.autofill;
    const plan = data.transition;
    planned.textContent = plan ? [
      plan.technique,
      'Outgoing cue ' + timestamp(plan.outgoing_cue),
      'Incoming cue ' + timestamp(plan.cue),
      'Fade ' + Math.max(0, plan.fade).toFixed(1) + ' s',
      data.locked ? 'Locked' : ''
    ].filter(Boolean).join(' · ') : '';
    const next = JSON.stringify([data.revision, data.items, data.suggestions, data.next_id, data.active?.id]);
    if (signature === next) return;
    signature = next;
    function renderList(id, tracks, suggested) {
      const list = $(id);
      list.replaceChildren();
      if (!tracks.length) {
        const empty = document.createElement('li');
        empty.textContent = suggested ? 'No suggestions match the current playlist.' :
          'Add tracks from the library or let Auto DJ choose.';
        list.append(empty);
      }
      tracks.forEach((track, index) => {
        const row = document.createElement('li');
        const info = document.createElement('strong');
        info.textContent = [name(track.name), track.bpm?.toFixed(1), track.musical_key].filter(Boolean).join(' · ');
        row.append(info);
        const controls = document.createElement('div');
        controls.className = 'queue-actions';
        row.append(controls);
        if (suggested) {
          control(controls, 'Play Next', () => change('next', track.id), !!data.locked);
          control(controls, 'Add to queue', () => change('append', track.id));
        } else {
          control(controls, 'Move up', () => change('move', track.id, {index:index - 1}), index === 0 || index === 1 && !!data.locked);
          control(controls, 'Move down', () => change('move', track.id, {index:index + 1}), index === tracks.length - 1 || track.id === data.locked);
          control(controls, 'Remove', () => change('remove', track.id), track.id === data.locked);
        }
        control(controls, 'Preview', () => preview(track.id), !data.active?.duration || track.id === data.active.id);
        if (track.id === data.locked) control(controls, 'Unlock', () => change('unlock'));
        else if (track.id === data.next_id) control(controls, 'Lock transition', () => change('lock', track.id));
        list.append(row);
      });
    }
    renderList('queue-items', data.items, false);
    renderList('queue-suggestions', data.suggestions, true);
  }

  async function loadQueue() {
    if (pending) return;
    try {
      const response = await fetch('/station/queue');
      if (response.ok && !pending) {
        const data = await response.json();
        if (!state || data.revision >= state.revision) render(data);
      }
    } catch {
      // Keep the last visible queue while the service reconnects.
    }
  }

  async function change(action, track, options = {}) {
    if (pending) return;
    if (!state) await loadQueue();
    if (!state || pending) return;
    pending = true;
    try {
      const response = await fetch('/station/queue', {
        method:'PUT', headers:{'Content-Type':'application/json'},
        body:JSON.stringify({revision:state.revision, action, track, ...options})
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || 'Unable to update the queue.');
      render(data);
      message.textContent = action === 'next' ? 'Track set to play next.' : 'Live Queue updated.';
    } catch (error) {
      message.textContent = error.message;
    } finally {
      pending = false;
      loadQueue();
    }
  }

  async function preview(id) {
    const track = state?.active;
    if (!track || track.position >= track.duration) return;
    const plannedTrack = id === state.next_id ? state.transition : null;
    const params = new URLSearchParams({
      position:Math.max(track.position, plannedTrack?.outgoing_cue || 0),
      duration:track.duration, profile:state.profile, rate:track.rate || 1, creative:state.creative
    });
    message.textContent = 'Preparing transition preview…';
    try {
      const url = '/tracks/' + encodeURIComponent(track.id) + '/transition-preview/' + encodeURIComponent(id);
      const response = await fetch(url + '?' + params);
      if (!response.ok) throw new Error((await response.json()).detail || 'Preview unavailable.');
      const audio = await response.blob();
      player.pause();
      if (source) URL.revokeObjectURL(source);
      source = URL.createObjectURL(audio);
      player.src = source;
      player.hidden = false;
      $('queue-headphone-preview').hidden = false;
      message.textContent = 'Preview ready. Choose headphones to keep listening to the live mix.';
    } catch (error) {
      message.textContent = error.message;
    }
  }

  $('queue-headphone-preview').addEventListener('click', () => {
    if (source && window.mixmasterHeadphones) {
      player.pause();
      window.mixmasterHeadphones.audition(source, 0, 'transition preview', message);
    }
  });
  player.addEventListener('play', () => {
    $('radio').pause();
    a.forEach(deck => deck.pause());
  });
  $('radio').addEventListener('play', () => player.pause());
  autofill.addEventListener('change', () => change('autofill', undefined, {enabled:autofill.checked}));
  document.addEventListener('queue-track', event => change(event.detail.action, event.detail.id));
  window.mixmasterQueue = {change, refresh:loadQueue};
  loadQueue();
  setInterval(loadQueue, 2500);
})();
