(() => {
  const inbox = $('guest-inbox');
  const toggle = $('guest-toggle');
  const status = $('guest-status');
  let enabled = false;
  async function api(path, options) {
    const response = await fetch(path, options);
    const data = await response.json();
    if (!response.ok) throw Error(data.detail || 'Could not update guest requests.');
    return data;
  }
  const put = data => ({method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
  async function refresh() {
    try {
      const config = await api('/guest-settings');
      enabled = Boolean(config.code && config.url);
      toggle.textContent = enabled ? 'Close guest requests' : 'Enable guest requests';
      const link = $('guest-link');
      link.replaceChildren();
      if (enabled) {
        const anchor = document.createElement('a');
        anchor.href = config.url;
        anchor.target = '_blank';
        anchor.rel = 'noopener';
        anchor.textContent = 'Open guest request page';
        link.append(anchor, ' · Code: ' + config.code + ' · Share the link and code with guests on the same network.');
      }
      const requests = await api('/guest-requests');
      inbox.replaceChildren();
      for (const request of requests) {
        const row = document.createElement('li');
        const select = document.createElement('select');
        select.setAttribute('aria-label','Library match for '+request.query);
        request.candidates.forEach(track => select.add(new Option(
          [track.title || track.name,track.artist,track.remix].filter(Boolean).join(' · '),track.id)));
        async function resolve(track) {
          try { await api('/guest-requests/'+request.id,put({track})); await refresh(); }
          catch(error){status.textContent=error.message;}
        }
        const approve = document.createElement('button');
        approve.textContent = 'Add to Live Queue';
        approve.onclick = () => resolve(select.value);
        const dismiss = document.createElement('button');
        dismiss.textContent = 'Dismiss';
        dismiss.onclick = () => resolve(null);
        row.append(request.query+' ',select,approve,dismiss);
        inbox.append(row);
      }
      if (!requests.length) inbox.textContent = 'No requests waiting.';
    } catch (error) { status.textContent = error.message; }
  }
  toggle.onclick = async () => {
    toggle.disabled = true;
    try { await api('/guest-settings',put({enabled:!enabled})); await refresh(); }
    catch(error){status.textContent=error.message;}
    finally{toggle.disabled=false;}
  };
  document.querySelector('[data-page=requests]').addEventListener('click',refresh);
})();
