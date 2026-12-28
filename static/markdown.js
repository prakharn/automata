'use strict';
// Local markdown-it 15.1.0. Replies are untrusted, including fence labels.
// Never load images or allow generated HTML, local paths or app navigation.
// Shared by chat and Learn. Load the local renderer only for math, never during boot.
let mathReady;
const renderedMath = new Map();
function loadMath() {
  if (window.katex) return;
  return mathReady ??= new Promise(resolve => {
    const script = document.createElement('script');
    script.src = '/katex.min.js';
    script.onload = () => {
      for (const el of document.querySelectorAll('.math-pending')) {
        el.outerHTML = formulaHTML(el.textContent, el.dataset.delimiter);
      }
      resolve();
    };
    script.onerror = () => { mathReady = null; script.remove(); resolve(); };
    document.head.append(script);
  });
}
function formulaHTML(raw, delimiter) {
  if (!window.katex) {
    loadMath();
    return '<span class="math-pending" data-delimiter="' + esc(delimiter) + '">' + esc(raw) + '</span>';
  }
  if (renderedMath.has(raw)) return renderedMath.get(raw);
  const display = delimiter === '$$' || delimiter === '\\[';
  let html;
  try {
    const math = window.katex.renderToString(raw.slice(delimiter.length, -delimiter.length).trim(), {
      displayMode: display, output: 'mathml', trust: false, throwOnError: true,
      maxExpand: 300, maxSize: 20, strict: 'ignore'
    });
    html = '<span class="' + (display ? 'math-display' : 'math-inline') + '">' + math + '</span>';
  } catch {
    html = esc(raw);
  }
  // Closed expressions repeat on every streaming update. Keep this cache small.
  if (html.length <= 24000) {
    if (renderedMath.size >= 64) renderedMath.delete(renderedMath.keys().next().value);
    renderedMath.set(raw, html);
  }
  return html;
}
function parseFormula(state, silent) {
  const {src, pos, posMax} = state;
  if (src[pos] !== '$' && src[pos] !== '\\') return false;
  const pair = src.slice(pos, pos + 2);
  const open = pair === '$$' || pair === '\\[' || pair === '\\(' ? pair : src[pos];
  if (open === '\\') return false;
  const close = open === '\\[' ? '\\]' : open === '\\(' ? '\\)' : open;
  const start = pos + open.length;
  if (open === '$' && (/\s/.test(src[start]) || src[pos-1] === '$')) return false;
  const limit = Math.min(posMax, start + 4096);
  for (let end = start; end < limit; end++) {
    if (src[end] === '`' || (src[end] === '\n' && (open === '$' || open === '\\('))) return false;
    if (src.startsWith(close, end) && end + close.length <= posMax) {
      if (end === start || (open === '$' && (/\s/.test(src[end-1]) || /\d/.test(src[end+1])))) return false;
      state.pos = end + close.length;
      if (!silent) {
        const token = state.push('formula', '', 0);
        token.markup = open;
        token.content = src.slice(pos, state.pos);
      }
      return true;
    }
    if (src[end] === '\\') end++;
  }
  return false;
}

// Infer only compact scientific notation in prose. Markdown owns code, links
// and explicit formulas. Never interpret arbitrary label text as HTML.
function scienceText(text) {
  const pattern=/(?<![\p{L}\p{N}_/])[A-Za-zα-ωΑ-Ω](?:[_^](?:\{[^{}\n]{1,100}\}|[0-9]+|[a-zA-Z]{1,8})|[²³]|[*](?=→)|(?=[≤≥→]))(?:[≤≥→][−-]?(?:∞|\d+(?:\/\d+)?))?(?![\p{L}\p{N}_])/gu;
  let html='',last=0;
  for(const match of text.matchAll(pattern)){
    const raw=match[0];
    if(raw.length===1)continue;
    const tex=raw.replace(/_([A-Za-z]{2,8})/g,'_{\\mathrm{$1}}')
      .replace(/_([0-9]+)/g,'_{$1}').replace(/\^([0-9]+)/g,'^{$1}')
      .replaceAll('□','\\Box ').replaceAll('²','^{2}').replaceAll('³','^{3}')
      .replace(/([≤≥])(\d+)\/(\d+)/g,'$1\\frac{$2}{$3}');
    html+=esc(text.slice(last,match.index))+formulaHTML('$'+tex+'$','$');
    last=match.index+raw.length;
  }
  return html+esc(text.slice(last));
}
const labelMath=window.markdownit?.('zero',{html:false});
if(labelMath){
  labelMath.enable(['escape','backticks']);
  labelMath.inline.ruler.before('escape','formula',parseFormula);
  labelMath.renderer.rules.formula=(tokens,i)=>formulaHTML(tokens[i].content,tokens[i].markup);
  labelMath.renderer.rules.text=(tokens,i)=>scienceText(tokens[i].content);
}
function mathLabel(text){
  return labelMath?labelMath.renderInline(String(text??'')):esc(text);
}

