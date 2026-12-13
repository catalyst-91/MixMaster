(() => {
  const bank = $('sample-bank');
  const select = $('sample-bank-select');
  const stopAll = $('sample-stop');
  const status = $('sampler-status');
  const defaults = {volume:.65, loop:false, route:'local'};
  let banks = [], selected, voices = [], loading = false, switching = false;

  const storage = new Promise((resolve, reject) => {
    const request = indexedDB.open('MixMasterSampler', 1);
    request.onupgradeneeded = () => request.result.createObjectStore('sampler');
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });

  async function stored(key, value) {
    const db = await storage;
    return new Promise((resolve, reject) => {
      const transaction = db.transaction('sampler', value === undefined ? 'readonly' : 'readwrite');
      const store = transaction.objectStore('sampler');
      const operation = value === undefined ? store.get(key) : store.put(value, key);
      transaction.oncomplete = () => resolve(operation.result);
      transaction.onabort = () => reject(transaction.error);
    });
  }

  function refreshStop() {
    stopAll.disabled = voices.every(voice => !voice.playing());
  }

  async function stopVoices() {
    await Promise.all(voices.map(voice => voice.stop()));
  }

  function report(error) {
    status.textContent = error.message || 'Sampler operation failed.';
  }

  stopAll.onclick = () => stopVoices().catch(report);

  function makePad(index, value, bankId) {
    const key = bankId + ':' + index;
    const settingsKey = key + ':settings';
    let settings = {...defaults, ...value.settings};
    let sample = value.sample;
    let source = sample && URL.createObjectURL(sample);
    let air, pending, timer;
    const player = new Audio();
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
    const label = document.createElement('span');
    pad.append(number, icon, label);
    const details = document.createElement('details');
    details.className = 'sampler-settings';
    const summary = document.createElement('summary');
    summary.textContent = 'Pad settings';
    details.append(summary);

    function setting(caption, input) {
      const field = document.createElement('label');
      field.append(caption + ' ', input);
      details.append(field);
      return input;
    }
    const volume = setting('Volume', document.createElement('input'));
    Object.assign(volume, {type:'range', min:0, max:1, step:.01, value:settings.volume});
    const mode = setting('Playback', document.createElement('select'));
    mode.replaceChildren(new Option('One-shot','false'), new Option('Loop','true'));
    mode.value = String(settings.loop);
    const route = setting('Output', document.createElement('select'));
    route.replaceChildren(new Option('Local','local'), new Option('Main Radio','air'));
    route.value = settings.route;
    const replace = document.createElement('button');
    replace.type = 'button';
    replace.textContent = 'Replace sample';
    replace.onclick = () => file.click();
    details.append(replace);

    const playing = () => !player.paused || Boolean(air || pending);
    function paint() {
      const active = playing();
      pad.setAttribute('aria-pressed', String(active));
      pad.setAttribute('aria-label', 'Pad ' + index + ': ' +
        (sample ? (active ? 'Stop ' : 'Play ') + sample.name : 'Load sample'));
      icon.textContent = active ? '■' : sample ? '▶' : '+';
      label.textContent = sample ? sample.name.replace(/\.[^.]+$/, '') : 'Load sample';
      label.title = sample?.name || '';
      number.textContent = String(index).padStart(2, '0') + (settings.route === 'air' ? ' · AIR' : '');
      details.hidden = !sample;
      refreshStop();
    }

    async function stop() {
      player.pause();
      if (pending) pending.cancelled = true;
      if (air) {
        const response = await fetch('/station/samples/' + air, {method:'DELETE'});
        if (!response.ok) throw new Error('Could not stop the on-air pad.');
        air = undefined;
      }
      clearTimeout(timer);
      paint();
    }

    async function saveSettings() {
      await stop();
      settings = {volume:Number(volume.value), loop:mode.value === 'true', route:route.value};
      await stored(settingsKey, settings);
      paint();
    }
    [volume, mode, route].forEach(control => control.addEventListener('change', () => saveSettings().catch(report)));
    ['play', 'pause', 'ended'].forEach(event => player.addEventListener(event, paint));
    file.addEventListener('change', async () => {
      const replacement = file.files[0];
      file.value = '';
      if (!replacement) return;
      try {
        await stop();
        await stored(key, replacement);
        if (source) URL.revokeObjectURL(source);
        sample = replacement;
        source = URL.createObjectURL(replacement);
        paint();
      } catch (error) { report(error); }
    });
    pad.onclick = async () => {
      try {
        if (switching) return;
        if (!sample) return file.click();
        if (playing()) return await stop();
        status.textContent = '';
        if (settings.route === 'local') {
          player.src = source;
          player.volume = settings.volume;
          player.loop = settings.loop;
          await player.play();
          return;
        }
        const id = crypto.randomUUID();
        const request = {id, cancelled:false};
        pending = request;
        paint();
        try {
          const query = new URLSearchParams({volume:settings.volume, loop:settings.loop});
          const response = await fetch('/station/samples/' + id + '?' + query, {method:'PUT', body:sample});
          const result = await response.json();
          if (!response.ok) throw new Error(result.detail || 'Could not play the on-air pad.');
          air = id;
          if (request.cancelled) return await stop();
          timer = setTimeout(() => { air = undefined; paint(); },
            (settings.loop ? 900 : result.duration) * 1000);
        } finally {
          pending = undefined;
          paint();
        }
      } catch (error) { report(error); }
    };
    slot.append(pad, details, file);
    paint();
    return {
      slot, stop, playing,
      release() { if (source) URL.revokeObjectURL(source); },
      endSession() {
        if (air) fetch('/station/samples/' + air, {method:'DELETE', keepalive:true}).catch(() => {});
        air = undefined;
        clearTimeout(timer);
        if (pending) pending.cancelled = true;
        paint();
      }
    };
  }

  async function openBank(id) {
    if (loading) return;
    loading = switching = true;
    select.disabled = true;
    try {
      await stopVoices();
      const values = await Promise.all(Array.from({length:8}, async (_, i) => {
        const key = id + ':' + (i + 1);
        const [sample, settings] = await Promise.all([stored(key), stored(key + ':settings')]);
        return {sample, settings};
      }));
      await stored('selected', id);
      voices.forEach(voice => voice.release());
      voices = values.map((value, index) => makePad(index + 1, value, id));
      bank.replaceChildren(...voices.map(voice => voice.slot));
      selected = id;
      select.value = id;
      refreshStop();
    } finally {
      loading = switching = false;
      select.disabled = false;
    }
  }

  function showBanks() {
    select.replaceChildren(...banks.map(item => new Option(item.name, item.id)));
    select.value = selected;
  }

  $('sample-bank-add').onclick = async () => {
    const name = prompt('Sampler bank name')?.trim().slice(0, 40);
    if (!name || loading) return;
    try {
      const item = {name, id:crypto.randomUUID()};
      const next = [...banks, item];
      await stored('banks', next);
      banks = next;
      showBanks();
      await openBank(item.id);
    } catch (error) { report(error); }
  };
  $('sample-bank-rename').onclick = async () => {
    const item = banks.find(value => value.id === selected);
    if (!item || loading) return;
    const name = prompt('Sampler bank name', item.name)?.trim().slice(0, 40);
    if (!name) return;
    try {
      const next = banks.map(value => value.id === selected ? {...value, name} : value);
      await stored('banks', next);
      banks = next;
      showBanks();
    } catch (error) { report(error); }
  };
  select.onchange = () => openBank(select.value).catch(error => {select.value = selected; report(error);});
  window.addEventListener('pagehide', () => voices.forEach(voice => voice.endSession()));
  let wasRunning = false;
  document.addEventListener('station-state', ({detail}) => {
    if (wasRunning && !detail.running) voices.forEach(voice => voice.endSession());
    wasRunning = detail.running;
  });

  async function start() {
    banks = await stored('banks') || [{id:'default', name:'Default'}];
    const last = await stored('selected');
    selected = banks.some(item => item.id === last) ? last : banks[0].id;
    showBanks();
    await openBank(selected);
  }
  start().catch(report);
})();
