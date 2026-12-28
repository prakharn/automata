'use strict';
/* The phone layout's moving parts: the drawer, sheets of actions, swipes, the Back button and the
   keyboard. Styles are in phone.css. Actions in a sheet press the page's own buttons, which stay
   in the page but hidden, so a phone does exactly what a computer does. */
window.Phone = (() => {
  const body = document.body, side = document.querySelector('.sidebar');
  const on = () => narrow.matches;
  const still = () => reduced() || document.documentElement.dataset.motion === 'reduce';
  const ease = 'cubic-bezier(.2,.8,.2,1)';
  $('phone-new').innerHTML = icon('edit');
  $('phone-more').innerHTML = icon('more');

  // ---- the drawer
  const isOpen = () => body.hasAttribute('data-drawer');
  function places() {
    const here = S.labPage ? 'researchlab' : S.coding ? 'code' : S.view === 'learn' ? 'learn' : 'home';
    const count = $('learnbtn').querySelector('.nav-count')?.outerHTML || '';
    const row = (act, mark, label, extra = '') => `<button type="button" data-act="${act}" ${act === here ? 'aria-current="page"' : ''}>${icon(mark)}<span>${label}</span>${extra}</button>`;
    $('drawer-places').innerHTML = `<strong class="drawer-name">Automata</strong>${row('home', 'chats', 'Chats')}
      ${modesOn() ? row('code', 'code', 'Code') + row('researchlab', 'layers', 'Research Lab') + row('learn', 'graph', 'Learn', count) : ''}
      ${$('open-voids').hidden ? '' : `<button type="button" data-phone="voids">${icon('spark')}<span>Void</span></button>`}
      ${$('open-library').hidden ? '' : `<button type="button" data-phone="library">${icon('folder')}<span>Library</span></button>`}
      <button type="button" data-phone="hold">${icon('note')}<span>Hold Tray</span></button>`;
    const p = defaultProfile();
    $('drawer-foot').innerHTML = `<button type="button" data-act="routes">${p ? routeDot(p) : icon('cpu')}<span>${esc(p ? routeLabel(p) : 'Add a model')}</span></button>
      <button type="button" class="round" data-act="settings" aria-label="Settings">${icon('gear')}</button>`;
  }
  function drawer(open) {
    side.style.transform = side.style.transition = '';
    if (open) { document.activeElement?.blur(); places(); }
    body.toggleAttribute('data-drawer', open);
    side.inert = on() && !open;
  }
  const settle = () => { if (!on()) body.removeAttribute('data-drawer'); side.inert = on() && !isOpen(); };
  narrow.addEventListener('change', settle);
  settle();
  // Going anywhere closes it. Its own search, row menus, groups and Select keep it open.
  side.addEventListener('click', ev => {
    const act = ev.target.closest('[data-act],[data-phone]')?.dataset;
    if (!on() || !act) return;
    if (act.act === 'open' && S.selecting) return;
    if (act.phone || ['home', 'code', 'researchlab', 'learn', 'open', 'opengroup', 'new', 'settings', 'routes'].includes(act.act)) drawer(false);
  });

  // ---- a sheet of actions, each pressing a button of the page
  let rows = [];
  function sheet(title, list) {
    rows = list;
    showModal('phone', modalHead(esc(title)) + `<div class="modal-body phone-rows">${list.map((r, i) =>
      `<button type="button" data-phone="row" data-row="${i}" ${r.on ? 'aria-pressed="true"' : ''} ${r.danger ? 'class="danger"' : ''}>${r.mark}<span><strong>${esc(r.label)}</strong>${r.note ? `<small>${esc(r.note)}</small>` : ''}</span>${r.on ? icon('check') : ''}</button>`).join('')}</div>`);
  }
  // The page can be redrawn while a sheet is open, so look a replaced button up again.
  function press(el) {
    if (el.isConnected) return el.click();
    const same = [...el.attributes].filter(a => a.name.startsWith('data-')).map(a => `[${a.name}="${CSS.escape(a.value)}"]`).join('');
    if (same) document.querySelector((el.closest('article') ? '.message ' : '') + same)?.click();
  }
  const markOf = el => el.querySelector('.ic')?.outerHTML || icon({pin: 'dot', hold: 'note'}[el.dataset.hold] || 'spark');
  const TOOLS = {attach: ['Attach files', 'Photos, video, PDF, Word, PowerPoint or text'], context: ['Context window', 'What the model can see, and its tools'],
    research: ['Web research', 'Searches, reads up to 10 pages and cites them'], swarm: ['Swarm', 'A team of models answers in this chat'],
    tools: ['Skills & add-ons', 'Extra abilities'], open: ['Who answers', 'A persona, or several as a council']};
  let wasOpen = false;  // pressing + again closes its menu
  document.addEventListener('pointerdown', ev => { const b = ev.target.closest('.plus-btn'); wasOpen = !!b && popOpen() && S.popFor === b; }, true);
  function tools(from) {
    const list = [...document.querySelectorAll('.composer-bar > button')].filter(b => !b.matches('.plus-btn,.send,.routepick,[data-voice]'));
    const found = list.map(b => {
      const [label, note] = TOOLS[b.dataset.act || b.dataset.manage || b.dataset.persona] || [b.getAttribute('aria-label') || b.innerText.trim(), ''];
      return {label: b.dataset.act === 'swarm' ? b.getAttribute('aria-label') : label, note, on: b.getAttribute('aria-pressed') === 'true',
        mark: b.dataset.persona ? icon('user') : markOf(b), run: () => press(b)};
    });
    found.push({label: 'Commands', note: 'Goals, compacting and more', mark: icon('menu'), run: () => CodeMode.commands()});
    if (on()) return sheet('Add to this message', found);
    if (wasOpen) return closePopover();
    rows = found;
    openPopover(from, found.map((r, i) => `<button type="button" data-phone="row" data-row="${i}" ${r.on ? 'aria-pressed="true"' : ''} title="${esc(r.note)}">${r.mark}<span>${esc(r.label)}</span>${r.on ? icon('check') : ''}</button>`).join(''));
    const box = from.closest('.composer-box').getBoundingClientRect(), at = from.getBoundingClientRect(), p = $('popover');
    p.style.left = Math.max(8, box.left) + 'px';
    p.style.top = (at.top - p.offsetHeight - 8 > 8 ? at.top - p.offsetHeight - 8 : at.bottom + 8) + 'px';
  }
  function messageMenu(id) {
    const m = $('m-' + id), model = m.querySelector('.meta .micro')?.textContent.trim();
    sheet(model || 'Message', [...m.querySelectorAll('.meta .tool:not(.msg-more)')].map(b => ({
      label: {pin: b.textContent.trim() + (b.textContent.trim() === 'Pin' ? ' to this chat' : ''), hold: 'Keep in the Hold Tray'}[b.dataset.hold] || b.textContent.trim(),
      mark: markOf(b), danger: b.classList.contains('danger'), run: () => press(b)})));
  }
  // The chat's options, with the views that have their own buttons on a wide screen on top.
  function chatMenu() {
    $('chatopts')?.click();
    if (S.dialog !== 'chatopts') return;
    const other = S.tab === 'summary' ? ['transcript', 'chats', 'Conversation'] : ['summary', 'timeline', 'Summary'];
    modal.querySelector('.modal-body').insertAdjacentHTML('afterbegin', `<div class="quick-acts">${
      [other, ['note-toggle', 'note', 'Notepad'], ['stats-toggle', 'bars', 'Stats']].map(([id, mark, label]) =>
        `<button type="button" data-phone="view" data-to="${id}" ${$(id)?.getAttribute('aria-pressed') === 'true' ? 'aria-pressed="true"' : ''}>${icon(mark)}${label}</button>`).join('')}</div>`);
  }
  document.addEventListener('click', ev => {
    const b = ev.target.closest('[data-phone]');
    if (b) {
      const does = b.dataset.phone;
      if (does === 'shut') drawer(false);
      else if (does === 'tools') tools(b);
      else if (does === 'message') messageMenu(b.dataset.msg);
      else if (does === 'chat') chatMenu();
      else if (does === 'view') { closeModal(); $(b.dataset.to)?.click(); }
      else if (does === 'library') $('open-library').click();
      else if (does === 'voids') $('open-voids').click();
      else if (does === 'hold') document.querySelector('.top [data-hold=toggle]').click();
      else if (does === 'row') { const r = rows[b.dataset.row]; closeModal(); closePopover(); r?.run(); }
      return;
    }
    if (ev.target.closest('[data-act=drawer]')) return drawer(true);
    // Your own messages show their actions when tapped.
    const mine = on() && ev.target.closest('.message.question');
    if (mine && !ev.target.closest('a,button,summary') && getSelection().isCollapsed) mine.classList.toggle('tapped');
  });

  // ---- swipes: right anywhere for the drawer, left to close it, down on a sheet's top to dismiss it
  const slides = el => {
    for (; el && el !== body; el = el.parentElement) {
      if (el.matches('input,textarea,select,canvas,.sculpture,.map-scroll,.graph,iframe')) return true;
      if (el.scrollWidth > el.clientWidth + 1 && /auto|scroll/.test(getComputedStyle(el).overflowX)) return true;
    }
    return false;
  };
  let pull = null;
  document.addEventListener('touchstart', ev => {
    pull = null;
    if (!on() || ev.touches.length > 1 || popOpen()) return;
    const {clientX: x, clientY: y} = ev.touches[0];
    if (modal.open) { if (ev.target.closest('.modal-head') || (ev.target === modal && y < modal.getBoundingClientRect().top + 24)) pull = {kind: 'sheet', x, y, at: ev.timeStamp}; }
    else if (isOpen() || !slides(ev.target)) pull = {kind: 'drawer', x, y, at: ev.timeStamp, from: isOpen()};
  }, {passive: true});
  document.addEventListener('touchmove', ev => {
    if (!pull) return;
    const dx = ev.touches[0].clientX - pull.x, dy = ev.touches[0].clientY - pull.y;
    if (pull.kind === 'sheet') {
      pull.d = Math.max(0, dy);
      modal.style.transition = 'none';
      modal.style.transform = `translateY(${pull.d}px)`;
      return;
    }
    if (!pull.live) {
      if (Math.abs(dy) > 10 && Math.abs(dy) > Math.abs(dx)) { pull = null; return; }  // a scroll
      if (Math.abs(dx) < 14 || Math.abs(dx) < 1.6 * Math.abs(dy) || (dx > 0) === pull.from) return;
      if (!getSelection().isCollapsed) { pull = null; return; }
      pull.live = true;
      pull.wide = side.offsetWidth;
      if (!pull.from) places();
      body.setAttribute('data-pulling', '');
      side.style.transition = 'none';
    }
    pull.d = Math.max(-pull.wide, Math.min(0, (pull.from ? 0 : -pull.wide) + dx));
    side.style.transform = `translateX(${pull.d}px)`;
  }, {passive: true});
  function release(ev) {
    const p = pull;
    pull = null;
    if (!p || p.d === undefined) return;
    const quick = ev.timeStamp - p.at < 260;
    if (p.kind === 'sheet') {
      modal.style.transition = '';
      if (p.d > 110 || (quick && p.d > 40)) (modal.querySelector('.modal-head [data-act=close]') || {click: closeModal}).click();
      modal.style.transform = '';
      return;
    }
    body.removeAttribute('data-pulling');
    const shown = 1 + p.d / p.wide;
    drawer(quick ? !p.from : shown > .5);
  }
  document.addEventListener('touchend', release, {passive: true});
  document.addEventListener('touchcancel', release, {passive: true});

  // ---- the keyboard. The app resizes the page once, as the keyboard starts to move. Sliding the
  // composer from where it was keeps it on the keyboard's edge without laying the page out each frame.
  let was = [innerWidth, innerHeight];
  addEventListener('resize', () => {
    const [w, h] = was, moved = h - innerHeight;
    was = [innerWidth, innerHeight];
    if (!on() || w !== innerWidth || Math.abs(moved) < 120) return;
    if (tail.on && S.view === 'chat' && S.tab === 'transcript') { scrollTo({top: transcriptEnd(), behavior: 'instant'}); tail.y = scrollY; }
    if (!still()) document.querySelector('#workspace .composer')?.animate([{transform: `translateY(${moved}px)`}, {transform: 'none'}], {duration: 260, easing: ease});
  });

  // ---- a short fade when a different page arrives, not when one is redrawn
  let page = null;
  function arrived() {
    if (isOpen()) places();
    const next = [S.view, S.chatId, S.tab, S.coding, S.labPage].join();
    if (page !== null && page !== next && on() && !still()) main.animate([{opacity: 0}, {opacity: 1}], {duration: 150, easing: 'ease-out'});
    page = next;
  }

  // ---- Android's Back button: close what is open, then go up a page. False means leave the app.
  window.automataBack = () => {
    if (popOpen()) closePopover();
    else if (modal.open) (modal.querySelector('.modal-head [data-act=close]') || {click: closeModal}).click();
    else if (isOpen()) drawer(false);
    else if (S.sheet) { S.sheet = null; render({keepScroll: true}); }
    else if (document.querySelector('.lc-panel')) document.querySelector('.lc-panel [data-lc=toggle]').click();
    else if (!$('hold-tray').hidden) document.querySelector('#hold-tray [data-hold=close]').click();
    else if (S.view === 'chat' && S.showNote) $('note-toggle')?.click();
    else if (S.view === 'home') return false;
    else if (S.coding && S.chatId) go('#/code');
    else if (S.labPage && (S.chatId || S.view === 'papers')) go('#/lab');
    else if (S.view === 'learn' && location.hash.split('/').length > 2) go('#/learn');
    else if (S.view === 'graph' && S.selected) go('#/graph');
    else go('#/');
    return true;
  };
  return {arrived, drawer, sheet};
})();
