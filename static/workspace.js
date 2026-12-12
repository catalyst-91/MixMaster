(() => {
  const nav = [...document.querySelectorAll('[data-page]')];
  for (const [id, destination] of [
    ['apple-panel', '.browser-sidebar'],
    ['live-queue', '.performance-sidebar'],
    ['live-station', '.browser-sidebar'],
    ['headphone-monitoring', '.performance-sidebar']
  ]) {
    document.querySelector(destination).append($(id));
  }
  function showPage(page) {
    for (const tab of nav) {
      if (tab.dataset.page === page) tab.setAttribute('aria-current', 'page');
      else tab.removeAttribute('aria-current');
    }
    for (const panel of document.querySelectorAll('[data-view]')) {
      panel.hidden = !panel.dataset.view.split(' ').includes(page) ||
        Boolean(panel.dataset.source && panel.dataset.source !== document.body.dataset.source);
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
  async function listen() {
    a.forEach(deck => deck.pause());
    radio.src = '/station/listen?quality=' + quality.value;
    try {
      await radio.play();
      return true;
    } catch {
      $('stationState').textContent = 'Click Listen live to enable sound in this browser.';
      return false;
    }
  }
  $('listen-live').addEventListener('click', listen);
  const automix = $('automix-start');
  const automixStatus = $('automix-status');
  automix.addEventListener('click', async () => {
    automix.disabled = true;
    automixStatus.textContent = 'Starting AutoMix…';
    try {
      const response = await fetch('/station/automix', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({profile: $('profile').value, creative: $('creative').checked})
      });
      if (!response.ok) {
        const error = await response.json().catch(() => ({}));
        throw new Error(error.detail || 'Could not start AutoMix.');
      }
      $('console-radio').click();
      const monitoring = !radio.paused || await listen();
      automixStatus.textContent = monitoring ?
        'Main Radio · Local monitor on' : 'Main Radio started. Select Listen live for local audio.';
    } catch (error) {
      automixStatus.textContent = error.message;
    } finally {
      automix.disabled = false;
    }
  });
  radio.addEventListener('pause', () => {
    if (automixStatus.textContent === 'Main Radio · Local monitor on') {
      automixStatus.textContent = 'Local monitor off';
    }
  });

  $('stop-live').addEventListener('click', () => radio.pause());
  quality.addEventListener('change', () => {
    localStorage.setItem('mixmaster-stream-quality', quality.value);
    if (!radio.paused) listen();
  });
  radio.addEventListener('error', () => {
    if (quality.value === 'flac') {
      quality.value = 'mp3';
      localStorage.setItem('mixmaster-stream-quality', 'mp3');
      listen();
    }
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
