"use strict";
/* Automata — client. Talks to the local Automata server; no external requests. */

const $ = id => document.getElementById(id);
const marks = {
  chats:'<path d="M5 4h14a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H9l-5 4v-4a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2z"/><path d="M7 9h9M7 13h5"/>',
  graph:'<circle cx="5" cy="11" r="3"/><circle cx="16" cy="5" r="3"/><circle cx="18" cy="18" r="3"/><path d="m7.6 9.6 5.8-3.2m-5.7 6 7.6 4.1m1-8.5 1.3 7"/>',
  menu:'<path d="M4 6h16M4 12h16M4 18h10"/>',
  cpu:'<rect x="5" y="5" width="14" height="14" rx="3"/><rect x="9" y="9" width="6" height="6" rx="1"/><path d="M9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3"/>',
  down:'<path d="m6 9 6 6 6-6"/>',
  spark:'<path d="m10 3 2.4 6.5L19 12l-6.6 2.5L10 21l-2.4-6.5L1 12l6.6-2.5zM19 2v6m-3-3h6"/>',
  phone:'<rect x="6" y="2" width="12" height="20" rx="3"/><path d="M11 18h2"/>',
  monitor:'<rect x="2" y="3" width="20" height="14" rx="2"/><path d="M8 21h8m-4-4v4"/>',
  cloud:'<path d="M6 19a5 5 0 0 1-.9-9.9A7 7 0 0 1 18.9 10 4.5 4.5 0 0 1 19 19z"/>',
  layers:'<path d="m12 3 10 5-10 5L2 8zM2 12l10 5 10-5M2 16l10 5 10-5"/>',
  timeline:'<circle cx="5" cy="5" r="2"/><circle cx="5" cy="19" r="2"/><path d="M5 7v10M11 5h10m-10 7h7m-7 7h10"/>',
  arrow:'<path d="M5 19 19 5M6 5h13v13"/>',
  close:'<path d="m6 6 12 12M6 18 18 6"/>',
  check:'<path d="m4 12 5 5L20 6"/>',
  note:'<path d="M5 3h14a1 1 0 0 1 1 1v11l-6 6H5a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1zM14 21v-6h6M8 8h8m-8 4h4"/>',
  link:'<path d="M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.7 1.7M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7l1.7-1.7"/>',
  unlink:'<path d="m7 3 1 3m-6 1 3 1m17 9-3-1m-1 6-1-3M10 8l3-4a5 5 0 0 1 7 7l-3 3m-3 2-3 4a5 5 0 0 1-7-7l3-3"/>',
  back:'<path d="M20 12H4m7-7-7 7 7 7"/>',
  user:'<circle cx="12" cy="8" r="4"/><path d="M4 21a8 6 0 0 1 16 0"/>',
  lock:'<rect x="4" y="10" width="16" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3m-4 5v2"/>',
  headset:'<path d="M3 16v-4a9 9 0 0 1 18 0v5q0 4-6 4"/><rect x="3" y="11" width="4" height="7" rx="1"/><rect x="17" y="11" width="4" height="7" rx="1"/>',
  local:'<rect x="3" y="4" width="18" height="16" rx="3"/><path d="M3 13h18m-5 4h1"/>',
  dot:'<circle cx="12" cy="12" r="7"/><circle cx="12" cy="12" r="2"/>',
  plus:'<path d="M12 5v14M5 12h14"/>',
  search:'<circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/>',
  gear:'<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
  stop:'<rect x="6" y="6" width="12" height="12" rx="2"/>',
  send:'<path d="M5 12h13M12 5l7 7-7 7"/>',
  code:'<path d="m8 7-5 5 5 5M16 7l5 5-5 5M13.5 4l-3 16"/>',
  copy:'<rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v1"/>',
  trash:'<path d="M3 6h18M8 6V4h8v2m-9 0 1 14h8l1-14"/>',
  retry:'<path d="M3 12a9 9 0 0 1 15.5-6.3L21 8M21 3v5h-5M21 12a9 9 0 0 1-15.5 6.3L3 16m0 5v-5h5"/>',
  edit:'<path d="M4 20h4L19 9l-4-4L4 16zM13.5 6.5l4 4"/>',
  download:'<path d="M12 3v12m-5-5 5 5 5-5M4 21h16"/>',
  more:'<circle cx="5" cy="12" r="1.4"/><circle cx="12" cy="12" r="1.4"/><circle cx="19" cy="12" r="1.4"/>',
  folder:'<path d="M3 6a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
  chevron:'<path d="m9 6 6 6-6 6"/>',
  select:'<rect x="3" y="3" width="18" height="18" rx="4"/><path d="m8 12 3 3 5-6"/>',
  merge:'<path d="M6 3v6a6 6 0 0 0 6 6h6M18 15l-3-3m3 3-3 3M6 21v-6"/>',
  bars:'<path d="M5 20V11M12 20V4M19 20v-6"/>',
  wifi:'<path d="M2 9a15 15 0 0 1 20 0M5.5 12.5a10 10 0 0 1 13 0M9 16a5 5 0 0 1 6 0"/><circle cx="12" cy="19.5" r="1"/>'
};
const icon = (key, cls = '') => `<svg class="ic ${cls}" aria-hidden="true" viewBox="0 0 24 24">${marks[key] || marks.dot}</svg>`;
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const sleep = ms => new Promise(r => setTimeout(r, ms));
const reduced = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
const mobile = () => matchMedia('(max-width: 704px)').matches;
const coarse = () => matchMedia('(pointer: coarse)').matches;
const pad2 = n => String(n).padStart(2, '0');
const MONTHS = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
const fmtTime = ts => { const d = new Date(ts * 1000); return pad2(d.getHours()) + ':' + pad2(d.getMinutes()); };
const fmtDate = ts => { const d = new Date(ts * 1000); return `${d.getDate()} ${MONTHS[d.getMonth()]} ${d.getFullYear()}`; };
const sameDay = (a, b) => new Date(a * 1000).toDateString() === new Date(b * 1000).toDateString();
const fmtWhen = ts => sameDay(ts, Date.now() / 1000) ? fmtTime(ts) : fmtDate(ts).replace(/ \d{4}$/, m => new Date(ts * 1000).getFullYear() === new Date().getFullYear() ? '' : m);
const plural = (n, one, many = one + 's') => `${n} ${n === 1 ? one : many}`;

// ------------------------------------------------------------------ API
class ApiError extends Error { constructor(msg, status, kind) { super(msg); this.status = status; this.kind = kind; } }
async function api(method, path, body, signal) {
  const headers = {'X-Automata': '1'};
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  let res;
  try {
    res = await fetch(path, {method, headers, body: body === undefined ? undefined : JSON.stringify(body), signal, credentials: 'same-origin', cache: 'no-store'});
  } catch (e) {
    if (e.name === 'AbortError') throw e;
    throw new ApiError("Can't reach Automata on the PC.", 0, 'offline');
  }
  let data = {};
  try { data = await res.json(); } catch { /* empty body */ }
  if (!res.ok) throw new ApiError(data.error || `Request failed (${res.status})`, res.status, data.kind);
  if (!S.online) setOnline(true);
  return data;
}
const GET = (p, signal) => api('GET', p, undefined, signal);
const POST = (p, b = {}) => api('POST', p, b);
const PUT = (p, b) => api('PUT', p, b);
const PATCH = (p, b) => api('PATCH', p, b);
const DEL = p => api('DELETE', p);

async function streamEvents(method, path, body, handlers) {
  const res = await fetch(path, {method, credentials: 'same-origin', cache: 'no-store',
    headers: {'X-Automata': '1', ...(body ? {'Content-Type': 'application/json'} : {})},
    body: body ? JSON.stringify(body) : undefined});
  const type = res.headers.get('content-type') || '';
  if (!res.ok || !type.includes('event-stream')) {
    let data = {};
    try { data = await res.json(); } catch { /* not JSON */ }
    if (!res.ok) throw new ApiError(data.error || `Request failed (${res.status})`, res.status, data.kind);
    return false;
  }
  const reader = res.body.getReader(), dec = new TextDecoder();
  let buf = '';
  for (;;) {
    const {value, done} = await reader.read();
    if (done) break;
    buf += dec.decode(value, {stream: true});
    let i;
    while ((i = buf.indexOf('\n\n')) >= 0) {
      const block = buf.slice(0, i);
      buf = buf.slice(i + 2);
      let ev = '', data = '';
      for (const line of block.split('\n')) {
        if (line.startsWith('event: ')) ev = line.slice(7);
        else if (line.startsWith('data: ')) data += line.slice(6);
      }
      if (ev === 'approval') Workspace.approval(JSON.parse(data));
      else if (['delta','thinking','activity','reset','done'].includes(ev)) Workspace.answered();  // the reply moved on
      if (ev === 'approval') continue;
      if (ev && handlers[ev]) handlers[ev](JSON.parse(data));
    }
  }
  return true;
}

// ---------------------------------------------------------------- state
const store = {
  get(k, d) { try { const v = localStorage.getItem('automata.' + k) ?? localStorage.getItem('engram.' + k); return v === null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v) { try { localStorage.setItem('automata.' + k, JSON.stringify(v)); } catch { /* private mode */ } }
};
const S = {
  state: null, version: -1, online: true, loaded: false,
  view: 'home', chatId: null, tab: 'summary', data: null, highlight: null, from: null,
  graph: null, selected: null, graphKind: 'topic', graphFind: '', depth: 0, showDecisions: store.get('showDecisions', true),
  showNote: store.get('showNote', true), showStats: store.get('showStats', false), search: '',
  drafts: store.get('drafts', {}), notes: {}, newRoute: null, newModel: null,
  genStart: {}, genNotes: {}, thinkOpen: {}, actOpen: {}, todoOpen: {}, modes: store.get('modes', {}), newPersona: null,
  groupId: null, group: null, groupTab: 'merged', selecting: false, picked: new Set(),
  collapsed: new Set(store.get('collapsedGroups', [])),
  stream: null, turns: 0, following: null, pendingRender: false, fresh: false,
  dialog: null, routeForm: null, settings: null
};
const main = $('workspace'), modal = $('dialog');
const chatById = id => S.state?.chats.find(c => c.id === id);
const profileById = id => S.state?.profiles.find(p => p.id === id);
const defaultProfile = () => profileById(S.state?.default_profile) || S.state?.profiles[0] || null;
const routeOf = chat => profileById(chat?.profile_id) || null;
const routeLabel = p => p ? `${p.name} · ${p.model || 'no model'}` : 'No model route';
const routeDot = p => `<i class="route-dot ${p ? (p.local ? '' : 'cloud') : 'none'}" aria-hidden="true"></i>`;

function announce(text) { $('announce').textContent = ''; setTimeout(() => { $('announce').textContent = text; }, 30); }
let toastTimer;
function toast(text, bad = false) {
  const t = $('toast');
  t.textContent = text;
  t.className = 'show' + (bad ? ' bad' : '');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { t.className = bad ? 'bad' : ''; }, bad ? 6000 : 3200);
}
function fail(e) {
  if (e?.name === 'AbortError') return;
  console.error(e);
  toast(e?.message || 'Something went wrong.', true);
}

// ------------------------------------------------------------ markdown
function liveTheme() {
  const probe = document.createElement('span');
  document.body.append(probe);
  const read = v => { probe.style.color = `var(${v})`; return getComputedStyle(probe).color; };
  const theme = {paper: read('--paper'), surface: read('--surface'), ink: read('--ink'), muted: read('--muted'), faint: read('--faint'),
    rule: read('--rule'), accent: read('--violet-ink'), 'accent-2': read('--ember-ink'), 'accent-3': read('--blue-ink'), good: read('--acid-ink'),
    scheme: document.documentElement.dataset.tone === 'light' ? 'light' : 'dark'};
  probe.remove();
  return theme;
}
const liveFrames = () => [...document.querySelectorAll('iframe.live-frame')];
window.addEventListener('message', e => {
  const frame = liveFrames().find(f => f.contentWindow === e.source);
  if (!frame || !e.data) return;
  if (e.data.type === 'ready') {
    const block = frame.closest('.live-block');
    frame.contentWindow.postMessage({type: 'show', kind: block.dataset.kind, code: block.querySelector('pre code').textContent, theme: liveTheme()}, '*');
  } else if (e.data.type === 'size') frame.style.height = Math.min(Math.max(Number(e.data.height) || 0, 48), 760) + 'px';
});
// Recolour open pictures when the theme changes.
new MutationObserver(() => {
  const frames = liveFrames();
  if (frames.length) { const theme = liveTheme(); for (const f of frames) f.contentWindow?.postMessage({type: 'theme', theme}, '*'); }
}).observe(document.documentElement, {attributes: true, attributeFilter: ['data-tone', 'style']});

