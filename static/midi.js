(() => {
  const device = $('midi-device'), action = $('midi-action'), status = $('midi-status');
  const mappings = $('midi-mappings');
  let access, learning = false, saved = {}, input;
  try { saved = JSON.parse(localStorage.getItem('mixmaster-midi-v1') || '{}'); } catch {}
  const actions = new Map();
  function slider(label, value) {
    const node = [...document.querySelectorAll('input[type=range]')].find(el => el.getAttribute('aria-label') === label);
    if (!node) return;
    node.value = Number(node.min) + (Number(node.max) - Number(node.min)) * value / 127;
    node.dispatchEvent(new Event('input', {bubbles:true}));
  }

  const loops = [null, null];
  a.forEach((deck, index) => {
    const name = index ? 'B' : 'A';
    const prefix = 'Deck ' + name + ' ';
    actions.set(prefix+'Play / pause', {kind:'button', run:() => {
      if (!loaded[index] || busy) return;
      if (deck.paused) {
        $('radio').pause();
        window.mixmasterMixer?.start();
        deck.play().catch(error => {status.textContent=error.message;});
      } else deck.pause();
    }});
    actions.set(prefix+'Cue', {kind:'button',run:() => $('cue-deck-'+name.toLowerCase()).click()});
    actions.set(prefix+'Four-beat loop', {kind:'button',run:() => {
      if (loops[index]) {loops[index]=null; return;}
      if (!loaded[index]?.bpm || !Number.isFinite(deck.duration)) return;
      const points = JSON.parse(loaded[index].beats || '[]');
      const from = points.filter(value=>value<=deck.currentTime).at(-1) ?? deck.currentTime;
      const to = Math.min(deck.duration, from+240/loaded[index].bpm);
      if (to-from >= .1) loops[index]={from,to};
    }});
    deck.addEventListener('timeupdate', () => {
      const loop=loops[index];
      if (loop && deck.currentTime >= loop.to) deck.currentTime=loop.from;
    });
    deck.addEventListener('loadstart', () => {loops[index]=null;});
    for (const band of ['Low','Mid','High']) actions.set(prefix+band+' EQ', {
      kind:'knob',run:value=>{const element=deck.closest('.deck').querySelector('[aria-label="'+band+' EQ"]');if(element) {
        element.value=Number(element.min)+(Number(element.max)-Number(element.min))*value/127;
        element.dispatchEvent(new Event('input',{bubbles:true}));
      }}
    });
    actions.set(prefix+'trim',{kind:'knob',run:value=>slider(prefix+'trim',value)});
  });
  actions.set('Crossfader',{kind:'knob',run:value=>slider('Crossfader',value)});
  action.replaceChildren(...Array.from(actions.keys(), label=>new Option(label,label)));

  const profileKey = port => (port.manufacturer || '')+' · '+(port.name || port.id);
  function profile(){return input ? (saved[profileKey(input)] ||= {}) : {};}
  function display(){
    mappings.replaceChildren();
    for (const [key,name] of Object.entries(profile())) {
      const row=document.createElement('li');
      row.textContent=name+' · '+key;
      mappings.append(row);
    }
  }
  function save(){localStorage.setItem('mixmaster-midi-v1',JSON.stringify(saved));display();}
  function message(event){
    const [statusByte,number,value]=event.data;
    const kind=statusByte & 240;
    if (![144,176].includes(kind) || (kind===144 && !value)) return;
    const key=(kind===144?'Note ':'CC ')+number+' / channel '+((statusByte&15)+1);
    const selected=actions.get(action.value);
    if (learning) {
      if ((selected.kind==='knob' && kind!==176) || (!value && selected.kind==='button')) return;
      for (const [old,name] of Object.entries(profile())) if(name===action.value) delete profile()[old];
      profile()[key]=action.value;
      learning=false;
      status.textContent='Mapped '+action.value+' to '+key;
      save();
      return;
    }
    const assigned=actions.get(profile()[key]);
    if (assigned && (assigned.kind==='knob' || value>=64)) assigned.run(value);
  }
  function switchInput(){
    if(input) input.onmidimessage=null;
    input=access?.inputs.get(device.value);
    learning=false;
    if(input) input.onmidimessage=message;
    status.textContent=input?'Connected · '+(input.name||'MIDI input'):'Connect a MIDI controller.';
    display();
  }
  function list(){
    const previous=device.value;
    const ports=Array.from(access.inputs.values()).filter(port=>port.state==='connected');
    device.replaceChildren(...ports.map(port=>new Option(port.name||port.id,port.id)));
    if(ports.some(port=>port.id===previous)) device.value=previous;
    switchInput();
  }
  $('midi-connect').onclick=async ()=>{
    if(!navigator.requestMIDIAccess){status.textContent='This browser does not expose MIDI. Use a Web MIDI browser on localhost or HTTPS.';return;}
    try {access=await navigator.requestMIDIAccess({sysex:false});access.onstatechange=list;list();}
    catch(error){status.textContent=error.message;}
  };
  device.onchange=switchInput;
  $('midi-learn').onclick=()=>{if(input){learning=true;status.textContent='Move or press a control for '+action.value;}};
  $('midi-clear').onclick=()=>{for(const [key,value] of Object.entries(profile())) if(value===action.value) delete profile()[key];save();};
})();
