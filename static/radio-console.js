(() => {
  const radio = $('radio');
  const consoleBox = $('dj-console');
  const monitor = $('console-monitor');
  const skip = $('console-skip');
  const labels = {playing:'On air', queued:'Cued', mixing:'In the mix', waiting:'Waiting'};
  const palette = ['#55dada','#d1fa9a','#94b0ff'];
  const moving = track => track?.state === 'playing' || track?.state === 'mixing';
  let mode = 'radio', state, received = 0, frame = null;
  const widgets = [0,1].map(index => {
    const shell = $('live-deck-' + index);
    const label = document.createElement('small');
    const title = document.createElement('strong');
    const info = document.createElement('span');
    const clock = document.createElement('output');
    const platter = document.createElement('div');
    platter.className = 'platter';
    platter.setAttribute('aria-hidden','true');
    const cue = document.createElement('button');
    cue.type = 'button';
    cue.textContent = 'Headphone cue';
    cue.onclick = () => {
      const button = $(index ? 'cue-deck-b' : 'cue-deck-a');
      if (button.disabled) $('console-status').textContent = 'Choose a separate headphone output in Settings.';
      else button.click();
    };
    const details = document.createElement('div');
    details.className = 'radio-deck-details';
    details.append(label,title,info,clock,cue);
    shell.append(platter,details);
    return {shell,label,title,info,clock,cue,canvas:$('radio-wave-'+index),wave:null,key:null,request:null};
  });
  const fmt = value => {
    if (!Number.isFinite(value)) return '–:––';
    const whole = Math.max(0,Math.floor(value));
    return Math.floor(whole/60) + ':' + String(whole%60).padStart(2,'0');
  };

  function clean(value) {
    try { return decodeURIComponent(value); } catch { return value; }
  }
  function setMode(next) {
    mode = next;
    const live = next === 'radio';
    $('console-radio').setAttribute('aria-pressed', String(live));
    $('console-manual').setAttribute('aria-pressed', String(!live));
    $('console-waves').hidden = !live;
    $('radio-mixer').hidden = !live;
    consoleBox.toggleAttribute('data-radio',live);
    widgets.forEach(({shell}) => {
      shell.hidden = !live;
      shell.closest('.deck').toggleAttribute('data-live',live);
    });
    schedule();
  }
  window.mixmasterConsole = {manual:()=>setMode('manual'),isRadio:()=>mode==='radio'};
  $('console-radio').onclick = () => setMode('radio');
  $('console-manual').onclick = () => setMode('manual');
  monitor.onclick = () => radio.paused ? $('listen-live').click() : radio.pause();
  skip.onclick = async () => {
    try {
      const response = await fetch('/station/skip?quick=true',{method:'POST'});
      if (!response.ok) throw Error((await response.json()).detail || 'Unable to mix next.');
      $('console-status').textContent = 'Mix requested.';
    } catch (error) { $('console-status').textContent = error.message; }
  };
  radio.addEventListener('play', () => { setMode('radio'); monitor.textContent = 'Stop monitoring'; });
  radio.addEventListener('pause', () => { monitor.textContent = 'Listen live'; });

  async function waveform(widget, track, seconds) {
    const start = Math.max(0, Math.floor(seconds / 8) * 8 - 4);
    const key = track.id + ':' + start;
    if (widget.key === key) return;
    widget.key = key;
    const analysed = rows.find(item => item.id === track.id);
    let beats = [];
    try { beats = JSON.parse(analysed?.beats || '[]'); } catch {}
    widget.grid = {id:track.id, beats, downbeat:analysed?.downbeat_index ?? 0};
    widget.request?.abort();
    const request = new AbortController();
    widget.request = request;
    try {
      const response = await fetch('/tracks/'+encodeURIComponent(track.id)+'/waveform-window?start='+start+'&seconds=24',{signal:request.signal});
      if (!response.ok) throw Error();
      const data = await response.json();
      if (!request.signal.aborted) widget.wave = {...data,id:track.id};
    } catch {
      // The live station can continue while a waveform is unavailable.
    }
  }

  function paint(widget, track, elapsed) {
    const {canvas,wave} = widget;
    const ctx = canvas.getContext('2d');
    const w=canvas.width,h=canvas.height, span=12, left=elapsed-span/2;
    ctx.fillStyle='#0a141c';
    ctx.fillRect(0,0,w,h);
    if (!track) return;
    const x = value => (value-left)*w/span;
    if (widget.grid?.id === track.id) {
      const {beats,downbeat} = widget.grid;
      for (let index=0; index<beats.length; index++) {
        const beat=beats[index];
        if (beat<left) continue;
        if (beat>left+span) break;
        ctx.fillStyle = index%4===downbeat ? '#48616c' : '#263843';
        ctx.fillRect(x(beat),0,1,h);
      }
    }
    if (wave?.id === track.id) {
      const extent = Math.min(wave.seconds, Number.isFinite(track.duration) ? Math.max(0,track.duration-wave.start) : wave.seconds);
      wave.bands.forEach((band,k) => {
        ctx.fillStyle=palette[k];
        const step=extent/band.length;
        for(let i=0;i<band.length;i++){
          const at=wave.start+i*step;
          if(at<left-step||at>left+span)continue;
          const height=Math.max(1,Math.min(28,band[i]*110));
          ctx.fillRect(x(at),(k+.5)*h/3-height/2,Math.max(1,step*w/span),height);
        }
      });
    }
    ctx.fillStyle='#ecf9ff';
    ctx.fillRect(w/2-1,0,2,h);
  }

  function render(now) {
    frame=null;
    if (mode !== 'radio') return;
    const live = state?.running;
    widgets.forEach((widget,index) => {
      const track = live ? state.decks?.[index] : null;
      const lift = moving(track) ? Math.min(2.1,(now-received)/1000)*(track.rate || 1) : 0;
      const position = track ? Math.min(track.duration ?? Infinity,track.position+lift) : 0;
      widget.shell.dataset.state=track?.state || 'empty';
      widget.label.textContent=labels[track?.state] || 'Standby';
      widget.title.textContent=track ? clean(track.name) : (live ? 'Waiting for a track' : 'Radio stopped');
      widget.info.textContent=track ? [track.artist,track.remix,Number.isFinite(track.bpm) ? track.bpm.toFixed(1)+' BPM' : '',track.key].filter(Boolean).join(' · ') : '';
      widget.clock.textContent=track ? fmt(position)+' elapsed · '+fmt(track.duration-position)+' left' : '';
      widget.cue.disabled=!track;
      if (track) waveform(widget,track,position);
      paint(widget,track,position);
    });
    if (state?.decks?.some(moving)) schedule();
  }

  function schedule() {
    if (frame === null) frame=requestAnimationFrame(render);
  }
  document.addEventListener('station-state', ({detail}) => {
    state=detail;
    received=performance.now();
    const peaks=state.levels?.peaks || [0,0];
    $('console-left').value=Math.min(1,peaks[0]);
    $('console-right').value=Math.min(1,peaks[1]);
    $('console-transition').textContent=state.transition?.technique || (state.running?'Waiting for the next mix':'Station offline');
    skip.disabled=!state.running || !state.next;
    schedule();
  });
  skip.disabled=true;
  setMode('radio');
})();
