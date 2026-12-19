"use strict";
/* Automata • Timer. Ticks from a monotonic anchor (performance.now), not by counting intervals,
   so a backgrounded or throttled tab cannot drift. Wall-clock endsAt is kept alongside it only so
   a reload restores the same moment. */
(function () {
  const KEY = 'automata.timer';
  const CIRC = 2 * Math.PI * 46; // r=46 in the dial's viewBox

  const $ = id => document.getElementById(id);
  const el = {
    clock: $('clock'), state: $('state'), prog: $('prog'), face: $('face'),
    start: $('start'), reset: $('reset'), lap: $('lap'),
    modeCount: $('mode-count'), modeStop: $('mode-stop'),
    presets: $('presets'), laps: $('laps'), laplist: $('laplist')
  };

  const S = {
    mode: 'count', running: false,
    total: 600000,          // countdown length, ms
    endsAt: 0,              // wall-clock ms, for reload only
    perfAt: 0,              // performance.now() when the current run began
    acc: 0,                 // stopwatch: ms accumulated by finished runs
    laps: []
  };

  // ---- persistence
  function save() {
    try {
      localStorage.setItem(KEY, JSON.stringify({
        mode: S.mode, total: S.total, laps: S.laps, acc: elapsed(),
        running: S.running, endsAt: S.endsAt, at: Date.now()
      }));
    } catch { /* private mode */ }
  }
  function load() {
    let p;
    try { p = JSON.parse(localStorage.getItem(KEY)); } catch { return; }
    if (!p || typeof p !== 'object') return;
    if (p.mode === 'stop' || p.mode === 'count') S.mode = p.mode;
    if (Number.isFinite(p.total) && p.total > 0 && p.total <= 864e5) S.total = p.total;
    if (Array.isArray(p.laps)) S.laps = p.laps.filter(n => Number.isFinite(n)).slice(0, 500);
    if (Number.isFinite(p.acc) && p.acc >= 0) S.acc = p.acc;
    if (p.running && Number.isFinite(p.at) && Number.isFinite(p.endsAt)) {
      const now = Date.now();
      S.endsAt = p.endsAt;
      S.acc = S.mode === 'count'
        ? Math.min(S.total, Math.max(0, S.total - (p.endsAt - now)))
        : S.acc + Math.max(0, now - p.at);
      S.perfAt = performance.now();
      S.running = S.mode === 'stop' || S.acc < S.total;
    }
  }

  // ---- time
  function elapsed() {
    if (!S.running) return S.acc;
    return S.acc + (performance.now() - S.perfAt);
  }
  function remaining() { return Math.max(0, S.total - elapsed()); }

  function fmt(ms, tenths) {
    const t = Math.max(0, tenths ? Math.floor(ms / 1000) : Math.ceil(ms / 1000));
    const h = Math.floor(t / 3600), m = Math.floor(t / 60) % 60, s = t % 60;
    const base = (h ? String(h).padStart(2, '0') + ':' : '') +
      String(m).padStart(2, '0') + ':' + String(s).padStart(2, '0');
    return tenths ? base + '.' + (Math.floor(ms / 100) % 10) : base;
  }

  // ---- render
  function render() {
    const count = S.mode === 'count';
    const ms = count ? remaining() : elapsed();
    const text = fmt(ms, !count);
    if (el.clock.textContent !== text) {
      el.clock.textContent = text;
      el.clock.setAttribute('datetime', 'PT' + (count ? Math.ceil(ms / 1000) : Math.floor(ms / 100) / 10) + 'S');

    }

    const frac = count ? (S.total ? ms / S.total : 0) : (ms % 60000) / 60000;
    el.prog.setAttribute('stroke-dashoffset', String(CIRC * (1 - frac)));

    const done = count && S.running === false && S.acc > 0 && ms === 0;
    const title = (done ? 'Finished' : S.running ? text : 'Timer') + ' · Automata';
    if (document.title !== title) document.title = title;
    el.face.classList.toggle('done', done);
    el.state.textContent = done ? 'Finished' : S.running ? (count ? 'Running' : 'Counting') : (S.acc > 0 ? 'Paused' : 'Ready');

    el.start.textContent = S.running ? 'Pause' : (S.acc > 0 && !done ? 'Resume' : 'Start');
    el.reset.disabled = !S.running && S.acc === 0 && S.laps.length === 0;
    el.lap.disabled = count || !S.running;
    el.modeCount.setAttribute('aria-pressed', String(count));
    el.modeStop.setAttribute('aria-pressed', String(!count));
    for (const b of el.presets.children) b.setAttribute('aria-pressed', String(count && Number(b.dataset.ms) === S.total));

    el.laps.hidden = S.laps.length === 0;
    if (S.laps.length) drawLaps();
  }

  let lapKey = '';
  function drawLaps() {
    const splits = S.laps.map((v, i) => v - (S.laps[i-1] || 0));
    const best = splits.length > 1 ? Math.min(...splits) : -1;
    const rows = splits.map((v, i) => ({ v, i })).reverse();
    const key = rows.map(r => r.v).join(',');
    if (key === lapKey) return;
    lapKey = key;
    el.laplist.innerHTML = rows.map(r =>
      `<li${r.v === best ? ' class="fast"' : ''}><span>Lap ${r.i + 1}</span><span>${fmt(r.v, true)}</span></li>`).join('');
  }

  // ---- actions
  function start() {
    if (S.running) return;
    if (S.mode === 'count' && remaining() === 0) S.acc = 0;
    S.perfAt = performance.now();
    S.endsAt = Date.now() + (S.mode === 'count' ? remaining() : 0);
    S.running = true;
    askNotify();
    save(); render();
  }
  function pause() {
    if (!S.running) return;
    S.acc = elapsed();
    S.running = false;
    S.endsAt = 0;
    save(); render();
  }
  function reset() {
    S.running = false; S.acc = 0; S.endsAt = 0; S.laps = []; lapKey = '';
    save(); render();
  }
  function lap() {
    if (S.mode === 'count' || !S.running) return;
    S.laps.push(elapsed());
    save(); render();
  }
  function setMode(mode) {
    if (S.mode === mode) return;
    S.mode = mode; S.running = false; S.acc = 0; S.endsAt = 0; S.laps = []; lapKey = '';
    save(); render();
  }

  // ---- end of countdown
  function finish() {
    S.running = false; S.acc = S.total; S.endsAt = 0;
    save();
    try {
      if ('Notification' in window && Notification.permission === 'granted') {
        new Notification('Timer finished', { body: fmt(S.total, false) + ' elapsed.', tag: 'automata-timer' });
      }
    } catch { /* not permitted */ }
    render();
  }
  let asked = false;
  function askNotify() {
    if (asked || !('Notification' in window) || Notification.permission !== 'default') return;
    asked = true;
    try { Notification.requestPermission(); } catch { /* ignore */ }
  }

  // ---- tick: recompute from the anchor, never accumulate a counter
  function tick() {
    if (!S.running) return;
    if (S.mode === 'count' && remaining() === 0) { finish(); return; }
    render();
  }
  setInterval(tick, 100);
  addEventListener('visibilitychange', () => { if (!document.hidden) tick(); });

  // ---- controls
  el.start.addEventListener('click', () => S.running ? pause() : start());
  el.reset.addEventListener('click', reset);
  el.lap.addEventListener('click', lap);
  el.modeCount.addEventListener('click', () => setMode('count'));
  el.modeStop.addEventListener('click', () => setMode('stop'));
  el.presets.addEventListener('click', e => {
    const b = e.target.closest('button[data-ms]');
    if (!b) return;
    setMode('count');
    S.total = Number(b.dataset.ms);
    S.running = false; S.acc = 0; S.endsAt = 0;
    save(); render();
  });

  addEventListener('keydown', e => {
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    const t = e.target;
    if (t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.isContentEditable)) return;
    if (e.code === 'Space') { e.preventDefault(); S.running ? pause() : start(); }
    else if (e.key === 'r' || e.key === 'R') { e.preventDefault(); reset(); }
    else if (e.key === 'l' || e.key === 'L') { e.preventDefault(); lap(); }
  });

  // ---- pointer sheen on the panes
  const fine = matchMedia('(pointer:fine)');
  for (const pane of document.querySelectorAll('.pane')) {
    pane.addEventListener('pointermove', e => {
      if (!fine.matches) return;
      const r = pane.getBoundingClientRect();
      pane.style.setProperty('--mx', ((e.clientX - r.left) / r.width * 100).toFixed(1) + '%');
      pane.style.setProperty('--my', ((e.clientY - r.top) / r.height * 100).toFixed(1) + '%');
    });
  }

  load();
  render();
})();
