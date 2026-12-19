'use strict';
// The chat stats panel: where replies run, how full the context is, and the timings and
// token counts recorded for this chat's replies. Shown beside the notepad and in Code.
const Stats = (() => {
  const cache = {};  // chat id → {key, data}
  let loading = null;
  const COLORS = {conversation: 'var(--blue)', tools: 'var(--acid-ink)', context: 'var(--violet)', system: 'var(--ember)'};
  const num = n => n >= 1e6 ? (n / 1e6).toFixed(1) + 'M' : n >= 1e3 ? (n / 1e3).toFixed(1).replace(/\.0$/, '') + 'k' : String(Math.round(n));
  const pct = (n, of) => of ? (100 * n / of).toFixed(1) + '%' : '–';
  const secs = s => s == null ? '–' : s < 60 ? (s < 10 ? s.toFixed(1) : Math.round(s)) + 's' : Math.floor(s / 60) + 'm' + pad2(Math.round(s % 60)) + 's';
  const row = (label, value, title = '') => `<div class="stat-row"${title ? ` title="${esc(title)}"` : ''}><span>${label}</span><b>${value}</b></div>`;
  const busy = cid => S.stream?.chatId === cid || S.state?.generating?.includes(cid);
  // Refetch when the chat's replies change, not on every render.
  const key = cid => [cid, S.data?.messages?.length ?? 0, S.data?.messages?.at(-1)?.status ?? '', busy(cid) ? 1 : 0].join(':');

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
      ${c.compacted ? `<p class="stat-note">${c.compacted} older message${c.compacted > 1 ? 's' : ''} compacted to fit.</p>` : ''}</div>`;
  }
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
  return {panel, mount};
})();