// ---------------------------------------------------------------- routing
// Code, Research Lab and Learn run on the PC; a paired phone may use them when the PC allows it.
const modesOn = () => !!(S.state?.on_pc || S.state?.modes) && !S.away;
function parseHash() {
  const parts = location.hash.replace(/^#\/?/, '').split('/').filter(Boolean);
  if (parts[0] === 'chat' && parts[1]) return {view: 'chat', chatId: parts[1], tab: parts[2] === 'transcript' ? 'transcript' : 'summary', msg: parts[3] || null};
  if (parts[0] === 'lab' && modesOn()) {
    if(parts[1]==='papers')return {view:'papers',labPage:true};
    if(parts[1]==='from' && /^[0-9a-f]+$/.test(parts[2]) && /^[0-9a-f]+$/.test(parts[3]))
      return {view:'lab',labPage:true,source:parts[2],question:parts[3]};
    return parts[1] && S.state.lab_chats?.includes(parts[1]) ?
      {view:'chat',chatId:parts[1],tab:'transcript',labPage:true} : {view:'lab',labPage:true};
  }
  if (parts[0] === 'code' && modesOn()) {
    const id=parts[1];
    return id && S.state.code?.tasks?.[id] ? {view:'chat',chatId:id,tab:'transcript',coding:true} : {view:'code',coding:true};
  }
  if (parts[0] === 'learn') return {view:'learn', course:parts[1], section:parts[2], topic:parts[3], problem:parts[4]};
  if (parts[0] === 'graph') {
    let node = null;
    try { node = parts[1] ? decodeURIComponent(parts[1]) : null; } catch { /* not one of our links */ }
    return {view: 'graph', node};
  }
  if (parts[0] === 'group' && parts[1]) return {view: 'group', groupId: parts[1]};
  return {view: 'home'};
}
function go(hash, {replace = false} = {}) {
  if (location.hash === hash) return applyRoute();
  if (replace) { history.replaceState(null, '', hash); applyRoute(); } else location.hash = hash;
}
const chatHash = (id, tab = 'summary', msg = null) => `#/chat/${id}${tab === 'transcript' ? '/transcript' : ''}${msg ? '/' + msg : ''}`;

async function applyRoute() {
  const r = parseHash();
  closeModal();
  const same = r.view === S.view && r.chatId === S.chatId && (r.node || null) === (S.view === 'graph' ? S.selected : null);
  const prevTab = S.tab;
  S.view = r.view;
  S.sheet = null;
  if (narrow.matches && !same) S.showNote = false;  // on a phone the notepad is a sheet over the composer: start closed
  S.coding = !!r.coding;
  if(!same)Subagents.reset();
  S.labPage = !!r.labPage;
  if(S.labPage){
    await ResearchDesk.load();
    if(r.source){
      const source=await GET('/api/chats/'+r.source);
      const msg=source.messages.find(m=>m.id===r.question && m.role==='user');
      if(msg)S.drafts['new-lab']=msg.content;
      history.replaceState(null,'','#/lab');
    }
  }
  S.highlight = r.msg || null;
  if (r.view === 'chat') {
    if (S.chatId !== r.chatId) { S.data = null; S.chatId = r.chatId; }
    S.tab = r.tab;
    if (!S.data) await loadChat();
    if (!S.data) return;
  } else {
    S.chatId = null; S.data = null;

    if (r.view === 'learn') await Learn.load(r);
    if (r.view === 'graph') { S.selected = r.node; await loadGraph(); }
    if (r.view === 'group') {
      if (S.groupId !== r.groupId) { S.group = null; S.groupId = r.groupId; }
      await loadGroup();
      if (!S.group) return;
    } else { S.groupId = null; S.group = null; }
  }
  if (!r.msg && S.from && location.hash !== S.from.hash) S.from = null;
  render();
  const restoring = S.from && location.hash === S.from.hash;
  if (restoring) {
    const from = S.from;
    S.from = null;
    render();
    tail.on = false;
    scrollTo(0, from.scroll);
    ($(from.focus) || $('summary'))?.focus({preventScroll: true});
  } else if (r.msg) {
    const target = $('m-' + r.msg);
    tail.on = false;
    if (target) { target.focus({preventScroll: true}); target.scrollIntoView({block: 'center', behavior: reduced() ? 'auto' : 'smooth'}); }
  } else if (!same || prevTab !== S.tab) {
    if (S.view === 'chat' && S.tab === 'transcript' && S.data?.messages.length) scrollToEnd(false);
    else { tail.on = false; scrollTo(0, 0); }
  }
  if (S.view === 'chat' && S.data?.generating && !S.stream) follow(S.chatId);
}

// ---------------------------------------------------------------- loading
async function loadState() {
  if (S.away) { S.state = snapshot.state; return; }
  S.state = await GET('/api/state');
  S.version = S.state.version;
  Stats.notice();
}
async function loadChat(id = S.chatId) {
  const turns = S.turns, load = ++loadChat.started;
  try {
    const data = S.away ? awayView(id) : await GET(`/api/chats/${id}`);
    if (!data) { toast("That chat isn't saved on this device.", true); S.chatId = null; go('#/', {replace: true}); return; }
    if (id !== S.chatId) return;
    // Don't put back an older copy: a send that started while this was loading has newer messages
    // (and the live reply), and so has a load that started later but came back first.
    if (S.data?.chat.id === id && (S.turns !== turns || load < loadChat.shown)) return;
    loadChat.shown = load;
    S.data = data;
    const n = S.notes[id];
    if (!n || (!n.dirty && !n.inflight)) S.notes[id] = {value: data.note.body, version: data.note.version, dirty: false, inflight: false};
    else n.version = Math.max(n.version, n.inflightVersion ?? n.version);
  } catch (e) {
    if (e.status === 404) { toast('That chat no longer exists.', true); S.chatId = null; go('#/', {replace: true}); return; }
    throw e;
  }
}
loadChat.started = loadChat.shown = 0;
async function loadGraph() {
  S.graph = S.away ? (snapshot.graph || {nodes: [], edges: []}) : await GET('/api/graph');
  if (S.selected && !S.graph.nodes.some(n => n.id === S.selected)) S.selected = null;
}
async function refresh() {
  if (S.away) { render({keepScroll: true}); return; }
  if (S.stream) { S.pendingRender = true; await loadState(); renderNav(); return; }
  scheduleSnapshot();
  await loadState();
  if (S.view === 'chat' && S.chatId) {
    if (!chatById(S.chatId)) { S.chatId = null; toast('This chat was deleted.'); return go('#/', {replace: true}); }
    await loadChat();
  }
  if (S.view === 'graph') await loadGraph();
  if (S.view === 'group') {
    if (!(S.state.groups || []).some(g => g.id === S.groupId)) { toast('That group was removed.'); return go('#/', {replace: true}); }
    await loadGroup();
  }
  render({keepScroll: true});
  if (S.view === 'chat' && S.data?.generating && !S.stream) follow(S.chatId);
}

async function watch() {
  let delay = 1000, lost = false;
  for (;;) {
    try {
      const r = await GET(`/api/changes?since=${S.version}`);
      delay = 1000;
      if (S.away && !(await exitAway())) { await sleep(5000); continue; }
      // After a reconnect the server may have restarted (its counter starts over).
      if (lost || r.version !== S.version) { lost = false; await refresh(); }
    } catch (e) {
      if (e.status === 401) { location.reload(); return; }
      lost = true;
      if (!S.away && canGoAway() && !S.stream) enterAway();
      setOnline(false);
      await sleep(delay);
      delay = Math.min(delay * 2, 5000);
    }
  }
}
function setOnline(on) {
  S.online = on;
  if (on) { $('banner').innerHTML = ''; return; }
  if (S.away) {
    const r = awayRoute(), n = outboxSize();
    $('banner').innerHTML = `<div class="banner info" role="status">${icon('cloud')}<span><b>Away mode.</b> The PC can't be reached, so you're using the copy saved on this device (${snapshot?.savedAt ? fmtDate(snapshot.savedAt) + ' ' + fmtTime(snapshot.savedAt) : 'earlier'}). Replies come straight from ${esc(r?.name || 'your away route')}${n ? ` · ${plural(n, 'change')} waiting to sync` : ''}.</span></div>`;
  } else {
    $('banner').innerHTML = `<div class="banner" role="alert">${icon('wifi')}Can't reach Automata on the PC. Your work is safe there; reconnecting…${awayRoute() ? '' : ' <button data-act="settings">Set up away mode</button>'}</div>`;
  }
}

// ---------------------------------------------------------------- rendering
// ----- on a phone: a title in the top bar, a back button inside a conversation, tabs elsewhere
const narrow = matchMedia('(max-width: 704px)');
function phoneChrome() {
  const detail = S.view === 'chat' || S.view === 'group' || S.view === 'graph';
  document.body.toggleAttribute('data-detail', detail);
  document.body.toggleAttribute('data-tabs', modesOn());
  const title = S.view === 'chat' ? (S.data?.chat?.title || '') : S.view === 'group' ? (S.group?.group?.name || '')
    : S.view === 'graph' ? 'Knowledge graph' : S.labPage ? 'Research Lab' : S.coding ? 'Code' : S.view === 'learn' ? 'Learn' : 'Automata';
  $('toptitle').textContent = title;
  // A plain chat gets the menu, like the home page. Pages opened from another page get a way back.
  const back = narrow.matches && detail && (S.view !== 'chat' || S.coding || S.labPage);
  const choose = $('choose'), act = back ? 'back' : narrow.matches ? 'drawer' : 'home';
  if (choose.dataset.act !== act) {
    choose.dataset.act = act;
    choose.innerHTML = icon(back ? 'back' : 'menu');
    choose.title = {back: 'Back', drawer: 'Menu', home: 'Home'}[act];
    choose.setAttribute('aria-label', choose.title);
  }
  window.Phone?.arrived();
}
narrow.addEventListener('change', () => S.state && phoneChrome());
let moneySelection = '', moneyQueue = Promise.resolve();
function shareModel() {
  if (!S.state?.on_pc || S.away || document.hidden || !['home','chat','code'].includes(S.view)) return;
  if (S.view === 'chat' && S.data?.chat?.id !== S.chatId) return;
  const {pid, model} = pickerTarget();
  const selection = JSON.stringify([pid, model]);
  if (!pid || !model || moneySelection === selection) return;
  moneySelection = selection;
  moneyQueue = moneyQueue.then(() => POST('/api/local-model', {pid,model}))
    .catch(() => {moneySelection = '';});
}
document.addEventListener('visibilitychange', () => {
  if (!document.hidden) {moneySelection = ''; shareModel();}
});
function render({keepScroll = false} = {}) {
  shareModel();
  if (!S.state) return;
  const y = scrollY, side = keepScroll ? main.querySelector('.layout>.aside')?.scrollTop : 0;
  const active = document.activeElement;
  const focusId = active?.id, sel = active && 'selectionStart' in active ? [active.selectionStart, active.selectionEnd] : null;
  renderNav();
  document.body.dataset.view = S.view;
  document.body.toggleAttribute('data-coding',!!S.coding);
  document.body.toggleAttribute('data-lab',!!S.labPage);
  phoneChrome();
  document.title = 'Automata — ' + (S.view === 'graph' ? 'Knowledge graph' : S.view === 'chat' && S.data ? S.data.chat.title
    : S.view === 'group' && S.group ? S.group.group.name : 'Chats');
  if(S.labPage){
    document.title='Automata — Research Lab';
    if(S.view==='papers')main.innerHTML=ResearchDesk.view();
    else {
      main.innerHTML=labView();
      Subagents.refresh(S.data?.messages.findLast(m=>acts(m).some(a=>a.tool==='lab')));
    }
  } else if (S.coding) {
    document.title='Automata — Code';
    main.innerHTML=S.away ? '<p>Reconnect to the host PC to use Code.</p>' : CodeMode.view();
  }
  else if (S.view === 'learn') {
    document.title = 'Automata — Learn';
    main.innerHTML = Learn.view();
    Learn.mount();
  }
  else if (S.view === 'graph') main.innerHTML = graphView();
  else if (S.view === 'group' && S.group) main.innerHTML = groupView();
  else if (S.view === 'chat' && S.data) main.innerHTML = chatView();
  else {
    // Keep the live canvas and camera mounted during background state updates.
    const desk=main.querySelector('.home.console > .desk');
    if(desk)desk.innerHTML=homeDesk();
    else main.innerHTML=homeView();
  }
  afterRender();
  if (keepScroll) {
    scrollTo(0, y);
    const aside = side && main.querySelector('.layout>.aside');
    if (aside) aside.scrollTop = side;
  }
  if (focusId && $(focusId) && focusId !== 'search') {
    const el = $(focusId);
    el.focus({preventScroll: true});
    if (sel && 'setSelectionRange' in el) try { el.setSelectionRange(sel[0], sel[1]); } catch { /* not a text input */ }
  }
  if(!S.labPage && focusId==='composer' && $('composer'))CodeMode.menu($('composer'));
  S.fresh = false;
}
function afterRender() {
  globalThis.Tray?.pins().catch(fail);
  const note = $('notetext');
  if (note && S.chatId) note.value = S.notes[S.chatId]?.value ?? '';
  const comp = $('composer');
  if (comp) { comp.value = S.drafts[draftKey()] || ''; autosize(comp); }
  if (S.view === 'graph') wireGraph();
  if (S.state) Stats.notice();
  window.Automata?.mount();
}
const draftKey = () => S.view === 'chat' ? S.chatId : S.labPage ? 'new-lab' : S.coding ? 'code:'+S.state?.code?.folder : 'new';
// Research, Swarm and the council belong to a chat, like its drafts: they stay as they were set until
// changed, and never carry over into another chat. S.research, S.swarm and S.council are this chat's.
for (const [name, unset] of [['research', false], ['swarm', null], ['council', null]]) Object.defineProperty(S, name, {
  get() {
    const v = S.modes[draftKey()]?.[name] ?? unset;
    return name === 'council' && v && S.state?.personas && !v.members.every(id => S.state.personas.some(p => p.id === id)) ? unset : v;
  },
  set(v) {
    const key = draftKey(), next = {...S.modes[key], [name]: v};
    if (v === unset) delete next[name];
    if (Object.keys(next).length) S.modes[key] = next; else delete S.modes[key];
    store.set('modes', S.modes);
  }
});
function moveModes(from, to) {  // a chat that has just been made takes what was set on the page it came from
  if (to && S.modes[from]) S.modes[to] = S.modes[from];
  delete S.modes[from];
  store.set('modes', S.modes);
}

function navList() {
  const st = S.state, q = S.search.trim().toLowerCase();
  const match = c => !q || c.title.toLowerCase().includes(q) || c.summary.toLowerCase().includes(q);
  const groups = st.groups || [];
  const members = new Map(groups.map(g => [g.id, []]));
  const loose = [];
  for (const c of st.chats) if (match(c)) (members.get(c.group_id) || loose).push(c);
  let html = groups.map(g => {
    const list = members.get(g.id);
    if (q && !list.length) return '';
    const open = !!q || !S.collapsed.has(g.id);
    const current = S.view === 'group' && S.groupId === g.id;
    return `<div class="navgroup ${open ? 'open' : ''}">
      <div class="grouprow ${current ? 'current' : ''}">
        <button class="grouptoggle" data-act="togglegroup" data-id="${g.id}" aria-expanded="${open}" aria-label="${open ? 'Collapse' : 'Expand'} ${esc(g.name)}">${icon('chevron')}</button>
        <button class="groupname" data-act="opengroup" data-id="${g.id}" ${current ? 'aria-current="page"' : ''}>${icon('folder')}<span>${esc(g.name)}</span><small>${g.chat_count}</small></button>
        <button class="rowmenu" data-act="groupmenu" data-id="${g.id}" aria-label="Options for ${esc(g.name)}" title="Group options">${icon('more')}</button>
      </div>
      ${open ? `<div class="group-chats">${list.map(chatRow).join('') || '<p class="chatlist-empty">Empty. Use a chat’s ⋯ menu to move it here.</p>'}</div>` : ''}
    </div>`;
  }).join('');
  if (groups.length && loose.length) html += `<div class="loose-label micro">Not in a group</div>`;
  html += loose.map(chatRow).join('');
  return html || `<p class="chatlist-empty">${q ? 'No chats match.' : 'No chats yet.'}</p>`;
}
function chatRow(c) {
  return `<div class="chatrow ${S.selecting ? 'selecting' : ''}" data-chat="${c.id}">${chatItem(c)}${S.selecting ? ''
    : `<button class="rowmenu" data-act="chatmenu" data-chat="${c.id}" aria-label="Options for ${esc(c.title)}" title="Chat options">${icon('more')}</button>`}</div>`;
}
function selbar() {
  if (!S.selecting) return '';
  const n = S.picked.size, off = n ? '' : 'disabled';
  return `<div class="selbar"><span><b>${n}</b> selected</span>
    <div class="selbtns"><button class="small-btn" data-act="bulkgroup" ${off}>${icon('folder')}Group</button>
    <button class="small-btn" data-act="bulkungroup" ${off}>Ungroup</button>
    ${S.state.on_pc ? `<button class="small-btn" data-act="bulkexport" ${off} title="Export selected chats as JSON">${icon('download')}Export</button>` : ''}
    <button class="small-btn danger" data-act="bulkdelete" ${off}>${icon('trash')}Delete</button>
    <button class="small-btn" data-act="selectmode">Done</button></div></div>`;
}
function renderNav() {
  $('open-library').hidden=!S.state?.on_pc || S.away;
  window.Voids?.nav();
  const st = S.state;
  $('chats').innerHTML = navList();
  if (S.dialog === 'chats' && modal.querySelector('.chatlist')) modal.querySelector('.chatlist').innerHTML = $('chats').innerHTML;
  $('selbar').innerHTML = selbar();
  $('selectbtn').setAttribute('aria-pressed', String(S.selecting));
  $('chatcount').textContent = pad2(st.chats.length);
  const graph = S.view === 'graph';
  const learning = S.view === 'learn';
  $('labbtn').hidden = $('codebtn').hidden = $('learnbtn').hidden = !modesOn();
  for (const [id, active] of [['home', !graph && !learning && !S.coding && !S.labPage], ['labbtn',!!S.labPage], ['codebtn', S.coding], ['learnbtn', learning]]) {
    if (active) $(id).setAttribute('aria-current', 'page');
    else $(id).removeAttribute('aria-current');
  }
  Study.nav();
  const p = defaultProfile();
  $('routebtn').innerHTML = (p ? routeDot(p) : icon('cpu')) + '<span class="route-label">Model routes</span>' + icon('down');
  $('routebtn').title = p ? `Default route: ${routeLabel(p)}` : 'Add a model route';
  $('storage').className = 'row';
  $('storage').innerHTML = icon('local') + 'Saved on this PC';
  $('storageinfo').textContent = st.profiles.length
    ? `Chats, notes and links live in Automata's database. New chats use ${p ? p.name : 'no route'}.`
    : 'Add a model route to start chatting.';
}
function chatItem(c) {
  const current = S.view === 'chat' && S.chatId === c.id;
  const busy = S.state.generating.includes(c.id) || ['pending', 'running'].includes(c.analysis_state);
  const picked = S.picked.has(c.id);
  return `<button class="chatitem" data-act="open" data-chat="${c.id}" ${current && !S.selecting ? 'aria-current="page"' : ''} ${S.selecting ? `aria-pressed="${picked}"` : ''}>
    ${S.selecting ? `<span class="pick ${picked ? 'on' : ''}" aria-hidden="true">${icon('check')}</span>` : icon(c.glyph)}<span><strong>${esc(c.title)}</strong><small>${fmtWhen(c.updated_at)} &middot; ${plural(c.message_count, 'message')}</small></span>
    ${busy ? '<i class="busy" title="Working" aria-label="Working"></i>' : c.suggested_count ? `<span class="sugg" title="${plural(c.suggested_count, 'related chat')} suggested" aria-label="Related chat suggested">${icon('spark')}</span>` : ''}
    ${c.linked_count ? `<span class="paired" title="Linked" aria-label="Linked">${icon('link')}</span>` : ''}</button>`;
}

// A title with one letter in a blinking pink block; automata.js scrambles it on arrival.
function tagWord(word, at) {
  return `<span class="sr-only">${esc(word)}</span><span class="word" aria-hidden="true">${[...word].map((c, i) =>
    `<span class="ch${i === at ? ' tag' : ''}">${esc(c)}</span>`).join('')}</span>`;
}

// ----- home
function homeView() {
  return `<div class="home console">
    <section class="vista" aria-label="Automata">
      <div class="horizon">
        <div class="title-plane">
          <div class="stamp"><i></i><time id="local-time"></time><span></span><time id="local-date"></time></div>
          <h1 id="name" class="tagword" data-word="Automata">${tagWord('Automata', 5)}</h1>
        </div>
        <button type="button" class="sculpture" aria-label="Exploded view of the core" title="Expand core" aria-pressed="false">
          <canvas id="core" aria-hidden="true"></canvas>
          <span class="core-caption">Drag to rotate &nbsp; / &nbsp; Click to <b>expand</b></span>
        </button>
      </div>
    </section>
    <div class="desk">${homeDesk()}</div>
  </div>`;
}
function homeDesk() {
  const {chats, groups, profiles} = S.state;
  const cards = chats.length ? chats.slice(0, 12).map(card).join('') : [
    ['routes', profiles.length ? 'Manage models' : 'Connect a model', 'Ollama, Claude or an API'],
    ['samples', 'Load sample chats', 'Explore four conversations'],
    ['settings', 'Personalize', 'Theme, behavior and devices']
  ].map(([act,title,detail],i) => `<button type="button" class="module" data-act="${act}">
    <canvas data-shape="${i}" aria-hidden="true"></canvas><span><strong>${title}</strong><small>${detail}</small></span>${icon('arrow')}</button>`).join('');
  return `
      ${composer(null)}
      <div class="shelf-head"><h2>${chats.length ? 'Recent chats' : 'Quick start'}</h2>
        ${chats.length ? `<button data-act="chats">All chats · ${chats.length}</button>` : ''}
      </div>
      <div class="rack">${cards}</div>
      ${groups?.length ? `<div class="shelf-head"><h2>Groups</h2><button data-act="newgroup">${icon('plus')}New group</button></div>
        <div class="rack">${groups.map(g => `<button class="module" data-act="opengroup" data-id="${g.id}">${icon('folder')}<span><strong>${esc(g.name)}</strong><small>${plural(g.chat_count, 'chat')}</small></span>${icon('arrow')}</button>`).join('')}</div>` : ''}
  `;
}
function card(c) {
  return `<button class="card" data-act="open" data-chat="${c.id}">
    <span class="row">${icon(c.glyph)}${fmtDate(c.updated_at)}</span>
    <strong>${esc(c.title)}</strong>
    <p>${esc(c.summary || (c.message_count ? 'Summary on its way.' : 'No messages yet.'))}</p>
    <span class="foot"><span>${plural(c.message_count, 'message')}</span>
    ${c.linked_count ? `<span class="violet">${icon('link')}${c.linked_count} linked</span>` : ''}
    ${c.suggested_count ? `<span class="violet">${icon('spark')}related</span>` : ''}</span></button>`;
}

// ----- chat
function chatView() {
  const d = S.data, c = d.chat, isSummary = S.tab === 'summary';
  const suggestions = d.links.filter(l => l.status === 'suggested');
  const linked = d.links.filter(l => l.status === 'linked');
  const showAside = S.showNote || S.showStats || (isSummary && suggestions.length);
  const facts = isSummary && !linked.length ? factsPanel() : '';
  const rail = !isSummary ? outline() : '';
  const cls = [isSummary ? 'mode-summary' : 'mode-transcript', isSummary && linked.length ? 'linked' : '',
    showAside ? '' : 'one', facts ? 'has-facts' : '', rail ? 'has-outline' : ''].filter(Boolean).join(' ');
  return `${header()}
    <div class="layout ${cls}">
      ${rail}
      <section class="article" id="content" aria-label="${isSummary ? 'Summary timeline' : 'Full transcript'}">
        ${isSummary ? timeline() : transcript()}
        ${composer(c)}
      </section>
      ${facts}
      <aside class="aside" ${showAside ? '' : 'hidden'}>${isSummary ? suggestions.map(proposal).join('') : ''}${notepad()}${S.showStats ? Stats.panel() : ''}</aside>
    </div>`;
}
function factsPanel() {
  const facts = S.data.facts || [];
  const topics = [...new Map(facts.filter(f => f.kind === 'topic').map(f => [f.norm, f])).values()];
  const decisions = facts.filter(f => f.kind === 'decision');
  if (!topics.length && !decisions.length) return '';
  return `<section class="facts" aria-label="Topics and decisions">
    ${topics.length ? `<div class="spread sectionhead"><h2>Topics</h2><span class="micro">${topics.length}</span></div>
      <div class="chips">${topics.map(t => `<button class="chip" data-act="topicnode" data-id="t:${esc(t.norm)}" title="Show in the knowledge graph">${icon('dot')}${esc(t.label)}</button>`).join('')}</div>` : ''}
    ${decisions.length ? `<div class="spread sectionhead"><h2>Decisions</h2><span class="micro">${decisions.length}</span></div>
      <div class="decisions">${decisions.map(f => f.message_id
        ? `<button class="decision" data-act="source" data-chat="${S.chatId}" data-msg="${f.message_id}">${icon('check')}<span>${esc(f.label)}</span>${icon('arrow')}</button>`
        : `<button class="decision" data-act="opennote" data-chat="${S.chatId}">${icon('note')}<span>${esc(f.label)}</span>${icon('arrow')}</button>`).join('')}</div>` : ''}
  </section>`;
}
function outline() {
  const ev = S.data.events;
  if (!ev.length) return '';
  return `<nav class="outline" aria-label="Key moments"><span class="micro">Key moments</span>
    ${ev.map(e => `<button data-act="jumpmsg" data-msg="${e.message_id}" ${S.highlight === e.message_id ? 'aria-current="true"' : ''}>
      <time>${e.at ? fmtTime(e.at) : ''}</time><span>${esc(e.title)}</span></button>`).join('')}</nav>`;
}
function header() {
  const d = S.data, c = d.chat, isSummary = S.tab === 'summary';
  const words = c.title.split(/\s+/);
  const first = words.shift();
  const p = routeOf(c);
  const count = d.messages.length;
  let summary = c.summary ? esc(c.summary) : '';
  if (!summary) summary = count ? 'Automata writes the summary and timeline after each reply.' : 'A fresh conversation. Say something below; the summary and timeline follow the first reply.';
  const st = c.analysis_state;
  let line = '';
  if (st === 'pending' || st === 'running') line = `<div class="analysis-line">${routeDot(p)}${st === 'running' ? 'Updating summary' : 'Summary queued'} via ${esc(p?.name || 'route')}</div>`;
  else if (st === 'waiting') line = `<div class="analysis-line error waiting" role="status">${icon('lock')}<span>${esc(c.analysis_error || 'Summary waiting for a trusted local route.')}</span><button data-act="pickroute">Pick a local route</button></div>`;
  else if (st === 'error') line = `<div class="analysis-line error" role="status">${icon('spark')}<span>Summary didn't update: ${esc(c.analysis_error || 'unknown error')}</span><button data-act="analyze">Try again</button></div>`;
  return `${heroStart()}
      <div class="eyebrow"><i aria-hidden="true" class="signal"></i>${fmtDate(c.created_at)}<span class="slash">/</span><span class="meta-count routeinfo">${c.sample ? 'Sample chat' : routeDot(p) + esc(p ? p.name : 'No route')}</span>${c.stay_local ? `<span class="slash">/</span><span class="policy-tag" title="Only trusted local routes see this chat">${icon('lock')}Stays local</span>` : ''}<span class="compact-meta">${plural(count, 'msg')}</span></div>
      <h1 id="name" class="${c.title.length > 24 ? 'longest' : c.title.length > 13 ? 'longer' : ''}">${esc(first)} ${words.length ? `<span>${esc(words.join(' '))}</span>` : ''}</h1>
      <p class="${c.summary ? '' : 'pending'}">${summary}</p>${line}
    </section>
    <nav class="tabs ${S.from ? 'has-back' : ''}" aria-label="Chat views">
      <button class="tab" id="summary" data-act="summary" ${isSummary ? 'aria-current="page"' : ''}>${icon('timeline')}Summary</button>
      <button class="tab" id="transcript" data-act="transcript" ${!isSummary ? 'aria-current="page"' : ''}>${icon('chats')}Transcript<span class="num">${count}</span></button>
      ${S.from ? `<button class="return" data-act="return" id="return">${icon('back')}${S.from.label}</button>` : ''}
      <button id="note-toggle" class="notetoggle" data-act="note" aria-controls="note-area" aria-pressed="${S.showNote}">${icon('note')}Notepad</button>
      <button id="stats-toggle" class="notetoggle statstoggle" data-act="stats" aria-controls="stats-area" aria-pressed="${S.showStats}" title="Context, timings and token usage">${icon('bars')}Stats</button>
      <button class="round" data-act="chatopts" id="chatopts" aria-label="Chat options" title="Chat options">${icon('more')}</button>
    </nav>`;
}
function eventTime(e, chat) {
  if (!e.at) return '<time>--:--</time>';
  return `<time datetime="${new Date(e.at * 1000).toISOString()}">${fmtTime(e.at)}${sameDay(e.at, chat.created_at) ? '' : `<small>${fmtDate(e.at).slice(0, -5)}</small>`}</time>`;
}
function eventButton(chat, e, compact = false, preview = false) {
  const time = eventTime(e, chat);
  return `<button class="event" id="${preview ? 'review' : 'event'}-${e.id}" data-act="source" data-chat="${chat.id}" data-msg="${e.message_id}" aria-label="${esc(e.title)}. Open the source message in ${esc(chat.title)}">
    ${compact ? '' : time}<span class="event-dot" aria-hidden="true"></span>
    <span class="evtext">${compact ? time : ''}<strong>${esc(e.title)}</strong>${preview ? '' : `<span class="snippet">${esc(e.short)}</span>`}</span>${icon('arrow')}
  </button>`;
}
function lane(chat, events, {compact = false, cls = '', preview = false, unlink = false, tone = null} = {}) {
  return `<section class="lane ${cls}" aria-label="${esc(chat.title)} timeline" ${tone ? `style="--tone:${tone};--soft:color-mix(in srgb,${tone} 18%,transparent)"` : ''}>
    ${compact ? `<h3><span>${esc(chat.title)}</span>${unlink ? `<button data-act="unlink" data-other="${chat.id}" aria-label="Unlink ${esc(chat.title)}">${icon('unlink')}Unlink</button>` : ''}</h3>` : ''}
    ${events.length ? events.map(e => eventButton(chat, e, compact, preview)).join('') : '<p class="muted" style="padding:12px 0;color:var(--faint)">No timeline yet.</p>'}</section>`;
}
function timeline() {
  const d = S.data, c = d.chat;
  const linked = d.links.filter(l => l.status === 'linked');
  const dismissed = d.links.filter(l => l.status === 'dismissed');
  let body;
  if (!d.events.length && !linked.length) {
    body = d.messages.length
      ? `<div class="empty"><strong>No timeline yet</strong>${c.analysis_state === 'error' ? 'The last summary attempt failed (see above).' : 'It appears here once Automata has summarized the conversation.'}
         <br><button class="btn flat" data-act="transcript">${icon('chats')}Read the transcript</button></div>`
      : `<div class="empty"><strong>Nothing here yet</strong>Each important moment of the conversation will show up here, linked to the exact message it came from.</div>`;
  } else if (linked.length) {
    const tones = ['alt', 'alt alt2', 'alt alt3'];
    body = `<div class="split ${linked.length > 1 ? 'many' : ''} ${S.fresh ? 'fresh' : ''}">${lane(c, d.events, {compact: true})}${linked.map((l, i) => lane(l.chat, l.events || [], {compact: true, cls: tones[i % 3], unlink: true})).join('')}</div>`;
  } else {
    body = lane(c, d.events);
  }
  return `<div class="spread sectionhead"><h2>${linked.length ? 'Parallel timelines' : 'Timeline'}</h2>
      ${d.events.length && !linked.length ? `<span class="source-tip">${icon('arrow')}Open a source message</span>` : ''}</div>
    ${body}
    ${dismissed.length ? `<div class="recovery"><span>${plural(dismissed.length, 'suggestion')} dismissed</span><span class="dismissed-list">${dismissed.map(l => `<button class="textlink" data-act="restore" data-other="${l.other}">Undo: ${esc(l.chat.title)}</button>`).join('')}</span></div>` : ''}`;
}
function proposal(l) {
  return `<section class="proposal" aria-labelledby="related-${l.other}">
    <div class="spread"><span class="micro">${icon('spark')}Related chat</span><button class="round" data-act="dismiss" data-other="${l.other}" aria-label="Dismiss suggestion" title="Dismiss suggestion">${icon('close')}</button></div>
    <h3 id="related-${l.other}">${esc(l.chat.title)}</h3>
    <p>${esc(l.reason)}</p>
    <div class="actions"><button class="btn flat" data-act="preview" data-other="${l.other}">Preview</button><button class="btn hot" data-act="link" data-other="${l.other}">${icon('link')}Link timelines</button></div>
  </section>`;
}
function notepad() {
  const n = S.notes[S.chatId] || {};
  return `<section id="note-area" class="notebox" ${S.showNote ? '' : 'hidden'}>
    <div class="notehead"><label for="notetext">${icon('note')}Notepad</label>
    <span id="save" class="save" role="status">${noteStatus(n)}</span></div>
    <textarea spellcheck="true" rows="6" id="notetext" placeholder="Notes for ${esc(S.data.chat.title)}. Automata reads these when it answers…" aria-describedby="notefor"></textarea>
    <div class="notefoot" id="notefor">${icon('lock')}Only this chat's replies see this note</div>
  </section>`;
}
function noteStatus(n) {
  if (n.error) return `<span class="warn">Not saved yet, retrying</span>`;
  if (n.dirty || n.inflight) return 'Saving…';
  return icon('check') + 'Saved';
}
function transcript() {
  const d = S.data;
  if (!d.messages.length) return `<div class="spread sectionhead"><h2>Transcript</h2></div>
    <div class="empty"><strong>No messages yet</strong>Write to ${esc(Personas.speaker())} below. ${routeOf(d.chat) ? `This chat uses ${esc(routeLabel(routeOf(d.chat)))}.` : 'Pick a model route first.'}</div>`;
  const last = d.messages[d.messages.length - 1];
  const unanswered = last.role === 'user' && !S.stream && !d.generating && !S.away;
  return `<div class="spread sectionhead"><h2>Transcript</h2><span class="micro">${plural(d.messages.length, 'message')}</span></div>
    <div id="messages">${d.messages.map(m => message(m, m === last)).join('')}</div>
    ${unanswered ? `<div class="msg-note" style="margin:4px 0 0 43px"><button class="textlink" data-act="retry">Get ${esc(Personas.speaker())}’s reply</button></div>` : ''}`;
}
const CUT_OFF = "Cut off at the model's output limit.";
function message(m, isLast) {
  const bot = m.role === 'assistant';
  const active = S.highlight === m.id;
  const streaming = m.status === 'streaming';
  const p = profileById(m.profile_id);
  let extra = '';
  const panel = bot ? labPanel(m) : '';
  const canRetry = isLast && !S.away && !panel;
  if (m.status === 'error') extra = `<div class="msg-error" role="alert"><span>${esc(m.error || 'The reply failed.')}</span>${canRetry ? `<button data-act="retry">Try again</button><button data-act="pickroute">Switch route</button>` : ''}</div>`;
  // The server keeps a reply that hit the model's output limit (see CUT_OFF in core/server.py).
  const cutOff = bot && m.status === 'stopped' && m.context_note?.includes(CUT_OFF);
  if (cutOff) extra = `<div class="msg-note">Cut off at the model’s output limit${canRetry ? ` &middot; <button class="textlink" data-act="continuereply">Continue</button> &middot; <button class="textlink" data-act="retry">Regenerate</button>` : ''}</div>`;
  else if (m.status === 'stopped') extra = `<div class="msg-note">Stopped${canRetry ? ` &middot; <button class="textlink" data-act="retry">Regenerate</button>` : ''}</div>`;
  if(panel) extra = (m.status==='error'?extra:'') + panel;
  const failedCheck = bot && m.context_note?.includes('Check failed.');
  const shownNote = cutOff ? m.context_note.replace(/Cut off at the model's output limit\.[^.]*\.\s*/, '').trim() : m.context_note;
  if (shownNote && !failedCheck) extra += `<div class="msg-note policy-note">${icon(/privacy|local.only|stays local/i.test(shownNote) ? 'lock' : 'note')}${esc(shownNote)}</div>`;
  const copy = !streaming && m.content ? `<button class="tool${bot ? ' show' : ''}" data-act="copy" data-msg="${m.id}">${icon('copy')}${bot ? 'Copy answer' : 'Copy'}</button>` : '';
  const tools = streaming || S.away ? copy : `${copy}
      ${bot && m.content && modesOn() ? `<button class="tool show" data-voice="read" data-mid="${m.id}">${icon('headset')}Read aloud</button>`:''}
      ${!bot && !S.labPage && !S.coding && modesOn() ? `<a class="tool" href="#/lab/from/${S.chatId}/${m.id}">Open in Research Lab</a>`:''}
      ${isLast && bot && !S.labPage && m.status === 'ok' && !S.stream ? `<button class="tool" data-act="retry">${icon('retry')}Regenerate</button>` : ''}
      <button class="tool danger" data-act="delmsg" data-msg="${m.id}">${icon('trash')}Delete</button>
      <button class="tool msg-more" data-phone="message" data-msg="${m.id}" aria-label="More for this message" aria-haspopup="dialog">${icon('more')}</button>`;
  return `<article id="m-${m.id}" class="message ${bot ? 'answer' : 'question'} ${active ? 'is-source' : ''} ${streaming ? 'streaming' : ''}" tabindex="-1">
    ${Personas.ofMessage(m)}
    <div style="min-width:0"><h3>${bot ? esc(Personas.nameOf(m)) : 'You'} <time ${pref('showTimes', true) ? '' : 'hidden'} datetime="${new Date(m.created_at * 1000).toISOString()}">${sameDay(m.created_at, Date.now() / 1000) ? fmtTime(m.created_at) : fmtDate(m.created_at) + ' ' + fmtTime(m.created_at)}</time>${active ? '<span class="mark">Source</span>' : ''}${streaming ? genStatus(m) : ''}</h3>
    ${bot ? Personas.council(m) + thinkingBlock(m, streaming) : ''}
    ${failedCheck ? `<div class="msg-error answer-warning" role="alert"><span>${esc(m.context_note)}</span></div>` : ''}
    <div class="body">${bot ? ResearchDesk.cite(md(m.content, streaming, !!S.labPage || acts(m).some(a=>a.tool==='lab')),m) : `<p>${userText(m.content).replace(/\n/g, '<br>')}</p>`}</div>${bot ? goalBlock(m, isLast) + todoBlock(m, isLast) + activityBlock(m) : ''}${extra}
    <div class="meta">${!streaming && m.content && !m.id.startsWith('tmp-')?`<button class="tool" data-hold="pin" data-id="${m.id}">Pin</button>${bot?`<button class="tool" data-hold="hold" data-id="${m.id}">Hold</button>`:''}`:''}${bot && m.model && pref('showModel', true) ? `<span class="micro">${esc(p ? p.name + ' · ' : '')}${esc(m.model)}</span>` : ''}${tools}</div></div></article>`;
}
const labDrafts = new Map();
const labSetup = () => labDrafts.get(draftKey()) || {count:5, proposals:[]};
function labHint(){
  const {count,proposals}=labSetup();
  return `<button type="button" class="textlink" data-act="lab-setup">${count} generated${proposals.length?' + '+proposals.length+' yours':''} · Edit approaches</button>
    · ${ResearchDesk.hint()}<div>Three rounds with peer review. Pause or steer anytime.</div>`;
}
function editLab(){
  const key=draftKey(), {count,proposals}=labSetup();
  showModal('lab-setup',modalHead('Research approaches')+`<form id="lab-setup">
    <div class="modal-body">
      <label class="field">Generated approaches
        <select class="input" id="lab-count">${[2,3,4,5,6,7,8].map(n=>`<option value="${n}" ${n===count?'selected':''}>${n}</option>`).join('')}</select>
      </label>
      <p>Each approach gets an agent and a peer review. More approaches take longer.</p>
      <label class="field">Your approaches · optional
        <textarea class="input" id="lab-ideas" rows="5" placeholder="Try a streaming algorithm with constant memory.&#10;Compare against a lookup table.">${esc(proposals.join('\n'))}</textarea>
        <small>One per line, up to three. Each gets the same review as a generated approach.</small>
      </label>
      <div id="lab-total" role="status"></div>
    </div>
    <div class="modal-actions"><button type="button" class="btn flat" data-act="close">Cancel</button>
      <button class="btn hot" id="lab-save">Apply</button></div></form>`);
  const form=$('lab-setup');
  function read(){
    const count=Number($('lab-count').value);
    const proposals=$('lab-ideas').value.split('\n').map(s=>s.trim()).filter(Boolean);
    const duplicates=new Set(proposals.map(s=>s.toLowerCase().replace(/\s+/g,' '))).size!==proposals.length;
    const error=proposals.length>3?'Enter up to three approaches.':proposals.some(s=>s.length>2000)?'Limit each approach to 2,000 characters.':duplicates?'Remove duplicate approaches.':'';
    $('lab-total').textContent=error || (count+proposals.length)+' approaches in the first round';
    $('lab-save').disabled=!!error;
    return !error && {count,proposals};
  }
  form.oninput=read;
  read();
  form.onsubmit=e=>{
    e.preventDefault();
    const value=read();
    if(!value)return;
    labDrafts.set(key,value);
    closeModal();
    updateModes();
  };
}
function labView(){
  const chats=S.state.chats.filter(c=>S.state.lab_chats?.includes(c.id));
  const m=S.data?.messages.findLast(m=>acts(m).some(a=>a.tool==='lab'));
  const title=S.data?.chat.title || 'Swarm Research';
  return `<div class="code-layout lab-layout"><aside class="code-tasks">
    <div class="code-caption">Research Lab</div>
    <a class="code-project" href="#/lab">${icon('plus')} New problem</a>
    <button type="button" class="sheet-btn" data-act="sheet" data-sheet="lab" aria-expanded="${S.sheet==='lab'}">${icon('layers')}Approaches</button>
    <nav>${chats.map(c=>`<a href="#/lab/${c.id}" data-chat="${c.id}" title="${esc(c.title)} · right-click for more" ${S.chatId===c.id?'aria-current="page"':''}>${icon(S.state.generating.includes(c.id)?'spark':'layers')}<span>${esc(c.title)}</span></a>`).join('')||'<p>Your research runs will appear here.</p>'}</nav>
    </aside><section class="code-main" id="content">
      ${ResearchDesk.tabs()}
      <div class="code-caption">Swarm Research · Three rounds${S.data?.chat?`<button type="button" data-act="exportchat" data-chat="${S.data.chat.id}" title="Download a PDF report of the problem, recommendation, every round's decisions and the working notes">${icon('download')}Export</button>`:''}</div>
      <h1>${esc(title)}</h1>
      <div id="agent-strip"></div>
      ${S.data?transcript():'<p>Give the team a problem. Each agent develops one approach, challenges its peers and proposes what to keep. The strongest ideas advance to the next round.</p>'}
      ${composer(S.data?.chat||null)}
    </section><aside class="code-progress${S.sheet==='lab'?' open':''}" id="lab-board" aria-label="Approaches and decisions">${labSheetHead()}${labBoard(m)}</aside>${S.sheet==='lab'?'<button type="button" class="sheet-scrim" data-act="sheet" data-sheet="lab" aria-label="Close"></button>':''}</div>`;
}
// On a phone the board is a sheet; this is its title and close button (hidden on wide screens).
const labSheetHead=()=>`<div class="sheet-head"><strong>Approaches</strong><button type="button" class="round" data-act="sheet" data-sheet="lab" aria-label="Close">${icon('close')}</button></div>`;
function labBoard(m){
  const log=m?acts(m).filter(a=>a.tool==='lab'):[];
  const decisions=log.filter(a=>a.decision);
  const first=log.find(a=>a.candidates);
  const phase=log.filter(a=>a.stage).at(-1);
  const pending=!m||m.status==='streaming';
  const info=m?.status==='ok'?'Recommendation ready':!pending?'Paused':m?'Generating approaches':'Awaiting a problem';
  if(!first)return `<div class="code-caption">Approaches</div><p>${info}</p>
    <p>Each candidate will appear here with its review status. Open a round to compare the reasons for keeping or dropping each one.</p>`;
  const sections=[...decisions];
  const next=decisions.length+1;
  if(!decisions.length || (phase && Number(phase.stage.split('.')[0])===next)){
    const last=decisions.at(-1);
    const candidates=last?last.decision.keep.map(i=>last.candidates[i-1]):first.candidates;
    if(last&&candidates.length===1)candidates.push('Counterexample and fallback');
    sections.push({candidates,own:last?0:first.own});
  }
  const stages=new Set(log.map(a=>a.stage));
  return `<div class="code-caption">Approaches · ${first.candidates.length}</div>
    ${sections.map(({candidates,decision,own},r)=>`<details class="lab-round" ${r===sections.length-1?'open':''}>
      <summary>Round ${r+1} · ${decision?decision.keep.length+' kept / '+(candidates.length-decision.keep.length)+' dropped':pending?'In review':info}</summary>
      ${candidates.map((idea,i)=>{
        const kept=decision?.keep.includes(i+1);
        const label=decision?(kept?'Keep':'Drop'):stages.has((r+1)+'.review.'+(i+1))?'Reviewed':stages.has((r+1)+'.work.'+(i+1))?'Reported':'Proposed';
        return `<article><b class="${kept?'kept':''}">${i+1} · ${label}${i<own?' · Yours':''}</b>
        <p>${mathLabel(idea)}</p>${decision?`<small>${mathLabel(decision.reasons[i])}</small>`:''}</article>`;
      }).join('')}</details>`).join('')}`;
}
function labPanel(m) {
  if (!modesOn() || !acts(m).some(a=>a.tool==='lab') || m.status==='ok') return '';
  const live=m.status==='streaming';
  const control=(action,label)=>`<button class="btn flat" data-act="lab-control" data-id="${action}" data-msg="${m.id}">${label}</button>`;
  return `<div class="lab-panel"><strong>${live?'Research Lab':'Research paused'}</strong>
    ${live?control('pause','Pause'):control('resume','Resume')}
    ${control('steer',live?'Steer':'Steer & resume')}${control('finish','Conclude now')}</div>`;
}
async function controlLab(mid, action) {
  const url=`/api/chats/${S.chatId}/lab/${mid}`;
  const live=S.data.messages.find(m=>m.id===mid)?.status==='streaming';
  if(action==='steer'){
    showModal('lab',modalHead('Guide the next step')+`<form id="lab-form">
      <div class="modal-body"><label class="field">What should the team prioritize?
      <textarea class="input" id="lab-direction" rows="4" maxlength="3000" required autofocus placeholder="Explore option 2 further and compare its worst-case cost."></textarea></label>
      <small>Completed work stays in the transcript. Your direction applies from the next step.</small></div>
      <div class="modal-actions"><button class="btn hot">${live?'Send direction':'Resume with direction'}</button></div></form>`);
    $('lab-form').onsubmit=async e=>{
      e.preventDefault();
      const direction=$('lab-direction').value.trim();
      if(!direction)return;
      const btn=e.currentTarget.querySelector('button');
      btn.disabled=true;
      try{
        await POST(url,{action:live?'steer':'resume',direction});
        closeModal();
        if(!live)await refresh();
        toast('Direction saved');
      }catch(err){fail(err)}finally{btn.disabled=false}
    };
    return;
  }
  await POST(url,{action});
  if(!live)await refresh();
  else toast(action==='pause'?'Pausing at the last saved step…':'Concluding after this step…');
}
function swarmButton() {
  const auto = S.state.swarm_auto && S.swarm === null && !(S.research && !S.coding);
  const label = auto ? 'Swarm · Auto' : S.swarm === false ? 'Swarm · Off' : 'Swarm';
  const hint = auto ? 'Automatic on hard questions. Click to use Swarm for every reply in this chat.'
    : S.swarm ? 'Swarm is on in this chat. Click to turn off.'
    : S.swarm === false ? 'Off in this chat. Click to restore Auto.' : 'Use a team of models in this chat.';
  return `<button type="button" class="tool access-btn swarm-btn" data-act="swarm" aria-label="${label}"
    aria-pressed="${auto ? 'mixed' : !!S.swarm}" title="${hint} Configure in Settings → Swarm.">${icon('graph')}<span>${label}</span></button>`;
}
function updateModes() {

  const hint=$('lab-hint');
  if(hint){hint.hidden=!S.labPage;hint.innerHTML=labHint();}
  document.querySelector('.research-btn')?.setAttribute('aria-pressed', S.research);
  const button = document.querySelector('.swarm-btn');
  if (button) button.outerHTML = swarmButton();
  Personas.refreshButton();
}
function addModes(payload) {
  if (!payload.lab && !payload.research && S.swarm !== null && document.querySelector('.swarm-btn')) payload.swarm = S.swarm;
  if (!payload.lab && S.council && document.querySelector('.who-btn')) payload.council = S.council;
}
function queueList(items, busy) {
  if(!items?.length)return '';
  return `<div class="queue-title">Queued · ${items.length}
    ${busy?'':`<button type="button" class="textlink" data-act="resumequeue" data-id="${items[0].id}">Resume queue</button>`}</div>
    ${items.map((q,i)=>`<div class="queue-item"><span>${i+1} · ${esc(q.preview)}</span>
      <button type="button" class="textlink" data-act="unqueue" data-id="${q.id}">Remove</button></div>
      ${q.error?`<div class="msg-error">${esc(q.error)}</div>`:''}`).join('')}`;
}
function showQueue(cid, items) {
  if(S.data?.chat.id!==cid)return;
  S.data.queue=items;
  const box=$('queued-turns');
  if(box)box.innerHTML=queueList(items, S.data.generating || S.stream?.chatId===cid || S.state.generating.includes(cid));
}
async function changeQueue(action,id){
  const cid=S.chatId;
  const res=await POST('/api/chats/'+cid+'/queue',{action,id});
  showQueue(cid,res.queue);
  if(!S.stream)await refresh();
}
const queuePending = new Set();
async function queueTurn(cid,payload,comp,interrupt){
  if(queuePending.has(cid))return;
  queuePending.add(cid);
  const original=comp.value;
  try{
    const result=await POST('/api/chats/'+cid+(payload.lab?'/lab/start':'/send'),{...payload,delivery:interrupt?'interrupt':'queue'});
    if(S.drafts[cid]===original){S.drafts[cid]='';saveDrafts()}
    if(payload.lab)labDrafts.delete(cid);
    Workspace.clear(cid);
    if(S.chatId===cid){
      if(comp.value===original){comp.value='';autosize(comp)}
      $('attachments')?.replaceChildren();
      updateModes();
      showQueue(cid,result.queue);
      comp.focus();
    }
    if(!S.stream)await refresh();
  }catch(e){fail(e)}finally{queuePending.delete(cid)}
}
function composer(chat) {
  const away = S.away ? awayRoute() : null;
  const route = chat ? routeOf(chat) || defaultProfile() : (profileById(S.newRoute) || defaultProfile());
  const p = away ? {name: away.name, model: away.model, local: false}
    : route && {...route, model: (chat ? chat.model : S.newModel) || route.model};
  const busy = chat && (S.stream?.chatId === chat.id || S.state.generating.includes(chat.id));
  let policy = '';
  if (chat?.stay_local && S.away) {
    policy = `<div class="policy-bar">${icon('lock')}<span>This chat stays local, so sending waits for the PC. Your draft is kept.</span>
      <button type="button" class="textlink" data-act="freshcloud" data-chat="${chat.id}">Fresh cloud chat</button>
      <button type="button" class="textlink" data-act="allowcloud" data-chat="${chat.id}">Use the cloud…</button></div>`;
  } else if (chat?.stay_local && route && !route.trusted) {
    policy = `<div class="policy-bar">${icon('lock')}<span>This chat stays local, but “${esc(route.name)}” isn't a trusted local route.</span>
      <button type="button" class="textlink" data-act="pickroute">Pick a local route</button></div>`;
  }
  const blocked = !!policy;
  const replay = chat && S.data?.chat.id === chat.id && S.data.replay;
  return `<form class="composer" id="composer-form" autocomplete="off">
    ${policy}
    <div id="queued-turns">${chat&&!S.away?queueList(S.data?.queue,busy):''}</div>
    ${replay ? `<div class="policy-bar" role="status">${icon('retry')}<span>Regenerating reply ${replay.current} of ${replay.total}</span>
      <progress aria-label="Replies completed" value="${replay.current-1}" max="${replay.total}"></progress></div>` : ''}
    <div class="composer-box${busy ? ' generating' : ''}">
      ${S.labPage ? `<div id="lab-hint">${labHint()}</div>`:''}
      <div id="attachments">${Workspace.chips()}</div>
      <label class="sr-only" for="composer">Message ${esc(Personas.speaker())}</label>
      <div class="ink-wrap"><textarea id="composer" rows="1" placeholder="${S.labPage?'What problem should the agents investigate?':S.coding?'Describe a change':`Message ${esc(Personas.speaker())}`}"></textarea><div id="composer-ink" aria-hidden="true" hidden></div></div>
      ${busy && !S.away?`<div class="queue-actions">
        <button type="button" data-act="queue" class="btn hot" title="Send after the current reply">Queue</button>
        <button type="button" class="btn flat" data-act="interrupt" title="Stop the current reply and send this message first">Interrupt &amp; send</button>
      </div>`:''}
      ${S.labPage?'':`<div id="think-note" class="think-note" role="status" hidden>${icon('spark')}Maximum thinking for this message</div>`}
      <div id="compact-line" class="compact-line" role="status" hidden></div>
      <div class="composer-bar">
        ${S.labPage?'':`<button type="button" class="tool plus-btn" data-phone="tools" title="Add files and tools" aria-label="Add files and tools" aria-haspopup="menu">${icon('plus')}</button>`}
        ${S.labPage?'':Workspace.controls()}
        ${S.labPage ? '' : CodeMode.controls()}
        ${S.coding || S.away || S.labPage ? '' : `<button type="button" class="tool access-btn research-btn" data-act="research" aria-pressed="${S.research}" title="Deep research is on: plans searches, reads up to 10 pages and cites them. Click to turn it off">${icon('search')}<span>Web research</span></button>`}
        ${!S.labPage && !S.away && S.state.on_pc && p?.trusted ? swarmButton() : ''}
        ${Personas.button()}
        ${S.state.on_pc&&!S.away&&!S.labPage?`<button type="button" class="tool" data-manage="tools" aria-label="Skills and add-ons">${icon('layers')}</button>`:''}
        <span class="bar-gap"></span>
        ${S.away ? `<span class="hint dest">${icon('cloud')}Sends to ${esc(awayHost())}</span>` : ''}
        <button type="button" class="routepick" data-act="pickroute" title="${esc(p ? routeLabel(p) + '. Choose another model' : 'Choose a model')}" aria-label="Model: ${esc(p ? routeLabel(p) : 'none')}">${routeDot(p)}<span>${esc(p ? p.model || p.name : 'Select model')}</span>${icon('down')}</button>
        ${!S.labPage&&!S.coding&&modesOn()?`<button type="button" data-voice="chat" class="tool voice-btn" title="Voice conversation" aria-label="Voice conversation">${icon('headset')}</button>`:''}
        ${busy ? `<button type="button" class="btn send icon-send" data-act="stop" title="Stop" aria-label="Stop">${icon('stop')}</button>`
               : blocked ? `<button type="submit" class="btn send" title="Sending is paused for this chat">${icon('lock')}Paused</button>`
               : !p ? `<button type="button" class="btn hot send" data-act="routes">${icon('plus')}Add route</button>`
               : S.labPage ? `<button type="submit" class="btn hot send">${icon('send')}Start research</button>`
               : `<button type="submit" class="btn hot send icon-send" title="Send · ${pref('sendKey', 'enter') === 'ctrl' ? 'Ctrl+Enter' : 'Enter'}" aria-label="Send">${icon('send')}</button>`}
      </div>
    </div>
  </form>`;
}
// ----- a guess at the next message (core/next_message.py), greyed out in the empty message box
const guesses = new Map();  // chat id -> {text, after}: the reply it follows
function guessNow() {
  const g = S.view === 'chat' && !S.away && !S.labPage && guesses.get(S.chatId);
  const last = S.data?.chat.id === S.chatId ? S.data.messages.at(-1) : null;
  return g && g.text && last?.id === g.after && !S.stream && !S.following && !$('composer')?.value ? g.text : '';
}
function paintGuess(t) {
  const wrap = t.closest('.ink-wrap');
  if (!wrap) return;
  const text = guessNow();
  let ghost = $('guess');
  wrap.classList.toggle('guessing', !!text);
  if (!text) { ghost?.remove(); t.removeAttribute('aria-describedby'); return; }
  if (!ghost) {
    ghost = document.createElement('div');
    ghost.id = 'guess';
    ghost.innerHTML = `<span></span><button type="button" data-act="useguess"></button>`;
    wrap.append(ghost);
  }
  ghost.querySelector('span').textContent = text;
  const key = ghost.querySelector('button');
  key.textContent = coarse() ? 'Use' : 'Tab';
  key.setAttribute('aria-label', 'Use the suggested message: ' + text);
  const look = getComputedStyle(t);
  for (const k of ['font', 'letterSpacing', 'padding']) ghost.style[k] = look[k];
  t.style.height = Math.max(t.offsetHeight, ghost.offsetHeight) + 'px';
}
function useGuess() {
  const comp = $('composer'), text = guessNow();
  if (!comp || !text) return false;
  comp.value = text;
  comp.focus();
  comp.dispatchEvent(new Event('input', {bubbles: true}));
  return true;
}
function dropGuess() {
  if (!guessNow()) return false;
  guesses.delete(S.chatId);
  autosize($('composer'));
  return true;
}
async function guessNext(cid) {
  const last = S.data?.messages.at(-1);
  if (S.settings?.predict_next === false || S.away || S.labPage || S.chatId !== cid || S.view !== 'chat' || document.hidden
    || S.stream || S.following || S.data?.queue?.length || last?.role !== 'assistant' || last.status !== 'ok' || guesses.get(cid)?.after === last.id || $('composer')?.value) return;
  guesses.set(cid, {text: '', after: last.id});
  try {
    const {text, after} = await POST(`/api/chats/${cid}/next`);
    guesses.set(cid, {text, after});
    if (S.chatId === cid && $('composer')) autosize($('composer'));
  } catch { /* a guess is never worth an error */ }
}
const ULTRA = /\bultrathink\b/i;  // the same word core/commands.py looks for
function autosize(t) {
  t.style.height = 'auto';
  t.style.height = Math.min(t.scrollHeight + 2, innerHeight * .38) + 'px';
  if ($('think-note')) $('think-note').hidden = !ULTRA.test(t.value);
  inkUltra(t);
  if (t.id === 'composer') paintGuess(t);
}
const ultraHTML = text => esc(text).replace(/\bultrathink\b/gi, '<span class="ultra">$&</span>');
// A text box can't colour one word. While it holds "ultrathink", the box keeps the caret and the
// editing, its own letters are hidden, and this copy laid exactly over it draws them.
const inkFit = new ResizeObserver(([seen]) => inkUltra(seen.target));  // the sidebar and notepad change its width
function inkUltra(t) {
  const ink = $('composer-ink');
  if (!ink || t.id !== 'composer') return;
  const on = !!$('think-note') && t.value.length < 20000 && ULTRA.test(t.value);
  t.classList.toggle('inked', on);
  ink.hidden = !on;
  if (!on) { inkFit.disconnect(); ink.replaceChildren(); return; }
  if (inkUltra.box !== t || !ink.firstChild) { inkFit.disconnect(); inkFit.observe(t); inkUltra.box = t; }
  const look = getComputedStyle(t);
  for (const k of ['font', 'letterSpacing', 'wordSpacing', 'fontKerning', 'fontFeatureSettings', 'textIndent', 'tabSize', 'padding']) ink.style[k] = look[k];
  Object.assign(ink.style, {left: t.offsetLeft + t.clientLeft + 'px', top: t.offsetTop + t.clientTop + 'px',
    width: t.clientWidth + 'px', height: t.clientHeight + 'px'});
  ink.innerHTML = ultraHTML(t.value) + '\u200b';  // so an empty last line still has height
  ink.scrollTop = t.scrollTop;
  // Typing redraws the copy; keep the shimmer moving instead of starting over at each letter.
  ink.getAnimations({subtree: true}).forEach(a => { a.startTime = 0; });
}
document.addEventListener('scroll', ev => {
  if (ev.target.id === 'composer' && $('composer-ink')) $('composer-ink').scrollTop = ev.target.scrollTop;
}, {capture: true, passive: true});
// Only the user's own words count, not a file pasted after them (see typed() in core/commands.py).
function userText(content) {
  const at = S.labPage ? 0 : content.search(/(?:^|\n\n)\[[^\n]{1,400}\](?:\n|$)/);
  const own = at < 0 ? content : content.slice(0, at);
  return ultraHTML(own) + esc(content.slice(own.length));
}
// The notepad can sit below the transcript on narrow screens.
function transcriptEnd() {
  const article = $('content');
  const bottom = article ? article.getBoundingClientRect().bottom + scrollY : document.documentElement.scrollHeight;
  return Math.max(0, bottom - innerHeight);
}
// A growing reply is followed only while the reader is at its end. Scrolling up, by any amount,
// lets go; coming back down to the end takes hold again. Same for the thinking box inside a reply.
// Positions the app itself sets are recorded too, or new text could hide a small scroll up.
const tail = {on: false, y: 0}, looseBoxes = new WeakSet(), boxTops = new WeakMap();
addEventListener('scroll', () => {
  const y = scrollY, was = tail.y;
  tail.y = y;
  if (S.view !== 'chat' || S.tab !== 'transcript') return;
  const end = transcriptEnd();
  if (y < was - .5 && y < end - 1) tail.on = false;
  // The page has some space under the reply; further down is the notepad, on a narrow screen.
  else if (y > end + 120) { if (y > was + .5) tail.on = false; }
  // The reply grows during the scroll down, so arriving can land a little short.
  else if (y > was + .5 ? y >= end - 140 : y >= end - 1) tail.on = true;
}, {passive: true});
document.addEventListener('scroll', ev => {
  const box = ev.target;
  if (!box.matches?.('.thinking-body')) return;
  const y = box.scrollTop, end = box.scrollHeight - box.clientHeight;
  const was = boxTops.get(box) ?? 0;
  if (y < was - .5 && y < end - 1) looseBoxes.add(box);
  else if (y > was + .5 ? y >= end - 60 : y >= end - 1) looseBoxes.delete(box);
  boxTops.set(box, y);
}, {capture: true, passive: true});
function scrollToEnd(smooth = true) {
  tail.on = true;
  requestAnimationFrame(() => {
    if (!tail.on || S.view !== 'chat' || S.tab !== 'transcript') return;
    scrollTo({top: transcriptEnd(), behavior: smooth && !reduced() ? 'smooth' : 'auto'});
  });
}

// ----- graph
// The map draws a readable part of the graph: what ties the chats together, or everything around
// one chosen thing. The list beside it has the rest.
const GRAPH_KINDS = {topic: 'Topics', chat: 'Chats', decision: 'Decisions'};
const graphHash = id => '#/graph' + (id ? '/' + encodeURIComponent(id) : '');
let graphIndexed = {};
function graphIndex() {
  const g = S.graph || {nodes: [], edges: []};
  if (graphIndexed.g === g) return graphIndexed;
  const byId = new Map(g.nodes.map(n => [n.id, n])), links = new Map(g.nodes.map(n => [n.id, []]));
  for (const e of g.edges) {
    if (!byId.has(e.a) || !byId.has(e.b)) continue;
    links.get(e.a).push([byId.get(e.b), e]);
    links.get(e.b).push([byId.get(e.a), e]);
  }
  const of = (id, type) => (links.get(id) || []).filter(([n]) => n.type === type);
  // Nodes of the same type two steps away, with what they share: chats by topic, topics by chat.
  const beside = (id, through) => {
    const type = byId.get(id).type, out = new Map();
    for (const [mid] of of(id, through)) for (const [n] of of(mid.id, type)) {
      if (n.id === id) continue;
      if (!out.has(n.id)) out.set(n.id, {node: n, shared: []});
      out.get(n.id).shared.push(mid);
    }
    return [...out.values()].sort((a, b) => b.shared.length - a.shared.length);
  };
  const weight = new Map(g.nodes.map(n => [n.id, n.type === 'chat' ? beside(n.id, 'topic').length : of(n.id, 'chat').length]));
  const ranked = type => g.nodes.filter(n => n.type === type).sort((a, b) =>
    weight.get(b.id) - weight.get(a.id) || links.get(b.id).length - links.get(a.id).length || a.label.localeCompare(b.label));
  return graphIndexed = {g, byId, links, of, beside, weight, ranked};
}
function visibleGraph() {
  const {g, byId, of, beside, weight, ranked} = graphIndex(), small = narrow.matches;
  const first = (list, n) => list.slice(0, n), heavy = list => list.map(([n]) => n).sort((a, b) => weight.get(b.id) - weight.get(a.id));
  const node = byId.get(S.selected);
  let nodes;
  if (!node) {
    const tied = ranked('chat').filter(c => weight.get(c.id));
    const chats = first(small && tied.length ? tied : ranked('chat'), small ? 4 : 10), on = new Set(chats.map(n => n.id));
    const topics = ranked('topic').filter(t => of(t.id, 'chat').some(([c]) => on.has(c.id)));
    const shared = topics.filter(t => weight.get(t.id) > 1);
    nodes = [...chats, ...first(shared.length ? shared : topics, small ? 6 : 12)];
    // A chat that shares nothing still shows what it is about.
    if (!small) nodes.push(...chats.filter(c => !weight.get(c.id)).flatMap(c => first(heavy(of(c.id, 'topic')), 1)));
  } else {
    const decisions = S.showDecisions ? of(node.id, 'decision').map(([n]) => n) : [];
    if (node.type === 'chat') nodes = [node, ...first(heavy(of(node.id, 'topic')), small ? 5 : 8),
      ...first(beside(node.id, 'topic'), small ? 2 : 4).map(x => x.node), ...first(decisions, small ? 1 : 3)];
    else if (node.type === 'topic') nodes = [node, ...first(heavy(of(node.id, 'chat')), small ? 4 : 8), ...first(decisions, small ? 3 : 5),
      ...first(beside(node.id, 'chat').filter(x => x.shared.length > 1), small ? 0 : 4).map(x => x.node)];
    else {
      const topics = of(node.id, 'topic').map(([n]) => n);
      nodes = [node, ...of(node.id, 'chat').map(([n]) => n), ...topics,
        ...(S.showDecisions ? first(topics.flatMap(t => of(t.id, 'decision').map(([n]) => n)), small ? 4 : 10) : [])];
    }
  }
  nodes = [...new Set(nodes)];
  const ids = new Set(nodes.map(n => n.id));
  return {nodes, edges: g.edges.filter(e => ids.has(e.a) && ids.has(e.b))};
}
let graphLayout = {key: '', pos: {}};
function layout(nodes, edges) {
  const key = nodes.map(n => n.id).sort().join('|') + '#' + edges.length;
  if (graphLayout.key === key) return graphLayout.pos;
  const hash = s => { let h = 2166136261; for (const ch of s) h = Math.imul(h ^ ch.charCodeAt(0), 16777619); return ((h >>> 0) % 1000) / 1000; };
  const W = 1.7, idx = new Map(nodes.map((n, i) => [n.id, i]));
  const chats = nodes.filter(n => n.type === 'chat');
  const P = nodes.map((n, i) => {
    if (n.type === 'chat') { const k = chats.indexOf(n), a = (k / Math.max(chats.length, 1)) * Math.PI * 2 + .4; return [W / 2 + Math.cos(a) * .62, .5 + Math.sin(a) * .36]; }
    const a = hash(n.id) * Math.PI * 2, r = n.type === 'topic' ? .18 + hash(n.id + 'r') * .14 : .42;
    return [W / 2 + Math.cos(a) * r, .5 + Math.sin(a) * r * .6];
  });
  const E = edges.map(e => [idx.get(e.a), idx.get(e.b), nodes[idx.get(e.b)].type === 'decision' || nodes[idx.get(e.a)].type === 'decision' ? .16 : .3]);
  const n = nodes.length;
  for (let it = 0; it < 420; it++) {
    const cool = 1 - it / 420, F = P.map(() => [0, 0]);
    for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) {
      let dx = P[i][0] - P[j][0], dy = (P[i][1] - P[j][1]) * 1.9;
      let d2 = dx * dx + dy * dy;
      if (d2 < 1e-6) { dx = hash(i + ':' + j) - .5; dy = .01; d2 = .001; }
      const f = Math.min(.0042 / d2, .2), d = Math.sqrt(d2);
      F[i][0] += dx / d * f; F[i][1] += dy / d * f; F[j][0] -= dx / d * f; F[j][1] -= dy / d * f;
    }
    for (const [a, b, L] of E) {
      const dx = P[b][0] - P[a][0], dy = P[b][1] - P[a][1], d = Math.hypot(dx, dy) || 1e-3, f = (d - L) * .09;
      F[a][0] += dx / d * f; F[a][1] += dy / d * f; F[b][0] -= dx / d * f; F[b][1] -= dy / d * f;
    }
    for (let i = 0; i < n; i++) {
      F[i][0] += (W / 2 - P[i][0]) * .012; F[i][1] += (.5 - P[i][1]) * .02;
      const step = .9 * cool + .05;
      P[i][0] += Math.max(-.05, Math.min(.05, F[i][0] * step));
      P[i][1] += Math.max(-.05, Math.min(.05, F[i][1] * step));
    }
  }
  const xs = P.map(p => p[0]), ys = P.map(p => p[1]);
  const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  const pos = {};
  nodes.forEach((node, i) => {
    pos[node.id] = [n === 1 ? 50 : 11 + (P[i][0] - x0) / ((x1 - x0) || 1) * 78, n === 1 ? 50 : 8 + (P[i][1] - y0) / ((y1 - y0) || 1) * 84];
  });
  graphLayout = {key, pos};
  return pos;
}
function graphView() {
  const {nodes, edges} = visibleGraph(), {byId, weight, ranked} = graphIndex();
  const count = t => ranked(t).length, node = byId.get(S.selected);
  const pos = layout(nodes, edges);
  const shown = nodes.length < byId.size;
  return `<section class="graph-page${node ? ' focused' : ''}">
    <div class="eyebrow"><i class="signal"></i>${pad2(count('chat'))} chats <span class="slash">/</span> ${pad2(count('topic'))} topics <span class="slash">/</span> ${pad2(count('decision'))} decisions</div>
    <h1 class="graph-title">Knowledge graph</h1>
    ${nodes.length ? `<div class="graph-tools" role="group" aria-label="Show in graph">
      ${node ? `<button data-act="upgraph">${icon('back')}Everything</button><button data-act="toggledecisions" aria-pressed="${S.showDecisions}">${icon('check')}Decisions</button>` : ''}
      <label class="axis">${icon('layers')}Depth<input type="range" aria-label="Graph layer depth" id="depth" value="${S.depth}" min="0" max="100"></label>
      <span class="graph-note">${node ? '' : shown ? 'Your chats and the topics they share' : ''}</span>
    </div>` : ''}
    <div class="graph-main"><div>
      <div class="graph" id="map" style="min-height:${narrow.matches ? Math.max(260, 60 + nodes.length * 36) : Math.max(405, Math.min(1100, 120 + nodes.length * 19))}px">
        <svg class="wires" aria-hidden="true" id="edges"></svg>
        ${nodes.map(n => {
          const [x, y] = pos[n.id];
          const cls = n.type === 'chat' ? 'chatnode' : n.type === 'decision' ? 'decision' : '';
          return `<button class="node ${cls}" id="node-${cssId(n.id)}" data-act="node" data-id="${esc(n.id)}" title="${esc(n.label)}" aria-pressed="${n === node}" style="--x:${x.toFixed(2)}%;--y:${y.toFixed(2)}%">${n.type === 'chat' ? icon(n.glyph) : n.type === 'topic' ? icon('dot') : ''}<span>${esc(n.label)}</span>${n.type === 'topic' && weight.get(n.id) > 1 ? `<small title="In ${weight.get(n.id)} chats">${weight.get(n.id)}</small>` : ''}</button>`;
        }).join('')}
        ${nodes.length ? '' : `<div class="empty"><strong>The graph is empty</strong>Topics and decisions appear here once your chats have summaries.${S.state.chats.some(c => c.sample) ? '' : ` <button class="textlink" data-act="samples">Load the sample chats</button> to see one.`}</div>`}
      </div>
      <div class="row legend"><span class="row"><span class="accent">${icon('chats')}</span>Chat</span><span class="row"><span class="violet">${icon('dot')}</span>Topic</span><span class="row"><span style="color:var(--muted)">${icon('check')}</span>Decision</span><span class="spacer"></span><button class="quiet-action" data-act="home">${icon('back')}Back to chats</button></div>
    </div>
    <section id="details" aria-label="${node ? 'Connections' : 'Find in the graph'}" class="gdetails">${node ? graphDetails(node) : graphFinder()}</section></div>
  </section>`;
}
const cssId = id => id.replace(/[^a-zA-Z0-9_-]/g, '_');
function graphRow(n, note) {
  return `<button class="grow-row" data-act="node" data-id="${esc(n.id)}">${icon(n.type === 'chat' ? n.glyph : n.type === 'topic' ? 'dot' : 'check')}
    <span><strong>${esc(n.label)}</strong>${note ? `<small>${esc(note)}</small>` : ''}</span></button>`;
}
function graphFinder() {
  if (!S.graph?.nodes.length) return '';
  return `<input class="input" type="search" id="graphfind" aria-label="Find a topic, chat or decision" placeholder="Find a topic, chat or decision" value="${esc(S.graphFind)}" autocomplete="off">
    <div class="seg" role="radiogroup" aria-label="List">${Object.entries(GRAPH_KINDS).map(([k, name]) => `<button role="radio" data-act="graphkind" data-id="${k}" aria-checked="${S.graphKind === k}">${name}</button>`).join('')}</div>
    <div id="graphlist">${graphList()}</div>`;
}
function graphList() {
  const {of, beside, ranked} = graphIndex(), words = S.graphFind.toLowerCase().split(/\s+/).filter(Boolean);
  const note = n => {
    if (n.type === 'decision') return [of(n.id, 'topic')[0]?.[0].label, of(n.id, 'chat')[0]?.[0].label].filter(Boolean).join(' · ');
    const made = of(n.id, 'decision').length, tail = made ? ' · ' + plural(made, 'decision') : '';
    if (n.type === 'topic') return plural(of(n.id, 'chat').length, 'chat') + tail;
    const near = beside(n.id, 'topic').length;
    return (near ? `Shares topics with ${plural(near, 'chat')}` : plural(of(n.id, 'topic').length, 'topic')) + tail;
  };
  // A search looks through everything; without one the list is the chosen kind, most connected first.
  const found = (words.length ? Object.keys(GRAPH_KINDS) : [S.graphKind]).map(kind => [kind,
    ranked(kind).filter(n => words.every(w => n.label.toLowerCase().includes(w)))]).filter(([, list]) => list.length);
  if (!found.length) return `<p class="muted">${words.length ? 'Nothing in the graph matches that.' : `No ${GRAPH_KINDS[S.graphKind].toLowerCase()} yet.`}</p>`;
  return found.map(([kind, list]) => (words.length ? `<h3 class="micro">${GRAPH_KINDS[kind]}</h3>` : '') + list.map(n => graphRow(n, note(n))).join('')).join('');
}
function sourceButton(s, title) {
  if (s.note) return `<button class="gsource" data-act="opennote" data-chat="${s.chat}"><span class="spread"><span class="note-tag">${esc(title)} &middot; Notepad</span>${icon('note')}</span><p>From the notepad of ${esc(s.chat_title)}</p></button>`;
  return `<button class="gsource" data-act="source" data-chat="${s.chat}" data-msg="${s.message}" data-from="graph">
    <span class="spread">${esc(title)}${s.at ? ' &middot; ' + fmtTime(s.at) : ''}${icon('arrow')}</span><p>${esc(s.text.replace(/[*`]+|^#+ | #{1,6} (?=\S)|^> /g, ' ').replace(/\s+/g, ' ').trim())}</p></button>`;
}
function graphDetails(node) {
  const {of, beside, weight} = graphIndex();
  const group = (title, html) => html ? `<div class="group"><h3 class="micro">${title}</h3>${html}</div>` : '';
  const chips = list => list.length ? `<div class="chips">${list.map(n => `<button class="chip" data-act="node" data-id="${esc(n.id)}">${icon('dot')}${esc(n.label)}${weight.get(n.id) > 1 ? ` <small>${weight.get(n.id)}</small>` : ''}</button>`).join('')}</div>` : '';
  // Many decisions come from one long reply, so the list names them and leaves the text to the chat.
  const decided = list => list.map(([d, e]) => {
    const s = e.sources[0], to = s.note ? 'data-act="opennote"' : `data-act="source" data-msg="${s.message}" data-from="graph"`;
    return `<button class="grow-row" ${to} data-chat="${s.chat}">${icon(s.note ? 'note' : 'check')}<span><strong>${esc(d.label)}</strong><small>${node.type === 'chat' ? '' : esc(s.chat_title) + (s.at ? ' · ' : '')}${s.at ? fmtDate(s.at) : ''}</small></span></button>`;
  }).join('');
  const chats = of(node.id, 'chat'), topics = of(node.id, 'topic').sort((a, b) => weight.get(b[0].id) - weight.get(a[0].id)), decisions = of(node.id, 'decision');
  const head = (kind, facts) => `<span class="micro">${[kind, ...facts].join(' &nbsp;/&nbsp; ')}</span><h2 tabindex="-1">${esc(node.label)}</h2>`;
  if (node.type === 'chat') {
    const near = beside(node.id, 'topic');
    const shares = x => 'Both cover ' + x.shared.slice(0, 3).map(t => t.label).join(', ') + (x.shared.length > 3 ? ` and ${x.shared.length - 3} more` : '');
    return head('Chat', [plural(topics.length, 'topic'), plural(decisions.length, 'decision')])
      + `<button class="btn" data-act="open" data-chat="${node.chat}">${icon('layers')}Open chat</button>`
      + group('Connected chats', near.map(x => graphRow(x.node, shares(x))).join(''))
      + group('Topics', chips(topics.map(([t]) => t))) + group('Decided here', decided(decisions));
  }
  if (node.type === 'topic') return head('Topic', [plural(chats.length, 'chat'), plural(decisions.length, 'decision')])
    + group('Decided about this', decided(decisions))
    + group('Where it came up', chats.map(([c, e]) => graphRow(c) + e.sources.map(s => sourceButton(s, 'Go to the message')).join('')).join(''))
    + group('Often comes up with', chips(beside(node.id, 'chat').filter(x => x.shared.length > 1).slice(0, 10).map(x => x.node)));
  const [source] = chats[0]?.[1].sources || [];
  return head('Decision', []) + (source ? sourceButton(source, chats[0][0].label) : '')
    + group('Chat', chats.map(([c]) => graphRow(c)).join('')) + group('Topic', chips(topics.map(([t]) => t)))
    + group('Also decided about this', decided([...new Map(topics.flatMap(([t]) => of(t.id, 'decision')).filter(([d]) => d !== node).map(x => [x[0].id, x])).values()]));
}
let graphWatcher, settled = {}, settledFor = '';
function settleNodes() {
  // Push overlapping labels apart using their real rendered size, inside the frame.
  const map = $('map');
  if (!map) return;
  const W = map.clientWidth, H = map.clientHeight, pad = 8;
  const key = graphLayout.key + '@' + W + 'x' + H;
  if (settledFor === key) return;
  const boxes = [...map.querySelectorAll('.node')].map(el => {
    const [x, y] = graphLayout.pos[el.dataset.id] || [50, 50];
    return {el, id: el.dataset.id, x: x * W / 100, y: y * H / 100, w: el.offsetWidth + 12, h: el.offsetHeight + 10};
  });
  const clamp = (v, lo, hi) => lo > hi ? (lo + hi) / 2 : Math.max(lo, Math.min(hi, v));
  let moved = false;
  for (let it = 0; it < 600; it++) {
    moved = false;
    for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length; j++) {
      const a = boxes[i], b = boxes[j];
      const ox = (a.w + b.w) / 2 - Math.abs(a.x - b.x), oy = (a.h + b.h) / 2 - Math.abs(a.y - b.y);
      if (ox <= 0 || oy <= 0) continue;
      moved = true;
      if (ox < oy) { const s = (a.x <= b.x ? -1 : 1) * (ox / 2 + .5); a.x += s; b.x -= s; }
      else { const s = (a.y <= b.y ? -1 : 1) * (oy / 2 + .5); a.y += s; b.y -= s; }
    }
    for (const b of boxes) {
      const x = clamp(b.x, b.w / 2 + pad, W - b.w / 2 - pad), y = clamp(b.y, b.h / 2 + pad, H - b.h / 2 - pad);
      if (Math.abs(x - b.x) + Math.abs(y - b.y) > .01) moved = true;  // brought back inside, perhaps onto another
      b.x = x; b.y = y;
    }
    if (!moved) break;
  }
  if (moved && H < 1800) {
    // Not enough room for every label: give the map more height and settle again.
    map.style.minHeight = Math.round(H * 1.3) + 'px';
    return settleNodes();
  }
  const before = settled;
  settled = {};
  for (const b of boxes) {
    settled[b.id] = [b.x / W * 100, b.y / H * 100];
    b.el.style.setProperty('--x', settled[b.id][0].toFixed(2) + '%');
    b.el.style.setProperty('--y', settled[b.id][1].toFixed(2) + '%');
    // What was already on the map glides to its new place.
    const at = settledFor === '' && before[b.id], to = settled[b.id];
    if (at && !reduced() && Math.hypot(at[0] - to[0], at[1] - to[1]) > 1)
      b.el.animate([{left: at[0] + '%', top: at[1] + '%'}, {left: to[0] + '%', top: to[1] + '%'}], {duration: 320, easing: 'cubic-bezier(.2,.8,.2,1)'});
  }
  settledFor = key;
}
function drawEdges() {
  const map = $('map');
  if (!map) return;
  settleNodes();
  const {edges} = visibleGraph();
  const pos = {...graphLayout.pos, ...settled}, w = map.clientWidth, h = map.clientHeight;
  $('edges').setAttribute('viewBox', `0 0 ${w} ${h}`);
  $('edges').innerHTML = edges.map(e => {
    if (!pos[e.a] || !pos[e.b]) return '';
    const [x1, y1] = [pos[e.a][0] * w / 100, pos[e.a][1] * h / 100], [x2, y2] = [pos[e.b][0] * w / 100, pos[e.b][1] * h / 100];
    const mid = (y1 + y2) / 2, active = e.a === S.selected || e.b === S.selected;
    return `<path class="${active ? 'bright' : ''}" data-a="${esc(e.a)}" data-b="${esc(e.b)}" d="M${x1.toFixed(1)} ${y1.toFixed(1)} C${x1.toFixed(1)} ${mid.toFixed(1)},${x2.toFixed(1)} ${mid.toFixed(1)},${x2.toFixed(1)} ${y2.toFixed(1)}"/>`;
  }).join('');
}
function wireGraph() {
  graphWatcher?.disconnect();
  const map = $('map');
  map.style.setProperty('--depth', S.depth / 100);
  map.onpointermove = e => {
    if (!S.depth || reduced() || e.pointerType === 'touch') return;
    const box = map.getBoundingClientRect();
    map.style.setProperty('--turn', ((e.clientX-box.left)/box.width-.5)*12+'deg');
  };
  map.onpointerleave = () => map.style.removeProperty('--turn');
  // Pointing at something on the map shows what it is tied to.
  const point = e => {
    const id = e.type === 'pointerover' && e.pointerType !== 'touch' && e.target.closest('.node')?.dataset.id, near = new Set([id]);
    for (const w of map.querySelectorAll('.wires path')) {
      const on = !!id && (w.dataset.a === id || w.dataset.b === id);
      w.classList.toggle('bright', on || (!id && !!S.selected && (w.dataset.a === S.selected || w.dataset.b === S.selected)));
      if (on) near.add(w.dataset.a).add(w.dataset.b);
    }
    for (const n of map.querySelectorAll('.node')) n.classList.toggle('dim', !!id && !near.has(n.dataset.id));
  };
  map.onpointerover = map.onpointerout = point;
  settledFor = '';
  drawEdges();
  document.fonts.ready.then(() => {
    if ($('map') === map) { settledFor = ''; drawEdges(); }
  });
  if ('ResizeObserver' in window && $('map')) { graphWatcher = new ResizeObserver(drawEdges); graphWatcher.observe($('map')); }
}

