'use strict';
// The chat stats panel: where replies run, how full the context is, and the timings and
// token counts recorded for this chat's replies. Shown beside the notepad and in Code.
const Stats = (() => {
  const cache = {};  // chat id → {key, data}
  let loading = null, drawn = '', done = 0;  // done: how often something here changed the context
  const COLORS = {conversation: 'var(--blue)', tools: 'var(--acid-ink)', context: 'var(--violet)', system: 'var(--ember)'};
  const num = n => n >= 1e6 ? (n / 1e6).toFixed(1) + 'M' : n >= 1e3 ? (n / 1e3).toFixed(1).replace(/\.0$/, '') + 'k' : String(Math.round(n));
  const pct = (n, of) => of ? (100 * n / of).toFixed(1) + '%' : '–';
  const secs = s => s == null ? '–' : s < 60 ? (s < 10 ? s.toFixed(1) : Math.round(s)) + 's' : Math.floor(s / 60) + 'm' + pad2(Math.round(s % 60)) + 's';
  const row = (label, value, title = '') => `<div class="stat-row"${title ? ` title="${esc(title)}"` : ''}><span>${label}</span><b>${value}</b></div>`;
  const busy = cid => S.stream?.chatId === cid || S.state?.generating?.includes(cid);
  // Refetch when the chat's replies change, not on every render.
  const job = cid => S.state?.compacting?.[cid];
  const key = cid => [cid, job(cid) ? 'c' + job(cid).part : '', done, S.data?.messages?.length ?? 0, S.data?.messages?.at(-1)?.status ?? '', busy(cid) ? 1 : 0].join(':');

  function environment(e) {
    const mode = e.mode === 'Code' ? 'code' : e.mode === 'Research Lab' ? 'layers' : 'chats';
    return `<div class="stat-card"><div class="stat-cap">Environment</div>
      ${e.route ? `<div class="stat-line" title="${esc(e.route)}">${icon(e.where === 'This computer' ? 'monitor' : 'cloud')}<span>${esc(e.where)}</span></div>
      <div class="stat-line" title="Route: ${esc(e.route)}">${icon('cpu')}<span>${esc(e.model || e.route)}</span></div>` :
      '<div class="stat-line">Choose a model route first.</div>'}
      ${e.folder ? `<div class="stat-line" title="${esc(e.folder)}">${icon('folder')}<span>${esc(e.folder.split('/').filter(Boolean).pop() || e.folder)} · ${esc(e.folder.replace(/^\/home\/[^/]+/, '~'))}</span></div>` : ''}
      <div class="stat-line">${icon(mode)}<span>${esc(e.mode)} mode${e.stay_local ? ' · stays local' : ''}</span></div></div>`;
  }
  function context(c) {
    if (!c) return '';
    const free = Math.max(0, c.budget - c.used);
    const bar = c.parts.filter(p => p.tokens).map(p =>
      `<i style="width:${Math.min(100, 100 * p.tokens / c.window)}%;background:${COLORS[p.key]}" title="${esc(p.label)}"></i>`).join('');
    const reserve = c.reserved ? `<i class="reserve" style="width:${100 * c.reserved / c.window}%" title="Kept free for the reply"></i>` : '';
    return `<div class="stat-card"><div class="stat-cap">Context <small>next request · estimated</small></div>
      <div class="stat-row big"><span>${pct(c.used, c.window).replace('.0', '')} used</span><b>${num(c.used)} / ${num(c.window)}</b></div>
      <div class="ctx-bar" role="img" aria-label="${pct(c.used, c.window)} of the context window used">${bar}<span class="grow"></span>${reserve}</div>
      ${c.parts.map(p => `<div class="stat-row part"><span><i style="background:${COLORS[p.key]}"></i>${esc(p.label)}</span><em>${num(p.tokens)}</em><b>${pct(p.tokens, c.window)}</b></div>`).join('')}
      <div class="stat-row part"><span><i class="reserve"></i>Kept for the reply</span><em>${num(c.reserved)}</em><b>${pct(c.reserved, c.window)}</b></div>
      <div class="stat-row part free"><span><i></i>Free space</span><em>${num(free)}</em><b>${pct(free, c.window)}</b></div>
      ${compacting(c)}</div>`;
  }
  // ---- compacting: the chat's model sums up the older messages, and what the user names is kept word for word
  const act = (name, text, cls = 'btn') => `<button type="button" class="${cls}" data-compact="${name}">${text}</button>`;
  function compacting(c) {
    if (S.away) return '';
    const now = job(S.chatId);
    if (now) return `<div class="compact-box"><p class="stat-note" role="status">${working(now)}</p>${act('stop', 'Stop')}</div>`;
    const many = plural(c.compacted, 'older message');
    const said = c.brief ? `${many} compacted${c.raw > c.used ? `, about ${num(c.raw - c.used)} tokens saved` : ''}.` : c.compacted ? `${many} left out to fit. The model finds passages in them by search.` : '';
    return `<div class="compact-box">${c.compact_error ? `<p class="stat-note bad" role="alert">${esc(c.compact_error)}</p>` : ''}
      ${said ? `<p class="stat-note">${said}</p>` : ''}
      ${c.brief?.keep ? `<p class="stat-note keep"><b>Never lost:</b> ${esc(c.brief.keep)}</p>` : ''}
      <div class="compact-acts">${act('open', c.brief ? 'Compact again…' : 'Compact…')}${c.brief ? act('kept', 'What was kept') : ''}${c.manual ? act('undo', 'Undo', 'textlink') : ''}</div>
      ${S.state.on_pc ? `<label class="switch"><input type="checkbox" data-compact-auto ${c.auto ? 'checked' : ''}>Shorten by itself when ${c.threshold}% full</label>` : ''}</div>`;
  }
  const working = now => `Compacting older messages${now.of > 1 ? ` · part ${now.part} of ${now.of}` : ''}…`;
  const post = body => POST('/api/chats/' + S.chatId + '/context', body);
  const mine = new Map();  // chats this page asked to compact → what must stay
  const EXAMPLE = 'For example: the ₹40,000 budget, the API design, every file name we agreed on';
  async function redo() { done++; await mount(); }
  function cannot() {
    // A page newer than the running server: that one would ignore what must stay.
    const why = !S.chatId || S.view !== 'chat' ? 'Open a chat first.' : !S.state.compacting ? 'Restart Automata to use this.' : '';
    if (why) toast(why, true);
    return why;
  }
  async function start(keep = '', recent = 2) {
    if (cannot()) return;
    const cid = S.chatId;
    await post({action: 'compact', keep, recent});
    mine.set(cid, keep);
    await loadState();
    notice();
  }
  async function open(keep = '') {
    if (cannot()) return;
    const before = (await GET('/api/chats/' + S.chatId + '/stats')).context?.brief?.keep;
    showModal('compact', modalHead('Compact this chat') + `<form id="compact-form"><div class="modal-body">
      <p>The model sums up the older messages, and that summary goes with your next messages instead. The transcript stays as it is, and you can undo this.</p>
      <label class="field"><span>What must not be lost?</span><textarea class="input" name="keep" rows="4" maxlength="2000" autofocus placeholder="${EXAMPLE}">${esc(keep)}</textarea>
      <small>Copied word for word and kept apart from the summary. You can check and edit the result.${before ? ' Already kept: ' + esc(before) : ''}</small></label>
      <label class="field"><span>Leave as they are</span><select class="input" name="recent"><option value="2">The last 2 messages</option><option value="6">The last 6 messages</option><option value="12">The last 12 messages</option></select></label></div>
      <div class="modal-actions"><button type="button" class="btn flat" data-act="close">Cancel</button><button class="btn hot">Compact</button></div></form>`);
    const form = $('compact-form');
    form.keep.focus();
    form.onsubmit = async e => {
      e.preventDefault();
      const go = form.querySelector('.hot');
      go.disabled = true;
      try { await start(form.keep.value.trim(), Number(form.recent.value)); closeModal(); } catch (error) { fail(error); go.disabled = false; }
    };
  }
  async function kept() {
    const brief = (await GET('/api/chats/' + S.chatId + '/stats')).context?.brief;
    if (!brief) return toast('This chat is not compacted.', true);
    const missing = brief.keep && !brief.kept;
    showModal('compact', modalHead('What was kept') + `<form id="compact-form"><div class="modal-body">
      ${brief.keep ? `<p><b>You asked to keep:</b> ${esc(brief.keep)}</p>` : ''}
      ${missing ? '<p class="msg-error">Nothing in the older messages matched that. Your words themselves are kept. Add what is missing below.</p>' : ''}
      <label class="field"><span>Word for word</span><textarea class="input" name="kept" rows="8" maxlength="16000" placeholder="Nothing yet. Anything you write here stays, whatever is compacted later.">${esc(brief.kept)}</textarea></label>
      <label class="field"><span>Summary of the rest</span><textarea class="input" name="summary" rows="9" maxlength="16000" required>${esc(brief.summary)}</textarea></label></div>
      <div class="modal-actions"><button type="button" class="btn flat" data-act="close">Close</button><button class="btn hot">Save changes</button></div></form>`, {wide: true});
    const form = $('compact-form');
    form.onsubmit = async e => {
      e.preventDefault();
      try { await post({action: 'save', kept: form.kept.value, summary: form.summary.value}); closeModal(); toast('Saved. The model gets this with your next message.'); await redo(); } catch (error) { fail(error); }
    };
  }
  // Runs whenever the page hears news from the server.
  function notice() {
    const line = $('compact-line'), now = S.chatId && job(S.chatId);
    if (line) { line.hidden = !now; line.innerHTML = now ? `<span>${working(now)}</span>${act('stop', 'Stop', 'textlink')}` : ''; }
    for (const [cid, keep] of mine) if (!(cid in (S.state.compacting || {}))) { mine.delete(cid); finished(cid, keep).catch(fail); }
    const el = $('stats-area'), state = S.chatId + JSON.stringify(now ?? '');
    if (el && drawn !== state && cache[S.chatId]) el.innerHTML = body(cache[S.chatId].data);  // at once, the numbers follow
    drawn = state;
    if (el) mount();
  }
  async function finished(cid, keep) {
    const c = (await GET('/api/chats/' + cid + '/stats')).context;
    if (c?.compacting) { mine.set(cid, keep); return loadState(); }  // the page's news was older than the request
    done++;
    if (S.chatId === cid) mount();
    if (c?.compact_error) return toast(c.compact_error, true);
    if (!c?.brief) return;
    toast(`${plural(c.compacted, 'message')} compacted${c.raw > c.used ? `: ${num(c.raw)} → ${num(c.used)} tokens` : ''}.`);
    if (keep && S.chatId === cid && S.view === 'chat' && !modal.open && !$('composer')?.value) await kept();  // so it can be checked
  }
  document.addEventListener('click', e => {
    const b = e.target.closest('[data-compact]');
    if (!b) return;
    ({open: () => open(), kept, stop: () => post({action: 'stop'}),
      undo: async () => { await post({action: 'restore'}); toast('The model gets the older messages again.'); await redo(); }})[b.dataset.compact]?.()?.catch?.(fail);
  });
  document.addEventListener('change', async e => {
    if (e.target.dataset?.compactAuto === undefined) return;
    try {
      const cfg = (await GET('/api/settings')).workspace;
      await PUT('/api/workspace', {...cfg, auto: e.target.checked});
      await redo();
    } catch (error) { e.target.checked = !e.target.checked; fail(error); }
  });
  function session(s) {
    const speed = s.speed == null ? '–' : (s.speed_estimated ? '≈ ' : '') + Math.round(s.speed) + ' tok/s';
    return `<div class="stat-card"><div class="stat-cap">Session stats</div>
      ${row('Turns', s.turns, 'Replies in this chat')}
      ${row('Steps', s.steps, 'Model calls behind those replies, including tool rounds, continues and checks')}
      ${row('Output speed', speed, s.speed_estimated ? 'Estimated from characters: this route did not report token counts' : '')}
      ${row('First token avg', secs(s.first_s), 'Time from sending a request to the first word back')}
      ${row('Model time', secs(s.model_s))}
      ${row('Tool time', secs(s.tool_s), 'Time spent running tools: searches, files, commands')}
      ${s.recorded < s.turns ? `<p class="stat-note">Stats are recorded from now on; ${s.turns - s.recorded} earlier repl${s.turns - s.recorded > 1 ? 'ies have' : 'y has'} none.</p>` : ''}</div>`;
  }
  function tokens(t) {
    const any = t.reported > 0;
    const out = t.output != null ? num(t.output) + ' tok' : t.output_estimate ? '≈ ' + num(t.output_estimate) + ' tok' : '–';
    return `<div class="stat-card"><div class="stat-cap">Token usage <small>${any ? 'as reported by the model' : 'not reported yet'}</small></div>
      ${row('Cache hit', t.hit_rate != null ? t.hit_rate + '%' : '–', 'Share of input tokens read from the prompt cache')}
      ${row('Uncached input', t.uncached != null ? num(t.uncached) + ' tok' : '–')}
      ${row('Cache read', t.cache_read != null ? num(t.cache_read) + ' tok' : '–')}
      ${row('Cache write', t.cache_write != null ? num(t.cache_write) + ' tok' : '–')}
      ${row('Output', out, t.reasoning ? `Includes ${num(t.reasoning)} reasoning tokens` : '')}
      ${t.reasoning ? row('of which reasoning', num(t.reasoning) + ' tok') : ''}</div>`;
  }
  function body(d) {
    return environment(d.environment) + context(d.context) + session(d.session) + tokens(d.tokens);
  }
  function panel(extra = '') {
    const c = cache[S.chatId];
    return `<section id="stats-area" class="statsbox ${extra}" aria-label="Chat stats" aria-busy="${c ? 'false' : 'true'}">${c ? body(c.data) : '<p class="stat-note">Loading stats…</p>'}</section>`;
  }
  async function mount() {
    const el = $('stats-area'), cid = S.chatId;
    if (!el || !cid) return;
    const k = key(cid);
    if (cache[cid]?.key === k || loading === k) return;
    loading = k;
    try {
      const data = await GET('/api/chats/' + cid + '/stats');
      cache[cid] = {key: k, data};
      const now = $('stats-area');
      if (now && S.chatId === cid) { now.innerHTML = body(data); now.setAttribute('aria-busy', 'false'); }
    } catch (e) {
      const now = $('stats-area');
      if (now && S.chatId === cid && !cache[cid]) now.innerHTML = `<p class="stat-note">${esc(e.message)}</p>`;
    } finally { if (loading === k) loading = null; }
  }
  return {panel, mount, notice, open, start};
})();
