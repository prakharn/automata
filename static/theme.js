"use strict";
/* Applies this device's appearance settings before the page paints (no flash of the wrong theme). */
(function () {
  if (new URLSearchParams(location.search).get('software')==='1')
    document.documentElement.dataset.software='true';
  const THEMES = {dark: {paper: '#161714', ink: '#e8e5d9'}, light: {paper: '#e4e1d5', ink: '#302f2a'}};
  const GENERIC = new Set(['serif', 'sans-serif', 'monospace', 'system-ui', 'cursive', 'ui-sans-serif', 'ui-serif', 'ui-monospace', 'ui-rounded']);
  const hex = v => typeof v === 'string' && /^#[0-9a-f]{6}$/i.test(v) ? v : null;
  function read() {
    try { return JSON.parse((localStorage.getItem('automata.prefs') ?? localStorage.getItem('engram.prefs'))) || {}; } catch { return {}; }
  }
  function luminance(h) {
    const n = parseInt(h.slice(1), 16);
    const c = [n >> 16 & 255, n >> 8 & 255, n & 255].map(v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; });
    return .2126 * c[0] + .7152 * c[1] + .0722 * c[2];
  }
  function contrast(a, b) {
    const [x, y] = [luminance(a) + .05, luminance(b) + .05];
    return Math.max(x, y) / Math.min(x, y);
  }
  const rgb = h => { const n = parseInt(h.slice(1), 16); return [n >> 16 & 255, n >> 8 & 255, n & 255]; };
  const toHex = c => '#' + c.map(v => Math.round(Math.max(0, Math.min(255, v))).toString(16).padStart(2, '0')).join('');
  const mix = (a, b, t) => { const A = rgb(a), B = rgb(b); return toHex(A.map((v, i) => v * (1 - t) + B[i] * t)); };
  function readable(colour, paper) {
    if (contrast(colour, paper) >= 4.5) return colour;
    const toward = luminance(paper) > .35 ? '#000000' : '#ffffff';
    for (let t = .05; t < 1; t += .05) { const c = mix(colour, toward, t); if (contrast(c, paper) >= 4.5) return c; }
    return toward;
  }
  const onColour = fill => contrast(fill, '#11130a') >= contrast(fill, '#ffffff') ? '#11130a' : '#ffffff';
  function fontStack(name) {
    const n = String(name || '').replace(/["\\;{}<>]/g, '').trim().slice(0, 60);
    if (!n) return null;
    return `${GENERIC.has(n) ? n : `"${n}"`}, "Segoe UI", Arial, Helvetica, sans-serif`;
  }
  function mode(p) {
    if (!p.theme || p.theme === 'light') return 'light';
    if (p.theme === 'system') return matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark';
    return 'dark';
  }
  function autoScale() {
    return innerWidth >= 3200 ? 130 : innerWidth >= 2400 ? 115 : 100;
  }
  function apply(p = read()) {
    const root = document.documentElement, base = THEMES[mode(p)];
    const paper = hex(p.bg) || base.paper, ink = hex(p.text) || base.ink;
    root.style.setProperty('--paper', paper);
    root.style.setProperty('--ink', ink);
    const accent = hex(p.accent) || base.ink, second = hex(p.second) || (mode(p)==='light' ? '#844634' : '#e7b0a4');
    root.style.setProperty('--acid', accent);
    root.style.setProperty('--violet', second);
    // Accent-coloured text and icons must stay readable on the background; text drawn
    // on top of an accent fill picks dark or light, whichever contrasts more.
    root.style.setProperty('--acid-ink', readable(accent, paper));
    root.style.setProperty('--violet-ink', readable(second, paper));
    root.style.setProperty('--on-acid', onColour(accent));
    root.style.setProperty('--on-violet', onColour(second));
    const font = fontStack(p.font);
    if (font) root.style.setProperty('--font', font); else root.style.removeProperty('--font');
    // "Auto" (no choice saved): grow the interface a little on very large windows.
    const scale = p.scale ? Number(p.scale) : autoScale();
    root.style.zoom = scale >= 80 && scale <= 140 && scale !== 100 ? String(scale / 100) : '';
    root.dataset.coreColor = hex(p.coreColor) || '#f67743';
    root.dataset.thinkingAnimation = ['dots','abstract'].includes(p.thinkingAnimation) ? 'abstract' : 'core';
    root.dataset.tone = luminance(paper) > .35 ? 'light' : 'dark';
    root.dataset.motion = p.motion === 'reduce' ? 'reduce' : '';
    document.querySelector('meta[name=theme-color]')?.setAttribute('content', paper);
  }
  let resizeTimer;
  addEventListener('resize', () => { clearTimeout(resizeTimer); resizeTimer = setTimeout(() => { if (!read().scale) apply(); }, 150); });
  // Publish only this PC's appearance. Never forward the whole preference object.
  let pending;
  function publish(p) {
    if (!['localhost','127.0.0.1','[::1]'].includes(location.hostname)) return;
    clearTimeout(pending);
    pending = setTimeout(() => {
      const {theme, bg, text, accent, second, font, motion, scale, coreColor} = p;
      fetch('/api/local-appearance', {method:'POST', headers:{'X-Automata':'1','Content-Type':'application/json'},
        body:JSON.stringify({theme:theme || 'light', bg, text, accent, second, font, motion, scale, coreColor})}).catch(()=>{});
    }, 160);
  }
  publish(read());
  window.AutomataTheme = {read, apply, contrast, THEMES, mode, autoScale,
    save(p) { try { localStorage.setItem('automata.prefs', JSON.stringify(p)); } catch { /* private mode */ } apply(p); publish(p); }};
  apply();
  const mq = matchMedia('(prefers-color-scheme: light)');
  (mq.addEventListener ? mq.addEventListener.bind(mq, 'change') : mq.addListener.bind(mq))(() => { if (read().theme === 'system') apply(); });
})();
