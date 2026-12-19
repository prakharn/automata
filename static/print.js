'use strict';
const icon = () => '';
function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

function buildReport({title, messages, paper, url, sandbox}) {
  document.title = title;
  document.body.className = paper + (url ? " printing" : "");
  const lab = messages.some(m => m.kind === 'run');
  const main = document.querySelector('main');
  main.innerHTML = `<header>AUTOMATA / ${lab?'RESEARCH LAB':'TRANSCRIPT'}</header><h1>${esc(title)}</h1>`;
  function section(label, meta, text, mid) {
    const part = document.createElement('section');
    part.innerHTML = `<h2 class="speaker">${esc(label.toUpperCase())} <small>${esc(meta)}</small></h2>`
      + md(text, false, lab);
    for (const block of part.querySelectorAll('.live-block')) {
      const frame = block.querySelector('iframe');
      frame.removeAttribute('src');
      frame.loading = url ? 'eager' : 'lazy';
      frame.srcdoc = sandbox;
      if (url) {
        const link = document.createElement('a');
        link.href = url + encodeURIComponent(mid);
        link.textContent = 'Open in Automata on this PC ↗';
        block.append(link);
      }
    }
    for (const link of part.querySelectorAll('a[href^="/files/"]')) link.removeAttribute('href');
    main.append(part);
  }
  for (const m of messages) {
    if (m.kind !== 'run') {
      section(m.who, [m.time,m.status].filter(Boolean).join(' · '), m.content, m.mid);
      continue;
    }
    section('Problem',m.time,m.problem,m.mid);
    section('Recommendation',m.status==='ok'?'':m.status,m.recommendation || 'No recommendation yet.',m.mid);
    if (m.rounds.length) {
      const rounds = m.rounds.map((r,n) => {
        const keep = r.keep?.length ? r.keep : null;
        const status = keep ? keep.length+' kept, '+(r.candidates.length-keep.length)+' dropped' : 'in review';
        return ['### Round '+(n+1)+' · '+status,...r.candidates.map((idea,i) => {
          const verdict = keep ? (keep.includes(i+1)?'KEEP':'DROP') : 'OPEN';
          return '**'+String(i+1).padStart(2,'0')+' '+verdict+'**  \n'+(i<r.own?'Your approach · ':'')+idea+'\n\n'+(r.reasons?.[i]||'');
        })].join('\n\n');
      });
      section('Approaches','',rounds.join('\n\n'),m.mid);
    }
    if (m.working) section('Working notes','',m.working,m.mid);
  }
  fitReport();
}

window.addEventListener('message', e => {
  const f = Array.from(document.querySelectorAll('iframe')).find(x=>x.contentWindow===e.source);
  if (!f) return;
  if (e.data?.type === 'ready') {
    const b = f.closest('.live-block');
    e.source.postMessage({type:'show',kind:b.dataset.kind,code:b.querySelector('pre code').textContent,
      theme:{scheme:'light',surface:'#f7f6f1',paper:'#ffffff'}},'*');
  } else if (e.data?.type === 'size') {
    f.style.height = Math.min(4000, Math.max(48, Number(e.data.height)||0))+'px';
    f.dataset.ready = '1';
  }
});
function fitReport() {
  for (const el of document.querySelectorAll('.math-display,table')) {
    el.style.fontSize = '';
    if (el.scrollWidth > el.clientWidth && el.clientWidth)
      el.style.fontSize = Math.max(.55,el.clientWidth/el.scrollWidth*.98)+'em';
  }
}
window.addEventListener('resize',fitReport);
