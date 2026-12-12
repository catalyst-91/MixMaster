(() => {
  function dbfs(level) { return level > 0 ? 20 * Math.log10(level) : -Infinity; }
  function create(container) {
    container.classList.add('level-pair');
    const channels = ['L','R'].map(label => {
      const row = document.createElement('div');
      row.className = 'level-channel';
      const caption = document.createElement('span');
      caption.textContent = label;
      const bar = document.createElement('meter');
      bar.min = -60;
      bar.max = 0;
      bar.low = -18;
      bar.high = -3;
      bar.optimum = -12;
      bar.value = -60;
      bar.setAttribute('aria-label', label + ' channel peak in dBFS');
      const value = document.createElement('span');
      value.className = 'level-value';
      value.textContent = '−∞ dBFS';
      const clip = document.createElement('span');
      clip.className = 'clip-indicator';
      clip.textContent = 'CLIP';
      row.append(caption, bar, value, clip);
      container.append(row);
      return {bar, value, clip, hold:0};
    });
    return (levels = [0,0], clipped = [false,false]) => {
      const now = performance.now();
      channels.forEach(({bar, value, clip}, i) => {
        const level = dbfs(levels[i]);
        bar.value = Math.max(-60, Math.min(0, level));
        const text = level < -60 ? '−∞ dBFS' : level.toFixed(1) + ' dBFS';
        if (value.textContent !== text) value.textContent = text;
        if (clipped[i]) channels[i].hold = now + 1500;
        clip.classList.toggle('active', channels[i].hold > now);
      });
    };
  }
  window.mixmasterMeters = {create};
  const stationMeter = create($('station-meter'));
  const gain = $('station-master-gain');
  const limiter = $('station-limiter');
  const display = $('station-master-value');
  const status = $('station-limiter-status');
  const api = '/station/audio-settings';
  let saved, pending;
  function displaySaved(data) {
    saved = data;
    gain.value = data.gain_db;
    gain.dispatchEvent(new Event('mixmaster-control-sync'));
    display.textContent = data.gain_db + ' dB';
    limiter.checked = data.limiter;
  }
  gain.oninput = () => { display.textContent = gain.value + ' dB'; };
  async function update() {
    if (pending) return;
    pending = true;
    gain.disabled = limiter.disabled = true;
    try {
      const response = await fetch(api, {method:'PUT', headers:{'Content-Type':'application/json'},
        body:JSON.stringify({gain_db:Number(gain.value), limiter:limiter.checked})});
      if (!response.ok) throw new Error('Could not save station audio settings.');
      displaySaved(await response.json());
      status.textContent = '';
    } catch (error) {
      if (saved) displaySaved(saved);
      status.textContent = error.message;
    } finally {
      pending = false;
      gain.disabled = limiter.disabled = false;
    }
  }
  gain.onchange = limiter.onchange = update;
  fetch(api).then(response => {
    if (response.ok) return response.json();
    throw Error('Unable to load station audio settings.');
  }).then(data => { if (!pending) displaySaved(data); }).catch(error => { status.textContent = error.message; });
  document.addEventListener('station-state', ({detail}) => {
    const levels = detail.levels || {};
    stationMeter(levels.peaks, levels.clipped);
    if (Number.isFinite(levels.limit_db) && levels.limit_db >= .1) {
      status.textContent = 'Limiter reduction · ' + levels.limit_db.toFixed(1) + ' dB';
    } else if (status.textContent.startsWith('Limiter reduction')) {
      status.textContent = '';
    }
  });
})();
