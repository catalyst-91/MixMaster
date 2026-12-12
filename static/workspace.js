(() => {
  const nav = [...document.querySelectorAll('[data-page]')];
  function showPage(page) {
    for (const tab of nav) {
      if (tab.dataset.page === page) tab.setAttribute('aria-current', 'page');
      else tab.removeAttribute('aria-current');
    }
    for (const panel of document.querySelectorAll('[data-view]')) {
      panel.hidden = !panel.dataset.view.split(' ').includes(page);
    }
    if (page !== 'studio' && document.body.classList.contains('performance-only')) {
      $('mobile-performance').click();
    }
    if (page === 'settings') loadWatchedFolders();
  }
  for (const tab of nav) tab.addEventListener('click', () => showPage(tab.dataset.page));

  const radio = $('radio');
  const quality = $('stream-quality');
  const preferred = localStorage.getItem('mixmaster-stream-quality');
  if (preferred === 'flac' && radio.canPlayType('audio/flac')) quality.value = preferred;
  if (!radio.canPlayType('audio/flac')) quality.querySelector('[value=flac]').disabled = true;
  let station;
  const widgets = [0, 1].map(index => {
    const section = $('live-deck-' + index);
    const platter = document.createElement('div');
    platter.className = 'platter';
    platter.setAttribute('aria-hidden', 'true');
    const summary = document.createElement('div');
    const role = document.createElement('small');
    const name = document.createElement('strong');
    const detail = document.createElement('span');
    const progress = document.createElement('progress');
    progress.setAttribute('aria-label', 'Deck ' + (index ? 'B' : 'A') + ' progress');
    summary.append(role, name, detail, progress);
    section.append(platter, summary);
    return {section, role, name, detail, progress};
  });

  function displayName(name) {
    try { return decodeURIComponent(name); } catch { return name; }
  }
  function clock(seconds) {
    const whole = Math.floor(seconds || 0);
    return Math.floor(whole / 60) + ':' + String(whole % 60).padStart(2, '0');
  }
  function renderDecks() {
    const live = !radio.paused && station?.running && station.decks?.some(Boolean);
    widgets.forEach(({section, role, name, detail, progress}, index) => {
      const track = live ? station.decks[index] : null;
      section.hidden = !live;
      section.closest('.deck').toggleAttribute('data-live', Boolean(live));
      section.dataset.state = track?.state || 'empty';
      role.textContent = {playing:'On air', queued:'Cued', mixing:'In the mix'}[track?.state] || 'Standby';
      name.textContent = track ? displayName(track.name) : 'Waiting for next track';
      detail.textContent = track ? [clock(track.position), Number.isFinite(track.bpm) ? track.bpm.toFixed(1) + ' BPM' : '', track.key].filter(Boolean).join(' · ') : '';
      progress.hidden = !(track?.duration > 0);
      progress.max = track?.duration || 1;
      progress.value = Math.min(track?.position || 0, progress.max);
    });
  }
  async function listen() {
    a.forEach(deck => deck.pause());
    radio.src = '/station/listen?quality=' + quality.value;
    try {
      await radio.play();
    } catch {
      $('stationState').textContent = 'Click Listen live to enable sound in this browser.';
    }
    renderDecks();
  }
  $('listen-live').addEventListener('click', listen);
  $('stop-live').addEventListener('click', () => radio.pause());
  quality.addEventListener('change', () => {
    localStorage.setItem('mixmaster-stream-quality', quality.value);
    if (!radio.paused) listen();
  });
  radio.addEventListener('play', renderDecks);
  radio.addEventListener('pause', renderDecks);
  radio.addEventListener('error', () => {
    if (quality.value === 'flac') {
      quality.value = 'mp3';
      localStorage.setItem('mixmaster-stream-quality', 'mp3');
      listen();
    }
  });
  document.addEventListener('station-state', event => {
    station = event.detail;
    renderDecks();
  });

  async function folderRequest(method = 'GET', folder) {
    let url = '/settings/watched-folders';
    const options = {method};
    if (method === 'DELETE') url += '?' + new URLSearchParams({path:folder.path});
    if (method === 'PUT') {
      options.headers = {'Content-Type':'application/json'};
      options.body = JSON.stringify(folder);
    }
    const response = await fetch(url, options);
    const result = await response.json();
    if (!response.ok) throw new Error(result.detail || 'Could not update watched folders.');
    return result;
  }
  function showWatchedFolders(data) {
    const list = $('watch-folders');
    list.replaceChildren();
    const inbox = document.createElement('li');
    inbox.textContent = 'Built-in inbox · ' + data.inbox;
    list.append(inbox);
    for (const item of data.folders) {
      const row = document.createElement('li');
      const name = document.createElement('span');
      name.textContent = item.path + ' · ' + (item.enabled ? item.status : 'Paused');
      const toggle = document.createElement('button');
      toggle.textContent = item.enabled ? 'Pause' : 'Resume';
      const remove = document.createElement('button');
      remove.textContent = 'Remove';
      toggle.onclick = () => changeFolders('PUT', {path:item.path, enabled:!item.enabled});
      remove.onclick = () => changeFolders('DELETE', item);
      row.append(name, toggle, remove);
      list.append(row);
    }
  }
  async function changeFolders(method, folder) {
    try {
      showWatchedFolders(await folderRequest(method, folder));
      $('watch-status').textContent = method === 'GET' ? '' : 'Watched folders updated.';
      return true;
    } catch (error) {
      $('watch-status').textContent = error.message;
      return false;
    }
  }
  function loadWatchedFolders() { return changeFolders('GET'); }
  $('watch-form').addEventListener('submit', async event => {
    event.preventDefault();
    const path = $('watch-path');
    if (await changeFolders('PUT', {path:path.value.trim()})) path.value = '';
  });
})();
