'use strict';
// Profile pictures, the personas the user makes, and councils of them (core/personas.py, core/council.py).
const Personas = (() => {
  const all = () => S.state?.personas || [];
  const find = id => all().find(p => p.id === id) || null;
  const here = () => S.view === 'chat' ? S.data?.chat.persona_id : S.newPersona;
  const current = () => find(here());
  const speaker = () => current()?.name || 'Automata';
  const usable = () => !S.away && !S.coding && !S.labPage && !!S.state?.personas;
  const stamp = p => p ? JSON.stringify({id: p.id, name: p.name}) : '';
  function author(m) {
    try { return m.persona ? JSON.parse(m.persona) : null; } catch { return null; }
  }
  const nameOf = m => author(m)?.name || 'Automata';

  // ---- pictures: the user's, Automata's, or a persona's. Without one: an icon, or a letter on the persona's own colour.
  const hue = id => [...String(id)].reduce((h, c) => (h * 31 + c.charCodeAt(0)) % 360, 7);
  function avatar(id, name = '') {
    const own = id === 'user' || id === 'automata';
    const version = own ? S.state?.pictures?.[id] : find(id)?.picture;
    const img = version ? `<img alt="" draggable="false" src="/picture/${id}?v=${version}">` : '';
    if (own) return `<span class="avatar ${id === 'automata' ? 'bot' : ''}" aria-hidden="true">${icon(id === 'user' ? 'user' : 'spark')}${img}</span>`;
    return `<span class="avatar persona" aria-hidden="true" style="--hue:${find(id)?.hue ?? hue(id)}">${esc([...(name || '?')][0].toUpperCase())}${img}</span>`;
  }
  document.addEventListener('error', e => { if (e.target.matches?.('.avatar img')) e.target.remove(); }, true);
  const ofMessage = m => {
    if (m.role !== 'assistant') return avatar('user');
    const who = author(m);
    return who ? avatar(who.id, who.name) : avatar('automata');
  };
  const face = p => p ? avatar(p.id, p.name) : avatar('automata');

  // ---- what a council said, above its conclusion
  const shut = new Set();
  const turnsOf = m => acts(m).filter(a => a.tool === 'council');
  const stateText = a => ({waiting: 'Waiting', speaking: a.text ? 'Writing' : 'Thinking', failed: a.detail || 'No answer'})[a.state] || '';
  const heading = a => `<h4 class="council-round">${a.round === 2 ? 'Replies to each other' : 'First answers'}</h4>`;
  function turn(a, i, live) {
    return `<article class="council-turn ${a.state}" data-turn="${i}">${avatar(a.persona, a.arg)}
      <div><strong>${esc(a.arg)}</strong> <small class="council-model">${esc(a.model)}</small> <small class="council-state">${esc(stateText(a))}</small>
      <div class="body">${a.text ? md(a.text, live) : ''}</div></div></article>`;
  }
  const names = list => [...new Set(list.map(a => a.arg))].join(', ');
  function council(m) {
    const list = turnsOf(m);
    if (!list.length) return '';
    const live = m.status === 'streaming', replied = list.some(a => a.round === 2);
    return `<details class="council" data-msg="${m.id}" ${shut.has(m.id) ? '' : 'open'}>
      <summary>${icon('chats')}<span>Council · ${esc(names(list))}</span>${icon('down')}</summary>
      <div class="council-turns">${list.map((a, i) => (replied && a.round !== list[i - 1]?.round ? heading(a) : '') + turn(a, i, live)).join('')}</div></details>
      <h4 class="council-end" ${m.content ? '' : 'hidden'}>Conclusion</h4>`;
  }
  // Update the cards in place while members are speaking, so nothing jumps or reloads.
  function paint(el, m) {
    const list = turnsOf(m);
    if (!list.length) return;
    let box = el.querySelector('.council-turns');
    if (!box) {
      el.querySelector('.thinking, .body').insertAdjacentHTML('beforebegin', council(m));
      box = el.querySelector('.council-turns');
    }
    el.querySelector('.council-end').hidden = !m.content;
    list.forEach((a, i) => {
      const card = box.querySelector(`[data-turn="${i}"]`);
      if (!card) {
        const head = a.round === 2 && list[i - 1]?.round !== 2 ? heading(a) : '';
        box.insertAdjacentHTML('beforeend', head + turn(a, i, true));
        return;
      }
      card.className = 'council-turn ' + a.state;
      const state = card.querySelector('.council-state'), text = stateText(a);
      if (state.textContent !== text) state.textContent = text;
      if (card.said !== a.text) { card.said = a.text; paintMarkdown(card.querySelector('.body'), a.text, m); }
    });
  }
  document.addEventListener('click', e => {
    const box = e.target.closest('.council > summary')?.parentElement;
    if (box) setTimeout(() => { box.open ? shut.delete(box.dataset.msg) : shut.add(box.dataset.msg); }, 0);
  });
  // The whole exchange as Markdown, for exports.
  function written(m) {
    const said = turnsOf(m).filter(a => a.text);
    if (!said.length) return m.content;
    return [...said.map(a => `**${a.arg}**${a.round === 2 ? ' · reply to the others' : ''}\n\n${a.text}`), '**Conclusion**\n\n' + m.content].join('\n\n');
  }

  // ---- the button in the message box, and its dialog
  function button() {
    if (!usable()) return '';
    const on = S.council, label = on ? `Council · ${on.members.length}` : speaker();
    return `<button type="button" class="tool access-btn who-btn${on || current() ? '' : ' idle'}" data-persona="open" aria-pressed="${!!on}" aria-haspopup="dialog"
      aria-label="${on ? `Council of ${on.members.length} in this chat` : `Answered by ${esc(label)}`}. Change"
      title="${on ? 'Several personas answer each message in this chat' : 'Choose who answers, or ask a council'}">${on ? icon('chats') : face(current())}<span>${esc(label)}</span></button>`;
  }
  const refreshButton = () => { const b = document.querySelector('.who-btn'); if (b) b.outerHTML = button(); };
  let page = 'one', seats = [], discuss = true;
  function last() {
    const saved = store.get('council', null);
    return {members: (saved?.members || []).filter(find), discuss: saved ? !!saved.discuss : true, saved: !!saved};
  }
  function open(which) {
    if (!usable()) return;
    page = which || (S.council ? 'council' : 'one');
    const before = S.council || last();
    seats = [...before.members];
    if (!S.council && !before.saved && !seats.length) seats = all().slice(0, 3).map(p => p.id);
    discuss = before.discuss;
    draw();
  }
  const btn = (action, label, id = '', cls = 'flat') => `<button type="button" class="btn ${cls}" data-persona="${action}" data-id="${esc(id)}">${label}</button>`;
  function draw() {
    const row = p => `<div class="persona-pick"><button type="button" data-persona="answer" data-id="${p?.id || ''}" aria-pressed="${(p?.id || null) === (current()?.id || null)}">
      ${face(p)}<span class="grow"><strong>${esc(p?.name || 'Automata')}</strong><small>${esc(p ? p.about : 'Automata’s own voice')}${p?.profile_id && profileById(p.profile_id) ? ' · ' + esc(routeLabel(profileById(p.profile_id))) : ''}</small></span></button>${p ? `<button type="button" class="btn flat" data-persona="edit" data-id="${p.id}" aria-label="Edit ${esc(p.name)}">Edit</button>` : ''}</div>`;
    const n = seats.length, calls = n * (discuss ? 2 : 1) + 1;
    const one = `<div class="pick-list persona-list">${[null, ...all()].map(row).join('')}</div>`;
    const many = `<p class="muted">Each one answers your messages in this chat, then ${esc(speaker())} writes the conclusion. They can’t use tools, but ${esc(speaker())} can.</p>
      <div class="persona-seats">${all().map(p => `<label class="council-seat"><input type="checkbox" data-seat="${p.id}" ${seats.includes(p.id) ? 'checked' : ''} ${!seats.includes(p.id) && n >= 5 ? 'disabled' : ''}>
        ${face(p)}<span><strong>${esc(p.name)}</strong><small>${esc(p.about)}</small></span></label>`).join('')}</div>
      <label class="switch"><input type="checkbox" id="council-discuss" ${discuss ? 'checked' : ''}>Let them reply to each other</label>
      <p class="form-status" role="status">${n < 2 ? 'Choose 2 to 5 personas.' : `${plural(calls, 'model call')} for each message, until you choose No council.`}</p>`;
    showModal('personas', modalHead('Who answers?') + `<div class="modal-body">
      <div class="seg" role="radiogroup" aria-label="Who answers">${[['one', 'One persona'], ['council', 'Council']].map(([v, l]) =>
        `<button type="button" role="radio" data-persona="page" data-id="${v}" aria-checked="${page === v}">${l}</button>`).join('')}</div>
      ${page === 'one' ? one : many}</div>
      <div class="modal-actions">${btn('manage', 'Manage personas')}${page === 'one' ? btn('new', icon('plus') + 'New persona') : ''}
      ${page === 'council' ? (S.council ? btn('council-off', 'No council') : '') + `<button type="button" class="btn hot" data-persona="council-on" ${n < 2 ? 'disabled' : ''}>${icon('chats')}Use this council</button>` : ''}</div>`);
  }
  function convene(council) {
    S.council = council;
    if (council) { S.research = false; S.swarm = null; updateModes(); }
    refreshButton();
  }
  // "/council question": the last council again. Without one yet, the dialog opens first.
  function ask() {
    const again = last();
    if (again.members.length < 2) { open('council'); return false; }
    convene({members: again.members, discuss: again.discuss});
    return true;
  }
  async function answerAs(id) {
    const p = find(id);
    if (S.view === 'chat' && S.chatId) {
      await PATCH('/api/chats/' + S.chatId, {persona_id: p?.id || null});
      await refresh();
    } else {
      S.newPersona = p?.id || null;
      if (p?.profile_id && profileById(p.profile_id)) { S.newRoute = p.profile_id; S.newModel = null; }
      render({keepScroll: true});
    }
    closeModal();
    $('composer')?.focus();
  }

  // ---- Settings → Personas
  let editing = null;
  async function edit(p) {
    editing = p;
    if (S.dialog === 'settings' && S.settingsTab === 'personas') renderSettings();
    else await openSettings('personas');
    const form = modal.querySelector('#persona-form');
    form?.scrollIntoView({block: 'nearest'});
    form?.querySelector('input').focus();
  }
  function tab() {
    const picture = (id, has) => `<label class="btn flat filebtn">${has ? 'Change picture' : 'Add picture'}<input type="file" accept="image/*" hidden data-picture="${id}"></label>${has ? btn('unpicture', 'Remove picture', id) : ''}`;
    const own = (id, name, note) => `<article class="manager-item persona-row">${avatar(id)}<div><strong>${name}</strong><small>${note}</small>
      <div class="manager-actions">${picture(id, S.state.pictures[id])}</div></div></article>`;
    return `<h3 class="section-title">Pictures</h3>
      ${own('user', 'You', 'Shown next to your messages.')}${own('automata', 'Automata', 'Shown next to replies without a persona.')}
      <h3 class="section-title">Personas</h3>
      <p class="muted">Give each a way of thinking and talking. Pick who answers under + in the message box, or ask several at once as a council.</p>
      ${editing ? editor(editing) : `<div class="manager-actions">${btn('new', icon('plus') + 'New persona', '', 'hot')}</div>`}
      ${all().map(p => `<article class="manager-item persona-row">${face(p)}<div><strong>${esc(p.name)}</strong><small>${esc(p.about)}${p.profile_id ? ' · ' + esc(routeLabel(profileById(p.profile_id))) : ''}</small>
        <div class="manager-actions">${btn('chat', 'New chat', p.id)}${btn('edit', 'Edit', p.id)}${picture(p.id, p.picture)}${btn('delete', 'Delete', p.id)}</div></div></article>`).join('')}`;
  }
  function editor(p) {
    return `<form id="persona-form" class="manager-item">
      <label class="field"><span>Name</span><input class="input" name="name" required maxlength="40" value="${esc(p.name)}" placeholder="Captain Margin"></label>
      <label class="field"><span>In a few words</span><input class="input" name="about" maxlength="120" value="${esc(p.about)}" placeholder="Strict maths tutor"></label>
      <label class="field"><span>Personality and instructions</span><textarea class="input" name="brief" rows="6" maxlength="6000" placeholder="How they think, what they care about, how they talk…">${esc(p.brief)}</textarea></label>
      <label class="field"><span>Model</span><select class="input" name="profile_id"><option value="">Whatever the chat uses</option>${S.state.profiles.map(r =>
        `<option value="${r.id}" ${r.id === p.profile_id ? 'selected' : ''}>${esc(routeLabel(r))}</option>`).join('')}</select>
        <small>A council can mix models this way. Choosing this persona for a chat switches the chat to its model.</small></label>
      <div class="manager-actions"><button class="btn hot">Save</button>${btn('cancel', 'Cancel')}</div></form>`;
  }
  function redraw(state) {
    if (state) Object.assign(S.state, {personas: state.personas, pictures: state.pictures});
    if (S.newPersona && !find(S.newPersona)) S.newPersona = null;
    if (S.council && !S.council.members.every(find)) S.council = null;
    render({keepScroll: true});
    if (S.dialog === 'settings' && S.settingsTab === 'personas') renderSettings();
  }
  // A centred square, small enough to send with every page.
  async function square(file) {
    let img;
    try { img = await createImageBitmap(file); } catch { throw Error('That file isn’t a picture this browser can read.'); }
    const side = Math.min(img.width, img.height), c = document.createElement('canvas');
    c.width = c.height = 256;
    const x = c.getContext('2d');
    x.imageSmoothingQuality = 'high';
    x.drawImage(img, (img.width - side) / 2, (img.height - side) / 2, side, side, 0, 0, 256, 256);
    return c.toDataURL('image/webp', .9).split(',')[1];
  }
  document.addEventListener('change', async e => {
    const t = e.target;
    if (t.dataset.seat) {
      seats = t.checked ? [...seats, t.dataset.seat] : seats.filter(id => id !== t.dataset.seat);
      const id = t.dataset.seat, y = modal.querySelector('.modal-body')?.scrollTop, top = modal.scrollTop;
      draw();
      modal.scrollTop = top; modal.querySelector('.modal-body').scrollTop = y;
      modal.querySelector(`[data-seat="${id}"]`)?.focus({preventScroll: true});
    } else if (t.id === 'council-discuss') {
      discuss = t.checked; draw(); $('council-discuss').focus();
    } else if (t.dataset.picture && t.files.length) {
      try { redraw(await POST('/api/pictures/' + t.dataset.picture, {image: await square(t.files[0])})); toast('Picture saved.'); } catch (err) { t.value = ''; fail(err); }
    }
  });
  document.addEventListener('submit', async e => {
    if (e.target.id !== 'persona-form') return;
    e.preventDefault();
    try {
      const r = await POST('/api/personas', {...Object.fromEntries(new FormData(e.target)), action: 'save', id: editing.id});
      editing = null;
      redraw(r);
      toast('Persona saved.');
    } catch (err) { fail(err); }
  });
  document.addEventListener('click', async e => {
    const b = e.target.closest('[data-persona]');
    if (!b) return;
    const {persona: action, id} = b.dataset;
    try {
      if (action === 'open') open();
      else if (action === 'page') { page = id; draw(); modal.querySelector(`[data-persona=page][data-id=${id}]`).focus(); }
      else if (action === 'answer') await answerAs(id);
      else if (action === 'council-on') {
        store.set('council', {members: seats, discuss});
        convene({members: [...seats], discuss});
        closeModal();
        $('composer')?.focus();
      } else if (action === 'council-off') { convene(null); closeModal(); $('composer')?.focus(); }
      else if (action === 'manage') { editing = null; await openSettings('personas'); }
      else if (action === 'new') await edit({});
      else if (action === 'edit') {
        const found = (await GET('/api/personas')).items.find(p => p.id === id);
        if (found) await edit(found);
      } else if (action === 'cancel') { editing = null; renderSettings(); }
      else if (action === 'delete') {
        if (!confirm(`Delete ${find(id).name}? Its chats go back to Automata. Replies it already wrote stay.`)) return;
        if (editing?.id === id) editing = null;
        redraw(await POST('/api/personas', {action: 'delete', id}));
      } else if (action === 'unpicture') redraw(await POST('/api/pictures/' + id, {image: null}));
      else if (action === 'chat') { closeModal(); go('#/'); await answerAs(id); }
    } catch (err) { fail(err); }
  });
  return {avatar, ofMessage, nameOf, speaker, current, stamp, council, paint, written, button, refreshButton, open, ask, tab};
})();
