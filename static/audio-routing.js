(() => {
  const media = navigator.mediaDevices;
  const cuePlayer = $('headphone-player');
  const cueState = $('headphone-state');
  const outputState = $('output-state');
  const route = {
    master: $('output-master'),
    headphones: $('output-headphones'),
    stream: $('output-stream')
  };
  const supportsRouting = typeof cuePlayer.setSinkId === 'function' && Boolean(media);
  const streamPlayers = [$('radio'), $('channelAudio')];
  const storageKey = 'mixmaster-audio-output';
  const known = new Map();
  let outputs = {master:'',headphones:'',stream:''};
  let station;
  let cueGeneration = 0;
  let routeChange = Promise.resolve();
  try {
    const saved = JSON.parse(localStorage.getItem(storageKey) || '{}');
    for (const role of Object.keys(outputs)) {
      if (typeof saved[role] === 'string') outputs[role] = saved[role];
    }
  } catch {
    // Ignore an unreadable browser preference.
  }
  if (!supportsRouting) outputs = {master:'',headphones:'',stream:''};

  function stopCue() {
    cueGeneration++;
    cuePlayer.pause();
    cuePlayer.removeAttribute('src');
    cuePlayer.load();
    $('stop-headphone-cue').disabled = true;
  }

  function samePhysicalOutput(primary, headphones) {
    const device = known.get(primary || 'default');
    const cue = known.get(headphones);
    if (!primary && !device) return true;
    if (primary === headphones || device?.deviceId === headphones) return true;
    if (!primary && (!device?.groupId || !cue?.groupId)) return true;
    return Boolean(device?.groupId && cue?.groupId && device.groupId === cue.groupId);
  }

  function checkCueOutput() {
    const id = outputs.headphones;
    if (!supportsRouting || !id || !known.has(id)) throw new Error('Choose a headphone output in Settings first.');
    if (samePhysicalOutput(outputs.master, id) || samePhysicalOutput(outputs.stream, id)) {
      throw new Error('Choose a headphone device separate from both Master and Stream.');
    }
    return id;
  }

  function updateCueControls() {
    let reason = '';
    try { checkCueOutput(); } catch (error) { reason = error.message; }
    $('cue-deck-a').disabled = $('cue-deck-b').disabled = Boolean(reason);
    if (reason) {
      stopCue();
      cueState.textContent = reason;
    } else if (cuePlayer.paused) {
      cueState.textContent = 'Headphone output ready.';
    }
  }

  function listDevices() {
    for (const [role, select] of Object.entries(route)) {
      const title = role === 'headphones' ? 'Select a headphone output' : 'System default';
      const options = [new Option(title, '')];
      let index = 0;
      for (const device of known.values()) {
        if (!device.deviceId || device.deviceId === 'default' || device.deviceId === 'communications') continue;
        options.push(new Option(device.label || 'Audio output ' + (++index), device.deviceId));
      }
      if (outputs[role] && !known.has(outputs[role])) {
        const unavailable = new Option('Previously selected output unavailable', outputs[role]);
        unavailable.disabled = true;
        options.push(unavailable);
      }
      select.replaceChildren(...options);
      select.value = outputs[role];
      select.disabled = !supportsRouting;
    }
    updateCueControls();
  }

  async function refreshDevices() {
    if (!supportsRouting) {
      outputState.textContent = 'This browser uses the system output. Choose a browser that exposes separate audio outputs for private cueing.';
      listDevices();
      return;
    }
    try {
      const devices = await media.enumerateDevices();
      known.clear();
      for (const device of devices.filter(item => item.kind === 'audiooutput')) known.set(device.deviceId, device);
      const missing = ['master','stream'].filter(role => outputs[role] && !known.has(outputs[role]));
      if (missing.includes('master')) {
        routeStatus.master = false;
        a.forEach(deck => deck.pause());
        $('master-monitor').pause();
      }
      if (missing.includes('stream')) {
        routeStatus.stream = false;
        streamPlayers.forEach(player => player.pause());
      }
      outputState.textContent = missing.length ? 'Reconnect the selected output or choose another device.' :
        ![...known.keys()].some(id => id && id !== 'default' && id !== 'communications') ?
          'Connect a separate audio device and refresh the list.' : '';
    } catch {
      outputState.textContent = 'Could not list audio outputs. Check browser permissions and refresh.';
    }
    listDevices();
  }

  const routeStatus = {master:false, stream:false};
  async function applyOutput(role, id) {
    if (!supportsRouting) return;
    if (role === 'master') await window.mixmasterMixer.setOutput(id);
    if (role === 'stream') await Promise.all(streamPlayers.map(player => player.setSinkId(id)));
    if (role === 'headphones' && id) await cuePlayer.setSinkId(id);
    if (role !== 'headphones') routeStatus[role] = true;
  }

  function saveOutput(role, id) {
    stopCue();
    routeChange = routeChange.catch(() => {}).then(async () => {
      try {
        await applyOutput(role, id);
        outputs[role] = id;
        localStorage.setItem(storageKey, JSON.stringify(outputs));
        outputState.textContent = 'Audio output saved.';
      } catch (error) {
        if (role !== 'headphones') {
          routeStatus[role] = false;
          const affected = role === 'master' ? [...a, $('master-monitor')] : streamPlayers;
          affected.forEach(player => player.pause());
          try { await applyOutput(role, outputs[role]); } catch {
            // The selected sink may have disconnected. Keep its players paused.
          }
        }
        outputState.textContent = error.message || 'Could not change the output.';
      }
      listDevices();
    });
  }

  function afterMetadata(player, promise) {
    return new Promise((resolve, reject) => {
      const complete = () => { cleanup(); resolve(); };
      const fail = () => { cleanup(); reject(new Error('Could not load this track for cueing.')); };
      const cleanup = () => {
        clearTimeout(timer);
        player.removeEventListener('loadedmetadata', complete);
        player.removeEventListener('error', fail);
        player.removeEventListener('abort', fail);
      };
      const timer = setTimeout(fail, 8000);
      player.addEventListener('loadedmetadata', complete, {once:true});
      player.addEventListener('error', fail, {once:true});
      player.addEventListener('abort', fail, {once:true});
      promise.catch(fail);
      if (player.readyState >= 1) complete();
    });
  }

  async function audition(url, position, label, feedback = cueState) {
    stopCue();
    const generation = cueGeneration;
    try {
      await routeChange;
      const id = checkCueOutput();
      await cuePlayer.setSinkId(id);
      if (generation !== cueGeneration) return;
      cuePlayer.volume = Number($('headphone-level').value);
      // Seek while muted to avoid auditioning the start before the cue point.
      cuePlayer.muted = true;
      cuePlayer.src = url;
      const playing = cuePlayer.play();
      await afterMetadata(cuePlayer, playing);
      if (generation !== cueGeneration) return;
      const end = Number.isFinite(cuePlayer.duration) ? Math.max(0, cuePlayer.duration - .05) : position;
      cuePlayer.currentTime = Math.max(0, Math.min(position || 0, end));
      await playing;
      if (generation !== cueGeneration) return;
      cuePlayer.muted = false;
      $('stop-headphone-cue').disabled = false;
      cueState.textContent = 'Cueing ' + label;
      feedback.textContent = 'Cueing ' + label;
    } catch (error) {
      if (generation !== cueGeneration) return;
      stopCue();
      cueState.textContent = error.message || 'Headphone playback could not start.';
      feedback.textContent = cueState.textContent;
    }
  }

  function cueDeck(index) {
    const live = station?.running && station.decks?.some(Boolean) && !$('radio').paused;
    const track = live ? station.decks[index] : loaded[index];
    if (!track) {
      cueState.textContent = 'Load a track on Deck ' + (index ? 'B' : 'A') + ' first.';
      return;
    }
    const position = live ? track.position : a[index].currentTime;
    audition('/audio/' + encodeURIComponent(track.id), position, 'Deck ' + (index ? 'B' : 'A'));
  }

  $('cue-deck-a').onclick = () => cueDeck(0);
  $('cue-deck-b').onclick = () => cueDeck(1);
  $('stop-headphone-cue').onclick = () => { stopCue(); updateCueControls(); };
  $('open-output-settings').onclick = () => document.querySelector('[data-page=settings]').click();
  $('refresh-outputs').onclick = refreshDevices;
  $('headphone-level').oninput = event => { cuePlayer.volume = Number(event.target.value); };
  $('headphone-player').addEventListener('ended', () => { stopCue(); updateCueControls(); });
  document.addEventListener('station-state', event => { station = event.detail; });
  for (const [role, select] of Object.entries(route)) select.onchange = () => saveOutput(role, select.value);
  media?.addEventListener?.('devicechange', () => { stopCue(); refreshDevices(); });

  const authorize = $('authorize-output');
  if (supportsRouting && typeof media.selectAudioOutput === 'function') {
    authorize.hidden = false;
    authorize.onclick = async () => {
      try {
        const device = await media.selectAudioOutput();
        await refreshDevices();
        known.set(device.deviceId, device);
        listDevices();
      } catch {
        outputState.textContent = 'No audio device was selected.';
      }
    };
  }

  for (const [role, players] of [['master', a], ['stream', streamPlayers]]) {
    for (const player of players) player.addEventListener('play', () => {
      if (outputs[role] && !routeStatus[role]) {
        player.pause();
        outputState.textContent = 'Reconnect the selected output or choose another device.';
      }
    });
  }
  window.mixmasterHeadphones = {
    audition(url, position, label, feedback) { return audition(url, position, label, feedback); }
  };
  stopCue();
  refreshDevices().then(async () => {
    for (const role of ['master','stream']) {
      if (!outputs[role] || !known.has(outputs[role])) continue;
      try { await applyOutput(role, outputs[role]); }
      catch { outputState.textContent = 'Select the output again to enable this browser to use it.'; }
    }
  });
})();