const markdown = window.markdownit?.({html: false, breaks: false, linkify: true});
if (markdown) {
  markdown.disable('image');
  markdown.renderer.rules.text=(tokens,i,options,env)=>env.science?scienceText(tokens[i].content):esc(tokens[i].content);
  // A token rule keeps escaped dollars, code spans and fenced code literal.
  markdown.inline.ruler.before('escape', 'formula', parseFormula);
  markdown.renderer.rules.formula = (tokens, i) => formulaHTML(tokens[i].content, tokens[i].markup);
  // Web links, and PDFs Automata made (served by this PC under /files/).
  markdown.validateLink = url => /^https?:\/\//i.test(url) || /^\/files\/[0-9a-f]{32}\/[^/?#]+\.pdf$/i.test(url);
  markdown.renderer.rules.link_open = (tokens, i, options, env, renderer) => {
    tokens[i].attrSet('target', '_blank');
    tokens[i].attrSet('rel', 'noopener noreferrer');
    return renderer.renderToken(tokens, i, options);
  };
  markdown.renderer.rules.fence = markdown.renderer.rules.code_block = (tokens, i, options, env) => {
    const token = tokens[i];
    const language = token.info.trim().split(/\s+/, 1)[0];
    // Drop only the newline separating the snippet from its closing fence.
    const code = token.content.replace(/\n$/, '');
    // Finished pictures and interactive snippets show live, in a frame that can't reach the app or the network.
    const live = LIVE_KINDS[language.toLowerCase()];
    if (live && !env.streaming && code.trim() && code.length <= 200000) return liveBlock(live, code);
    let html = esc(code);
    // Avoid repeatedly highlighting the entire response on every streamed delta.
    if (!env.streaming && language && code.length <= 50000 && window.hljs?.getLanguage(language)) {
      try { html = hljs.highlight(code, {language, ignoreIllegals: true}).value; }
      catch { /* keep escaped plain text */ }
    }
    return `<div class="code-block"><div class="code-bar"><span>${esc(language || 'Code')}</span>
      <button type="button" class="tool show" data-act="copycode">${icon('copy')}Copy code</button></div>
      <pre tabindex="0"><code>${html}</code></pre></div>`;
  };
}
// ----- live pictures and snippets in replies (see sandbox.html)
const LIVE_KINDS = {svg: 'svg', html: 'html', interactive: 'html'};
function liveBlock(kind, code) {
  const label = kind === 'svg' ? 'Picture' : 'Interactive';
  return `<div class="code-block live-block" data-kind="${kind}"><div class="code-bar"><span>${label}</span>
      <span class="live-tools"><button type="button" class="tool show" data-act="livecode" aria-pressed="false">${icon('code')}Code</button>
      <button type="button" class="tool show" data-act="copycode">${icon('copy')}Copy code</button></span></div>
      <iframe class="live-frame" sandbox="allow-scripts" src="/sandbox.html" title="${label} from the reply" loading="lazy"></iframe>
      <pre tabindex="0" hidden><code>${esc(code)}</code></pre></div>`;
}
// Reuse completed Markdown on redraw. Never retain partial streams or pending math.
const renderedReplies = new Map();
let replyCacheSize = 0;
function md(src, streaming = false, science = false) {
  const text = String(src || '');
  if (!markdown) return `<p>${esc(text).replace(/\n/g, '<br>')}</p>`;
  if (streaming) return markdown.render(text, {streaming,science});
  const key=(science?"math:":"text:")+text;
  const cached = renderedReplies.get(key);
  if (cached !== undefined) return cached;
  const html = markdown.render(text, {streaming,science});
  const size = key.length + html.length;
  if (size <= 250000 && !html.includes('math-pending')) {
    while (replyCacheSize + size > 2000000 || renderedReplies.size >= 512) {
      const key = renderedReplies.keys().next().value;
      replyCacheSize -= key.length + renderedReplies.get(key).length;
      renderedReplies.delete(key);
    }
    renderedReplies.set(key, html);
    replyCacheSize += size;
  }
  return html;
}

