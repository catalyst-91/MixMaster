(() => {
  const search = $('track-search');
  const status = $('track-state');
  const list = $('library');
  const headings = [...document.querySelectorAll('[data-sort]')];
  let sort = 'name';
  let direction = 1;
  const collections = [...document.querySelectorAll('[data-library-filter]')];
  let rendered = '';
  let queue;
  let tracksById = new Map();
  const dragType = 'application/x-mixmaster-track';
  const pitches = 'C C# D D# E F F# G G# A A# B'.split(' ');

  function wheel(key) {
    const [note, mode] = (key || '').split(':');
    const pitch = pitches.indexOf(note);
    return pitch < 0 || !['maj','min'].includes(mode) ? null :
      {position:((pitch + (mode === 'min' ? 3 : 0)) * 7) % 12, mode};
  }

  function compatibility(track, reference) {
    if (!reference || track.id === reference.id) return '—';
    const parts = [];
    if (reference.bpm > 0 && track.bpm > 0) {
      const delta = track.bpm - reference.bpm;
      parts.push((delta > 0 ? '+' : '') + delta.toFixed(1) + ' BPM');
    }
    const current = wheel(reference.musical_key || reference.key);
    const candidate = wheel(track.musical_key);
    if (current && candidate) {
      const distance = Math.abs(current.position - candidate.position);
      parts.push(distance === 0 ? (current.mode === candidate.mode ? 'Same key' : 'Relative key') :
        (distance === 1 || distance === 11) && current.mode === candidate.mode ? 'Adjacent key' : 'Key change');
    }
    return parts.join(' · ') || '—';
  }

  function loadDeck(track, index) {
    if (busy) return;
    a[index].pause();
    active = index;
    load(index, {...track, name:title(track.name)});
    a[index].volume = 1;
    msg('Loaded on Deck ' + (index ? 'B' : 'A'));
    updateHighlights();
  }

  function updateHighlights() {
    const isRadio = window.mixmasterConsole?.isRadio();
    const reference = isRadio ? queue?.active : loaded[active];
    const queued = new Set(queue?.items.map(item => item.id));
    for (const row of list.rows) {
      if (!row.dataset.id) continue;
      const track = tracksById.get(row.dataset.id);
      if (!track) continue;
      const inDeck = loaded.flatMap((item,i) => item?.id === track.id ? [i ? 'B' : 'A'] : []);
      const isQueued = Boolean(queued.has(track.id) || queue?.next_id === track.id);
      const playing = isRadio && queue?.active?.id === track.id;
      row.classList.toggle('track-in-deck', inDeck.length > 0 || playing);
      row.classList.toggle('track-in-queue', isQueued);
      row.querySelector('.track-match').textContent = compatibility(track, reference);
      row.querySelector('.track-placement').textContent =
        [playing ? 'On air' : inDeck.join(' / '), isQueued ? 'Queued' : ''].filter(Boolean).join(' · ');
    }
  }

  function dropTarget(element, onDrop) {
    element.addEventListener('dragover', event => {
      if (!event.dataTransfer.types.includes(dragType)) return;
      event.preventDefault();
      event.dataTransfer.dropEffect = 'copy';
      element.classList.add('drop-ready');
    });
    element.addEventListener('dragleave', event => {
      if (!element.contains(event.relatedTarget)) element.classList.remove('drop-ready');
    });
    element.addEventListener('drop', event => {
      element.classList.remove('drop-ready');
      if (!event.dataTransfer.types.includes(dragType)) return;
      event.preventDefault();
      const track = rows.find(item => item.id === event.dataTransfer.getData(dragType));
      if (track) onDrop(track);
    });
  }
  a.forEach((deck, index) => dropTarget(deck.closest('.deck'), track => loadDeck(track, index)));
  dropTarget($('live-queue'), track => window.mixmasterQueue.change('append', track.id));
  dropTarget($('automix-choose'), track => window.mixmasterQueue.change('next', track.id));
  const ordering = new Intl.Collator(undefined, {numeric:true, sensitivity:'base'});
  const labels = {ready:'Ready', queued:'Queued', analysing:'Analysing', review:'Needs review', error:'Error'};
  function title(value) {
    try { return decodeURIComponent(value); } catch { return value; }
  }
  function action(parent, label, run) {
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = label;
    button.onclick = run;
    parent.append(button);
    return button;
  }
  function cell(row, value) {
    const element = row.insertCell();
    element.textContent = value;
    return element;
  }
  async function request(path, options) {
    const response = await fetch(path, options);
    if (!response.ok) throw new Error('Unable to update this track.');
    await refresh();
  }
  function manage(track, label, fn, parent) {
    action(parent, label, async () => {
      try { await fn('/tracks/' + encodeURIComponent(track.id)); }
      catch (error) { msg(error.message); }
    });
  }
  function rowFor(track) {
    const row = document.createElement('tr');
    row.dataset.id = track.id;
    row.draggable = true;
    row.addEventListener('dragstart', event => {
      event.dataTransfer.setData(dragType, track.id);
      event.dataTransfer.effectAllowed = 'copy';
    });
    const name = cell(row, track.title || title(track.name));
    name.className = 'track-name';
    name.title = title(track.name);
    const grip = document.createElement('span');
    grip.className = 'track-drag-grip';
    grip.draggable = true;
    grip.textContent = '⠿';
    grip.title = 'Drag to a deck or the Live Queue';
    grip.setAttribute('aria-hidden', 'true');
    name.prepend(grip);
    const placement = document.createElement('small');
    placement.className = 'track-placement';
    name.append(placement);
    cell(row, track.artist || '—');
    cell(row, track.remix || '—');
    cell(row, Number.isFinite(track.bpm) ? track.bpm.toFixed(1) : '—').className = 'track-bpm';
    cell(row, track.musical_key || '—').className = 'track-key';
    cell(row, track.genre || '—');
    const state = cell(row, labels[track.status] || track.status);
    state.dataset.trackStatus = track.status;
    cell(row, '—').className = 'track-match';
    const decks = row.insertCell();
    decks.className = 'track-actions';
    ['A','B'].forEach((slot, index) => {
      action(decks, 'Load ' + slot, () => loadDeck(track, index)).setAttribute('aria-label', 'Load ' + title(track.name) + ' on Deck ' + slot);
    });
    const actions = row.insertCell();
    actions.className = 'track-actions';
    action(actions, 'Play', () => play({...track, name:title(track.name)}));
    action(actions, 'Prepare', () => {
      document.querySelector('[data-page=prep]').click();
      document.dispatchEvent(new CustomEvent('prepare-track', {detail:track.id}));
    });
    action(actions, 'Play Next', () => document.dispatchEvent(new CustomEvent('queue-track', {
      detail: {id: track.id, action: 'next'}
    }))).disabled = track.status !== 'ready';

    const menu = document.createElement('details');
    const summary = document.createElement('summary');
    summary.textContent = 'Manage';
    menu.append(summary);
    actions.append(menu);
    action(menu, 'Add to Live Queue', () => document.dispatchEvent(new CustomEvent('queue-track', {
      detail: {id: track.id, action: 'append'}
    }))).disabled = track.status !== 'ready';
    manage(track, 'Reanalyse', () => request('/reanalyze/' + encodeURIComponent(track.id), {method:'POST'}), menu);
    manage(track, 'Edit track info', async path => {
      const titleValue = prompt('Track title', track.title || title(track.name));
      if (titleValue === null) return;
      const artist = prompt('Artist', track.artist || '');
      if (artist === null) return;
      const remix = prompt('Remix / version', track.remix || '');
      if (remix === null) return;
      await request(path + '/metadata', {method:'PUT',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({title:titleValue,artist,remix})});
    }, menu);
    manage(track, 'Set genre', async path => {
      const value = prompt('Track genre', track.genre || '');
      if (value !== null) await request(path + '/genre', {
        method:'PUT', headers:{'Content-Type':'application/json'}, body:JSON.stringify({genre:value})
      });
    }, menu);
    manage(track, 'Transcribe lyrics', async () => {
      await request('/transcribe/' + encodeURIComponent(track.id), {method:'POST'});
      msg('Transcription queued');
    }, menu);
    manage(track, 'Edit lyric tags', async () => {
      const value = prompt('Lyric tags', track.lyrics || '');
      if (value !== null) await request('/lyrics/' + encodeURIComponent(track.id), {
        method:'PUT', headers:{'Content-Type':'application/json'}, body:JSON.stringify({lyrics:value})
      });
    }, menu);
    return row;
  }
  function render() {
    tracksById = new Map(rows.map(track => [track.id, track]));
    collections.forEach(button => {
      button.setAttribute('aria-pressed', String(button.dataset.libraryFilter === status.value));
    });
    const query = search.value.trim().toLowerCase();
    const selected = rows.filter(track => {
      const searchable = [title(track.name),track.title,track.artist,track.remix,track.genre,track.musical_key].join(' ').toLowerCase();
      const matchesStatus = !status.value || track.status === status.value ||
        (status.value === 'pending' && ['queued','analysing'].includes(track.status));
      return matchesStatus && searchable.includes(query);
    });
    const signature = JSON.stringify([sort,direction,selected]);
    $('library-count').textContent = selected.length + ' of ' + rows.length + ' tracks';
    if (signature === rendered) return;
    rendered = signature;
    selected.sort((a,b) => {
      if (sort === 'bpm') return direction * ((a.bpm ?? 0) - (b.bpm ?? 0));
      const value = item => sort === 'name' ? (item.title || title(item.name)) : item[sort] || '';
      return direction * ordering.compare(value(a), value(b));
    });
    const fragment = document.createDocumentFragment();
    for (const track of selected) fragment.append(rowFor(track));
    if (!selected.length) {
      const empty = document.createElement('tr');
      cell(empty, rows.length ? 'No tracks match the filters.' : 'Import audio to build your library.').colSpan = 10;
      fragment.append(empty);
    }
    list.replaceChildren(fragment);
    updateHighlights();
    for (const header of headings) {
      const column = header.closest('th');
      if (header.dataset.sort === sort) column.setAttribute('aria-sort', direction > 0 ? 'ascending' : 'descending');
      else column.removeAttribute('aria-sort');
    }
  }
  headings.forEach(header => header.onclick = () => {
    direction = sort === header.dataset.sort ? -direction : 1;
    sort = header.dataset.sort;
    render();
  });
  search.addEventListener('input', render);
  status.addEventListener('change', render);
  collections.forEach(button => button.addEventListener('click', () => {
    status.value = button.dataset.libraryFilter;
    render();
  }));
  document.addEventListener('library-updated', render);
  document.addEventListener('queue-state', ({detail}) => { queue = detail; updateHighlights(); });
  document.addEventListener('deck-loaded', updateHighlights);
  document.addEventListener('console-source', updateHighlights);
  render();
})();