// ---------------------------------------------------------------- dialogs
function showModal(kind, html, {wide = false} = {}) {
  S.dialog = kind;
  modal.className = wide ? 'wide' : '';
  modal.innerHTML = html;
  if (!modal.open) modal.showModal();
  modal.scrollTop = 0;
}
function closeModal() { if (modal.open) modal.close(); S.dialog = null; S.routeForm = null; }
const modalHead = title => `<div class="spread modal-head"><h2 id="modal-title">${title}</h2><button class="round" data-act="close" aria-label="Close">${icon('close')}</button></div>`;

async function openPreview(other) {
  const l = S.data.links.find(x => x.other === other);
  let view;
  try { view = await GET(`/api/chats/${other}`); } catch (e) { return fail(e); }
  showModal('preview', modalHead('Related chat') + `<div class="modal-body">
      <div class="micro violet">${fmtDate(view.chat.created_at)} &nbsp;/&nbsp; Preview</div><h3>${esc(view.chat.title)}</h3>
      <p>${esc(view.chat.summary || 'No summary yet.')}</p>${l?.reason ? `<p class="muted" style="margin-top:8px">${esc(l.reason)}</p>` : ''}
      ${lane(view.chat, view.events, {cls: 'alt', preview: true})}</div>
    <div class="modal-actions"><button class="btn flat" data-act="close">Cancel</button><button class="btn hot" data-act="link" data-other="${other}">${icon('link')}Link timelines</button></div>`);
}
function openChatsDialog() {
  showModal('chats', modalHead('Conversations') + `<div class="modal-body">
    <div class="row"><button class="small-btn newchat" data-act="new">${icon('plus')}New chat</button><button class="small-btn" data-act="newgroup">${icon('folder')}New group</button><button class="small-btn" data-act="autogroup">${icon('spark')}Auto-group</button></div>
    <label class="search">${icon('search')}<input id="history-query" autofocus type="search" aria-label="Search chats" placeholder="Search chats" value="${esc(S.search)}"></label>
    <nav class="chatlist" aria-label="Select a conversation">${navList()}</nav></div>`);
}
// ----- model picker: every route, with the models its server offers
const modelCache = {};
async function routeModels(pid, force = false) {
  const p = profileById(pid);
  if (!p) return {models: []};
  if (modelCache[pid] && !force) return modelCache[pid];
  modelCache[pid] = POST('/api/profiles/models', {id: pid, kind: p.kind})
    .then(r => ({models: r.models}), e => ({models: [], error: e.message}));
  const r = await modelCache[pid];
  modelCache[pid] = r;
  if (r.error) delete modelCache[pid];  // try again next time
  return r;
}
function pickerTarget() {
  const chat = S.view === 'chat' ? S.data?.chat : null;
  if (chat) { const p = routeOf(chat); return {chat, pid: p?.id, model: chat.model || p?.model}; }
  const p = profileById(S.newRoute) || defaultProfile();
  return {chat: null, pid: p?.id, model: S.newModel || p?.model};
}
function openPickRoute() {
  const {chat} = pickerTarget();
  const profiles = S.state.profiles;
  showModal('pickroute', modalHead(chat ? 'Model for this chat' : 'Model for the new chat') + `<div class="modal-body">
    ${profiles.length ? `<label class="search model-search"><span>${icon('search')}</span><span class="sr-only">Search models</span><input id="modelsearch" type="search" placeholder="Search models" autocomplete="off"></label>
      <div id="pickroutes">${profiles.map(p => `<section class="pick-route" data-pid="${p.id}">
        <div class="pick-route-head">${icon(p.local ? 'monitor' : 'cloud')}<strong>${esc(p.name)}</strong><span class="badge ${p.local ? '' : 'cloud'}">${p.local ? 'This PC' : 'Cloud'}</span><small>${esc(p.kind_label)}</small></div>
        <div class="model-list" id="pm-${p.id}"><p class="muted">Loading models…</p></div></section>`).join('')}</div>`
      : '<p class="muted">No routes yet. Add one to pick a model.</p>'}
    <p class="muted" style="margin-top:14px">Replies and this chat's background summaries use what you pick. Automata never switches on its own.</p></div>
    <div class="modal-actions"><button class="btn flat" data-act="routes">${icon('cpu')}Manage routes</button><button class="btn" data-act="close">Done</button></div>`, {wide: true});
  profiles.forEach(p => routeModels(p.id).then(() => fillPicker(p.id)));
  setTimeout(() => $('modelsearch')?.focus({preventScroll: true}), 30);
}
function fillPicker(pid) {
  const box = $('pm-' + pid);
  if (!box) return;
  const p = profileById(pid), cache = modelCache[pid] || {models: []};
  const {pid: curPid, model: curModel} = pickerTarget();
  const q = ($('modelsearch')?.value || '').trim().toLowerCase();
  let models = cache.models || [];
  if (!q) models = models.filter(m => !NOT_CHAT.test(m) || m === p.model);
  else models = models.filter(m => m.toLowerCase().includes(q));
  if (p.model && !models.includes(p.model) && (!q || p.model.toLowerCase().includes(q))) models.unshift(p.model);
  models = [...new Set(models)].sort((a, b) => (b === p.model) - (a === p.model) || b.localeCompare(a, undefined, {numeric: true}));
  const shown = models.slice(0, 80);
  box.closest('.pick-route').hidden = !!q && !shown.length;
  const locked = S.view === 'chat' && S.data?.chat.stay_local && !p.trusted;
  box.innerHTML = (locked ? `<p class="form-status">${icon('lock')} This chat stays local, so it can't use “${esc(p.name)}”.</p>` : '') +
    (cache.error ? `<p class="form-status bad">${esc(cache.error)}</p>` : '') +
    (shown.length ? shown.map(m => `<button data-act="setmodel" data-id="${pid}" data-model="${esc(m)}" ${locked ? 'disabled' : ''} aria-pressed="${pid === curPid && m === curModel}">
      <span>${esc(m)}</span>${m === p.model ? '<small>route default</small>' : ''}</button>`).join('')
      : cache.models ? '<p class="muted">No models match.</p>' : '<p class="muted">Loading models…</p>') +
    (models.length > shown.length ? `<p class="muted">${models.length - shown.length} more; search to narrow it down.</p>` : '');
}
async function setModel(pid, model) {
  const p = profileById(pid);
  const override = model === p.model ? null : model;
  if (S.view === 'chat' && S.chatId) {
    await PATCH(`/api/chats/${S.chatId}`, S.data.chat.profile_id === pid ? {model: override} : {profile_id: pid, model: override});
    await refresh();
    toast(`This chat now uses ${model}.`);
  } else {
    S.newRoute = pid; S.newModel = override;
    render({keepScroll: true});
  }
  closeModal();
}

