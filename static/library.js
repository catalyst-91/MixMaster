(() => {
  const search = $('track-search');
  const status = $('track-state');
  const list = $('library');
  const headings = [...document.querySelectorAll('[data-sort]')];
  let sort = 'name';
  let direction = 1;
  const collections = [...document.querySelectorAll('[data-library-filter]')];
  let rendered = '';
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
    const name = cell(row, track.title || title(track.name));
    name.className = 'track-name';
    name.title = title(track.name);
    cell(row, track.artist || '—');
    cell(row, track.remix || '—');
    cell(row, Number.isFinite(track.bpm) ? track.bpm.toFixed(1) : '—').className = 'track-bpm';
    cell(row, track.musical_key || '—').className = 'track-key';
    cell(row, track.genre || '—');
    const state = cell(row, labels[track.status] || track.status);
    state.dataset.trackStatus = track.status;
    const decks = row.insertCell();
    decks.className = 'track-actions';
    ['A','B'].forEach((slot, index) => {
      action(decks, 'Load ' + slot, () => {
        if (busy) return;
        a[index].pause();
        active = index;
        load(index, {...track, name:title(track.name)});
        a[index].volume = 1;
        msg('Loaded on Deck ' + slot);
      }).setAttribute('aria-label', 'Load ' + title(track.name) + ' on Deck ' + slot);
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
      cell(empty, rows.length ? 'No tracks match the filters.' : 'Import audio to build your library.').colSpan = 9;
      fragment.append(empty);
    }
    list.replaceChildren(fragment);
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
  render();
})();