const DEST_LABEL = {loopback: 'This PC', private: 'Your network', cloud: 'Cloud', unknown: 'Unknown host'};
const KIND_INFO = {
  ollama: {title: 'Ollama', icon: 'monitor', blurb: 'Models running on this PC', help: 'Install Ollama from ollama.com, then pull a model, for example <code>ollama pull llama3.1</code>. Nothing leaves your PC.'},
  anthropic: {title: 'Claude', icon: 'cloud', blurb: 'Anthropic API (key needed)', help: 'Create an API key at console.anthropic.com. The key stays on this PC and is never shown again in full.'},
  openai: {title: 'OpenAI-compatible', icon: 'layers', blurb: 'OpenAI, OpenRouter, LM Studio…', help: 'Use the server’s <code>/v1</code> address, e.g. <code>https://api.openai.com/v1</code>, <code>https://openrouter.ai/api/v1</code> or LM Studio’s <code>http://127.0.0.1:1234/v1</code>.'}
};
function openRoutes() {
  S.routeForm = null;
  const st = S.state;
  showModal('routes', modalHead('Model routes') + `<div class="modal-body">
    ${st.on_pc && !S.away ? `<div class="pick-list"><button data-act="modelmanager">${icon('cpu')}<span class="grow"><strong>Model install manager</strong><small>Check this PC, compare engines and download local models.</small></span>${icon('download')}</button></div>` : ''}
    ${st.profiles.length ? `<div class="routes-list">${st.profiles.map(p => `<div class="route-row">
        ${icon(KIND_INFO[p.kind].icon)}<span class="grow"><strong>${esc(p.name)} ${p.id === st.default_profile ? '<span class="badge">Default</span>' : ''}<span class="badge ${p.trusted ? 'muted' : 'cloud'}">${DEST_LABEL[p.destination] || 'Cloud'}${p.trusted ? ' · trusted' : ''}</span></strong>
        <small>${esc(p.kind_label)} · ${esc(p.model || 'no model')}${p.kind !== 'ollama' ? ` · key ${p.has_key ? esc(p.key_hint) : 'missing'}` : ''}</small></span>
        <button class="round" data-act="editroute" data-id="${p.id}" aria-label="Edit ${esc(p.name)}" title="Edit">${icon('edit')}</button></div>`).join('')}</div>`
      : `<p style="margin-bottom:16px">A route is where replies come from. Add one to start chatting; you can have several and pick one per chat.</p>`}
    <p class="muted">${icon('lock')} Keys are stored in Automata's database on this PC and never sent to other devices.</p></div>
    <div class="modal-actions"><button class="btn flat" data-act="close">Close</button><button class="btn hot" data-act="newroute">${icon('plus')}Add a route</button></div>`, {wide: true});
}
function openRouteForm(id = null) {
  S.formModels = null;
  const p = id ? profileById(id) : null;
  const kind = p?.kind || S.routeForm?.kind || 'ollama';
  const kinds = S.state.kinds;
  S.routeForm = {id, kind};
  const defaults = kinds[kind];
  showModal('routeform', modalHead(p ? `Edit ${esc(p.name)}` : 'Add a model route') + `<form class="modal-body" id="routeform" autocomplete="off">
    <div class="kinds" role="group" aria-label="Route type">${Object.keys(KIND_INFO).map(k => `<button type="button" data-act="routekind" data-kind="${k}" aria-pressed="${k === kind}">${icon(KIND_INFO[k].icon)}${KIND_INFO[k].title}<small>${KIND_INFO[k].blurb}</small></button>`).join('')}</div>
    <p class="muted" style="margin:-4px 0 16px">${KIND_INFO[kind].help}</p>
    <label class="field"><span>Name</span><input class="input" name="name" required maxlength="60" value="${esc(p?.name || (kind === 'ollama' ? 'PC model' : kind === 'anthropic' ? 'Claude' : 'Cloud'))}"></label>
    <label class="field"><span>Server address</span><input class="input" name="base_url" inputmode="url" placeholder="${esc(defaults.base_url)}" value="${esc(p?.base_url || '')}"><small>Leave empty for ${esc(defaults.base_url)}</small></label>
    ${kind !== 'ollama' ? `<label class="field"><span>API key</span><input class="input" name="api_key" type="password" autocomplete="off" placeholder="${p?.has_key ? `Saved (${esc(p.key_hint)}). Leave empty to keep it.` : kind === 'openai' ? 'Optional for local servers' : 'sk-ant-…'}"></label>` : ''}
    <div class="field"><span>Model</span><div class="input-row"><input class="input" name="model" id="formmodel" placeholder="${esc(defaults.model || 'model id')}" value="${esc(p?.model || defaults.model || '')}" required><button type="button" class="btn" data-act="fetchmodels">${icon('download')}List models</button></div>
      <div class="model-list form-models" id="formmodels" hidden></div><small id="modelhint">${kind === 'anthropic' ? 'claude-opus-5-5 is the most capable Opus model; claude-sonnet-5-5 and claude-haiku-5-5 are faster and cheaper.' : 'Use “List models” to see what the server offers.'}</small></div>
    <div id="routestatus" class="form-status" hidden></div>
    <label class="switch" style="margin:4px 0 6px"><input type="checkbox" name="trusted_local" ${p?.trusted ? 'checked' : ''} ${p && p.destination === 'loopback' ? 'checked disabled' : ''} ${p && p.destination === 'cloud' ? 'disabled' : ''}>Trusted local route</label>
    <p class="muted" style="margin:0 0 12px">${p ? `Goes to: <b>${DEST_LABEL[p.destination] || 'Cloud'}</b>. ` : ''}Chats that stay local only use trusted local routes. Routes on this PC always are; mark a route on your own network as trusted here. A cloud provider can't be.</p>
    ${p ? `<label class="switch" style="margin:4px 0 6px"><input type="checkbox" name="make_default" ${S.state.default_profile === p.id ? 'checked disabled' : ''}>Use for new chats</label>` : ''}
  </form>
  <div class="modal-actions left">
    <span>${p ? `<button class="btn danger" data-act="delroute" data-id="${p.id}">${icon('trash')}Delete</button>` : `<button class="btn flat" data-act="routes">${icon('back')}Back</button>`}</span>
    <span class="row"><button class="btn flat" data-act="testroute">Test</button><button class="btn hot" data-act="saveroute">${icon('check')}Save route</button></span>
  </div>`, {wide: true});
}
// Servers list embedding, speech, image and agent models too; pick a general chat model.
const NOT_CHAT = /embed|tts|audio|speech|image|imagen|veo|whisper|dall-?e|moderation|aqa|transcri|realtime|search|computer|robotics|antigravity|learnlm|live|vision-only/i;
function pickModel(models) {
  const chat = models.filter(m => !NOT_CHAT.test(m));
  const bare = m => m.replace(/^models\//, '');
  const stable = m => !/preview|exp|lite|nano|tuning/i.test(m);
  const prefs = [m => /^gemini-[\d.]+-flash$/.test(bare(m)), m => /^gemini-[\d.]+-pro$/.test(bare(m)),
    m => /^gpt-[\d.o]+(-mini)?$/.test(bare(m)), m => /claude/.test(m), m => /llama|qwen|mistral|deepseek|gemma/.test(m),
    m => /gemini/.test(m) && stable(m)];
  for (const p of prefs) {
    const hits = chat.filter(p).sort((a, b) => b.localeCompare(a, undefined, {numeric: true}));
    if (hits.length) return hits[0];
  }
  return chat[0] || models[0];
}
function fillFormModels() {
  const box = $('formmodels');
  if (!box || !S.formModels) return;
  const cur = $('formmodel').value.trim();
  const q = cur.toLowerCase();
  let models = S.formModels.filter(m => !NOT_CHAT.test(m));
  const typed = S.formModels.filter(m => m.toLowerCase().includes(q));
  if (q && !S.formModels.includes(cur) && typed.length) models = typed;  // typing filters the list
  models = models.sort((a, b) => b.localeCompare(a, undefined, {numeric: true})).slice(0, 60);
  box.hidden = !models.length;
  box.innerHTML = models.map(m => `<button type="button" data-act="formmodel" data-model="${esc(m)}" aria-pressed="${m === cur}"><span>${esc(m)}</span></button>`).join('');
}
function routeFormData() {
  const f = $('routeform');
  const v = n => f.elements[n]?.value.trim() ?? undefined;
  const data = {kind: S.routeForm.kind, name: v('name'), base_url: v('base_url'), model: v('model')};
  if (f.elements.trusted_local && !f.elements.trusted_local.disabled) data.trusted_local = f.elements.trusted_local.checked;
  if (f.elements.api_key && v('api_key')) data.api_key = v('api_key');
  if (S.routeForm.id) data.id = S.routeForm.id;
  return data;
}
function routeStatus(text, kind = '') {
  const el = $('routestatus');
  el.hidden = false;
  el.className = 'form-status ' + kind;
  el.textContent = text;
}
async function routeAction(act) {
  const data = routeFormData();
  try {
    if (act === 'fetchmodels') {
      routeStatus('Asking the server for its models…');
      const r = await POST('/api/profiles/models', data);
      S.formModels = r.models;
      routeStatus(r.models.length ? `Found ${plural(r.models.length, 'model')}: ${r.models.slice(0, 8).join(', ')}${r.models.length > 8 ? '…' : ''}` : 'The server has no models yet.', r.models.length ? 'ok' : 'bad');
      const input = $('routeform').elements.model;
      if (r.models.length && !r.models.includes(input.value)) {
        input.value = pickModel(r.models);
        routeStatus(`Found ${plural(r.models.length, 'model')}. Picked ${input.value}; pick another below if you prefer.`, 'ok');
      }
      fillFormModels();
    } else if (act === 'testroute') {
      if (!data.model) return routeStatus('Pick a model first.', 'bad');
      routeStatus('Sending a test message…');
      const r = await POST('/api/profiles/test', data);
      routeStatus(`Works (${r.seconds}s): “${r.reply}”`, 'ok');
    } else if (act === 'saveroute') {
      if (!data.name) return routeStatus('Give the route a name.', 'bad');
      if (!data.model) return routeStatus('Pick a model.', 'bad');
      const id = S.routeForm.id;
      const r = id ? await PATCH(`/api/profiles/${id}`, data) : await POST('/api/profiles', data);
      delete modelCache[r.profile.id];
      if ($('routeform').elements.make_default?.checked && !$('routeform').elements.make_default.disabled) await PUT('/api/settings', {default_profile: r.profile.id});
      await loadState();
      render({keepScroll: true});
      toast(id ? 'Route saved.' : `${r.profile.name} is ready.`);
      openRoutes();
    }
  } catch (e) {
    routeStatus(e.message, 'bad');
  }
}

function awaySection() {
  const r = awayRoute();
  const kind = r?.kind || 'anthropic';
  return `<h3 class="section-title">Away mode (this device)</h3>
    <p class="muted">If this device can't reach the PC, Automata keeps going from a copy of your chats saved on this device, and replies come straight from a cloud model using a key stored only here. Notes, links and new messages sync back once the PC is reachable. To open Automata with the PC switched off, use it over HTTPS (for example <code>tailscale serve</code>); over plain Wi-Fi it works while the tab stays open.</p>
    <form id="awayform" autocomplete="off" style="margin-top:14px">
      <label class="field"><span>Provider</span><select class="input" name="kind"><option value="anthropic" ${kind === 'anthropic' ? 'selected' : ''}>Claude (Anthropic API)</option><option value="openai" ${kind === 'openai' ? 'selected' : ''}>OpenAI-compatible (HTTPS)</option></select></label>
      <label class="field"><span>Server address</span><input class="input" name="base_url" inputmode="url" value="${esc(r?.base_url || '')}" placeholder="Leave empty for the provider's default"></label>
      <label class="field"><span>API key</span><input class="input" name="api_key" type="password" placeholder="${r?.api_key ? 'Saved on this device. Leave empty to keep it.' : 'Stored only on this device'}"></label>
      <label class="field"><span>Model</span><input class="input" name="model" value="${esc(r?.model || 'claude-opus-5-5')}"></label>
    </form>
    <p class="muted">${snapshot?.savedAt ? `Saved copy: ${plural(Object.keys(snapshot.views).length, 'chat')}, updated ${fmtDate(snapshot.savedAt)} ${fmtTime(snapshot.savedAt)}.` : 'No copy saved on this device yet.'}${outboxSize() ? ` ${plural(outboxSize(), 'change')} waiting to sync.` : ''}</p>
    ${outbox.failed.length ? `<h3 class="section-title">Couldn't sync</h3>
      <div class="pick-list">${outbox.failed.map((f, i) => `<div class="route-row">${icon(f.kind === 'edits' ? 'note' : 'chats')}<span class="grow"><strong>${f.kind === 'edits' ? 'Note edit' : f.kind === 'messages' ? 'Message' : 'Change'}</strong><small>${esc(f.message)}</small></span>
        ${(f.item.body ?? f.item.content) ? `<button class="btn flat" data-act="failedcopy" data-id="${i}">${icon('copy')}Copy text</button>` : ''}<button class="btn flat" data-act="faileddrop" data-id="${i}">Discard</button></div>`).join('')}</div>` : ''}
    <div class="row" style="flex-wrap:wrap;margin-top:12px">
      <button class="btn hot" data-act="awaysave">${icon('check')}${r ? 'Update away route' : 'Turn on away mode'}</button>
      ${r && !S.away ? `<button class="btn flat" data-act="awaysnap">${icon('download')}Save a copy now</button>` : ''}
      ${r ? `<button class="btn danger" data-act="awayremove">Turn off</button>` : ''}
    </div>`;
}
// ----- banner (shared by every device; set in Settings → Appearance)
const bannerConf = () => ({style: 'art', layout: 'side', height: 'regular', x: null, y: null, version: 0, ...(S.state?.banner || {})});
function heroStart() {
  const b = bannerConf();
  const style = b.style === 'image' && !b.version ? 'art' : b.style;
  let art = '';
  if ((style === 'art' && S.view !== 'chat') || style === 'image') {
    const img = style === 'image' ? `background-image:url('/banner?v=${encodeURIComponent(b.version)}');` : '';
    const pos = b.x != null || b.y != null ? `background-position:${b.x ?? 50}% ${b.y ?? 50}%;` : '';
    art = `<div class="heroart" role="img" aria-label="${style === 'image' ? 'Banner image' : 'Kinetic core'}" style="${img}${pos}">${style==='art' ? '<canvas id="core"></canvas>' : ''}</div>`;
  }
  return `<section class="hero banner-${style} banner-${b.layout} banner-${b.height}" aria-labelledby="name">${art}`;
}
async function uploadBanner(file) {
  if (!file) return;
  if (!/^image\/(png|jpeg|webp|gif)$/.test(file.type)) return toast('Use a PNG, JPEG, WebP or GIF image.', true);
  if (file.size > 12 * 1024 * 1024) return toast('That image is over 12 MB. Try a smaller one.', true);
  try {
    const res = await fetch('/api/banner', {method: 'POST', credentials: 'same-origin', body: file,
      headers: {'X-Automata': '1', 'Content-Type': file.type}});
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new ApiError(data.error || `Upload failed (${res.status})`, res.status);
    await loadState();
    render({keepScroll: true});
    renderSettings();
    toast('Banner updated on all your devices.');
  } catch (e) { fail(e); }
}
async function setBanner(fields) {
  const body = {};
  for (const [k, v] of Object.entries(fields)) body['banner_' + k] = v;
  await PUT('/api/settings', body);
  await loadState();
  render({keepScroll: true});
  renderSettings();
}
function bannerSection() {
  if (S.away) return '';
  const b = bannerConf();
  const seg = (key, options, current) => `<div class="seg" role="radiogroup">${options.map(([v, l]) =>
    `<button role="radio" data-act="banner" data-key="${key}" data-value="${v}" aria-checked="${current === v}">${l}</button>`).join('')}</div>`;
  const pictured = b.style === 'art' || b.style === 'image';
  return `<h3 class="section-title">Banner</h3>
    <p class="muted" style="margin-bottom:12px">The header above every chat. Shared by all your devices.</p>
    <div class="field"><span>Show</span>${seg('style', [['art', 'Kinetic core'], ['image', 'Your image'], ['gradient', 'Colour gradient'], ['none', 'Nothing']], b.style)}</div>
    ${`<div class="banner-pick">
        ${b.version ? `<div class="banner-thumb" style="background-image:url('/banner?v=${encodeURIComponent(b.version)}')"></div>` : ''}
        <div class="row" style="flex-wrap:wrap"><label class="btn flat filebtn">${icon('plus')}${b.version ? 'Replace image' : 'Upload an image'}<input type="file" id="bannerfile" accept="image/png,image/jpeg,image/webp,image/gif" hidden></label>
        ${b.version ? `<button class="btn flat" data-act="bannerremove">${icon('trash')}Remove</button>` : ''}</div>
        <small class="muted">PNG, JPEG, WebP or GIF, up to 12 MB. Wide images (about 3:1) fit best.</small></div>`}
    ${b.style !== 'none' ? `<div class="field"><span>Height</span>${seg('height', [['compact', 'Compact'], ['regular', 'Regular'], ['tall', 'Tall']], b.height)}</div>` : ''}
    ${pictured ? `<div class="field"><span>Picture</span>${seg('layout', [['side', 'Beside the title'], ['full', 'Full width']], b.layout)}</div>
      <div class="field"><span>Focus point</span>
        <div class="input-row"><small style="width:70px">Left–right</small><input type="range" min="0" max="100" step="1" data-banner="x" value="${b.x ?? (b.style === 'art' ? 56 : 50)}"></div>
        <div class="input-row"><small style="width:70px">Top–bottom</small><input type="range" min="0" max="100" step="1" data-banner="y" value="${b.y ?? (b.style === 'art' ? 42 : 50)}"></div>
        <small>Drag to keep the important part of the picture in view. <button class="textlink" data-act="bannerfocusreset">Reset</button></small></div>` : ''}`;
}

// ----- groups: user-made folders of chats with a merged timeline
const TONES = ['var(--acid-ink)', 'var(--violet-ink)', 'var(--blue-ink)', 'var(--ember-ink)', 'var(--warn-ink)', 'var(--danger-ink)'];
async function loadGroup(id = S.groupId) {
  if (S.away) {
    const g = (S.state.groups || []).find(x => x.id === id);
    if (!g) { S.group = null; toast("That group isn't saved on this device.", true); go('#/', {replace: true}); return; }
    const chats = S.state.chats.filter(c => c.group_id === id).sort((a, b) => a.created_at - b.created_at);
    const events = chats.flatMap(c => (snapshot.views[c.id]?.events || []).map(e => ({...e, chat_id: c.id}))).sort((a, b) => (a.at || 0) - (b.at || 0));
    S.group = {group: g, chats, events, linked_pairs: 0};
    return;
  }
  try { S.group = await GET(`/api/groups/${id}`); }
  catch (e) {
    S.group = null;
    if (e.status === 404) { toast('That group no longer exists.', true); go('#/', {replace: true}); return; }
    throw e;
  }
}
function groupView() {
  const {group: g, chats, events, linked_pairs} = S.group;
  const tone = Object.fromEntries(chats.map((c, i) => [c.id, TONES[i % TONES.length]]));
  const byId = Object.fromEntries(chats.map(c => [c.id, c]));
  const merged = S.groupTab !== 'lanes';
  const pairs = chats.length * (chats.length - 1) / 2;
  let body;
  if (!chats.length) body = `<div class="empty"><strong>No chats in this group yet</strong>Open a chat's ⋯ menu in the sidebar and choose this group, or use Select to move several at once.</div>`;
  else if (!events.length) body = `<div class="empty"><strong>No timeline yet</strong>Key moments appear here once these chats have summaries.</div>`;
  else if (merged) {
    let day = '';
    body = `<section class="lane merged" aria-label="Merged timeline">${events.map(e => {
      const c = byId[e.chat_id];
      const d = e.at ? fmtDate(e.at) : '';
      const sep = d && d !== day ? `<div class="daysep"><span>${d}</span></div>` : '';
      day = d || day;
      return sep + `<button class="event" data-act="source" data-chat="${c.id}" data-msg="${e.message_id}" style="--tone:${tone[c.id]};--soft:color-mix(in srgb,${tone[c.id]} 18%,transparent)" aria-label="${esc(e.title)} from ${esc(c.title)}. Open the source message">
        <time>${e.at ? fmtTime(e.at) : '--:--'}</time><span class="event-dot" aria-hidden="true"></span>
        <span class="evtext"><span class="evchat">${icon(c.glyph)}${esc(c.title)}</span><strong>${esc(e.title)}</strong><span class="snippet">${esc(e.short)}</span></span>${icon('arrow')}
      </button>`;
    }).join('')}</section>`;
  } else {
    body = `<div class="split many">${chats.map(c => lane(c, events.filter(e => e.chat_id === c.id), {compact: true, tone: tone[c.id]})).join('')}</div>`;
  }
  return `${heroStart()}
      <div class="eyebrow"><i aria-hidden="true" class="signal"></i>Group<span class="slash">/</span>${plural(chats.length, 'chat')}<span class="slash">/</span>${plural(events.length, 'moment')}</div>
      <h1 id="name" class="${g.name.length > 24 ? 'longest' : g.name.length > 13 ? 'longer' : ''}">${esc(g.name)}</h1>
      <p>Every key moment from these chats ${merged ? 'on one timeline, in the order it happened' : 'side by side'}. Open any of them to jump to the message it came from.</p>
    </section>
    <nav class="tabs" aria-label="Group views">
      <button class="tab" data-act="grouptab" data-id="merged" ${merged ? 'aria-current="page"' : ''}>${icon('merge')}Merged timeline</button>
      <button class="tab" data-act="grouptab" data-id="lanes" ${merged ? '' : 'aria-current="page"'}>${icon('timeline')}Side by side</button>
      <span class="spacer"></span>
      ${chats.length > 1 ? `<button class="notetoggle" data-act="linkall" data-id="${g.id}" title="Link every chat here with every other, so Automata can draw on all of them">${icon('link')}${linked_pairs >= pairs ? 'All linked' : 'Link all'}</button>` : ''}
      <button class="round" data-act="groupmenu" data-id="${g.id}" aria-label="Group options" title="Group options">${icon('more')}</button>
    </nav>
    <div class="layout one group-layout">
      <section class="article">
        ${chats.length ? `<div class="legend-chips">${chats.map(c => `<button class="chip" data-act="open" data-chat="${c.id}" style="--tone:${tone[c.id]}"><i></i>${esc(c.title)}</button>`).join('')}</div>` : ''}
        ${body}
      </section>
    </div>`;
}

// ----- menus (a popover in the top layer, so it also works over dialogs)
const pop = () => $('popover');
function openPopover(anchor, html, at) {
  const p = pop();
  p.innerHTML = html;
  if (p.showPopover) { try { p.showPopover(); } catch { /* already open */ } } else p.classList.add('open');
  const r = anchor.getBoundingClientRect();
  const w = p.offsetWidth, h = p.offsetHeight;
  let x = at ? at[0] : r.right - w, y = at ? at[1] : r.bottom + 6;
  if (y + h > innerHeight - 8) y = Math.max(8, (at ? at[1] : r.top) - h - 6);
  x = Math.max(8, Math.min(x, innerWidth - w - 8));
  p.style.left = x + 'px';
  p.style.top = y + 'px';
  S.popFor = anchor;
  p.querySelector('button')?.focus({preventScroll: true});
}
function closePopover() {
  const p = pop();
  if (!p) return;
  if (p.hidePopover) { try { p.hidePopover(); } catch { /* not open */ } } else p.classList.remove('open');
  S.popFor = null;
}
const popOpen = () => { const p = pop(); return !!p && (p.matches(':popover-open') || p.classList.contains('open')); };
function chatActions(c, detailed = false) {
  if (!S.state.on_pc || S.away) return '';
  const busy = S.state.generating.includes(c.id);
  const item = (act, mark, title, description, disabled) => `<button type="button" data-act="${act}" data-chat="${c.id}" ${disabled?'disabled':''}>${icon(mark)}
    ${detailed ? `<span class="grow"><strong>${title}</strong><small>${busy?'Wait for the current reply or stop it first.':description}</small></span>` : title+'…'}</button>`;
  return item('sharechat','link','Share chat','Review a copy and share text, a file or a temporary network link.',busy)
       + item('exportchat','download','Export chat','Download Markdown or an Automata JSON backup.',busy)
       + item('regeneratechat','retry','Regenerate entire chat',c.prompt_count?'Create a new copy with fresh replies.':'Send a prompt first.',busy || !c.prompt_count);
}
function chatMenu(cid) {
  const c = chatById(cid), groups = S.state.groups || [];
  return `<button data-act="renamechat" data-chat="${cid}">${icon('edit')}Rename…</button>
    ${chatActions(c)}
    <div class="pop-label">Move to group</div>
    ${groups.map(g => `<button data-act="movechat" data-chat="${cid}" data-id="${g.id}" ${c.group_id === g.id ? 'aria-current="true"' : ''}>${icon('folder')}<span>${esc(g.name)}</span>${c.group_id === g.id ? icon('check') : ''}</button>`).join('')}
    <button data-act="newgroup" data-chat="${cid}">${icon('plus')}New group…</button>
    ${c.group_id ? `<button data-act="movechat" data-chat="${cid}" data-id="">${icon('close')}Remove from group</button>` : ''}
    <hr><button data-act="linkpicker" data-chat="${cid}">${icon('link')}Link with…</button>
    <button data-act="selectmode" data-chat="${cid}">${icon('select')}Select several…</button>
    <hr><button class="danger" data-act="deletechat" data-chat="${cid}">${icon('trash')}Delete…</button>`;
}
// The Research Lab's run list: no sidebar there, so only what works without it.
function labMenu(cid) {
  const busy = S.state.generating.includes(cid);
  return `<button data-act="renamechat" data-chat="${cid}">${icon('edit')}Rename…</button>
    <button data-act="sharechat" data-chat="${cid}" ${busy?'disabled':''}>${icon('link')}Share chat…</button>
    <button data-act="exportchat" data-chat="${cid}" ${busy?'disabled title="Wait for the run to pause or finish."':''}>${icon('download')}Export…</button>
    <hr><button class="danger" data-act="deletechat" data-chat="${cid}">${icon('trash')}Delete…</button>`;
}
function groupMenu(gid) {
  return `<button data-act="opengroup" data-id="${gid}">${icon('merge')}Open merged timeline</button>
    <button data-act="renamegroup" data-id="${gid}">${icon('edit')}Rename…</button>
    <button data-act="linkall" data-id="${gid}">${icon('link')}Link all its chats</button>
    <hr><button class="danger" data-act="ungroup" data-id="${gid}">${icon('close')}Ungroup (keeps the chats)</button>`;
}

// ----- dialogs for naming, moving and linking
function openNameDialog(title, value, act, attrs, placeholder, help = '') {
  showModal('name', modalHead(title) + `<form class="modal-body" id="nameform" data-act="${act}" ${attrs}>
    <label class="field"><span>Name</span><input class="input" id="nameinput" maxlength="120" value="${esc(value)}" placeholder="${esc(placeholder)}" required></label>
    ${help ? `<p class="muted">${help}</p>` : ''}</form>
    <div class="modal-actions"><button class="btn flat" data-act="close">Cancel</button><button class="btn hot" data-act="namesave">${icon('check')}Save</button></div>`);
  const input = $('nameinput');
  input.focus();
  input.select();
}
function openMoveDialog(ids) {
  const groups = S.state.groups || [];
  showModal('move', modalHead(`Group ${plural(ids.length, 'chat')}`) + `<div class="modal-body">
    ${groups.length ? `<div class="pick-list">${groups.map(g => `<button data-act="bulkmove" data-id="${g.id}">${icon('folder')}<span class="grow"><strong>${esc(g.name)}</strong><small>${plural(g.chat_count, 'chat')}</small></span></button>`).join('')}</div>
      <h3 class="section-title">Or a new group</h3>` : ''}
    <form id="newgroupform" class="input-row"><input class="input" id="newgroupname" maxlength="80" placeholder="New group name"><button class="btn hot" type="submit">${icon('plus')}Create</button></form></div>`);
}
// ----- auto-group: a model suggests groups, the user checks them, then the chats move
const Sorting = (() => {
  let run = 0;  // a dialog closed meanwhile must not come back
  const send = body => POST('/api/groups/auto', body);
  const button = (name, text, cls = 'btn hot') => `<button type="button" class="${cls}" data-sort="${name}">${text}</button>`;
  const shown = n => run === n && modal.open && S.dialog === 'sorting';
  const show = (title, body, actions, wide) => showModal('sorting', modalHead(title) + `<div class="modal-body sorting">${body}</div><div class="modal-actions">${actions}</div>`, {wide});
  async function open() {
    if (S.away) return toast('This needs the PC.', true);
    let info;
    try { info = await GET('/api/groups/auto'); }
    catch (e) { return e.status === 404 ? toast('Restart Automata to use this.', true) : fail(e); }
    run++;
    const ready = info.model && info.loose;
    show('Auto-group chats', `
      <p>${!info.model ? 'Add a model route first. It reads the chats’ titles to sort them.'
        : !info.loose ? 'No chats to sort: every chat this model may read is in a group already.'
        : `<b>${esc(info.model)}</b> reads the titles and short summaries of ${info.loose === 1 ? 'the 1 chat' : `the ${info.loose} chats`} in no group and suggests where they go. You check it before anything moves.`}</p>
      ${info.online ? '<p class="msg-error">This model runs online, so those titles and summaries leave this PC.</p>' : ''}
      ${info.private ? `<p class="muted">${plural(info.private, 'chat')} left out: ${info.private === 1 ? 'it stays' : 'they stay'} local, and this model isn’t a trusted local one.</p>` : ''}
      <label class="switch"><input type="checkbox" data-sort-auto ${info.auto ? 'checked' : ''} ${info.model ? '' : 'disabled'}>Group new chats by themselves</label>
      <p class="muted">After a chat’s summary is written, it goes into a group that fits. A chat you take out of a group stays out.${info.summaries ? '' : ' <b>Automatic summaries are off</b>, so this only happens when you update a summary yourself.'}</p>
      ${info.undo ? `<p>${button('undo', `Undo the last sorting (${plural(info.undo, 'chat')})`, 'textlink')}</p>` : ''}`,
      `<button type="button" class="btn flat" data-act="close">Close</button>${ready ? button('suggest', `${icon('folder')}Suggest groups`) : ''}`);
  }
  async function suggest() {
    const mine = ++run;
    show('Auto-group chats', '<p role="status">Reading your chats… With many chats or a local model this can take a minute.</p>', '<button type="button" class="btn flat" data-act="close">Cancel</button>');
    let plan;
    try { plan = (await send({action: 'suggest'})).plan; }
    catch (e) { if (shown(mine)) { closeModal(); fail(e); } return; }
    if (!shown(mine) || !plan) return;
    // Chats may have been moved or deleted while the model was reading.
    const groups = plan.groups.map(g => ({...g, chats: g.chats.map(chatById).filter(c => c && !c.group_id)})).filter(g => g.chats.length);
    if (!groups.length) return show('Auto-group chats', '<p>The model found no chats that belong together. Nothing was moved.</p>', '<button type="button" class="btn hot" data-act="close">Close</button>');
    show('Suggested groups', `
      <p>Change a name, or untick what should stay where it is.</p>
      ${groups.map((g, i) => `<fieldset class="sort-group" data-group="${g.id || ''}"><legend class="sr-only">${esc(g.name)}</legend>
        <div class="sort-head"><input type="checkbox" checked data-sort-all aria-label="All of ${esc(g.name)}">
          ${g.id ? `${icon('folder')}<strong>${esc(g.name)}</strong>` : `<input class="input" value="${esc(g.name)}" maxlength="80" aria-label="Name of new group ${i + 1}">`}<small>${g.id ? 'your group' : 'new'}</small></div>
        ${g.chats.map(c => `<label><input type="checkbox" checked value="${c.id}"><span>${esc(c.title)}</span></label>`).join('')}</fieldset>`).join('')}
      ${plan.left ? `<p class="muted">${plural(plan.left, 'chat')} fit${plan.left === 1 ? 's' : ''} nowhere and stay${plan.left === 1 ? 's' : ''} ungrouped.</p>` : ''}`,
      `<button type="button" class="btn flat" data-act="close">Cancel</button>${button('apply', '')}`, true);
    count();
  }
  const ticked = box => [...box.querySelectorAll('label input:checked')].map(x => x.value);
  function count() {
    let n = 0;
    for (const box of modal.querySelectorAll('.sort-group')) {
      const on = ticked(box).length, all = box.querySelector('[data-sort-all]');
      n += on;
      all.checked = on === box.querySelectorAll('label').length;  // half ticked, a click ticks the rest
      all.indeterminate = on > 0 && !all.checked;
      box.classList.toggle('off', !on);
    }
    const go = modal.querySelector('[data-sort=apply]');
    go.textContent = `Move ${plural(n, 'chat')}`;
    go.disabled = !n;
  }
  async function apply(b) {
    const groups = [];
    for (const box of modal.querySelectorAll('.sort-group')) {
      const chats = ticked(box), field = box.querySelector('.input'), name = field ? field.value.trim() : box.querySelector('strong').textContent;
      if (!chats.length) continue;
      if (!name) { field.focus(); return toast('Give the group a name.', true); }
      groups.push({id: box.dataset.group || null, name, chats});
    }
    b.disabled = true;
    let done;
    try { done = await send({action: 'apply', groups}); } catch (e) { b.disabled = false; throw e; }
    await refresh();
    show('Chats grouped', `<p role="status">${plural(done.moved, 'chat')} moved into ${plural(done.groups, 'group')}. A group’s ⋯ menu renames or removes it, and your chats always stay.</p>`,
      `${done.moved ? button('undo', 'Undo', 'btn flat') : ''}<button type="button" class="btn hot" data-act="close">Done</button>`);
  }
  async function undo() {
    const {count: n} = await send({action: 'undo'});
    closeModal();
    await refresh();
    toast(`${plural(n, 'chat')} taken out again.`);
  }
  modal.addEventListener('click', e => {
    const b = e.target.closest('[data-sort]');
    if (b) ({suggest, undo, apply: () => apply(b)})[b.dataset.sort]().catch(fail);
  });
  modal.addEventListener('change', async e => {
    const box = e.target;
    if (box.dataset.sortAuto !== undefined) {
      try { await PUT('/api/settings', {auto_group: box.checked}); if (S.settings) S.settings.auto_group = box.checked; }
      catch (error) { box.checked = !box.checked; fail(error); }
    } else if (box.closest('.sort-group')) {
      if (box.dataset.sortAll !== undefined) for (const x of box.closest('.sort-group').querySelectorAll('label input')) x.checked = box.checked;
      count();
    }
  });
  // Closing the dialog while the model reads calls it off.
  modal.addEventListener('close', () => { if (modal.querySelector('.sorting [role=status]') && !modal.querySelector('[data-sort]')) { run++; send({action: 'stop'}).catch(() => {}); } });
  return {open};
})();
function openLinkPicker(cid) {
  const me = chatById(cid);
  const links = Object.fromEntries((S.state.links || []).map(l => [l.a === cid ? l.b : l.a, l.status]));
  showModal('linkpick', modalHead(`Link “${esc(me.title)}” with…`) + `<div class="modal-body">
    <p class="muted" style="margin-bottom:12px">Linked chats show as parallel timelines, and Automata can draw on each other's summaries. Unlink any time.</p>
    <label class="search"><span>${icon('search')}</span><input id="linksearch" type="search" placeholder="Search chats" autocomplete="off"></label>
    <div class="pick-list" id="linklist">${S.state.chats.filter(c => c.id !== cid).map(c => `<button data-act="linkwith" data-chat="${cid}" data-other="${c.id}" data-title="${esc(c.title.toLowerCase())}">
      ${icon(c.glyph)}<span class="grow"><strong>${esc(c.title)}</strong><small>${plural(c.message_count, 'message')}</small></span><span class="badge ${linkedWith(cid, c.id) ? '' : 'muted'}">${linkedWith(cid, c.id) ? 'Linked' : 'Link'}</span></button>`).join('')}</div></div>`);
  $('linksearch').focus();
}
const linkedWith = (a, b) => (S.linkCache?.[a] || []).includes(b);
async function refreshLinkCache(cid) {
  const v = await GET(`/api/chats/${cid}`);
  S.linkCache = {...(S.linkCache || {}), [cid]: v.links.filter(l => l.status === 'linked').map(l => l.other)};
}
async function bulk(action, extra = {}) {
  const ids = [...S.picked];
  if (!ids.length) return;
  const r = await POST('/api/chats/bulk', {ids, action, ...extra});
  S.picked.clear();
  if (action !== 'group') S.selecting = false;
  else S.selecting = false;
  closeModal();
  await refresh();
  return r;
}

// ----- settings
const prefs = () => AutomataTheme.read();
const pref = (k, d) => { const v = prefs()[k]; return v === undefined ? d : v; };
const FONTS = ['Segoe UI', 'Arial', 'Verdana', 'Tahoma', 'Trebuchet MS', 'Georgia', 'Cambria', 'Times New Roman', 'Garamond',
  'Consolas', 'Cascadia Code', 'JetBrains Mono', 'Courier New', 'system-ui', 'serif', 'monospace'];
const SETTING_TABS = [['appearance', 'Appearance', 'spark'], ['workspace', 'Tools & context', 'cpu'], ['instructions', 'Instructions', 'note'], ['personas', 'Personas', 'user'], ['replies', 'Replies', 'chats'], ['voice','Voice','headset'], ['pointer','Void','spark'], ['roles','Roles & reviewers','layers'], ['swarm', 'Swarm', 'graph'],
  ['skills','Skills','spark'], ['addons','Add-ons','layers'], ['memory', 'Memory', 'graph'], ['summaries', 'Summaries', 'timeline'], ['phone', 'Phone access', 'phone'], ['away', 'Away mode', 'cloud'],
  ['data', 'Your data', 'download'], ['shortcuts', 'Shortcuts', 'cpu']];
const PRESETS = [
  ['Night shift', {theme: 'dark'}],
  ['Daylight', {theme: 'light'}],
  ['Vermilion', {theme: 'dark', bg: '#140c0b', text: '#f7ebe3', accent: '#ff6a3d', second: '#ffc857'}],
  ['Deep sea', {theme: 'dark', bg: '#0a1420', text: '#e4eef8', accent: '#4fd1c5', second: '#8aa8ff'}],
  ['Forest', {theme: 'dark', bg: '#0e1611', text: '#e8f0e3', accent: '#a3e635', second: '#f2c14e'}],
  ['Orchid', {theme: 'dark', bg: '#16101c', text: '#f2eaf7', accent: '#ff7ad9', second: '#8fd3ff'}],
  ['Sand', {theme: 'light', bg: '#f3ecdf', text: '#2a2118', accent: '#e0662d', second: '#3a6fd8'}],
  ['Ink', {theme: 'light', bg: '#ffffff', text: '#111214', accent: '#1f5eff', second: '#c2410c'}]
];
const AWAY_TABS = new Set(['appearance', 'memory', 'away', 'shortcuts']);
const SHORTCUTS = [['Ctrl K', 'Search chats'], ['Ctrl Shift O', 'New chat'], ['Ctrl ,', 'Settings'], ['Alt S', 'Summary'],
  ['Alt T', 'Transcript'], ['Alt N', 'Notepad'], ['Alt G', 'Knowledge graph'], ['Esc', 'Stop a reply, close, or go back'],
  ['Enter', 'Send (or Ctrl Enter, see Replies)'], ['Shift Enter', 'New line']];

async function openSettings(tab) {
  if (tab) S.settingsTab = tab;
  if (!S.settingsTab || (S.away && !AWAY_TABS.has(S.settingsTab))) S.settingsTab = 'appearance';
  if (!S.away) {
    try { S.settings = await GET('/api/settings'); } catch (e) { return fail(e); }
  }
  renderSettings();
}
function renderSettings() {
  const tabs = SETTING_TABS.filter(([id]) => S.away ? AWAY_TABS.has(id) : !['roles','swarm','skills','addons','pointer'].includes(id) || S.state.on_pc);
  const body = {workspace: Workspace.tab, appearance: appearanceTab, instructions: instructionsTab, personas: () => Personas.tab(), replies: repliesTab, voice:()=>Voice.settings(), pointer:()=>ScreenHelper.tab(), roles: rolesTab, swarm: swarmTab, skills:()=>Managers.tab('skill'), addons:()=>Managers.tab('addon'), memory: memoryTab, summaries: summariesTab,
    phone: phoneTab, away: awaySection, data: dataTab, shortcuts: shortcutsTab}[S.settingsTab]();
  const html = modalHead('Settings') + `<div class="settings">
    <nav class="settings-nav" aria-label="Settings sections">${tabs.map(([id, label, ic]) =>
      `<button data-act="settab" data-id="${id}" ${id === S.settingsTab ? 'aria-current="page"' : ''}>${icon(ic)}<span>${label}</span></button>`).join('')}</nav>
    <div class="modal-body settings-body">${body}</div></div>`;
  const same = modal.open && S.dialog === 'settings' && S.lastSettingsTab === S.settingsTab;
  const y = same ? (modal.querySelector('.settings-body')?.scrollTop || 0) : 0;
  showModal('settings', html, {wide: true});
  modal.classList.add('settings-dialog');
  modal.querySelector('.settings-body').scrollTop = y;
  S.lastSettingsTab = S.settingsTab;
  if (S.settingsTab === 'workspace') { Workspace.usage(); Workspace.sites(); }
  if (S.settingsTab === 'phone') loadPhone();
}
const choice = (name, value, options) => `<select class="input" data-setting="${name}">${options.map(([v, label]) =>
  `<option value="${esc(v)}" ${String(v) === String(value ?? '') ? 'selected' : ''}>${esc(label)}</option>`).join('')}</select>`;
const toggle = (name, on, label, local = false) =>
  `<label class="switch"><input type="checkbox" ${local ? `data-pref="${name}"` : `data-setting="${name}" data-type="bool"`} ${on ? 'checked' : ''}>${label}</label>`;

function appearanceTab() {
  const p = prefs(), mode = AutomataTheme.mode(p), base = AutomataTheme.THEMES[mode];
  const bg = p.bg || base.paper, text = p.text || base.ink, accent = p.accent || base.ink, second = p.second || (mode === 'dark' ? '#e7b0a4' : '#844634');
  const active = PRESETS.find(([, v]) => (v.theme || 'dark') === (p.theme || 'light') && ['bg', 'text', 'accent', 'second'].every(k => (v[k] || '') === (p[k] || '')));
  const ratio = AutomataTheme.contrast(bg, text);
  const font = p.font || '';
  return `<h3 class="section-title">Theme</h3>
    <div class="seg" role="radiogroup" aria-label="Theme">${[['dark', 'Dark'], ['light', 'Light'], ['system', 'Match system']].map(([v, l]) =>
      `<button role="radio" data-act="pref" data-key="theme" data-value="${v}" aria-checked="${(p.theme || 'light') === v}">${l}</button>`).join('')}</div>
    <h3 class="section-title">Thinking orb</h3>
    <div class="seg" role="radiogroup" aria-label="Thinking animation">
      ${[['core','Colourful fluid'],['abstract','Monochrome']].map(([value,label])=>
        `<button role="radio" data-act="pref" data-key="thinkingAnimation" data-value="${value}" aria-checked="${document.documentElement.dataset.thinkingAnimation===value}">${label}</button>`).join('')}
    </div>
    <p class="muted">Changes only the inner sphere while thinking. The shell, orbits and motion stay the same.</p>
    <label class="color-field"><input type="color" data-pref="coreColor" value="${esc(p.coreColor || '#f67743')}"><span><strong>Core colour</strong><small>${esc(p.coreColor || '#f67743')}</small></span></label>
    <h3 class="section-title">Palettes</h3>
    <div class="presets">${PRESETS.map(([name, v], i) => {
      const base = AutomataTheme.THEMES[v.theme === 'light' ? 'light' : 'dark'];
      const bgc = v.bg || base.paper, tx = v.text || base.ink;
      return `<button class="preset" data-act="preset" data-id="${i}" aria-pressed="${active?.[0] === name}">
        <span class="sw" style="background:${bgc}"><b style="color:${tx}">Aa</b><i style="background:${v.accent || base.ink}"></i><i style="background:${v.second || (v.theme === 'dark' ? '#e7b0a4' : '#844634')}"></i></span>${esc(name)}</button>`;
    }).join('')}</div>
    <h3 class="section-title">Colours</h3>
    <div class="colors">
      <label class="color-field"><input type="color" data-pref="bg" value="${bg}"><span><strong>Background</strong><small>${bg}</small></span></label>
      <label class="color-field"><input type="color" data-pref="text" value="${text}"><span><strong>Text</strong><small>${text}</small></span></label>
      <label class="color-field"><input type="color" data-pref="accent" value="${accent}"><span><strong>Theme colour</strong><small>${accent}</small></span></label>
      <label class="color-field"><input type="color" data-pref="second" value="${second}"><span><strong>Second colour</strong><small>${second}</small></span></label>
    </div>
    ${ratio < 4.5 ? `<p class="form-status bad">Text and background are hard to tell apart (contrast ${ratio.toFixed(1)}:1; 4.5:1 or more reads comfortably).</p>` : ''}
    <p class="muted">Panels, borders and muted text are mixed from these. The theme colour marks buttons, the current chat and your timeline; the second colour marks related chats and topics. Coloured text is adjusted automatically so it stays readable.</p>
    <button class="btn flat" data-act="resetcolors" style="margin-top:10px">${icon('retry')}Reset colours</button>
    ${bannerSection()}
    <h3 class="section-title">Text</h3>
    <label class="field"><span>Font</span>${`<select class="input" data-pref="font"><option value="" ${font ? '' : 'selected'}>Default (Segoe UI)</option>${FONTS.slice(1).map(f =>
      `<option value="${esc(f)}" ${f === font ? 'selected' : ''} style="font-family:${esc(f)}">${esc(f)}</option>`).join('')}${font && !FONTS.includes(font) ? `<option selected value="${esc(font)}">${esc(font)}</option>` : ''}</select>`}</label>
    <label class="field"><span>Or type any installed font</span><input class="input" data-pref="font" data-lazy="1" placeholder="e.g. Inter, Aptos, Fira Sans" value="${esc(FONTS.includes(font) ? '' : font)}"></label>
    <div class="field"><span>Interface size <b id="scaleval">${p.scale ? p.scale + '%' : `Auto (${AutomataTheme.autoScale()}%)`}</b></span>
      <div class="input-row"><input type="range" min="80" max="140" step="5" data-pref="scale" value="${p.scale || AutomataTheme.autoScale()}">
      <button class="btn flat" data-act="autoscale" ${p.scale ? '' : 'disabled'}>Auto</button></div>
      <small>Auto grows the interface a little on very large screens.</small></div>
    ${toggle('motion', p.motion === 'reduce', 'Reduce motion', true)}
    <p class="muted" style="margin-top:12px">Appearance is saved on this device only, so your phone and PC can look different.</p>`;
}
function instructionsTab() {
  const s = S.settings;
  return `<h3 class="section-title">Instructions</h3>
    <label class="field"><span>Personality and instructions</span><textarea class="input" data-setting="persona" rows="5">${esc(s.persona || s.default_persona)}</textarea>
      <small>Sent with every chat, before the chat's notepad and any linked chats. <button class="textlink" data-act="resetpersona">Reset to default</button></small></label>
    <label class="field"><span>About you</span><textarea class="input" data-setting="about_user" rows="4" placeholder="Your name, what you work on, how you like answers (short, detailed, with examples)…">${esc(s.about_user || '')}</textarea>
      <small>Kept in mind in every chat.</small></label>
    <button class="btn hot" data-act="savesettings">${icon('check')}Save</button>`;
}
function rolesTab(){
  const cfg=S.settings.roles;
  const voices=['standard','mentor','engineer','skeptic','scientist','designer','strategist']
    .map(v=>[v,v[0].toUpperCase()+v.slice(1)]);
  const flows=[['solo','Solo'],['lesson','Student → Teacher → Revision'],['council','Reviewer panel → Synthesis']];
  const routes=[['','Active model'],...S.state.profiles.filter(p=>p.trusted&&p.model).map(p=>[p.id,routeLabel(p)])];
  function row(key,title,options){
    const list=options.some(([id])=>id===cfg[key])?options:[...options,[cfg[key],'Unavailable · change route']];
    return `<fieldset class="role-row"><legend>${title}</legend>
      <label>${options===flows?'Workflow':'Model route'}${choice(key,cfg[key],list)}</label>
      <label>Persona${choice(key+'Voice',cfg[key+'Voice'],voices)}</label></fieldset>`;
  }
  return `<h3 class="section-title">Roles & reviewers</h3>
    <p class="muted">The active model writes the final answer in your chosen persona. The student drafts, receives feedback and revises. Panel members answer independently, behind the scenes, before synthesis. For a visible discussion between your own personas, use the council in the message box.</p>
    ${[['workspace','Workspace'],['code','Code'],['lab','Research Lab · final recommendation'],['learn','Learn · maps, practice and tutoring']].map(([k,t])=>row(k,t,flows)).join('')}
    <h3 class="section-title">Shared reviewers</h3>
    <p class="muted">Teacher review adds two calls. The panel adds three. Reviewers receive task text only, without tools or images. Choose the active model or a trusted local route. Applies to requests made on this PC.</p>
    ${row('teacher','Teacher',routes)}
    ${['first','second','third'].map((k,i)=>row(k,'Panel member '+(i+1),routes)).join('')}
    <button class="btn hot" data-act="savesettings">${icon('check')}Save roles</button>`;
}

function swarmTab() {
  const cfg = S.settings.swarm;
  const routes = S.state.profiles.filter(p => p.trusted && p.model);
  const role = (key, title) => {
    const options = [['', 'Use the chat model'], ...routes.map(p => [p.id, routeLabel(p)])];
    if (cfg[key] && !routes.some(p => p.id === cfg[key])) options.push([cfg[key], 'Unavailable · select another route']);
    return `<label class="field"><span>${title}</span>${choice(key, cfg[key], options)}</label>`;
  };
  return `<h3 class="section-title">Swarm</h3>
    <p class="muted">The chat model assigns two tasks, then combines the proposals and critique into one answer. Click Swarm in Workspace or Code to run it once. Each run adds up to four model calls.</p>
    <div class="field">${toggle('adaptive', cfg.adaptive, 'Use Swarm automatically for hard questions')}
      <small>Simple prompts keep the usual path. With Auto enabled, click Swarm to cycle through On, Off and Auto for the next reply. Research runs separately.</small></div>
    <h3 class="section-title">Worker models</h3>
    <p class="muted">Add smaller models under Model routes to use them here. All roles require trusted local routes. Workers receive excerpts of chat text and available search results. Only the chat model can use tools and see images.</p>
    ${role('analyst', 'Analyst · constraints and evidence')}
    ${role('solver', 'Solver · proposed solution')}
    ${role('critic', 'Critic · errors and corrections')}
    <div class="field">${toggle('parallel', cfg.parallel, 'Run analyst and solver in parallel')}
      <small>Leave this off for one GPU. Parallel requests work best on separate servers or a server with batching.</small></div>
    <button class="btn hot" data-act="savesettings">${icon('check')}Save</button>`;
}
function repliesTab() {
  const s = S.settings, profiles = S.state.profiles;
  return `<h3 class="section-title">Models</h3>
    <label class="field"><span>Route for new chats</span><select class="input" data-setting="default_profile">${profiles.length ? profiles.map(p => `<option value="${p.id}" ${p.id === S.state.default_profile ? 'selected' : ''}>${esc(routeLabel(p))}</option>`).join('') : '<option value="">No routes yet</option>'}</select></label>
    <label class="field"><span>Answer checks</span>${choice('answer_quality', s.answer_quality || 'auto', [['auto', 'Auto · harder questions and code'], ['fast', 'Fast · local checks only'], ['thorough', 'Thorough · review each answer']])}
      <small>On this PC, Auto reviews harder questions, uncertain follow-ups and detected errors on trusted local routes. For specialist questions, Auto and Thorough can search and open references when web access is allowed. Stay local blocks web access. Thorough also reviews cloud replies. Extra checks take time, can add cost and may miss mistakes. Deep research has its own checks.</small></label>
    <label class="field"><span>Reasoning effort</span>${choice('effort', s.effort, [['', "Model's default"], ['low', 'Low (fastest)'], ['medium', 'Medium'], ['high', 'High'], ['xhigh', 'Extra high'], ['max', 'Max (slowest)']])}
      <small>For models that think before answering (Claude, OpenAI reasoning models, Gemini). Others ignore it.</small></label>
    <div class="field"><span>Temperature</span>
      <div class="input-row"><label class="switch" style="flex:none"><input type="checkbox" id="tempdefault" ${s.temperature == null ? 'checked' : ''}>Model's default</label>
      <input type="range" min="0" max="2" step="0.1" id="temprange" value="${s.temperature ?? 1}" ${s.temperature == null ? 'disabled' : ''}><b id="tempval">${s.temperature ?? '–'}</b></div>
      <small>Lower is more focused, higher more varied. Current Claude models don't take it.</small></div>
    <label class="field"><span>Longest reply</span>${choice('max_tokens', s.max_tokens, [['', "Automatic · available space"], [1024, 'About 750 words'], [2048, 'About 1,500 words'], [4096, 'About 3,000 words'], [8192, 'About 6,000 words'], [16384, 'About 12,000 words'], [32768, 'About 25,000 words']])}</label>
    <label class="field"><span>History sent with each message</span>${choice('context_messages', s.context_messages || 0, [[0, 'The whole chat'], [10, 'Last 10 messages'], [20, 'Last 20 messages'], [50, 'Last 50 messages'], [100, 'Last 100 messages']])}
      <small>Shorter history is faster and cheaper; the notepad and linked chats are always included.</small></label>
    <h3 class="section-title">Thinking</h3>
    ${toggle('show_thinking', s.show_thinking !== false, "Show the model's thinking")}
    <h3 class="section-title">Your next message</h3>
    ${toggle('predict_next', s.predict_next !== false, 'Predict my next message')}
    <p class="muted" style="margin:8px 0 16px">After a reply, a guess appears greyed out in the empty message box. Press Tab to use it, or just type. Each guess is one short extra request to the chat's own model.</p>
    <h3 class="section-title">Privacy</h3>
    ${toggle('protect_local_chats', s.protect_local_chats === true, 'New chats on a trusted local route stay local')}
    <p class="muted" style="margin:8px 0 16px">A chat that stays local is only ever sent to trusted local routes, for replies, summaries and linked context, and pauses on the phone when the PC is off. Change it per chat in the chat's ⋯ options.</p>
    <p class="muted" style="margin:8px 0 16px">Models that reason before answering (Claude, Gemini, DeepSeek, Qwen, gpt-oss and others) share it in a collapsible block above the reply. It's kept with the chat and never sent back to the model.</p>
    <button class="btn hot" data-act="savesettings">${icon('check')}Save</button>
    <h3 class="section-title">On this device</h3>
    ${toggle('thinkOpen', pref('thinkOpen', true), 'Keep the thinking block open while it streams', true)}
    <div style="height:14px"></div>
    <div class="field"><span>Send messages with</span><div class="seg" role="radiogroup">${[['enter', 'Enter'], ['ctrl', 'Ctrl + Enter']].map(([v, l]) =>
      `<button role="radio" data-act="pref" data-key="sendKey" data-value="${v}" aria-checked="${pref('sendKey', 'enter') === v}">${l}</button>`).join('')}</div></div>
    ${toggle('showTimes', pref('showTimes', true), 'Show message times', true)}
    <div style="height:10px"></div>
    ${toggle('showModel', pref('showModel', true), 'Show which model wrote each reply', true)}`;
}
function memoryTab() {
  const m = !S.away && S.settings?.memory;
  const option = (key, label) => `<label class="switch"><input type="checkbox" data-memory="${key}" ${m[key] ? 'checked' : ''}>${label}</label>`;
  const graph = `<h3 class="section-title">Knowledge graph</h3>
    <p class="muted" style="margin-bottom:16px">Explore connections between chats, topics and decisions, and trace them back to the original messages.</p>
    <button class="btn hot" data-act="graph">${icon('graph')}Open knowledge graph</button>`;
  if (!m) return graph;
  return `<h3 class="section-title">Memory manager</h3>
    <div class="memory-options">
      ${option('memory_use', 'Use saved memories in replies')}
      ${option('memory_learn', 'Learn from new chats on this PC')}
      ${option('memory_cloud', 'Share memories with cloud and other untrusted routes')}
      <p class="muted">Automata remembers details like your name, setup and preferences. Try “Remember that I prefer short answers.” Summaries can pick up other details. Keep sensitive information out of memory.</p>
      <p class="muted">Memories from Stay local chats only appear in Stay local chats. Deleting a source message removes its memories. Forgetting a memory leaves your chat history and About you unchanged.</p>
    </div>
    ${profileSection(m)}
    <h3 class="section-title">Saved memories · ${m.items.length} / ${m.limit}</h3>
    ${m.items.length >= m.limit ? '<p class="muted">Memory is full. Forget an entry to make room for new details.</p>' : ''}
    <div class="memory-editor">
      <textarea class="input" rows="2" id="memory-value" aria-label="Memory text" maxlength="300" placeholder="What should Automata remember?"></textarea>
      <div class="row"><button class="btn hot" id="memory-save" data-act="memsave">Add memory</button>
      <button class="btn flat" id="memory-cancel" data-act="memcancel" hidden>Cancel</button>
      ${m.items.length ? '<button class="textlink" data-act="memclear">Forget all</button>' : ''}</div>
    </div>
    <div class="manager-actions"><input id="memory-search" class="input" type="search" aria-label="Search memories" placeholder="Search memories">
      <select class="input" aria-label="Filter memories" id="memory-filter"><option value="all">All memories</option><option value="pinned">Pinned</option><option value="muted">Muted</option><option value="private">Stays local</option><option value="manual">Manual</option><option value="learned">Learned</option></select>
      <small id="memory-count"></small></div>
    <p class="muted">Pinned memories take priority within the context budget. Muted entries stay saved and are excluded from personal recall. Original chats remain unchanged.</p>
    ${[...m.items].sort((a,b)=>Number(b.state==='pinned')-Number(a.state==='pinned')).map(item => `<div class="memory-entry" data-mid="${esc(item.id)}">
      <small class="muted">${esc(item.topic)} · ${fmtWhen(item.updated)}${item.protected ? ' · Stays local' : ''}</small>
      <p>${esc(item.value)}</p>
      <div class="row">
        ${['pinned','muted'].map((state,i)=>`<button class="textlink" data-manage="flag" data-key="${esc(item.id)}" data-flag="${state===item.state?'normal':state}">${i?(state===item.state?'Unmute':'Mute'):(state===item.state?'Unpin':'Pin')}</button>`).join('')}
        <button class="textlink" data-act="memedit" data-id="${esc(item.id)}">Edit</button>
        <button class="textlink" data-act="memforget" data-id="${esc(item.id)}">Forget</button>
        ${item.chat_id ? `<button class="textlink" data-act="open" data-chat="${esc(item.chat_id)}">Source chat</button>` : ''}
      </div></div>`).join('')}
    ${graph}`;
}
// A model writes the profile from chat summaries; Learn, chats and Code get it as background.
function profileSection(m) {
  const p = m.profile || {}, busy = S.profileBusy;
  const why = !p.route ? 'Add a model route to build it.'
    : !p.route_allowed ? `${esc(p.route)} isn't a trusted local route, and memories stay off cloud routes. Choose a local route in Summaries, or allow sharing memories with cloud routes above.`
    : !p.available ? 'No summarized chats yet. Chat a little first.'
    : `Written with ${esc(p.route)} from your ${p.available} summarized chat${p.available === 1 ? '' : 's'}.`;
  const meta = p.text ? `<small class="muted">${p.chats ? `From ${p.chats} chat${p.chats === 1 ? '' : 's'}` : 'Written by you'}${p.built_at ? ' · ' + fmtWhen(p.built_at) : ''}${p.edited ? ' · edited by you' : ''}</small>` : '';
  return `<h3 class="section-title">Your profile</h3>
    <div class="memory-editor profile-editor">
      <p class="muted">A model reads your chat summaries and saved memories and writes a short profile: what you study and work on, your level, tools and how you like answers. Learn, chats and Code use it as background, with the same rules as memories. It's off when “Use saved memories” is off, it only goes to cloud routes if you allow that, and Stay local chats are never read for it. It refreshes at most once a day as your chats change, while “Learn from new chats” is on.</p>
      ${p.error ? `<p class="muted" role="alert">Last update failed: ${esc(p.error)}</p>` : ''}
      ${p.text ? `${meta}<textarea class="input" rows="10" id="profile-text" aria-label="Your profile" maxlength="3000">${esc(p.text)}</textarea>` : ''}
      <p class="muted">${why}</p>
      <div class="row">
        <button class="btn hot" data-act="profilebuild" ${busy || !p.route_allowed || !p.available ? 'disabled' : ''}>${icon('retry')}${busy ? 'Building…' : p.text ? 'Rebuild from chats' : 'Build from my chats'}</button>
        ${p.text ? `<button class="btn flat" data-act="profilesave" ${busy ? 'disabled' : ''}>${icon('check')}Save edits</button>
        <button class="textlink" data-act="profileclear" ${busy ? 'disabled' : ''}>Clear</button>` : ''}
      </div>
    </div>`;
}
async function changeMemory(body) {
  const memory = await POST('/api/memory', body);
  S.settings.memory = memory;
  if (body.action !== 'option' && modal.open && S.dialog === 'settings' && S.settingsTab === 'memory') renderSettings();
}
function summariesTab() {
  const s = S.settings, profiles = S.state.profiles;
  const sp = profileById(s.summary_profile);
  return `<h3 class="section-title">Summaries and timelines</h3>
    ${toggle('auto_summary', s.auto_summary !== false, 'Update summaries after every reply')}
    <p class="muted" style="margin:8px 0 14px">Off: summaries, timelines, topics and suggestions only update when you choose <b>Update summary now</b> in a chat's options. Each update is one extra model request.</p>
    ${toggle('auto_title', s.auto_title !== false, 'Let summaries name new chats')}
    ${toggle('auto_group', !!s.auto_group, 'Group new chats by themselves')}
    <p class="muted" style="margin:8px 0 14px">After its summary, a chat goes into a group that fits. The model below, or your default one if none is chosen, reads the titles and short summaries of your ungrouped chats for it. To sort the chats you already have, use the folder button above the chat list.</p>
    <h3 class="section-title">Model for summaries</h3>
    <label class="field"><span>Write summaries with</span><select class="input" data-setting="summary_profile">
      <option value="" ${sp ? '' : 'selected'}>Each chat's own model (default)</option>
      ${profiles.map(p => `<option value="${p.id}" ${sp?.id === p.id ? 'selected' : ''}>${esc(p.name)}</option>`).join('')}</select>
      <small>A small, cheap model is usually plenty. Chats set to Stay local never use it unless it's a trusted local route; their summaries use their own local model, or wait until one is available. Every other chat's text goes to this route for summaries.</small></label>
    <label class="field"><span>Model</span><input class="input" data-setting="summary_model" placeholder="${esc(sp?.model || "The route's default model")}" value="${esc(s.summary_model || '')}"></label>
    <button class="btn hot" data-act="savesettings">${icon('check')}Save</button>`;
}
function phoneTab() {
  const s = S.settings, r = s.remote;
  if (s.data_dir === null) return `<h3 class="section-title">Phone access</h3><p class="muted">You're on a paired device. Phone access is managed on the PC.</p>
    ${/AutomataApp\//.test(navigator.userAgent) ? `<h3 class="section-title">This app</h3><div class="row" style="flex-wrap:wrap;gap:8px">
      <a class="btn flat" href="automata-app://reload">${icon('retry')}Reload</a>
      <a class="btn flat" href="automata-app://switch">${icon('monitor')}Switch PC</a></div>` : ''}`;
  return `<h3 class="section-title">Phone access</h3>
    <label class="switch"><input type="checkbox" id="remotetoggle" ${r.enabled ? 'checked' : ''}>Let my phone use Automata on this PC</label>
    ${r.enabled ? `<label class="switch" style="margin-top:10px"><input type="checkbox" id="phonemodes" ${r.modes ? 'checked' : ''}>Let it use Code, Research Lab and Learn</label>
    <p class="muted" style="margin-top:6px">These run on this PC. Code can edit the connected project and run commands as your user, so anyone with the pairing link could too. Connecting a project and changing tools stay on the PC.</p>` : ''}
    <p class="muted" style="margin-top:10px">Your phone uses this PC's chats, notes and models, so the PC has to be on. Windows may ask to allow Python through the firewall; allow it on private networks.</p>
    ${r.error ? `<p class="form-status bad">${esc(r.error)}</p>` : ''}
    ${r.enabled && r.running ? `<div id="phone-setup">${phoneSetup()}</div>` : ''}`;
}
const APK = 'https://github.com/prakharn/automata/releases/latest';
function phoneSetup() {
  const d = S.phone, r = S.settings.remote;
  if (!d) return '<p class="muted" role="status">Checking this PC’s addresses…</p>';
  const net = d.tailscale, ready = net.state === 'ready';
  const step = (done, title, body = '') => `<li class="${done ? 'done' : ''}">${icon(done ? 'check' : 'chevron')}<div><strong>${title}</strong>${body}</div></li>`;
  const press = (action, label) => `<button class="btn" data-act="phonestep" data-id="${action}" ${S.phoneBusy ? 'disabled' : ''}>${S.phoneBusy === action ? 'Working…' : label}</button>`;
  const here = {
    missing: `<p>Tailscale is a free private network between your own devices.</p><a class="btn" href="https://tailscale.com/download" target="_blank" rel="noopener">Get Tailscale</a>`,
    stopped: d.linux ? `<p>Installed, but not running. This starts it now and whenever the PC starts, and lets your user manage it. The PC asks for your password.</p>${press('start', 'Start Tailscale')}` : '<p>Installed, but not running. Open the Tailscale app on this PC.</p>',
    signin: `<p>Sign in once. Use the same account on your phone.</p>${press('signin', 'Sign in')}`,
    ready: `<p>Connected as <code>${esc(net.name || net.ip || 'this PC')}</code>.</p>`}[net.state];
  return `${d.pair ? `<div class="phone-pair"><div class="phone-qr" role="img" aria-label="Pairing code to scan">${d.pair.qr}</div>
      <div><h3 class="section-title">Scan this with your phone</h3>
      <p>In the Automata app, tap <b>Scan the code on your PC</b>. It finds the address that works, at home or away.</p>
      <p>No app yet? <a href="${APK}" target="_blank" rel="noopener">Get it for Android</a>. On an iPhone, scan with the camera to open Automata in the browser.</p>
      <p class="muted">Treat the code like a password.</p></div></div>` : '<p class="form-status bad">No network address found. Is this PC on Wi-Fi?</p>'}
    <h3 class="section-title">Use it away from home</h3>
    <p class="muted">On the same Wi-Fi you're done. For anywhere else:</p>
    <ol class="phone-steps">${step(ready, 'Tailscale on this PC', here)}
      ${step(ready && net.phone, 'Tailscale on your phone', ready && net.phone ? '<p>A phone is on your network.</p>' : '<p>Install Tailscale from your phone’s app store and sign in with the same account.</p>')}
      ${step(!!net.https, 'Secure address', net.https ? `<p><code>${esc(net.https)}</code></p>` : net.https_taken ? '<p>Tailscale already serves something else over HTTPS on this PC, so Automata leaves it alone.</p>'
        : `<p>Lets your phone open Automata even when this PC is off. Only your own Tailscale devices can reach it.</p>${ready ? press('https', 'Turn on') : ''}`)}</ol>
    ${ready ? '<p class="muted">Paired before finishing these steps? Scan the code again so your phone learns the new address.</p>' : ''}
    <details class="phone-links"><summary>Links and pairing code</summary>
      ${[...(net.https ? [`${net.https}/pair?code=${encodeURIComponent(r.code || '')}`] : []), ...(r.pair_links || [])].map(u => `<div class="linkbox"><code>${esc(u)}</code><button class="btn" data-act="copytext" data-text="${esc(u)}">${icon('copy')}Copy</button></div>`).join('')}
      <p class="muted" style="margin-top:10px">Open one on your phone instead of scanning. <button class="textlink" data-act="rotatetoken">Make a new link</button> to unpair every device.</p></details>`;
}
// Tailscale changes outside this page (a sign-in, a phone joining), so look again while the tab is open.
let phoneTimer;
const phoneOpen = () => modal.open && S.dialog === 'settings' && S.settingsTab === 'phone' && $('phone-setup');
async function loadPhone() {
  clearTimeout(phoneTimer);
  if (!phoneOpen()) return;
  try { showPhone(await GET('/api/phone')); } catch (e) { if (!S.phone && phoneOpen()) $('phone-setup').innerHTML = `<p class="form-status bad">${esc(e.message)}</p>`; }
  phoneTimer = setTimeout(loadPhone, 5000);
}
function showPhone(data) {
  const same = JSON.stringify(data) === JSON.stringify(S.phone);
  S.phone = data;
  if (same || !phoneOpen()) return;
  const open = $('phone-setup').querySelector('details')?.open;
  $('phone-setup').innerHTML = phoneSetup();
  if (open) $('phone-setup').querySelector('details').open = true;
}
async function phoneStep(action) {
  if (S.phoneBusy) return;
  // A page opened after waiting for the PC would be blocked as a pop-up, so open it empty first.
  const page = action === 'start' ? null : window.open('', '_blank');
  S.phoneBusy = action;
  $('phone-setup').innerHTML = phoneSetup();
  try {
    const {open, ...data} = await POST('/api/phone', {action});
    S.phone = data;
    if (!open) page?.close();
    else if (page) { page.opener = null; page.location.href = open; }
    else toast('Allow pop-ups for Automata, then try again.', true);
  } catch (e) { page?.close(); fail(e); }
  S.phoneBusy = null;
  if (phoneOpen()) $('phone-setup').innerHTML = phoneSetup();
}
function dataTab() {
  const s = S.settings;
  return `<h3 class="section-title">Your data</h3>
    <p class="muted">${s.data_dir ? `Everything is stored in <code>${esc(s.data_dir)}</code>.` : 'Everything is stored on the PC.'}</p>
    <h3 class="section-title">Backup</h3>
    <p class="muted">Export saves every chat, note, timeline and link as one JSON file (API keys are left out). Import adds the chats from such a file; chats you already have are left as they are.</p>
    <div class="row" style="flex-wrap:wrap;margin-top:12px">
      <button class="btn flat" data-act="export">${icon('download')}Export all chats</button>
      <label class="btn flat filebtn">${icon('plus')}Import a backup<input type="file" id="importfile" accept=".json,application/json" hidden></label>
    </div>
    ${S.state.chats.some(c => c.sample) ? '' : `<h3 class="section-title">Samples</h3><button class="btn flat" data-act="samples">${icon('layers')}Load sample chats</button>`}`;
}
function shortcutsTab() {
  return `<h3 class="section-title">Keyboard shortcuts</h3>
    <table class="keys">${SHORTCUTS.map(([k, what]) => `<tr><td>${k.split(' ').map(x => `<kbd>${x}</kbd>`).join(' ')}</td><td>${what}</td></tr>`).join('')}</table>
    <p class="muted" style="margin-top:12px">On a Mac, use Cmd instead of Ctrl.</p>`;
}
function readSettings() {
  const out = {};
  modal.querySelectorAll('[data-setting]').forEach(el => {
    const key = el.dataset.setting;
    if (el.dataset.type === 'bool') out[key] = el.checked;
    else if (el.tagName === 'SELECT' && ['max_tokens', 'context_messages'].includes(key)) out[key] = el.value === '' ? null : Number(el.value);
    else out[key] = el.value === '' && key !== 'persona' ? null : el.value;
  });
  if ($('tempdefault')) out.temperature = $('tempdefault').checked ? null : Number($('temprange').value);
  if (S.settingsTab === 'roles') {
    for (const seat of ['teacher','first','second','third']) out[seat] ??= '';
  }
  if (S.settingsTab === 'swarm') {
    for (const role of ['analyst', 'solver', 'critic']) out[role] ??= '';
  }
  if (out.default_profile === null) delete out.default_profile;
  return out;
}
async function saveSettings() {
  const body = ['roles','swarm'].includes(S.settingsTab) ? {[S.settingsTab]: readSettings()} : readSettings();
  S.settings = await PUT('/api/settings', body);
  if (S.settingsTab === 'swarm') S.swarm = null;
  await loadState();
  render({keepScroll: true});
  renderSettings();
  toast('Settings saved.');
}
function setPref(key, value) {
  const p = prefs();
  if (value === null || value === undefined || value === '') delete p[key]; else p[key] = value;
  if (key === 'theme') { delete p.bg; delete p.text; }  // a theme switch starts from that theme's colours
  AutomataTheme.save(p);
}
async function importBackup(file) {
  if (!file) return;
  let data;
  try { data = JSON.parse(await file.text()); } catch { return toast("That file isn't valid JSON.", true); }
  try {
    const r = await POST('/api/import', data);
    await refresh();
    toast(r.added ? `Imported ${plural(r.added, 'chat')}${r.skipped ? ` (${r.skipped} already here)` : ''}.` : 'Nothing new to import; those chats are already here.');
  } catch (e) { fail(e); }
}

async function awayAction(act) {
  if (act === 'awaysave') {
    const f = $('awayform'), cur = awayRoute();
    const v = n => f.elements[n].value.trim();
    const route = {kind: v('kind'), base_url: v('base_url').replace(/\/+$/, ''), api_key: v('api_key') || cur?.api_key || '', model: v('model')};
    if (!route.model) return toast('Pick a model.', true);
    if (route.base_url && !/^https:\/\/|^http:\/\/(localhost|127\.0\.0\.1)[:/]/.test(route.base_url)) return toast('Away mode needs an https:// address.', true);
    if (!route.api_key) return toast('Add an API key for away mode.', true);
    route.name = (route.kind === 'anthropic' ? 'Claude' : 'Cloud') + ' (away)';
    store.set('awayRoute', route);
    if (!S.away) toast((await takeSnapshot()) ? 'Away mode is on. A copy of your chats is saved on this device.' : "Away mode is on, but the copy couldn't be saved yet.", !snapshot);
    else toast('Away route updated.');
    return openSettings();
  }
  if (act === 'awaysnap') {
    toast((await takeSnapshot()) ? 'Saved a fresh copy on this device.' : "Couldn't save a copy right now.", !snapshot);
    return openSettings();
  }
  if (act === 'awayremove') {
    if (outboxSize()) return toast('Some away changes haven’t synced yet. Reconnect to the PC first.', true);
    try { localStorage.removeItem('automata.awayRoute'); localStorage.removeItem('engram.awayRoute'); } catch { /* private mode */ }
    snapshot = null;
    await idb.set('snapshot', null).catch(() => {});
    toast('Away mode is off and the saved copy was removed from this device.');
    return openSettings();
  }
}

function openChatOptions() {
  const c = S.data.chat, p = routeOf(c);
  showModal('chatopts', modalHead('Chat options') + `<form class="modal-body" id="renameform">
    <label class="field"><span>Name</span><div class="input-row"><input class="input" id="renameinput" maxlength="120" value="${esc(c.title)}"><button class="btn" data-act="rename" type="submit">Rename</button></div>
      <small>${c.title_locked ? 'You named this chat, so summaries won’t rename it.' : 'Automata names the chat from its summary until you rename it.'}</small></label>
    <label class="switch" style="margin:4px 0 6px"><input type="checkbox" id="staylocal" ${c.stay_local ? 'checked' : ''}>Stay local</label>
    <p class="muted" style="margin-bottom:16px">Only trusted local routes (this PC, or ones you marked as yours) ever see this chat: replies, summaries, linked context and the phone's away mode.</p>
    <div class="pick-list">
      <button type="button" data-act="pickroute">${icon('cpu')}<span class="grow"><strong>Model</strong><small>${esc(routeLabel(p && {...p, model: c.model || p.model}))}</small></span>${icon('down')}</button>
      ${chatActions(c,true)}
      <button type="button" data-act="analyze">${icon('retry')}<span class="grow"><strong>Update summary now</strong><small>Rewrites the summary, timeline and topics with ${esc(p?.name || 'the chat’s route')}</small></span></button>
      <button type="button" data-act="delchat">${icon('trash')}<span class="grow"><strong>Delete chat</strong><small>Removes its messages, notepad and links</small></span></button>
    </div></form>`);
}
function confirmDialog(title, text, okLabel, act, extra = '') {
  showModal('confirm', modalHead(title) + `<div class="modal-body"><p>${text}</p></div>
    <div class="modal-actions"><button class="btn flat" data-act="close">Cancel</button><button class="btn danger" data-act="${act}" ${extra}>${okLabel}</button></div>`);
}

// ------------------------------------------------------------- away mode
// When the PC can't be reached, a device with its own cloud route keeps working from a
// copy of the chats saved on the device, and syncs what it did once the PC is back.
const idb = {
  db: null,
  open() {
    return this.db || (this.db = new Promise((res, rej) => {
      const r = indexedDB.open('engram', 1);  // the offline outbox; name kept from before the rename
      r.onupgradeneeded = () => r.result.createObjectStore('kv');
      r.onsuccess = () => res(r.result);
      r.onerror = () => rej(r.error);
    }));
  },
  async get(k) {
    const db = await this.open();
    return new Promise((res, rej) => { const q = db.transaction('kv').objectStore('kv').get(k); q.onsuccess = () => res(q.result); q.onerror = () => rej(q.error); });
  },
  async set(k, v) {
    const db = await this.open();
    return new Promise((res, rej) => { const t = db.transaction('kv', 'readwrite'); t.objectStore('kv').put(v, k); t.oncomplete = () => res(); t.onerror = () => rej(t.error); });
  },
  async setMany(values) {  // one transaction: all of them are saved, or none
    const db = await this.open();
    return new Promise((res, rej) => {
      const t = db.transaction('kv', 'readwrite');
      for (const [k, v] of Object.entries(values)) t.objectStore('kv').put(v, k);
      t.oncomplete = () => res(); t.onerror = () => rej(t.error); t.onabort = () => rej(t.error);
    });
  }
};
const awayRoute = () => store.get('awayRoute', null);
const OUTBOX_KINDS = ['chats', 'messages', 'edits', 'links', 'policies'];
const emptyOutbox = () => ({v: 2, chats: [], messages: [], edits: [], links: [], policies: [], failed: []});
let snapshot = null, outbox = emptyOutbox(), snapTimer;
const outboxSize = () => OUTBOX_KINDS.reduce((n, k) => n + outbox[k].length, 0);
function migrateOutbox(o) {
  // Older versions kept one note body per chat and links without ids; keep that work.
  if (!o || typeof o !== 'object') return emptyOutbox();
  const out = emptyOutbox();
  for (const k of [...OUTBOX_KINDS, 'failed']) if (Array.isArray(o[k])) out[k] = o[k];
  if (o.notes && typeof o.notes === 'object' && !Array.isArray(o.notes)) {
    for (const [cid, n] of Object.entries(o.notes)) {
      if (n && typeof n.body === 'string') out.edits.push({edit_id: hexId(), chat_id: cid, body: n.body, base_version: n.version ?? null, parent: null, sent: false});
    }
  }
  out.links = out.links.map(l => l.id ? l : {...l, id: hexId()});
  return out;
}
const protectedIds = () => new Set((snapshot?.state.chats || S.state?.chats || []).filter(c => c.stay_local).map(c => c.id));
const idsOf = v => new Set(String(v || '').split(',').filter(Boolean));
const awayHost = () => { const r = awayRoute(); return (r?.base_url || (r?.kind === 'anthropic' ? 'https://api.anthropic.com' : 'https://api.openai.com')).replace(/^https?:\/\//, '').split('/')[0]; };
function queueEdit(cid, body) {
  // An edit not yet sent absorbs further typing; once sent, new typing becomes a new edit
  // that follows it (parent), so the PC can tell a continuation from a real conflict.
  const v = snapshot.views[cid];
  const last = [...outbox.edits].reverse().find(e => e.chat_id === cid);
  if (last && !last.sent) { last.body = body; return; }
  outbox.edits.push({edit_id: hexId(), chat_id: cid, body, base_version: last ? last.base_version : v.note.version,
    parent: last ? last.edit_id : null, sent: false});
}
const hexId = () => [...crypto.getRandomValues(new Uint8Array(8))].map(b => b.toString(16).padStart(2, '0')).join('');
const nowTs = () => Date.now() / 1000;
const FALLBACK_MODELS = new Set(['claude-fable-5-2', 'claude-fable-5-1', 'claude-opus-5-5', 'claude-opus-5', 'claude-sonnet-5-5']);

async function loadAwayData() {
  try {
    snapshot = (await idb.get('snapshot')) || null;
    const raw = await idb.get('outbox');
    outbox = migrateOutbox(raw);
    if (raw && raw.v !== 2) await idb.set('outbox', outbox);
  } catch { snapshot = null; outbox = emptyOutbox(); }
}
function scheduleSnapshot() {
  if (!awayRoute() || S.away) return;
  clearTimeout(snapTimer);
  snapTimer = setTimeout(takeSnapshot, 3000);
}
async function takeSnapshot() {
  try {
    const snap = await GET('/api/snapshot');
    snap.savedAt = nowTs();
    snapshot = snap;
    await idb.set('snapshot', snap);
    return true;
  } catch { return false; }
}
async function saveAway() {
  try { await idb.set('snapshot', snapshot); await idb.set('outbox', outbox); }
  catch { toast("Couldn't save on this device. Storage may be full.", true); }
  if (S.away) setOnline(false);
}
const canGoAway = () => !!(awayRoute() && snapshot);
function enterAway() {
  if (S.away) return;
  S.away = true;
  S.state = snapshot.state;
  S.state.generating = [];
  S.graph = snapshot.graph;
  if (S.view === 'chat') S.data = snapshot.views[S.chatId] || null;
  setOnline(false);
  render({keepScroll: true});
}
const OUTBOX_KEY = {chats: c => `chat:${c.id}`, messages: m => `message:${m.id}`, edits: e => `edit:${e.edit_id}`,
  links: l => `link:${l.id}`, policies: p => `policy:${p.id}`};
let syncing = null;
async function syncOutbox() {
  if (!outboxSize()) return true;
  if (syncing) return syncing;
  syncing = (async () => {
    // Send a fixed batch. Edits in it are frozen: typing after this point becomes a new edit.
    for (const e of outbox.edits) e.sent = true;
    await idb.set('outbox', outbox);
    const batch = Object.fromEntries(OUTBOX_KINDS.map(k => [k, outbox[k].map(x => ({...x}))]));
    let r;
    try {
      r = await POST('/api/sync', {...batch, edits: batch.edits.map(({sent, ...e}) => e)});
    } catch (e) {
      toast(`Couldn't sync yet: ${e.message}`, true);
      return false;
    }
    const results = r.results || {};
    let done = 0, failed = 0;
    for (const kind of OUTBOX_KINDS) {
      const sent = new Set(batch[kind].map(OUTBOX_KEY[kind]));
      outbox[kind] = outbox[kind].filter(item => {
        const key = OUTBOX_KEY[kind](item), res = results[key];
        if (!sent.has(key) || !res) return true;  // added meanwhile, or not answered: keep it
        if (res.ok) { done++; return false; }
        failed++;
        outbox.failed.push({kind, key, item, error: res.error, message: res.message || 'The PC could not apply this.', at: nowTs()});
        return false;
      });
    }
    // Save the queue and a fresh copy of the chats together, then say it worked.
    let snap = null;
    if (awayRoute()) { try { snap = await GET('/api/snapshot'); snap.savedAt = nowTs(); } catch { snap = null; } }
    if (snap) snapshot = snap;
    await idb.setMany(snap ? {outbox, snapshot} : {outbox});
    if (failed) toast(`Synced ${plural(done, 'change')}. ${plural(failed, 'change')} couldn't be applied; see Settings → Away mode.`, true);
    else toast(r.note_conflicts?.length ? 'Synced. A note was also edited on the PC, so both versions are kept.' : 'Synced what you did while away.');
    return outboxSize() === 0;
  })();
  try { return await syncing; } finally { syncing = null; }
}
async function exitAway() {
  if (!(await syncOutbox())) { setOnline(false); return false; }
  S.away = false;
  setOnline(true);
  return true;
}
function awayView(cid) {
  const v = snapshot?.views[cid];
  if (v) v.generating = false;
  return v || null;
}
function awaySystemPrompt(cid) {
  const v = snapshot.views[cid];
  const parts = [snapshot.voices?.[v.chat.persona_id] || snapshot.persona || '', snapshot.writing || ''];
  if (snapshot.about_user) parts.push('What the user wants you to know about them:\n<about_user>\n' + snapshot.about_user + '\n</about_user>');
  const note = (S.notes[cid]?.value ?? v.note.body).trim();
  if (note) parts.push("The user keeps a notepad for this chat. Consult it when it's relevant; it reflects their current thinking.\n<notepad>\n" + note.slice(0, 12000) + '\n</notepad>');
  const prot = protectedIds();
  const linked = v.links.filter(l => l.status === 'linked' && !l.chat.stay_local && ![...idsOf(l.chat.derived_from)].some(x => prot.has(x)));
  if (linked.length) parts.push('The user linked these related chats to this one, so you may draw on them:\n' + linked.map(l =>
    `<linked_chat title="${l.chat.title}">\n${l.chat.summary}\n${(l.events || []).map(e => `- ${e.title}: ${e.short}`).join('\n')}\n</linked_chat>`).join('\n'));
  return parts.filter(Boolean).join('\n\n');
}
async function* directStream(r, system, history, signal) {
  const claude = r.kind === 'anthropic';
  const base = (r.base_url || (claude ? 'https://api.anthropic.com' : 'https://api.openai.com/v1')).replace(/\/+$/, '');
  const host = base.replace(/^https?:\/\//, '').split('/')[0];
  const ultra = ULTRA.test(history.at(-1)?.content || '');
  let url, headers, body;
  if (claude) {
    const turns = [];
    for (const m of history) {
      if (turns.length && turns[turns.length - 1].role === m.role) turns[turns.length - 1].content += '\n\n' + m.content;
      else turns.push({role: m.role, content: m.content});
    }
    while (turns.length && turns[0].role !== 'user') turns.shift();
    url = base + '/v1/messages';
    headers = {'content-type': 'application/json', 'x-api-key': r.api_key, 'anthropic-version': '2023-06-01', 'anthropic-dangerous-direct-browser-access': 'true'};
    body = {model: r.model, max_tokens: 16000, stream: true, system, messages: turns};
    if (FALLBACK_MODELS.has(r.model)) { headers['anthropic-beta'] = 'server-side-fallback-2026-07-01'; body.fallbacks = 'default'; }
    if (ultra || pref('awayThinking', true)) body.thinking = {type: 'adaptive', display: 'summarized'};
    if (ultra) Object.assign(body, {max_tokens: 32000, output_config: {effort: 'max'}});
  } else {
    url = base + '/chat/completions';
    headers = {'content-type': 'application/json', ...(r.api_key ? {authorization: `Bearer ${r.api_key}`} : {})};
    body = {model: r.model, stream: true, messages: [{role: 'system', content: system}, ...history]};
    if (ultra) body.reasoning_effort = 'high';
  }
  let res;
  for (let attempt = 0; ; attempt++) {
    try { res = await fetch(url, {method: 'POST', headers, body: JSON.stringify(body), signal, credentials: 'omit', referrerPolicy: 'no-referrer'}); }
    catch (e) { if (e.name === 'AbortError') throw e; throw new Error(`Can't reach ${host}. Check this device's internet connection.`); }
    if (res.ok) break;
    let msg = res.statusText;
    try { let j = await res.json(); if (Array.isArray(j)) j = j[0]; msg = j.error?.message || (typeof j.error === 'string' ? j.error : msg); } catch { /* not JSON */ }
    // Older models take less, or no, effort setting.
    if (res.status === 400 && body.output_config && /effort|max_tokens/i.test(msg)) {
      if (body.output_config.effort === 'max' && !/max_tokens/i.test(msg)) body.output_config = {effort: 'high'};
      else { delete body.output_config; body.max_tokens = 16000; }
      attempt--; continue;
    }
    if ([400, 422].includes(res.status) && body.reasoning_effort && /reasoning/i.test(msg)) { delete body.reasoning_effort; attempt--; continue; }
    if (res.status === 400 && body.thinking && /thinking/i.test(msg)) { delete body.thinking; attempt--; continue; }
    if ([429, 500, 502, 503, 504, 529].includes(res.status) && attempt < 3) {
      const wait = [2, 4, 8][attempt];
      setNote(`${host} is busy (${res.status}). Trying again in ${wait}s (${attempt + 1} of 3)`);
      await new Promise((ok, no) => { const t = setTimeout(ok, wait * 1000); signal.addEventListener('abort', () => { clearTimeout(t); no(new DOMException('Stopped', 'AbortError')); }, {once: true}); });
      continue;
    }
    throw new Error(res.status === 401 || res.status === 403 ? `${host} rejected this device's API key.`
      : [503, 529].includes(res.status) ? `${host} is overloaded right now (${res.status}): ${msg} Try again in a minute.` : `${host} returned ${res.status}: ${msg}`);
  }
  setNote('');
  const tags = new ThinkSplitter();
  const reader = res.body.getReader(), dec = new TextDecoder();
  let buf = '';
  for (;;) {
    const {value, done} = await reader.read();
    if (done) { yield* tags.flush(); return; }
    buf += dec.decode(value, {stream: true});
    let i;
    while ((i = buf.indexOf('\n')) >= 0) {
      const line = buf.slice(0, i).trim();
      buf = buf.slice(i + 1);
      if (!line.startsWith('data:')) continue;
      const data = line.slice(5).trim();
      if (data === '[DONE]') { yield* tags.flush(); return; }
      let ev;
      try { ev = JSON.parse(data); } catch { continue; }
      if (ev.error || ev.type === 'error') throw new Error((ev.error?.message || ev.error || 'The provider sent an error.') + '');
      if (claude) {
        if (ev.type === 'content_block_delta' && ev.delta?.type === 'text_delta') yield ['text', ev.delta.text];
        else if (ev.type === 'content_block_delta' && ev.delta?.type === 'thinking_delta' && ev.delta.thinking) yield ['thinking', ev.delta.thinking];
        else if (ev.type === 'message_delta' && ev.delta?.stop_reason === 'refusal') throw new Error('Claude declined to answer this.');
      } else {
        const delta = ev.choices?.[0]?.delta || {};
        const reasoning = typeof delta.reasoning_content === 'string' ? delta.reasoning_content : typeof delta.reasoning === 'string' ? delta.reasoning
          : (delta.reasoning_details || []).map(x => x?.text || x?.summary || '').filter(x => x && x !== '[REDACTED]').join('');
        if (reasoning) yield ['thinking', reasoning];
        if (delta.content) yield* tags.feed(delta.content);
      }
    }
  }
}
// ----- stay-local chats while away (P2)
function openPausedDialog(cid) {
  const c = chatById(cid) || snapshot.views[cid]?.chat;
  showModal('paused', modalHead('This chat stays local') + `<div class="modal-body">
    <p>“${esc(c.title)}” only talks to models on your PC, and the PC can't be reached right now. Your draft is kept; send it from here once the PC is back, and it goes out once.</p>
    <div class="pick-list" style="margin-top:14px">
      <button data-act="freshcloud" data-chat="${cid}">${icon('plus')}<span class="grow"><strong>Start a fresh cloud chat</strong><small>Your draft moves to a new chat with ${esc(awayRoute()?.name || 'the away route')} (${esc(awayHost())}). Nothing from this chat goes with it.</small></span></button>
      <button data-act="allowcloud" data-chat="${cid}">${icon('cloud')}<span class="grow"><strong>Let this chat use the cloud…</strong><small>Turns off Stay local for this chat, so its messages and notepad can be sent to ${esc(awayHost())}.</small></span></button>
    </div></div>
    <div class="modal-actions"><button class="btn" data-act="close">Keep waiting</button></div>`);
}
function saveDrafts() {
  clearTimeout(saveDrafts.t);
  saveDrafts.t = setTimeout(() => store.set('drafts', S.drafts), 300);
}

async function awaySend(text) {
  const route = awayRoute();
  let cid = S.view === 'chat' ? S.chatId : null;
  let v = cid ? awayView(cid) : null;
  if (v?.chat.stay_local) {
    // A stay-local chat never goes to the away route. Keep the draft; offer the explicit choices.
    S.drafts[cid] = text;
    saveDrafts();
    openPausedDialog(cid);
    return;
  }
  if (!v) {
    cid = hexId();
    const t = nowTs();
    const chat = {id: cid, title: 'New chat', title_locked: 0, glyph: 'phone', profile_id: null, created_at: t, updated_at: t, summary: '',
      analyzed_upto: 0, analysis_state: 'idle', analysis_error: null, analyzed_at: null, sample: 0, message_count: 0, linked_count: 0, suggested_count: 0};
    v = {chat, messages: [], events: [], note: {chat_id: cid, body: '', version: 0}, links: [], generating: false};
    snapshot.views[cid] = v;
    snapshot.state.chats.unshift(chat);
    outbox.chats.push({id: cid, title: 'New chat', created_at: t});
    S.drafts.new = '';
    history.pushState(null, '', chatHash(cid, 'transcript'));
    S.view = 'chat'; S.chatId = cid; S.tab = 'transcript'; S.data = v;
  } else if (S.tab !== 'transcript') {
    S.tab = 'transcript';
    history.pushState(null, '', chatHash(cid, 'transcript'));
  }
  const prot = protectedIds();
  const history_ = v.messages.filter(m => ['ok', 'stopped'].includes(m.status) && m.content.trim() && ![...idsOf(m.derived_from)].some(x => prot.has(x)))
    .map(m => ({role: m.role, content: m.content}));
  history_.push({role: 'user', content: text});
  const user = {id: hexId(), chat_id: cid, role: 'user', content: text, created_at: nowTs(), status: 'ok', model: null, profile_id: null};
  const bot = {id: hexId(), chat_id: cid, role: 'assistant', content: '', created_at: nowTs() + .001, status: 'streaming', model: route.model, profile_id: null,
    persona: Personas.stamp(Personas.current())};
  v.messages.push(user, bot);
  S.drafts[cid] = '';
  const controller = new AbortController();
  S.turns++; S.stream = {chatId: cid, msgId: bot.id, controller};
  render();
  scrollToEnd();
  try {
    let thinkStart = null, thinkEnd = null;
    for await (const [kind, chunk] of directStream(route, awaySystemPrompt(cid), history_, controller.signal)) {
      if (kind === 'thinking') thinkStart ??= Date.now(); else if (thinkStart && !thinkEnd) thinkEnd = Date.now();
      liveUpdate(kind, chunk);
    }
    if (thinkStart) bot.thought_for = Math.round(((thinkEnd || Date.now()) - thinkStart) / 100) / 10;
    bot.status = bot.content.trim() ? 'ok' : 'error';
    if (!bot.content.trim()) bot.error = 'The model sent back an empty reply.';
  } catch (e) {
    if (e.name === 'AbortError') bot.status = 'stopped';
    else { bot.status = 'error'; bot.error = e.message; }
  }
  v.chat.message_count = v.messages.length;
  v.chat.updated_at = nowTs();
  const listed = snapshot.state.chats.find(c => c.id === cid);
  if (listed && listed !== v.chat) Object.assign(listed, {message_count: v.messages.length, updated_at: v.chat.updated_at});
  snapshot.state.chats.sort((a, b) => b.updated_at - a.updated_at);
  outbox.messages.push({...user}, {...bot});
  S.stream = null;
  await saveAway();
  render({keepScroll: true});
  scrollToEnd();
}

// ---------------------------------------------------------------- actions
async function openChat(id, tab = narrow.matches ? 'transcript' : 'summary') {  // a phone goes straight to the conversation
  go(S.state.code?.tasks?.[id] && !S.away ? '#/code/'+id : chatHash(id, tab)); }

function replyUpdates(wrap = fn => fn) {
  return {
    delta: wrap(d => appendDelta(d.text)),
    thinking: wrap(d => liveUpdate('thinking', d.text)),
    activity: wrap(d => liveActivity(d.items)),
    status: wrap(d => setNote(d.text)),
    reset: wrap(resetLive)
  };
}
function replyHandlers(cid) {
  return {
    ...replyUpdates(),
    assistant: d => { replaceMsg('tmp-a', d.message, true); S.stream.msgId = d.message.id; },
    done: d => { if (S.chatId === cid) replaceMsg(S.stream.msgId, d.message); }
  };
}

async function send(interrupt=false, speech=null) {
  const comp = $('composer');
  if (!comp) return;
  let draft = comp.value.trim();
  const test=S.coding && /^\/test(?:\s|$)/.test(draft);
  const review=S.coding && /^\/review(?:\s|$)/.test(draft);
  if(S.coding || !S.labPage && !speech) {
    try {draft=await CodeMode.prepare(draft)} catch(e){return fail(e)}
    if(draft===null || comp!==$('composer'))return;
  }
  let payload;
  try { payload = Workspace.payload(draft); } catch (e) { return toast(e.message,true); }
  const text = payload.content, shown = payload.shown;
  delete payload.shown;
  if (!payload.files.length) delete payload.files;
  if (S.labPage) {
    if(!S.state.lab_chats)return toast('Restart the Automata server to enable Research Lab.',true);
    if(!profileById(pickerTarget().pid)?.trusted){toast('Choose a trusted local model for Research Lab.',true);return openPickRoute()}
    if(payload.files || payload.images.length)return toast('Research Lab takes text. Paste the relevant details into your question.',true);
    payload.lab=true;
    payload.lab_papers=ResearchDesk.ids();
    payload.lab_count=labSetup().count;
    payload.lab_proposals=labSetup().proposals;
  }
  if (S.away && (payload.files || payload.images.length)) return toast('Reconnect to the PC to send attachments.',true);
  if (!text && !payload.files) { comp.focus(); return; }
  if (S.away) return S.stream ? undefined : awaySend(text);
  const busy=S.view==='chat' && (S.stream?.chatId===S.chatId || S.data?.generating || S.state.generating.includes(S.chatId));
  if(S.stream && !busy)return toast('A reply is running in another chat.',true);
  if (!pickerTarget().pid) return S.state.profiles.length ? openPickRoute() : openRouteForm();
  if (S.view === 'chat' && S.data?.chat.stay_local && !(routeOf(S.data.chat) || defaultProfile())?.trusted) { toast('This chat stays local. Pick a trusted local route first.', true); return openPickRoute(); }
  let cid = S.view === 'chat' ? S.chatId : null;
  const key = draftKey();
  if(S.coding){payload.plan=CodeMode.planning();payload.review=review;payload.test=test;}
  try {
    if (!cid) {
      const r = await POST('/api/chats', {profile_id: S.newRoute || S.state.default_profile || undefined, model: S.newModel || undefined,
        persona_id: S.labPage || S.coding ? undefined : S.newPersona || undefined,
        ...(S.labPage ? {title:draft.slice(0,90)} : S.coding ? {project:S.state.code.folder,title:draft.slice(0,90)||'New task'} : {})});
      cid = r.chat.id;
      if (r.chat.persona_id) S.newPersona = null;
      Workspace.move(key,cid);
      moveModes(key,cid);
      S.drafts[key] = '';
      S.drafts[cid] = draft;
      if(payload.lab && labDrafts.has(key)){
        labDrafts.set(cid,labDrafts.get(key));
        labDrafts.delete(key);
      }
      await loadState();
      S.chatId = cid;
      if(S.coding)CodeMode.mode(payload.plan);
      history.pushState(null, '', S.labPage ? '#/lab/'+cid : S.coding ? '#/code/'+cid : chatHash(cid, 'transcript'));
      S.view = 'chat'; S.tab = 'transcript'; S.data = null;
      await loadChat(cid);
    } else if (S.tab !== 'transcript') {
      S.tab = 'transcript';
      history.pushState(null, '', chatHash(cid, 'transcript'));
    }
  } catch (e) { return fail(e); }
  if (!S.labPage && !S.coding && S.research) {
    if (S.data?.chat.stay_local) return toast('Research needs web access. This chat stays local. Your draft is saved.',true);
    if (S.state.code?.guard === 'locked' || S.state.code?.web === false) {
      toast('Enable web access for research. Your draft is saved.',true);
      return openSettings('workspace');
    }
    payload.research = true;
  }
  addModes(payload);
  if(busy || interrupt && cid)return queueTurn(cid,payload,comp,interrupt);
  const tempUser = {id: 'tmp-u', role: 'user', content: shown, created_at: Date.now() / 1000, status: 'ok'};
  const tempBot = {id: 'tmp-a', role: 'assistant', content: '', created_at: Date.now() / 1000, status: 'streaming', model: routeOf(S.data.chat)?.model, profile_id: S.data.chat.profile_id,
    persona: S.labPage || S.coding ? '' : Personas.stamp(Personas.current())};
  S.data.messages.push(tempUser, tempBot);
  S.drafts[cid] = '';
  S.turns++; S.stream = {chatId: cid, msgId: 'tmp-a', text: ''};
  render();
  scrollToEnd();
  $('composer')?.focus({preventScroll: true});
  let started = false;
  try {
    await streamEvents('POST', `/api/chats/${cid}/${payload.lab?'lab/start':'send'}`, payload, {
      user: d => {
        started = true;
        if(payload.lab)labDrafts.delete(cid);
        Workspace.clear(cid);
        if (S.chatId === cid) $('attachments')?.replaceChildren();
        replaceMsg('tmp-u', d.message);
      },
      ...replyHandlers(cid),
      ...(speech ? {
        delta:d=>{appendDelta(d.text);speech.delta(d.text);},
        reset:()=>{resetLive();speech.reset();},
        done:d=>{replyHandlers(cid).done(d);speech.done(d.message);}
      } : {})
    });
  } catch (e) {
    if (!started && S.chatId === cid) {
      S.data.messages = S.data.messages.filter(m => !m.id.startsWith('tmp-'));
      S.drafts[cid] = draft;
      if (e.kind === 'swarm') { S.stream = null; render(); toast(e.message, true); return openSettings('swarm'); }
      if (e.kind === 'council') { S.stream = null; S.council = payload.council; render(); toast(e.message, true); return Personas.open('council'); }
      if (e.kind === 'config') { S.stream = null; render(); toast(e.message, true); return openPickRoute(); }
    }
    fail(e);
  } finally {
    S.stream = null;
    if (S.chatId === cid && S.data?.messages.at(-1)?.status === 'streaming') Automata.reply(null);
    S.pendingRender = false;
    await refresh().catch(fail);
    if (tail.on && S.chatId === cid && S.tab === 'transcript') scrollToEnd();
    guessNext(cid);
  }
  if (S.chatId === cid) announce(Personas.speaker() + ' replied.');
}
function replaceMsg(oldId, msg, streaming = false) {
  if (!S.data) return;
  const i = S.data.messages.findIndex(m => m.id === oldId);
  if (i < 0) return;
  S.data.messages[i] = msg;
  if (oldId !== msg.id) {
    for (const map of [S.genStart, S.genNotes, S.thinkOpen]) if (oldId in map) { map[msg.id] = map[oldId]; delete map[oldId]; }
  }
  if (msg.role === 'assistant') Automata.reply(msg);
  const el = $('m-' + oldId);
  if (!el) return;
  const last = i === S.data.messages.length - 1;
  el.outerHTML = message(streaming ? {...msg, status: 'streaming'} : msg, last);
}
// ----- live reply status and thinking
const fmtSecs = s => s < 60 ? `${Math.max(0, Math.round(s))}s` : `${Math.floor(s / 60)}m ${String(Math.round(s % 60)).padStart(2, '0')}s`;
function replyPhase(m) {
  return m.content ? 'writing' : m.thinking ? 'thinking' : 'waiting';
}
function genStatus(m) {
  const phase = replyPhase(m);
  const route = profileById(m.profile_id)?.name || (S.away ? awayRoute()?.name : '') || 'the model';
  const note = S.genNotes[m.id];
  const label = note || (phase === 'waiting' ? `Waiting for ${route}` : phase === 'thinking' ? 'Thinking' : 'Writing');
  const start = S.genStart[m.id] || (S.genStart[m.id] = Date.now());
  return `<span class="gen-status ${phase}${note ? ' busy' : ''}" role="status">
    <span class="gen-label${note || phase === 'waiting' ? '' : ' sr-only'}">${esc(label)}</span><span class="gen-time" data-start="${start}">${fmtSecs((Date.now() - start) / 1000)}</span></span>`;
}
function thinkingBlock(m, streaming) {
  if (!m.thinking) return '';
  const live = streaming && !m.content;
  const open = S.thinkOpen[m.id] ?? (live && pref('thinkOpen', true));
  const researched = acts(m).some(a => a.tool === 'research');
  const label = live ? (researched ? 'Researching…' : 'Thinking…')
    : m.thought_for != null ? `${researched ? 'Researched' : 'Thought'} for ${fmtSecs(m.thought_for)}` : researched ? 'Research log' : 'Thinking';
  return `<details class="thinking ${live ? 'live' : ''}" data-msg="${m.id}" ${open ? 'open' : ''}>
    <summary>${icon('spark')}<span>${label}</span>${icon('down')}</summary>
    <div class="thinking-body">${md(m.thinking, streaming)}</div></details>`;
}
// Streaming Markdown can reinterpret previous lines (lists, links, fences).
// Reparse the changed field, but keep unchanged blocks, focus and scroll state.
const livePaints=new WeakMap();
function paintMarkdown(container, text, message) {
  const template=document.createElement('template');
  template.innerHTML=ResearchDesk.cite(md(text,true,!!S.labPage),message);
  let old=container.firstChild;
  for(const node of Array.from(template.content.childNodes)) {
    const next=old?.nextSibling;
    if(!old) container.append(node);
    else if(!old.isEqualNode(node)) {
      if(old.nodeType===1 && node.nodeType===1 &&
          old.matches('.code-block') && node.matches('.code-block') &&
          old.firstElementChild.isEqualNode(node.firstElementChild)) {
        old.querySelector('code').textContent=node.querySelector('code').textContent;
      } else old.replaceWith(node);
    }
    old=next;
  }
  while(old) {
    const next=old.nextSibling;
    old.remove();
    old=next;
  }
}
// ----- tools a reply used (searches, pages read, workspace actions), listed under it
function acts(m) {
  if (Array.isArray(m.activity)) return m.activity;
  try { return m.activity ? JSON.parse(m.activity) : []; } catch { return []; }
}
const hostOf = u => { try { return new URL(u).hostname.replace(/^www\./, ''); } catch { return String(u); } };
// ----- the to-do list a reply works through (core/todo.py): one entry, updated as steps are ticked
const todoOf = m => acts(m).find(a => a.tool === 'todo' && Array.isArray(a.steps));
function todoItems(list, live) {
  const now = live ? list.steps.findIndex(s => !s.done) : -1;
  return list.steps.map((s, i) => {
    const state = s.done ? 'done' : i === now ? 'now' : 'open';
    return `<li class="${state}"><i aria-hidden="true">${state === 'done' ? icon('check') : ''}</i><span>${esc(s.text)}</span><span class="sr-only">${{done: '(done)', now: '(in progress)', open: '(to do)'}[state]}</span></li>`;
  }).join('');
}
// ----- the goal a reply keeps working on (core/goals.py): what the last check said
const goalOf = m => acts(m).find(a => a.tool === 'goal');
function goalBlock(m, isLast) {
  const goal = goalOf(m);
  if (!goal) return '';
  const live = m.status === 'streaming', reached = goal.state === 'reached';
  const state = live && !reached ? 'Working on it' : {reached: 'Reached', blocked: 'Needs you', stuck: 'Stuck', paused: 'Paused'}[goal.state] || 'Not reached yet';
  const checks = goal.round > 1 ? ` · ${goal.round} checks` : '';
  const more = isLast && !live && !reached && !S.stream && !S.away
    ? `<button class="btn" data-act="continuegoal">${icon('arrow')}Continue the goal</button>` : '';
  return `<section class="goal-card ${live && !reached ? 'live' : ''} ${reached ? 'reached' : ''}" aria-label="Goal">
    <div><i aria-hidden="true">${reached ? icon('check') : ''}</i><span>${esc(goal.arg)}</span><small>${state}${checks}</small></div>
    ${goal.detail ? `<p>${esc(goal.detail)}</p>` : ''}${more}</section>`;
}
function todoBlock(m, isLast) {
  const list = todoOf(m);
  if (!list) return '';
  const live = m.status === 'streaming', done = list.steps.filter(s => s.done).length, all = done === list.steps.length;
  const open = S.todoOpen[m.id] ?? (live || isLast || !all);
  const goal = goalOf(m);  // its own button carries on with both
  const more = isLast && !live && !all && !S.stream && !S.away && (!goal || goal.state === 'reached')
    ? `<button class="btn" data-act="continuetodo">${icon('arrow')}Continue the list</button>` : '';
  return `<details class="todo ${live ? 'live' : ''}" data-msg="${m.id}" ${open ? 'open' : ''}>
    <summary><span>${esc(list.arg || 'To-do list')}</span><small>${done} of ${list.steps.length}</small>${icon('down')}</summary>
    <ol>${todoItems(list, live)}</ol>${more}</details>`;
}
// Only what changed is redrawn, so the moving dots don't start over with every tool the reply uses.
function paintTodo(el, m) {
  const list = todoOf(m), box = el.querySelector('.todo');
  if (!list) return box?.remove();
  if (!box) return el.querySelector('.body').insertAdjacentHTML('afterend', todoBlock(m, true));
  const next = Object.assign(document.createElement('div'), {innerHTML: todoBlock(m, true)}).firstElementChild;
  const swap = q => { const a = box.querySelector(q), b = next.querySelector(q); if (a.innerHTML !== b.innerHTML) a.innerHTML = b.innerHTML; };
  swap('summary');
  const rows = [...box.querySelectorAll('li')], fresh = [...next.querySelectorAll('li')];
  if (rows.length !== fresh.length) return swap('ol');
  fresh.forEach((li, i) => { if (rows[i].outerHTML !== li.outerHTML) { if (li.className === 'done' && rows[i].className !== 'done') li.classList.add('ticked'); rows[i].replaceWith(li); } });
}
function activityBlock(m) {
  const list = acts(m).filter(a => !['research','lab','council','todo','goal'].includes(a.tool));
  if (!list.length) return '';
  const count = tool => list.filter(a => a.tool === tool).length;
  const parts = [];
  if (count('search')) parts.push(plural(count('search'), 'search', 'searches'));
  if(count('session'))parts.push('Signed-in browser');
  if(count('inspect'))parts.push('Form inspection');
  if(count('fill'))parts.push('Form filling');
  if (count('browser')) parts.push(plural(count('browser'), 'browser visit'));
  if (count('web')) parts.push('read ' + plural(count('web'), 'page'));
  if (count('site')) parts.push(plural(count('site'), 'website step'));
  if (count('doc')) parts.push(plural(count('doc'), 'document lookup'));
  if (count('python')) parts.push('ran ' + plural(count('python'), 'program'));
  if (count('calculate')) parts.push(plural(count('calculate'), 'calculation'));
  if (count('pdf')) parts.push('made ' + plural(count('pdf'), 'PDF'));
  if (count('test')) {
    const check = list.filter(a => a.tool === 'test').at(-1);
    const scope = check.scope === 'browser' ? 'Browser checks' : check.scope === 'generated' ? 'Generated checks' : 'Project tests';
    const stale = list.slice(list.lastIndexOf(check)+1).some(a=>['shell','edit','create'].includes(a.tool));
    const state = stale || /unverified|some files/i.test(m.context_note||'') ? ' · unverified'
      : !check.ok || m.context_note?.includes('Check failed.') ? ' failed' : ' passed';
    parts.push(scope + state + (count('test') > 1 ? ' · ' + plural(count('test'), 'run') : ''));
  }
  if (count('swarm')) parts.push('Swarm · ' + plural(count('swarm'), 'step'));
  const local = list.filter(a => !['test', 'swarm', 'search', 'web', 'browser', 'session', 'site', 'fill', 'inspect', 'doc', 'python', 'calculate', 'pdf'].includes(a.tool) && !a.tool.includes('.')).length;
  const connected = list.filter(a => a.tool.includes('.')).length;
  if (connected) parts.push(plural(connected, 'connected tool'));
  if (local) parts.push(plural(local, 'workspace action'));
  const failed = list.filter(a => !a.ok && a.tool !== 'test').length;
  if (failed) parts.push(`${failed} failed`);
  const rows = list.map(a => {
    const where = a.url || a.arg;
    const what = ['web','browser'].includes(a.tool) && a.ok
      ? `<a href="${esc(where)}" target="_blank" rel="noopener noreferrer">${esc(a.title || hostOf(where))}</a><small>${a.tool==='browser'?'Chromium · ':''}${esc(hostOf(where))}${a.click?' · '+esc(a.click):''}${a.part ? ` · part ${a.part}` : ''}${a.find ? ` · “${esc(a.find)}”` : ''}</small>`
      : ['web','browser'].includes(a.tool) ? `<span>${esc(hostOf(where))}</span><small>${esc(a.detail || '')}</small>`
      : ['search','image_search'].includes(a.tool) ? `<span>${esc(a.arg)}</span><small>${esc(a.detail || '')}</small>`
      : a.tool === 'test' ? `<span>${a.blocked?'Unverified':a.ok?'Passed':'Failed'} · ${esc(a.arg)}</span><small style="white-space:pre-wrap">${esc(a.detail || '')}</small>`
      : a.tool === 'python' ? `<span><code>python</code> ${esc(a.arg.split('\n').find(l => l.trim() && !/^(import|from) /.test(l.trim())) || a.arg.split('\n')[0])}</span><small>${esc(a.detail || '')}</small>`
      : a.tool === 'pdf' && a.ok && /^\/files\/[0-9a-f]{32}\//.test(a.url || '') ? `<a href="${esc(a.url)}" target="_blank" rel="noopener">${esc(a.title || a.arg)}</a><small>PDF · ${esc(a.detail || '')} · <a href="${esc(a.url)}" download="${esc(a.title || a.arg)}">Download</a></small>`
      : a.tool === 'doc' && a.ok ? `<span>${esc(a.title || 'Document ' + a.arg)}</span><small>${esc([a.detail, a.part && 'part ' + a.part, a.find && `“${a.find}”`, a.ask && `Read all of it for: ${a.ask}`].filter(Boolean).join(' · '))}</small>`
      : a.tool === 'site' ? `<span>${esc(a.arg)}</span>${a.detail ? `<small>${esc(a.detail)}</small>` : ''}`
      : `<span><code>${esc(a.tool)}</code> ${esc(a.arg)}</span>${a.detail ? `<small>${esc(a.detail)}</small>` : ''}`;
    return `<li class="${a.ok ? '' : 'failed'}">${icon(a.tool === 'test' ? (a.ok ? 'check' : 'cpu') : a.tool === 'swarm' ? 'graph' : ['search','image_search'].includes(a.tool) ? 'search' : ['web','browser','site'].includes(a.tool) ? 'link' : ['shell', 'python', 'calculate'].includes(a.tool) ? 'cpu' : a.tool === 'doc' ? 'layers' : a.tool === 'pdf' ? 'download' : a.tool.includes('.') ? 'link' : 'folder')}<div>${what}</div></li>`;
  }).join('');
  return `<details class="activity" data-msg="${m.id}" ${S.actOpen[m.id] ? 'open' : ''}>
    <summary>${icon('layers')}<span>${esc(parts.join(' · '))}</span>${icon('down')}</summary><ol>${rows}</ol></details>`;
}
function verificationList(items) {
  const rows=new Map();
  for(const a of items){
    if(['edit','create'].includes(a.tool)&&a.ok){
      for(const [key,row] of rows)if(row.check)rows.set(key,{...row,state:'Recheck'});
      rows.set('file:'+a.arg,{name:a.arg,state:'Saved'});
    }
    if(a.tool==='test')rows.set('test:'+a.arg,{name:a.arg,check:true,state:a.blocked?'Blocked':a.ok?'Passed':'Failed'});
  }
  return [...rows.values()].map(row=>`<p class="code-goal" style="overflow-wrap:anywhere"><strong>${row.state}</strong> · ${esc(row.name)}</p>`).join('');
}
function liveActivity(items) {
  const m = liveMessage();
  if (!m) return;
  m.activity = items;
  if($('code-checklist')) $('code-checklist').innerHTML=verificationList(items);
  if(S.labPage && $('lab-board')){ $('lab-board').innerHTML=labSheetHead()+labBoard(m);Subagents.refresh(m); }
  redrawLive(m);
}
function liveMessage() {
  const st = S.stream || S.following;
  if (!st || !S.data || S.chatId !== st.chatId) return null;
  return S.data.messages.find(x => x.id === st.msgId) || null;
}
function liveUpdate(kind, text) {
  const m = liveMessage();
  if (!m) return;
  if (kind === 'thinking') m.thinking = (m.thinking || '') + text;
  else m.content += text;
  if(!acts(m).some(a=>a.tool==='lab')) delete S.genNotes[m.id];
  Automata.reply(m, text.length);
  redrawLive(m);
}
function setNote(text) {
  const m = liveMessage();
  if (!m) return;
  if (text) S.genNotes[m.id] = text; else delete S.genNotes[m.id];
  Automata.reply(m);
  redrawLive(m);
}
function redrawLive(m) {
  let paint=livePaints.get(m);
  if(!paint)livePaints.set(m,paint={});
  if(paint.pending)return;
  paint.pending=true;
  const statusAtSchedule=m.status;
  const draw=()=>{
    paint.pending=false;
    const began=performance.now();
    if (m.status!==statusAtSchedule || ['error','stopped'].includes(m.status) || !S.data?.messages.includes(m)) return;
    let el=$('m-'+m.id);
    if (!el) return;
    if(!el.classList.contains('streaming')) {
      el.outerHTML=message({...m,status:'streaming'},S.data.messages.at(-1)===m);
      el=$('m-'+m.id);
    }
    const body=el.querySelector('.body');
    const details=el.querySelector('details.thinking');
    const tb=details?.querySelector('.thinking-body');
    const follow=!tb || !looseBoxes.has(tb);
    const phase=replyPhase(m), note=S.genNotes[m.id];
    const fresh=paint.el?.deref()!==el;
    const labStatus=el.querySelector('.lab-panel strong');
    if(labStatus && note && note!==paint.note)labStatus.textContent=note;
    if(fresh || paint.phase!==phase || note!==paint.note) {
      const status=el.querySelector('.gen-status');
      if(status)status.outerHTML=genStatus(m);
    }
    if(!m.thinking) details?.remove();
    else if(!details || details.classList.contains('live')!==!m.content) {
      details?.remove();
      body.insertAdjacentHTML('beforebegin',thinkingBlock(m,true));
    } else if(fresh || paint.thinking!==m.thinking) paintMarkdown(tb,m.thinking);
    if(fresh || paint.content!==m.content)paintMarkdown(body,m.content,m);
    if(m.content)el.querySelector('.council-end')?.removeAttribute('hidden');
    if(fresh || paint.activity!==m.activity) {
      el.querySelector('.activity')?.remove();
      el.querySelector('.goal-card')?.remove();
      paintTodo(el,m);
      body.insertAdjacentHTML('afterend',goalBlock(m,true));
      (el.querySelector('.todo')||el.querySelector('.goal-card')||body).insertAdjacentHTML('afterend',activityBlock(m));
      Personas.paint(el,m);
    }
    const current=el.querySelector('.thinking[open] .thinking-body');
    if(current && follow) { current.scrollTop=current.scrollHeight; boxTops.set(current,current.scrollTop); }
    if(tail.on && S.view==='chat' && S.tab==='transcript'){ scrollTo({top:transcriptEnd(),behavior:'instant'}); tail.y=scrollY; }
    Object.assign(paint,{el:new WeakRef(el),phase,note,thinking:m.thinking,content:m.content,activity:m.activity,time:performance.now()});
    // Long replies take longer to redraw, and more so on a phone. Leave at least three times that
    // long between redraws, so scrolling and typing keep most of every second.
    paint.gap=Math.min(250,Math.max(32,.6*(paint.gap||32)+.4*4*(paint.time-began)));
  };
  // Coalesce bursts independently of the high-refresh animation loop.
  const delay=(paint.time??-300)+(paint.gap||32)-performance.now();
  if(delay>0)setTimeout(()=>requestAnimationFrame(draw),delay);
  else requestAnimationFrame(draw);
}
const appendDelta = text => liveUpdate('text', text);
function resetLive() {
  const m = liveMessage();
  if (!m) return;
  m.content = '';
  m.thinking = '';
  delete S.thinkOpen[m.id];
  Automata.reply(m);
  redrawLive(m);
}
setInterval(() => {
  document.querySelectorAll('.gen-time[data-start]').forEach(el => { el.textContent = fmtSecs((Date.now() - Number(el.dataset.start)) / 1000); });
}, 1000);
document.addEventListener('click', ev => {
  const todo = ev.target.closest('.todo > summary');
  if (todo) S.todoOpen[todo.parentElement.dataset.msg] = !todo.parentElement.open;
  const tools = ev.target.closest('.activity > summary');
  if (tools) { const d = tools.parentElement; setTimeout(() => { S.actOpen[d.dataset.msg] = d.open; }, 0); return; }
  const sum = ev.target.closest('.thinking > summary');
  if (!sum) return;
  const d = sum.parentElement;
  setTimeout(() => { S.thinkOpen[d.dataset.msg] = d.open; }, 0);
});
// Some models write their reasoning inline between <think> tags; split it out (tags may span chunks).
class ThinkSplitter {
  constructor() { this.buf = ''; this.inside = null; }
  static partial(buf, tags) {
    let best = 0;
    for (const t of tags) for (let n = 1; n < Math.min(t.length, buf.length + 1); n++) if (buf.endsWith(t.slice(0, n))) best = Math.max(best, n);
    return best;
  }
  feed(text) {
    const OPEN = ['<think>', '<thought>', '<thinking>'], out = [];
    this.buf += text;
    while (this.buf) {
      if (this.inside) {
        const end = this.buf.indexOf(this.inside);
        if (end >= 0) { out.push(['thinking', this.buf.slice(0, end)]); this.buf = this.buf.slice(end + this.inside.length).replace(/^\n+/, ''); this.inside = null; continue; }
        const keep = ThinkSplitter.partial(this.buf, [this.inside]);
        out.push(['thinking', this.buf.slice(0, this.buf.length - keep)]); this.buf = this.buf.slice(this.buf.length - keep); break;
      }
      const hits = OPEN.map(t => [this.buf.indexOf(t), t]).filter(([i]) => i >= 0).sort((a, b) => a[0] - b[0]);
      if (hits.length) { const [at, tag] = hits[0]; out.push(['text', this.buf.slice(0, at)]); this.buf = this.buf.slice(at + tag.length); this.inside = '</' + tag.slice(1); continue; }
      const keep = ThinkSplitter.partial(this.buf, OPEN);
      out.push(['text', this.buf.slice(0, this.buf.length - keep)]); this.buf = this.buf.slice(this.buf.length - keep); break;
    }
    return out.filter(([, t]) => t);
  }
  flush() { const rest = this.buf; this.buf = ''; return rest ? [[this.inside ? 'thinking' : 'text', rest]] : []; }
}

async function follow(cid) {
  if (S.following?.chatId === cid || S.stream || S.away) return;
  const msg = S.data?.messages.find(m => m.status === 'streaming');
  if (!msg) return;
  const stream = S.following = {chatId: cid, msgId: msg.id};
  // A replay can advance to a new message while a previous connection drains.
  const current = fn => data => {
    if (S.following === stream && !S.stream && S.chatId === cid && stream.msgId === msg.id) fn(data);
  };
  msg.content = '';
  msg.thinking = '';  // the stream replays everything from the start
  try {
    await streamEvents('GET', `/api/chats/${cid}/stream`, null, {
      assistant: d => { stream.msgId = d.message.id; },
      ...replyUpdates(current),
      done: () => {}
    });
  } catch { /* the change feed will catch up */ }
  if (S.following !== stream) return;
  S.following = null;
  await refresh().catch(fail);
  guessNext(cid);
}
async function stopReply() {
  if (S.stream?.controller) { S.stream.controller.abort(); return; }
  const cid = S.stream?.chatId || S.chatId;
  try { await POST(`/api/chats/${cid}/stop`); } catch (e) { fail(e); }
}
async function retry() {
  const cid = S.chatId;
  if (S.stream || !S.data) return;
  const body = S.coding ? {plan:CodeMode.planning()} : S.research ? {research: true} : {};
  addModes(body);
  const msgs = S.data.messages;
  if (msgs.length && msgs[msgs.length - 1].role === 'assistant') msgs.pop();
  const temp = {id: 'tmp-a', role: 'assistant', content: '', created_at: Date.now() / 1000, status: 'streaming', profile_id: S.data.chat.profile_id, model: routeOf(S.data.chat)?.model};
  msgs.push(temp);
  S.turns++; S.stream = {chatId: cid, msgId: 'tmp-a'};
  render();
  scrollToEnd();
  try {
    await streamEvents('POST', `/api/chats/${cid}/retry`, body, replyHandlers(cid));
  } catch (e) {
    if (e.kind === 'swarm') { S.stream = null; await refresh(); toast(e.message, true); return openSettings('swarm'); }
    if (e.kind === 'config') { S.stream = null; await refresh(); toast(e.message, true); return openPickRoute(); }
    fail(e);
  } finally {
    S.stream = null;
    if (S.chatId === cid && S.data?.messages.at(-1)?.status === 'streaming') Automata.reply(null);
    await refresh().catch(fail);
  }
}

// notes
function noteInput(value) {
  const cid = S.chatId;
  const n = S.notes[cid] || (S.notes[cid] = {value: '', version: 0});
  n.value = value;
  n.dirty = true;
  updateSave(n);
  clearTimeout(n.timer);
  n.timer = setTimeout(() => saveNote(cid), 600);
}
function updateSave(n) { const el = $('save'); if (el && S.notes[S.chatId] === n) el.innerHTML = noteStatus(n); }
async function saveNote(cid) {
  const n = S.notes[cid];
  if (!n || !n.dirty) return;
  if (S.away) {
    const v = snapshot.views[cid];
    if (v) { v.note.body = n.value; queueEdit(cid, n.value); }
    n.dirty = false;
    n.error = false;
    await saveAway();
    updateSave(n);
    return;
  }
  if (n.inflight) { n.again = true; return; }
  n.dirty = false;
  n.inflight = true;
  const body = n.value;
  if (!n.edit || n.edit.body !== body) n.edit = {id: hexId(), body};
  try {
    const r = await PUT(`/api/chats/${cid}/note`, {body, version: n.version, edit_id: n.edit.id});
    if (n.edit?.body === body) n.edit = null;
    n.version = r.note.version;
    n.error = false;
    if (r.conflict) {
      n.value = r.note.body;
      if (S.chatId === cid && $('notetext')) $('notetext').value = n.value;
      toast('This note was edited somewhere else at the same time. Both versions are kept.');
    }
  } catch (e) {
    n.dirty = true;
    n.error = true;
    if (e.status === 404) { delete S.notes[cid]; return; }
    if (e.status === 409) n.edit = null;  // id clash: the next try gets a fresh id
    clearTimeout(n.timer);
    n.timer = setTimeout(() => saveNote(cid), 3000);
  } finally {
    n.inflight = false;
    if (n.again) { n.again = false; if (n.dirty) saveNote(cid); }
    updateSave(n);
  }
}
function flushNotes() {
  if (S.away) return;
  for (const [cid, n] of Object.entries(S.notes)) {
    if (n.dirty && !n.inflight) {
      if (!n.edit || n.edit.body !== n.value) n.edit = {id: hexId(), body: n.value};
      fetch(`/api/chats/${cid}/note`, {method: 'PUT', keepalive: true, credentials: 'same-origin',
        headers: {'X-Automata': '1', 'Content-Type': 'application/json'}, body: JSON.stringify({body: n.value, version: n.version, edit_id: n.edit.id})});
      n.dirty = false;
    }
  }
}
function focusNote() {
  if (!S.showNote) { S.showNote = true; store.set('showNote', true); render({keepScroll: true}); }
  const t = $('notetext');
  if (t) { t.focus({preventScroll: true}); t.scrollIntoView({block: 'center', behavior: reduced() ? 'auto' : 'smooth'}); }
}

function awayLink(cid, other, status) {
  for (const [id, oid] of [[cid, other], [other, cid]]) {
    const v = snapshot.views[id];
    const l = v?.links.find(x => x.other === oid);
    if (!l) continue;
    l.status = status;
    if (status === 'linked' && !l.events) l.events = snapshot.views[oid]?.events || [];
    const listed = snapshot.state.chats.find(c => c.id === id);
    if (listed) {
      listed.linked_count = v.links.filter(x => x.status === 'linked').length;
      listed.suggested_count = v.links.filter(x => x.status === 'suggested').length;
    }
  }
  outbox.links.push({id: hexId(), a: cid, b: other, status});
  return saveAway();
}
async function setLink(other, status) {
  const cid = S.chatId;
  closeModal();
  if (S.away) await awayLink(cid, other, status);
  else try { await POST('/api/links', {a: cid, b: other, status}); } catch (e) { return fail(e); }
  S.fresh = status === 'linked';
  if (S.tab !== 'summary') { S.tab = 'summary'; history.replaceState(null, '', chatHash(cid)); }
  await loadState();
  await loadChat();
  render({keepScroll: true});
  const name = chatById(other)?.title || 'the chat';
  const msg = {linked: `Linked with ${name}. Both chats stay intact, and Automata can now draw on it here.`,
    dismissed: `Suggestion dismissed. Undo is below the timeline.`, suggested: `${name} is a suggestion again.`};
  announce(msg[status]);
  if (status === 'linked') { toast(`Linked with ${name}.`); $('content')?.scrollIntoView({block: 'start', behavior: reduced() ? 'auto' : 'smooth'}); }
  else if (status === 'suggested') { main.querySelector(`[data-act=link][data-other="${other}"]`)?.focus({preventScroll: true}); }
  else $('summary')?.focus({preventScroll: true});
}

function jumpToSource(chat, msg, fromGraph) {
  S.from = {hash: location.hash || '#/', scroll: scrollY, focus: document.activeElement?.id,
    label: fromGraph === 'group' ? 'Back to group' : fromGraph ? 'Back to graph' : 'Back to timeline'};
  go(chatHash(chat, 'transcript', msg));
}

async function copyText(text) {
  try {
    if (!navigator.clipboard) throw new Error();
    await navigator.clipboard.writeText(text);
  } catch {
    const t = document.createElement('textarea');
    t.value = text;
    t.style.position = 'fixed'; t.style.opacity = '0';
    document.body.appendChild(t);
    const previous = document.activeElement;
    try {
      t.select();
      if (!document.execCommand('copy')) throw new Error('Copy failed. Select the text and copy manually.');
    } finally {
      t.remove();
      previous?.focus({preventScroll: true});
    }
  }
  toast('Copied.');
}

function downloadChat(filename, content, type) {
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([content], {type}));
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
}
async function exportAll() {
  const data = await GET('/api/export');
  downloadChat(`automata-export-${new Date().toISOString().slice(0, 10)}.json`, JSON.stringify(data, null, 2), 'application/json');
}
async function shareChat(cid) {
  const base = '/api/chats/'+cid;
  const [{chat,messages}, info] = await Promise.all([GET(base), GET(base+'/share')]);
  const text = [chat.title, ...messages.filter(m => ['user','assistant'].includes(m.role) && m.content)
    .map(m => (m.role==='user'?'You':'Assistant')+(m.status==='ok'?'':' ('+m.status+')')+'\n'+m.content)].join('\n\n');
  showModal('sharechat', modalHead('Share chat') + `<div class="modal-body">
    <label for="sharetext">Review and edit the snapshot</label>
    <p>Only the text below is shared. Check for private details or pasted file contents. Edits leave the original chat unchanged.</p>
    <textarea id="sharetext" style="width:100%;height:32vh" spellcheck="false">${esc(text)}</textarea>
    <div class="row">
      <button class="primary" id="sharecopy">Copy text</button>
      <button id="sharesave">Save .txt</button>
      ${navigator.share?'<button id="sharenative">Share via…</button>':''}
    </div>
    <div id="sharelinks"></div></div>`, {wide:true});
  const input = $('sharetext'), panel = $('sharelinks');
  $('sharecopy').onclick = () => copyText(input.value).catch(fail);
  $('sharesave').onclick = () => downloadChat('automata-chat.txt',input.value,'text/plain;charset=utf-8');
  if ($('sharenative')) $('sharenative').onclick = () => navigator.share({text:input.value}).catch(e => {
    if (e.name!=='AbortError') fail(e);
  });
  function links({urls,path,expires}) {
    panel.innerHTML = `<h3>Read-only network link</h3>
      <p>${urls.length?'Anyone with the link on this network can read the snapshot over HTTP. Use a trusted network. Links expire after 24 hours or when Automata restarts or phone access is disabled.':'Enable phone access in Settings on a trusted network to create a link.'}</p>
      ${path?`<p>Existing snapshot · expires ${new Date(expires*1000).toLocaleString()}. Later edits are excluded.</p>
        ${urls.map(u=>`<div class="row"><input class="grow" readonly aria-label="Share link" value="${esc(u+path)}"><button class="copylink">Copy link</button></div>`).join('')}
        <button id="revokelink" class="danger">Revoke link</button>`:urls.length?'<button id="makelink">Create link</button>':''}`;
    for (const b of panel.querySelectorAll('.copylink')) b.onclick = () => copyText(b.previousElementSibling.value).catch(fail);
    const button = panel.querySelector('#makelink, #revokelink');
    if (button) button.onclick = async () => {
      button.disabled = true;
      try { links(await POST(base+'/share',path?{revoke:true}:{text:input.value})); }
      catch(e) { button.disabled=false; fail(e); }
    };
  }
  links(info);
}

function chooseExport(cid) {
  showModal('exportchat', modalHead('Export chat') + `<div class="modal-body">
    <h3>${esc(chatById(cid).title)}</h3>
    <div class="pick-list">
      <button data-act="downloadmd" data-chat="${cid}">${icon('note')}<span class="grow"><strong>Markdown (.md)</strong><small>Transcript with code and equations. Excludes the notepad, thinking and separate attachments.</small></span>${icon('download')}</button>
      <button data-act="downloadhtml" data-chat="${cid}">${icon('code')}<span class="grow"><strong>Interactive HTML (.html)</strong><small>Open offline in a browser. Includes working demos, diagrams, equations and code. Demos run in isolated frames.</small></span>${icon('download')}</button>
      <button data-act="downloadpdf" data-chat="${cid}">${icon('download')}<span class="grow"><strong>PDF (.pdf)</strong><small>${S.state.lab_chats?.includes(cid)?'A research report: the recommendation, each round\'s decisions and the working notes.':'Formatted transcript with demo previews and links to the live chat on this PC.'} On Automata's bone paper and grid.</small></span>${icon('download')}</button>
      <button data-act="downloadpdf" data-chat="${cid}" data-id="white">${icon('download')}<span class="grow"><strong>PDF for printing (.pdf)</strong><small>The same layout on plain white paper, without the background and grid.</small></span>${icon('download')}</button>
      <button data-act="downloadjson" data-chat="${cid}">${icon('layers')}<span class="grow"><strong>Automata backup (.json)</strong><small>Includes notes, saved thinking, activity, extracted documents and image frames. Import from Settings → Your data.</small></span>${icon('download')}</button>
    </div></div>`);
}
async function flushChatNote(cid) {
  const n = S.notes[cid];
  if (!n) return;
  if (n.dirty) await saveNote(cid);
  for(let i=0; n.inflight && i<100; i++) await sleep(50);
  if(n.dirty || n.inflight) throw new Error('The notepad is still saving. Try again in a moment.');
}
async function exportOne(cid, markdown) {
  if (!markdown) await flushChatNote(cid);
  const data = await GET('/api/chats/'+cid+(markdown?'':'/export'));
  const {chat, messages} = markdown ? data : data.chats[0];
  const filename = 'automata-' + (chat.title.replace(/[^\p{L}\p{N}._-]+/gu, '-').slice(0,90) || cid);
  if (markdown) {
    const sections = messages.map(m => {
      const label = m.role==='user'?'You':m.persona?Personas.nameOf(m):'Assistant';
      const status = m.status==='ok'?'':' ('+m.status+')';
      const warning = m.context_note?.includes('Check failed.') ? '> '+m.context_note+'\n\n' : '';
      return '## '+label+status+'\n\n'+warning+Personas.written(m);
    });
    downloadChat(filename+'.md', ['# '+chat.title,...sections].join('\n\n')+'\n','text/markdown;charset=utf-8');
  } else downloadChat(filename+'.json',JSON.stringify(data,null,2),'application/json');
  closeModal();
}
async function exportDocument(cid, query) {
  const res = await fetch('/api/chats/'+cid+'/pdf'+query, {headers: {'X-Automata': '1'}, credentials: 'same-origin', cache: 'no-store'});
  if (!res.ok) {
    let data = {};
    try { data = await res.json(); } catch { /* not JSON */ }
    throw new ApiError(data.error || `Export failed (${res.status})`, res.status, data.kind);
  }
  const name = decodeURIComponent((res.headers.get('content-disposition') || '').match(/filename\*=UTF-8''([^;]+)/)?.[1] || 'automata-chat.pdf');
  downloadChat(name, await res.blob(), 'application/pdf');
  closeModal();
}
function confirmRegenerate(cid) {
  const c=chatById(cid), p=routeOf(c) || defaultProfile();
  if(!p) return toast('Add a model route first.',true);
  const model=routeLabel({...p,model:c.model || p.model});
  showModal('regeneratechat', modalHead('Regenerate entire chat')+`<div class="modal-body">
    <h3>${esc(c.title)}</h3>
    <p>Send ${plural(c.prompt_count,'prompt')} in order to <strong>${esc(model)}</strong>. Each new answer becomes context for the next prompt. Your original chat stays intact.</p>
    <p class="muted">The new Workspace chat uses your saved notepad and attachments. File and shell access are off during regeneration. Stop at any time to keep a partial copy.</p>
    ${!p.local?'<p class="muted">This route sends data off this PC and may incur charges for each reply.</p>':''}</div>
    <div class="modal-actions"><button class="btn flat" data-act="close">Cancel</button>
    <button class="btn hot" data-act="regenerateok" data-chat="${cid}" data-profile="${p.id}" data-model="${esc(c.model||p.model)}">${icon('retry')}Regenerate in new chat</button></div>`);
}

const AWAY_BLOCKED = new Set(['staylocal', 'chatmenu', 'groupmenu', 'groupsmenu', 'autogroup', 'selectmode', 'newgroup', 'linkall', 'movechat', 'renamechat',
  'renamegroup', 'ungroup', 'deletechat', 'linkpicker', 'bulkgroup', 'bulkungroup', 'bulkdelete', 'bulkexport', 'banner', 'bannerremove', 'bannerfocusreset', 'routes', 'newroute', 'editroute', 'pickroute', 'setmodel', 'delmsg', 'delmsgok', 'analyze', 'rename',
  'delchat', 'delchatok', 'samples', 'export', 'sharechat', 'exportchat', 'downloadmd', 'downloadhtml', 'downloadpdf', 'downloadjson', 'regeneratechat', 'regenerateok', 'rotatetoken', 'savesettings', 'delroute', 'delrouteok', 'fetchmodels', 'testroute',
  'saveroute', 'chatopts', 'retry', 'resetpersona']);
document.addEventListener('click', async ev => {
  const b = ev.target.closest('[data-act]');
  if (popOpen() && !ev.target.closest('#popover') && !['chatmenu', 'groupmenu', 'groupsmenu'].includes(b?.dataset.act)) closePopover();
  if (!b || b.disabled) return;
  if (b.closest('#popover')) closePopover();
  if (b.dataset.act === 'open' && b.classList.contains('chatitem') && (S.selecting || ev.ctrlKey || ev.metaKey) && !S.away) {
    ev.preventDefault();
    S.selecting = true;
    const id = b.dataset.chat;
    if (S.picked.has(id)) S.picked.delete(id); else S.picked.add(id);
    renderNav();
    return;
  }
  const {act, chat, msg, other, id} = b.dataset;
  if (b.tagName === 'A') return;
  ev.preventDefault();
  if (S.away && AWAY_BLOCKED.has(act)) { toast('That needs Automata on the PC. It works again as soon as the PC is reachable.'); return; }
  try {
    switch (act) {
      case 'close': closeModal(); break;
      case 'home': go('#/'); break;
      case 'sheet': S.sheet = S.sheet === b.dataset.sheet ? null : b.dataset.sheet; render({keepScroll: true}); break;
      case 'back': go(S.coding ? '#/code' : S.labPage ? '#/lab' : '#/'); break;
      case 'new': closeModal(); S.newRoute = null; S.newModel = null; go('#/'); requestAnimationFrame(() => $('composer')?.focus()); break;
      case 'researchlab': go('#/lab'); break;
      case 'code': go('#/code'); break;
      case 'learn': go('#/learn'); break;
      case 'graph': go('#/graph'); break;
      case 'chats': openChatsDialog(); break;
      case 'open': closeModal(); openChat(chat); break;
      case 'freshcloud': {
        // A new away chat: empty history, no notepad, no links. Only the draft moves.
        const draft = S.drafts[chat] || $('composer')?.value || '';
        delete S.drafts[chat];
        S.drafts.new = draft;
        saveDrafts();
        closeModal();
        go('#/');
        toast(`New chat for ${awayRoute()?.name || 'the cloud'}. Nothing from the local chat goes with it.`);
        setTimeout(() => $('composer')?.focus(), 80);
        break;
      }
      case 'allowcloud': confirmDialog('Let this chat use the cloud?', `“${esc(chatById(chat)?.title)}” will stop staying local. Its messages and notepad can then be sent to <b>${esc(S.away ? awayHost() : 'cloud routes')}</b>. You can turn Stay local back on later, but whatever was sent stays sent.`, 'Use the cloud', 'allowcloudok', `data-chat="${chat}"`); break;
      case 'allowcloudok': {
        closeModal();
        if (S.away) {
          for (const c of [snapshot.views[chat]?.chat, snapshot.state.chats.find(x => x.id === chat)]) if (c) c.stay_local = 0;
          outbox.policies.push({id: hexId(), chat_id: chat, stay_local: false});
          await saveAway();
        } else {
          await PATCH(`/api/chats/${chat}`, {stay_local: false});
          await refresh();
        }
        render({keepScroll: true});
        toast('This chat can use the cloud now.');
        break;
      }
      case 'failedcopy': { const f = outbox.failed[Number(id)]; await copyText(f?.item.body ?? f?.item.content ?? ''); break; }
      case 'faileddrop': outbox.failed.splice(Number(id), 1); await idb.set('outbox', outbox); renderSettings(); break;
      case 'chatmenu': if (S.popFor === b && popOpen()) closePopover(); else openPopover(b, chatMenu(chat)); break;
      case 'groupmenu': if (S.popFor === b && popOpen()) closePopover(); else openPopover(b, groupMenu(id)); break;
      case 'togglegroup': {
        if (S.collapsed.has(id)) S.collapsed.delete(id); else S.collapsed.add(id);
        store.set('collapsedGroups', [...S.collapsed]);
        renderNav();
        break;
      }
      case 'opengroup': closeModal(); go(`#/group/${id}`); break;
      case 'grouptab': S.groupTab = id; render({keepScroll: true}); break;
      case 'selectmode':
        S.selecting = !S.selecting || !!chat;
        S.picked.clear();
        if (chat) S.picked.add(chat);
        closeModal();
        renderNav();
        if (S.selecting && getComputedStyle($('search').closest('.sidebar')).display === 'none') toast('Selecting works in the sidebar on a wider screen.');
        break;
      case 'renamechat': openNameDialog('Rename chat', chatById(chat).title, 'renamechatsave', `data-chat="${chat}"`, 'Chat name', 'Summaries won’t rename a chat you named yourself.'); break;
      case 'renamegroup': openNameDialog('Rename group', (S.state.groups || []).find(g => g.id === id)?.name || '', 'renamegroupsave', `data-id="${id}"`, 'Group name'); break;
      case 'groupsmenu':
        if (S.popFor === b && popOpen()) closePopover();
        else openPopover(b, `<button data-act="newgroup">${icon('plus')}New group…</button><button data-act="autogroup">${icon('spark')}Auto-group chats…</button>`);
        break;
      case 'autogroup': await Sorting.open(); break;
      case 'newgroup': openNameDialog('New group', '', 'newgroupsave', chat ? `data-chat="${chat}"` : '', 'e.g. Phone app', chat ? `“${esc(chatById(chat).title)}” moves into it.` : 'Then move chats in with their ⋯ menu, or select several.'); break;
      case 'namesave': $('nameform').requestSubmit(); break;
      case 'movechat': {
        await PATCH(`/api/chats/${chat}`, {group_id: id || null});
        await refresh();
        const g = (S.state.groups || []).find(x => x.id === id);
        toast(g ? `Moved to ${g.name}.` : 'Removed from the group.');
        break;
      }
      case 'linkall': {
        const r = await POST(`/api/groups/${id}/link-all`);
        await refresh();
        toast(r.linked ? `Linked ${plural(r.linked, 'pair')} of chats. Automata can now draw on all of them.` : 'Nothing to link yet.');
        break;
      }
      case 'ungroup': confirmDialog('Ungroup', `Remove the group <b>${esc((S.state.groups || []).find(g => g.id === id)?.name)}</b>? Its chats stay, just ungrouped.`, 'Ungroup', 'ungroupok', `data-id="${id}"`); break;
      case 'ungroupok': await DEL(`/api/groups/${id}`); closeModal(); if (S.view === 'group' && S.groupId === id) go('#/'); await refresh(); toast('Group removed. Its chats are still here.'); break;
      case 'deletechat': confirmDialog('Delete chat', `Delete <b>${esc(chatById(chat)?.title)}</b> with all its messages, its notepad and its links? This can't be undone.`, 'Delete chat', 'delchatid', `data-chat="${chat}"`); break;
      case 'delchatid': {
        await DEL(`/api/chats/${chat}`);
        closeModal();
        delete S.notes[chat];
        if (S.chatId === chat) { S.chatId = null; S.data = null; go(S.labPage ? '#/lab' : '#/'); }
        await refresh();
        toast('Chat deleted.');
        break;
      }
      case 'linkpicker': await refreshLinkCache(chat); openLinkPicker(chat); break;
      case 'linkwith': {
        const on = linkedWith(chat, other);
        await POST('/api/links', {a: chat, b: other, status: on ? 'suggested' : 'linked'});
        await refreshLinkCache(chat);
        await refresh();
        openLinkPicker(chat);
        toast(on ? 'Unlinked.' : `Linked with ${chatById(other)?.title}.`);
        break;
      }
      case 'bulkgroup': openMoveDialog([...S.picked]); break;
      case 'bulkexport': {
        const ids = [...S.picked];
        await Promise.all(ids.map(flushChatNote));
        const backup = await POST('/api/chats/bulk', {ids, action:'export'});
        downloadChat('automata-'+ids.length+'-chats.json', JSON.stringify(backup,null,2), 'application/json');
        break;
      }
      case 'bulkmove': { const n = S.picked.size; const r = await bulk('group', {group_id: id}); toast(`Moved ${plural(n, 'chat')} to ${r.group.name}.`); break; }
      case 'bulkungroup': { const n = S.picked.size; await bulk('ungroup'); toast(`Ungrouped ${plural(n, 'chat')}.`); break; }
      case 'bulkdelete': confirmDialog('Delete chats', `Delete <b>${plural(S.picked.size, 'chat')}</b> with their messages, notepads and links? This can't be undone.`, `Delete ${plural(S.picked.size, 'chat')}`, 'bulkdeleteok'); break;
      case 'bulkdeleteok': {
        const n = S.picked.size;
        if (S.picked.has(S.chatId)) { S.chatId = null; S.data = null; go('#/'); }
        await bulk('delete');
        toast(`Deleted ${plural(n, 'chat')}.`);
        break;
      }
      case 'summary': go(chatHash(S.chatId)); break;
      case 'transcript': go(chatHash(S.chatId, 'transcript')); break;
      case 'return': history.back(); break;
      case 'source': jumpToSource(chat, msg, S.view === 'group' ? 'group' : b.dataset.from === 'graph' || S.view === 'graph'); break;
      case 'opennote': closeModal(); await openChat(chat); setTimeout(focusNote, 60); break;
      case 'stats':
        S.showStats = !S.showStats; store.set('showStats', S.showStats); render({keepScroll: true});
        if (S.showStats && mobile()) $('stats-area')?.scrollIntoView({block: 'start', behavior: reduced() ? 'auto' : 'smooth'});
        break;
      case 'note':
        if (mobile() || (S.data?.links.some(l => l.status === 'linked') && S.tab === 'summary' && innerWidth <= 1270)) focusNote();
        else { S.showNote = !S.showNote; store.set('showNote', S.showNote); render({keepScroll: true}); if (S.showNote) focusNote(); else $('note-toggle')?.focus(); }
        break;
      case 'preview': await openPreview(other); break;
      case 'link': await setLink(other, 'linked'); break;
      case 'dismiss': await setLink(other, 'dismissed'); break;
      case 'unlink': case 'restore': await setLink(other, 'suggested'); break;
      case 'node': case 'topicnode': go(graphHash(id)); break;
      case 'jumpmsg': {
        S.highlight = msg;
        history.replaceState(null, '', chatHash(S.chatId, 'transcript', msg));
        render({keepScroll: true});
        const target = $('m-' + msg);
        target?.scrollIntoView({block: 'center', behavior: reduced() ? 'auto' : 'smooth'});
        target?.focus({preventScroll: true});
        break;
      }
      case 'upgraph': go('#/graph'); break;
      case 'graphkind': S.graphKind = id; S.graphFind = ''; $('details').innerHTML = graphFinder(); $('details').querySelector('[aria-checked=true]').focus(); break;
      case 'toggledecisions': S.showDecisions = !S.showDecisions; store.set('showDecisions', S.showDecisions); render({keepScroll: true}); break;
      case 'queue': await send(); break;
      case 'useguess': useGuess(); break;
      case 'interrupt': await send(true); break;
      case 'unqueue': await changeQueue('remove',id); break;
      case 'resumequeue': await changeQueue('resume',id); break;
      case 'stop': await stopReply(); break;
      case 'retry': closeModal(); await retry(); break;
      case 'continuetodo':
      case 'continuegoal':
      case 'continuereply': {
        // Ask in the chat, like typing it: the cut-off reply is in the history, so the model picks up there.
        const comp = $('composer');
        if (!comp) break;
        if (comp.value.trim()) { toast('Send or clear your draft first, then choose Continue.', true); break; }
        comp.value = act === 'continuetodo' ? 'Continue with the to-do list.' : act === 'continuegoal' ? 'Continue working on the goal.' : 'Continue from where you stopped.';
        await send();
        break;
      }
      case 'copy': await copyText(S.data.messages.find(m => m.id === msg)?.content || ''); break;
      case 'copycode': await copyText(b.closest('.code-block').querySelector('pre code').textContent); break;
      case 'livecode': { const pre = b.closest('.code-block').querySelector('pre'); pre.hidden = !pre.hidden; b.setAttribute('aria-pressed', String(!pre.hidden)); break; }
      case 'copytext': await copyText(b.dataset.text); break;
      case 'phonestep': await phoneStep(id); break;
      case 'delmsg': confirmDialog('Delete message', 'Delete this message from the chat? The summary updates afterwards.', 'Delete', 'delmsgok', `data-msg="${msg}"`); break;
      case 'delmsgok': await DEL(`/api/messages/${msg}`); closeModal(); await refresh(); toast('Message deleted.'); break;
      case 'pickroute': openPickRoute(); break;
      case 'setmodel': await setModel(id, b.dataset.model); break;
      case 'formmodel': $('formmodel').value = b.dataset.model; fillFormModels(); break;
      case 'modelmanager': await openModelManager(); break;
      case 'routes': if (S.state.profiles.length || S.state.on_pc) openRoutes(); else openRouteForm(); break;
      case 'newroute': openRouteForm(); break;
      case 'editroute': openRouteForm(id); break;
      case 'routekind': {
        const keep = S.routeForm.id;
        if (keep && profileById(keep).kind !== b.dataset.kind) { S.routeForm.kind = b.dataset.kind; }
        S.routeForm.kind = b.dataset.kind;
        const name = $('routeform').elements.name.value;
        openRouteForm(keep);
        if (keep) $('routeform').elements.name.value = name;
        break;
      }
      case 'fetchmodels': case 'testroute': case 'saveroute': await routeAction(act); break;
      case 'delroute': confirmDialog('Delete route', `Delete <b>${esc(profileById(id)?.name)}</b>? Chats that use it will ask you to pick another route.`, 'Delete route', 'delrouteok', `data-id="${id}"`); break;
      case 'delrouteok': await DEL(`/api/profiles/${id}`); await refresh(); openRoutes(); toast('Route deleted.'); break;
      case 'settings': S.lastSettingsTab = null; await openSettings(); break;
      case 'resetpersona': modal.querySelector('[data-setting=persona]').value = S.settings.default_persona; break;
      case 'memedit': {
        const editor = $('memory-value');
        editor.value = S.settings.memory.items.find(m => m.id === id).value;
        $('memory-save').dataset.id = id;
        $('memory-save').textContent = 'Save changes';
        $('memory-cancel').hidden = false;
        editor.focus();
        break;
      }
      case 'memcancel': renderSettings(); break;
      case 'memsave':
        await changeMemory({action: 'save', id: id || '', value: $('memory-value').value});
        toast('Memory saved.');
        break;
      case 'memforget': await changeMemory({action: 'forget', id}); toast('Memory forgotten.'); break;
      case 'profilebuild':
        S.profileBusy = true; renderSettings();
        try { await changeMemory({action: 'profile_build'}); toast('Profile updated.'); }
        finally { S.profileBusy = false; if (modal.open && S.dialog === 'settings' && S.settingsTab === 'memory') renderSettings(); }
        break;
      case 'profilesave':
        await changeMemory({action: 'profile_save', text: $('profile-text').value});
        toast('Profile saved.');
        break;
      case 'profileclear':
        if (window.confirm('Clear your profile? Your chats and memories stay. It can be rebuilt from your chats.')) {
          await changeMemory({action: 'profile_clear'});
          toast('Profile cleared.');
        }
        break;
      case 'memclear':
        if (window.confirm('Forget all saved memories? Your messages and About you will stay.')) {
          await changeMemory({action: 'clear'});
          toast('Memories cleared.');
        }
        break;
      case 'savesettings': await saveSettings(); break;
      case 'attach': $('upload-files').click(); break;
      case 'lab-setup': editLab(); break;
      case 'lab-control': await controlLab(msg,id); break;
      case 'research':
        S.research = !S.research;
        S.swarm = null; S.council = null;
        updateModes();
        break;
      case 'swarm':
        S.research = false; S.council = null;
        S.swarm = S.swarm === null ? true : S.swarm && S.state.swarm_auto ? false : null;
        updateModes();
        document.querySelector('.swarm-btn')?.focus({preventScroll:true});
        break;
      case 'unfile': Workspace.remove(Number(id)); break;
      case 'context': await openSettings('workspace'); break;
      case 'saveworkspace': await Workspace.save(); break;
      case 'restore': await Workspace.usage(act); break;
      case 'settab': S.settingsTab = id; renderSettings(); break;
      case 'pref': setPref(b.dataset.key, b.dataset.value); renderSettings(); render({keepScroll: true}); break;
      case 'banner':
        if (b.dataset.key === 'style' && b.dataset.value === 'image' && !bannerConf().version) {
          toast('Choose an image to use as the banner.');
          renderSettings();
          setTimeout(() => modal.querySelector('#bannerfile')?.click(), 50);
          break;
        }
        await setBanner({[b.dataset.key]: b.dataset.value});
        break;
      case 'bannerremove': await DEL('/api/banner'); await loadState(); render({keepScroll: true}); renderSettings(); toast('Banner image removed.'); break;
      case 'bannerfocusreset': await setBanner({x: null, y: null}); break;
      case 'autoscale': setPref('scale', null); renderSettings(); break;
      case 'resetcolors': { const p = prefs(); delete p.bg; delete p.text; delete p.accent; delete p.second; AutomataTheme.save(p); renderSettings(); break; }
      case 'preset': {
        const [, v] = PRESETS[Number(id)];
        const p = prefs();
        for (const k of ['theme', 'bg', 'text', 'accent', 'second']) delete p[k];
        AutomataTheme.save({...p, ...v});
        renderSettings();
        render({keepScroll: true});
        break;
      }
      case 'rotatetoken': await POST('/api/settings/rotate-token'); S.phone = null; await openSettings(); toast('New pairing link made. Paired devices need it again.'); break;
      case 'export': await exportAll(); break;
      case 'sharechat': await shareChat(chat); break;
      case 'exportchat': chooseExport(chat); break;
      case 'downloadmd': case 'downloadjson': await exportOne(chat, act==='downloadmd'); break;
      case 'downloadhtml': await exportDocument(chat, '?format=html'); break;
      case 'downloadpdf': await exportDocument(chat, id==='white'?'?paper=white':''); break;
      case 'regeneratechat': confirmRegenerate(chat); break;
      case 'regenerateok': {
        b.disabled = true;
        try {
          await flushChatNote(chat);
          const result = await POST('/api/chats/'+chat+'/regenerate',{profile_id:b.dataset.profile, model:b.dataset.model});
          closeModal();
          await loadState();
          go(chatHash(result.chat.id,'transcript'));
        } finally { b.disabled = false; }
        break;
      }
      case 'awaysave': case 'awaysnap': case 'awayremove': await awayAction(act); break;
      case 'samples': {
        const r = await POST('/api/samples');
        closeModal();
        await refresh();
        toast(r.ids.length ? 'Loaded the four sample chats.' : 'The sample chats are already here.');
        if (r.ids.length && S.view !== 'graph') openChat(r.ids[0]);
        break;
      }
      case 'chatopts': openChatOptions(); break;
      case 'rename': {
        const title = $('renameinput').value.trim();
        if (!title) { toast('A chat needs a name.', true); break; }
        await PATCH(`/api/chats/${S.chatId}`, {title}); closeModal(); await refresh(); toast('Renamed.');
        break;
      }
      case 'analyze': await POST(`/api/chats/${S.chatId}/analyze`); closeModal(); await refresh(); break;
      case 'delchat': confirmDialog('Delete chat', `Delete <b>${esc(S.data.chat.title)}</b> with all its messages, its notepad and its links? This can't be undone.`, 'Delete chat', 'delchatok'); break;
      case 'delchatok': {
        const cid = S.chatId;
        await DEL(`/api/chats/${cid}`); closeModal(); delete S.notes[cid]; moveModes(cid); S.chatId = null; S.data = null;
        await loadState(); go('#/'); toast('Chat deleted.');
        break;
      }
    }
  } catch (e) { fail(e); }
});

async function saveName(form) {
  const name = $('nameinput').value.trim();
  if (!name) { toast('A name is needed.', true); return; }
  const {act, chat, id} = form.dataset;
  if (act === 'renamechatsave') { await PATCH(`/api/chats/${chat}`, {title: name}); toast('Renamed.'); }
  else if (act === 'renamegroupsave') { await PATCH(`/api/groups/${id}`, {name}); toast('Group renamed.'); }
  else if (act === 'newgroupsave') {
    const r = await POST('/api/groups', {name, chat_ids: chat ? [chat] : []});
    S.collapsed.delete(r.group.id);
    toast(chat ? `Created ${r.group.name} and moved the chat in.` : `Created ${r.group.name}.`);
  }
  closeModal();
  await refresh();
}
document.addEventListener('submit', ev => {
  ev.preventDefault();
  if (ev.target.id === 'composer-form') send();
  else if (ev.target.id === 'renameform') document.querySelector('[data-act=rename]')?.click();
  else if (ev.target.id === 'routeform') routeAction('saveroute');
  else if (ev.target.id === 'nameform') saveName(ev.target).catch(fail);
  else if (ev.target.id === 'newgroupform') {
    const name = $('newgroupname').value.trim();
    if (!name) { toast('Give the group a name.', true); return; }
    const n = S.picked.size;
    bulk('group', {new_group: name}).then(r => toast(`Moved ${plural(n, 'chat')} to ${r.group.name}.`)).catch(fail);
  }
});
document.addEventListener('input', ev => {
  const t = ev.target;
  if (t.id === 'depth') {
    S.depth = Number(t.value);
    $('map').style.setProperty('--depth', S.depth / 100);
  }
  else if (t.id === 'graphfind') { S.graphFind = t.value; $('graphlist').innerHTML = graphList(); }
  else if (t.id === 'notetext') noteInput(t.value);
  else if (t.id === 'composer') { S.drafts[draftKey()] = t.value; autosize(t); saveDrafts(); }
  else if (t.id === 'search' || t.id === 'history-query') {
    S.search = $('search').value = t.value;
    renderNav();
  }
  else if (t.id === 'modelsearch') S.state.profiles.forEach(p => fillPicker(p.id));
  else if (t.id === 'linksearch') {
    const q = t.value.trim().toLowerCase();
    document.querySelectorAll('#linklist [data-title]').forEach(b => { b.hidden = !!q && !b.dataset.title.includes(q); });
  }
  else if (t.dataset.pref && t.type === 'color') { setPref(t.dataset.pref, t.value); t.nextElementSibling.querySelector('small').textContent = t.value; }
  else if (t.dataset.pref === 'scale') { $('scaleval').textContent = t.value + '%'; setPref('scale', Number(t.value)); }
  else if (t.dataset.pref === 'font' && t.dataset.lazy) setPref('font', t.value.trim() || null);
  else if (t.id === 'temprange') $('tempval').textContent = t.value;
  else if (t.dataset.banner) {
    const art = document.querySelector('.hero .heroart');
    const [x, y] = ['x', 'y'].map(k => modal.querySelector(`[data-banner=${k}]`).value);
    if (art) art.style.backgroundPosition = `${x}% ${y}%`;
  }
  else if (t.id === 'formmodel') fillFormModels();
});
document.addEventListener('change', async ev => {
  const t = ev.target;
  if (t.dataset.memory) {
    t.disabled = true;
    try { await changeMemory({action: 'option', key: t.dataset.memory, value: t.checked}); }
    catch (e) { t.checked = !t.checked; fail(e); }
    finally { t.disabled = false; }
    return;
  }
  if (t.dataset.pref === 'font' && t.tagName === 'SELECT') { setPref('font', t.value || null); renderSettings(); return; }
  if (t.dataset.pref && t.type === 'color') { renderSettings(); return; }  // refresh the contrast check
  if (t.dataset.pref && t.type === 'checkbox') {
    setPref(t.dataset.pref, t.dataset.pref === 'motion' ? (t.checked ? 'reduce' : null) : t.checked);
    render({keepScroll: true});
    return;
  }
  if (t.id === 'tempdefault') { $('temprange').disabled = t.checked; $('tempval').textContent = t.checked ? '–' : $('temprange').value; return; }
  if (t.id === 'importfile') { await importBackup(t.files[0]); t.value = ''; return; }
  if (t.id === 'staylocal') {
    try {
      await PATCH(`/api/chats/${S.chatId}`, {stay_local: t.checked});
      await refresh();
      const r = routeOf(S.data.chat);
      toast(t.checked ? (r?.trusted ? 'This chat now stays local.' : `This chat now stays local. “${r?.name}” isn't local, so pick a local route.`) : 'This chat can use any route again.');
    } catch (e) { fail(e); t.checked = !t.checked; }
    return;
  }
  if (t.id === 'bannerfile') { await uploadBanner(t.files[0]); t.value = ''; return; }
  if (t.dataset.banner) { await setBanner({[t.dataset.banner]: Number(t.value)}); return; }
  if (ev.target.id !== 'remotetoggle' && ev.target.id !== 'phonemodes') return;
  try {
    await PUT('/api/settings', ev.target.id === 'phonemodes' ? {phone_modes: ev.target.checked} : {remote_enabled: ev.target.checked});
    await openSettings();
  } catch (e) { fail(e); ev.target.checked = !ev.target.checked; }
});
document.addEventListener('keydown', ev => {
  const t = ev.target;
  const mod = ev.ctrlKey || ev.metaKey;
  if (t.id === 'composer' && !mod && !ev.altKey && !ev.shiftKey && !ev.isComposing
    && (['Tab', 'ArrowRight'].includes(ev.key) && useGuess() || ev.key === 'Escape' && dropGuess())) { ev.preventDefault(); return; }
  if (t.id === 'composer' && ev.key === 'Enter' && !ev.shiftKey && !ev.isComposing) {
    const ctrlMode = pref('sendKey', 'enter') === 'ctrl';
    if (ctrlMode ? mod : (!mod && !coarse())) {
      ev.preventDefault();
      send();
      return;
    }
  }
  if (t.id === 'composer' && ev.key === 'Escape' && (S.stream || S.following)) { ev.preventDefault(); stopReply(); return; }
  if (mod && !ev.altKey && (ev.key === 'k' || ev.key === 'K') && !ev.shiftKey) {
    ev.preventDefault();
    closeModal();
    if (getComputedStyle($('search').closest('.sidebar')).display === 'none') openChatsDialog();
    else { $('search').focus(); $('search').select(); }
    return;
  }
  if (mod && ev.shiftKey && (ev.key === 'o' || ev.key === 'O')) { ev.preventDefault(); document.querySelector('#newchat').click(); return; }
  if (mod && ev.key === ',') { ev.preventDefault(); S.lastSettingsTab = null; openSettings(); return; }
  if (ev.altKey && !mod && !modal.open) {
    const k = ev.key.toLowerCase(), c = S.view === 'chat' && S.chatId;
    if (k === 's' && c) { ev.preventDefault(); go(chatHash(S.chatId)); return; }
    if (k === 't' && c) { ev.preventDefault(); go(chatHash(S.chatId, 'transcript')); return; }
    if (k === 'n' && c && !S.coding) { ev.preventDefault(); focusNote(); return; }
    if (k === 'g') { ev.preventDefault(); go('#/graph'); return; }
  }
  if (modal.open || t.matches('textarea,input,select') || ev.key !== 'Escape') return;
  if (S.from) history.back();
  else if(S.coding && S.chatId)go('#/code');
  else if (S.view === 'chat' && S.tab !== 'summary') go(chatHash(S.chatId));
});
modal.addEventListener('click', e => {
  const r = modal.getBoundingClientRect();
  if (e.target === modal && (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom)) closeModal();
});
modal.addEventListener('close', () => { if (modal.open) return; S.dialog = null; S.routeForm = null; });
addEventListener('hashchange', () => { closePopover(); applyRoute().catch(fail); });
document.addEventListener('contextmenu', ev => {
  // Sidebar rows, the chat cards (Recent chats on the home page) and the Research Lab's runs.
  const row = ev.target.closest('.chatrow, .card[data-chat], .lab-layout .code-tasks a[data-chat]');
  if (!row || S.away || S.selecting || !chatById(row.dataset.chat)) return;
  ev.preventDefault();
  // The context-menu key reports no pointer position, so anchor to the row.
  const menu = row.closest('.lab-layout') ? labMenu : chatMenu;
  openPopover(row, menu(row.dataset.chat), ev.clientX || ev.clientY ? [ev.clientX, ev.clientY] : undefined);
});
document.addEventListener('keydown', ev => { if (ev.key === 'Escape' && popOpen()) { ev.stopPropagation(); closePopover(); } }, true);
addEventListener('resize', () => closePopover());
addEventListener('pagehide', flushNotes);
addEventListener('beforeunload', flushNotes);
addEventListener('resize', () => { const c = $('composer'); if (c) autosize(c); });

// ---------------------------------------------------------------- start
(async function start() {
  $('choose').innerHTML = icon('menu');
  $('home').innerHTML = icon('chats') + '<span>Workspace</span><span class="tab-label">Chats</span>';
  // On a phone these four become the bottom tab bar, each with its icon.
  $('codebtn').innerHTML = icon('code') + '<span>Code</span>';
  $('labbtn').innerHTML = icon('layers') + '<span><span class="tab-long">Research </span>Lab</span>';
  $('learnbtn').innerHTML = icon('graph') + '<span>Learn</span>';
  $('settingsbtn').innerHTML = icon('gear');
  $('newchat').innerHTML = icon('plus');
  $('searchicon').innerHTML = icon('search');
  $('newgroupbtn').innerHTML = icon('folder');
  $('selectbtn').innerHTML = icon('select');
  await loadAwayData();
  for (;;) {
    try { await loadState(); break; }
    catch (e) {
      if (e.status === 401) { main.innerHTML = '<div class="banner">This device isn’t paired. Open the pairing link from Settings → Phone access on your PC.</div>'; return; }
      if (canGoAway()) { enterAway(); break; }
      setOnline(false);
      await sleep(2000);
    }
  }
  if (!S.away) {
    setOnline(true);
    if (outboxSize() && await syncOutbox()) await loadState();
    scheduleSnapshot();
  }
  S.loaded = true;
  await applyRoute().catch(fail);
  watch();
  if ('serviceWorker' in navigator && isSecureContext) navigator.serviceWorker.register('/sw.js').catch(() => {});
})();
