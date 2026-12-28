'use strict';
const ResearchDesk=(()=>{
  const endpoint='/api/papers', columns=['idea','novelty','contribution','relevance'];
  const states=['Unread','Reading','Read'];
  let papers=[],project='',filter='',query='',busy='',error='',sort='created',profile=null;
  const pending=new Set();
  const current=()=>S.view==='papers';
  function tabs(){
    return `<nav class="research-tabs" aria-label="Research Lab">
      <a href="#/lab" ${!current()?'aria-current="page"':''}>${icon('layers')}Swarm Research</a>
      <a href="#/lab/papers" ${current()?'aria-current="page"':''}>${icon('book')}Papers</a></nav>`;
  }
  async function load(){
    if(profile===null)profile=store.get('paper-model','');
    if(!project)project=store.get('paper-project','General');
    try{papers=(await GET(endpoint)).papers;error=''}catch(e){error=e.message}
  }
  const option=(id,text,selected)=>`<option value="${esc(id)}" ${selected===id?'selected':''}>${esc(text)}</option>`;
  function selection(){
    const rows=papers.filter(p=>p.project===project && (!filter||p.status===filter) &&
      [p.title,p.filename,...columns.map(k=>p[k])].join(' ').toLowerCase().includes(query.toLowerCase()));
    if(sort==='title')rows.sort((a,b)=>a.title.localeCompare(b.title));
    if(sort==='status')rows.sort((a,b)=>states.indexOf(a.status)-states.indexOf(b.status));
    return rows;
  }
  function table(){
    const rows=selection();
    if(!rows.length)return `<div class="papers-empty">${papers.some(p=>p.project===project)?'No matching papers. Try another filter.':'Upload your first paper to start the reading table.'}</div>`;
    return `<table class="paper-grid"><thead><tr><th>Title</th><th>Reading</th><th>Core idea</th><th>Novelty</th><th>Contribution</th><th>Project relevance</th><th>Actions</th></tr></thead><tbody>
    ${rows.map(p=>`<tr data-paper="${p.id}">
      <td><button class="paper-title" data-paper-act="open" title="Open original">${esc(p.title)}</button><small>${esc(p.filename)}</small></td>
      <td><select class="input" data-paper-status aria-label="Reading status for ${esc(p.title)}">${states.map(s=>option(s,s,p.status)).join('')}</select></td>
      ${columns.map(k=>`<td><ul>${p[k].split('\n').filter(Boolean).map(x=>`<li>${esc(x)}</li>`).join('')||'—'}</ul></td>`).join('')}
      <td><button class="textlink" data-paper-act="edit">Edit</button>
      <button class="textlink" data-paper-act="analyze" ${pending.has(p.id)?'disabled':''}>${pending.has(p.id)?'Drafting…':'Draft notes'}</button>
      <button class="textlink" data-paper-act="delete">Remove</button></td></tr>`).join('')}</tbody></table>`;
  }
  function view(){
    const group=papers.filter(p=>p.project===project);
    const models=S.state.profiles.filter(p=>p.trusted&&p.model);
    if(!models.some(p=>p.id===profile))profile='';
    return `<section class="paper-desk" id="content">${tabs()}
      <div class="paper-header"><div><div class="code-caption">Research Lab · ${group.filter(p=>p.status==='Read').length} of ${group.length} read</div><h1>Papers</h1></div>
      <div class="paper-tools"><button type="button" class="btn" data-paper-act="csv">Export CSV</button>
      <button class="btn hot" data-paper-act="upload" ${busy?'disabled':''}>${icon('plus')}Add papers</button>
      <input hidden id="paper-files" type="file" multiple accept=".pdf,.txt,.md,.docx"></div></div>
      <div class="paper-tools"><label>Project<select class="input" id="paper-project">${[...new Set([project,...papers.map(p=>p.project)])].map(x=>option(x,x,project)).join('')}</select></label>
      <button class="btn" data-paper-act="new">New project</button>
      <label>Reading<select id="paper-filter" class="input">${option('','All',filter)+states.map(s=>option(s,s,filter)).join('')}</select></label>
      <label>Sort<select class="input" id="paper-sort">${[['created','Newest'],['title','Title'],['status','Reading']].map(([k,v])=>option(k,v,sort)).join('')}</select></label>
      <label>Notes on upload<select id="paper-model" class="input">${option('','Manual',profile)+models.map(p=>option(p.id,routeLabel(p),profile)).join('')}</select></label>
      <input class="input" id="paper-find" aria-label="Search papers" placeholder="Search papers and notes" value="${esc(query)}"></div>
      <p class="muted">PDF, DOCX, TXT or Markdown · 32 MB each. Choose a local model to draft pointers from paper excerpts. Click a title to open the original.</p>
      <div role="status" id="paper-status">${esc(busy||error)}</div><div class="paper-scroll" id="paper-list">${table()}</div></section>`;
  }
  function paint(){
    if(!current())return;
    const x=$('paper-list')?.scrollLeft||0;
    main.innerHTML=view();
    $('paper-list').scrollLeft=x;
  }
  function changeProject(value){
    chosen=null;project=value;filter=query='';store.set('paper-project',project);paint();
  }
  function saveBlob(blob,name,preview=false,page=null){
    const url=URL.createObjectURL(blob),a=document.createElement('a');
    a.href=url+(preview&&page?"#page="+page:"");
    if(preview){a.target='_blank';a.rel='noopener'}else a.download=name;
    a.click();setTimeout(()=>URL.revokeObjectURL(url),120000);
  }
  function exportRows(){
    const cell=s=>'"'+(/^[=+@\-\t\r]/.test(s)?"'":"")+String(s).replaceAll('"','""')+'"';
    const rows=selection().map(p=>[p.title,p.status,...columns.map(k=>p[k]),p.filename]);
    const csv=[['Title','Status','Idea','Novelty','Contribution','Project relevance','File'],...rows]
      .map(r=>r.map(cell).join(',')).join('\r\n');
    saveBlob(new Blob(['\uFEFF',csv],{type:'text/csv;charset=utf-8'}),project+'.csv');
  }
  async function modify(p,values){
    await PATCH(endpoint+'/'+p.id,values);
    Object.assign(p,values);paint();
  }
  function edit(p,notes={}){
    const draft={...p,...notes};
    showModal('paper',modalHead('Paper notes')+`<form class="modal-body" id="paper-form">
      <label class="field">Title<input class="input" name="title" required maxlength="500" value="${esc(draft.title)}"></label>
      <p class="muted">One pointer per line. Check AI drafts against the original.</p>
      ${columns.map(k=>`<label class="field">${k[0].toUpperCase()+k.slice(1)}<textarea class="input" rows="3" maxlength="1200" name="${k}">${esc(draft[k])}</textarea></label>`).join('')}
      <button class="btn hot">Save notes</button></form>`);
    $('paper-form').onsubmit=async e=>{
      e.preventDefault();
      try{await modify(p,Object.fromEntries(new FormData(e.target)));closeModal()}catch(err){fail(err)}
    };
  }
  async function analyze(p,model,auto=false){
    if(!model)throw Error('Choose a trusted local model under Notes on upload first.');
    pending.add(p.id);paint();
    try{
      const draft=await POST(endpoint+'/'+p.id,{profile:model});
      if(auto){
        const blank=Object.fromEntries(Object.entries(draft).filter(([k])=>k==='title'?p.title===p.filename.replace(/\.[^.]+$/,''):!p[k]));
        if(Object.keys(blank).length)await modify(p,blank);
      }else if(current())edit(p,draft);
    }finally{pending.delete(p.id);paint()}
  }
  async function upload(files){
    if(busy)return;
    const group=project,model=profile,problems=[];
    for(const [i,file] of files.entries()){
      busy=`${i+1}/${files.length} · ${file.name}`;paint();
      try{
        if(file.size>32*1024*1024)throw Error('Exceeds 32 MB');
        const data=await new Promise((resolve,reject)=>{
          const r=new FileReader();r.onload=()=>resolve(r.result.split(',')[1]);r.onerror=()=>reject(r.error);r.readAsDataURL(file);
        });
        const {id}=await POST(endpoint,{project:group,filename:file.name,data});
        papers=(await GET(endpoint)).papers;
        if(model)await analyze(papers.find(p=>p.id===id),model,true);
      }catch(e){problems.push(file.name+' · '+e.message)}
    }
    busy='';error=problems.join(' / ');paint();
    if(error)toast(error,true);
  }
  const paperFor=el=>papers.find(p=>p.id===el.closest('[data-paper]')?.dataset.paper);
  document.addEventListener('input',e=>{
    if(e.target.id==='paper-find'){query=e.target.value;$('paper-list').innerHTML=table()}
  });
  document.addEventListener('change',e=>{
    const el=e.target;
    if(el.id==='paper-files')upload([...el.files]);
    if(el.id==='paper-project')changeProject(el.value);
    if(el.id==='paper-filter'){filter=el.value;paint()}
    if(el.id==='paper-sort'){sort=el.value;paint()}
    if(el.id==='paper-model'){profile=el.value;store.set('paper-model',profile)}
    if(el.hasAttribute('data-paper-status'))modify(paperFor(el),{status:el.value}).catch(e=>{paint();fail(e)});
  });
  document.addEventListener('click',async e=>{
    const el=e.target.closest('[data-paper-act]');
    if(!el)return;
    const p=paperFor(el);
    try{
      switch(el.dataset.paperAct){
        case 'upload':$('paper-files').click();break;
        case 'new':{
          const value=prompt('Project name or research question')?.trim();
          if(value&&value.length<=160)changeProject(value);break;
        }
        case 'csv':exportRows();break;
        case 'edit':edit(p);break;
        case 'analyze':await analyze(p,profile);break;
        case 'delete':if(confirm('Remove '+p.title+' and its notes from this project?')){
          await DEL(endpoint+'/'+p.id);papers=papers.filter(x=>x.id!==p.id);paint()
        }break;
        case 'open':{
          const file=await GET(endpoint+'/'+p.id);
          const pdf=/\.pdf$/i.test(file.filename);
          saveBlob(new Blob([Uint8Array.from(atob(file.data),x=>x.charCodeAt(0))],{type:pdf?'application/pdf':'application/octet-stream'}),file.filename,pdf);break;
        }
      }
    }catch(ex){fail(ex)}
  });
  // Default to the active Papers project. Keep explicit selections across follow-ups.
  let chosen=null;
  function ids(){
    return papers.filter(p=>chosen===null?p.project===project:chosen.has(p.id)).map(p=>p.id);
  }
  function hint(){
    const count=ids().length;
    return `<button type="button" class="textlink" data-pick-papers> Papers · ${count}${chosen===null&&count?' · '+esc(project):''}</button>`;
  }
  function picker(){
    const selected=new Set(ids());
    const groups=[...new Set(papers.map(p=>p.project))];
    showModal('sources',modalHead('Swarm papers')+`<div class="modal-body">
      <p>All rounds use up to 12 ranked excerpts from the selected originals. Excerpts stay in this run even if the original is removed.</p>
      <div class="paper-tools"><button class="textlink" data-select="all">All</button><button class="textlink" data-select="none">None</button><button class="textlink" data-select="default">Follow active project</button></div>
      <div id="source-list">${groups.map(g=>`<h3>${esc(g)}</h3>`+papers.filter(p=>p.project===g).map(p=>`<label><input type="checkbox" value="${p.id}" ${selected.has(p.id)?'checked':''}> ${esc(p.title)} · ${p.status}</label>`).join('')).join('')||'<p>Upload papers in the Papers tab first.</p>'}</div>
      <button class="btn hot" id="save-sources">Apply selection</button></div>`);
    const boxes=[...$('source-list').querySelectorAll('input')];
    const apply=value=>{
      chosen=value;closeModal();
      if($('lab-hint'))$('lab-hint').innerHTML=labHint();
    };
    for(const button of modal.querySelectorAll('[data-select]'))button.onclick=()=>{
      if(button.dataset.select==='default')return apply(null);
      for(const b of boxes)b.checked=button.dataset.select==='all';
    };
    $('save-sources').onclick=()=>apply(new Set(boxes.filter(b=>b.checked).map(b=>b.value)));
  }
  const sources=m=>m&&acts(m).find(a=>a.tool==='lab'&&a.sources)?.sources;
  function cite(html,m){
    if(!html.includes('[P'))return html;
    const refs=sources(m);
    if(!refs)return html;
    const t=document.createElement('template');
    t.innerHTML=html;
    const walker=document.createTreeWalker(t.content,NodeFilter.SHOW_TEXT),nodes=[];
    while(walker.nextNode())nodes.push(walker.currentNode);
    for(const node of nodes){
      if(!node.data.includes('[P')||node.parentElement?.closest('pre,code,button,a,.katex'))continue;
      const parts=node.data.split(/(\[P\d+\])/g);
      if(parts.length===1)continue;
      node.replaceWith(...parts.map((part,i)=>{
        const key=part.slice(1,-1);
        if(i%2===0||!refs[key])return part;
        const b=document.createElement('button');
        b.type='button';b.className='paper-ref';b.dataset.ref=key;b.dataset.run=m.id;
        b.textContent=part;b.title=refs[key].title;
        return b;
      }));
    }
    return t.innerHTML;
  }
  document.addEventListener('click',e=>{
    if(e.target.closest('[data-pick-papers]'))return picker();
    const b=e.target.closest('button.paper-ref');
    if(!b)return;
    const m=S.data?.messages.find(x=>x.id===b.dataset.run);
    const item=sources(m)?.[b.dataset.ref];
    if(!item)return;
    showModal('excerpt',modalHead('Paper excerpt · '+b.dataset.ref)+`<div class="modal-body"><h3>${esc(item.title)}${item.page?' · page '+item.page:''}</h3>
      <p class="paper-passage">${esc(item.passage)}</p><button class="btn hot" id="source-open">Open original</button></div>`);
    $('source-open').onclick=async()=>{
      try{
        const file=await GET(endpoint+'/'+item.id);
        const pdf=/\.pdf$/i.test(file.filename);
        saveBlob(new Blob([Uint8Array.from(atob(file.data),x=>x.charCodeAt(0))],{type:pdf?'application/pdf':'application/octet-stream'}),file.filename,pdf,item.page);
      }catch(err){fail(err)}
    };
  });
  return {view,load,tabs,ids,hint,cite};

})();

const Subagents=(()=>{
  let selected=0,round=0,opened=false,message;
  // Drawn, not typed: a phone's fonts lack some of the characters that look like eyes.
  const dot='<circle r="1.7"/>';
  const faces=['<path d="M0-2.2A2.2 2.2 0 1 1-2.2 0H0z"/>',dot,'<path d="M-2-.8Q0 1.8 2-.8" fill="none" stroke="currentColor" stroke-width="1.2" stroke-linecap="round"/>',dot,
    '<circle r="2.2" fill="none" stroke="currentColor" stroke-width=".9"/><circle r="1"/>',dot,'<rect x="-.9" y="-2.4" width="1.8" height="4.8" rx=".9"/>',dot];
  function buddy(n,active){
    const eye=faces[n%faces.length];
    return `<span aria-hidden="true" class="mini-core ${active?'working':''}" style="--h:${(n*53+155)%360};--delay:-${n*.38}s"><i><b><svg viewBox="0 0 16 8" fill="currentColor"><g transform="translate(4 4)">${eye}</g><g transform="translate(12 4)">${eye}</g></svg></b></i></span>`;
  }
  function snapshot(m){
    const log=acts(m||{}).filter(a=>a.tool==='lab');
    const votes=log.filter(a=>a.decision);
    const last=log.findLast(a=>a.doing);
    const live=m?.status==='streaming';
    const active=live?last?.doing:'';
    const now=Math.min(3,Number((last?.doing||'').split('.')[0])||votes.length+1);
    const r=Math.min(round||now,now);
    const prior=votes[r-2];
    let ideas=r===1?log.find(a=>a.candidates)?.candidates:votes[r-1]?.candidates;
    if(!ideas&&prior){
      ideas=prior.decision.keep.map(i=>prior.candidates[i-1]);
      if(ideas.length===1)ideas.push('Counterexample and fallback');
    }
    const setup=labSetup();
    const rows=(ideas||Array(setup.count+setup.proposals.length).fill('Awaiting assignment')).map((idea,i)=>{
      const id=i+1;
      const work=log.find(a=>a.stage===r+'.work.'+id);
      const review=log.find(a=>a.stage===r+'.review.'+id);
      const vote=votes[r-1]?.decision;
      const on=active===r+'.work.'+id||active===r+'.review.'+id;
      const status=vote?(vote.keep.includes(id)?'Kept':'Dropped'):on?(active.includes('review')?'Reviewing':'Investigating'):review?'Reviewed':work?'Reported':m&&!live?'Paused':'Waiting';
      return {id,idea,work,review,on,status,reason:vote?.reasons[i],model:review?.model||work?.model||(on?last.model:'')};
    });
    return {rows,r,now,live,stage:live?last?.arg||'Forming team':m?.status==='ok'?'Recommendation ready':m?'Paused':'Ready'};
  }
  function strip(m){
    message=m;
    const {rows,stage}=snapshot(m);
    return `<button type="button" class="agent-strip" data-agents aria-expanded="${opened}" aria-label="Subagents">
      <span><strong>Subagents</strong><small>${esc(stage)}</small></span>
      <span class="mini-line">${rows.map(x=>buddy(x.id,x.on)).join('')}</span>${icon('arrow')}</button>`;
  }
  function panel(){
    const {rows,r,now,stage}=snapshot(message);
    const x=rows.find(a=>a.id===selected)||rows.find(a=>a.on)||rows[0];
    if(!x)return '';
    function report(event){
      if(!event)return '';
      if(event.report)return event.report;
      const text=message?.content||'',heading='### '+event.arg+'\n';
      return text.includes(heading)?text.split(heading)[1].split('\n### ')[0].trim():'';
    }
    const section=(title,text)=>text?`<section><h3>${title}</h3><div class="body">${ResearchDesk.cite(md(text,false,true),message)}</div></section>`:'';
    return `<div class="agent-head"><h2>Subagents</h2><button type="button" class="round" data-agents-close aria-label="Close subagents">${icon('close')}</button></div>
      <p role="status">${esc(stage)}</p>
      <div class="agent-rounds">${Array.from({length:now},(_,i)=>`<button data-round="${i+1}" aria-pressed="${r===i+1}">Round ${i+1}</button>`).join('')}<button data-round="0" aria-pressed="${!round&&!selected}">Follow</button></div>
      <div class="agent-choices">${rows.map(a=>`<button data-pick-agent="${a.id}" aria-pressed="${a===x}">${buddy(a.id,a.on)}<span>Agent ${a.id}<small>${a.status}</small></span></button>`).join('')}</div>
      <div class="agent-body"><div class="code-caption">Agent ${x.id} · ${x.status} ${esc(x.model)}</div>
      ${section('Approach',x.idea)}
      ${x.on?`<p class="agent-intent">${x.status==='Reviewing'?'Comparing the reports and checking assumptions.':'Testing the approach and identifying its limits.'}</p>`:''}
      ${section('Findings',report(x.work))}${section('Peer review',report(x.review))}${section('Decision · '+x.status,x.reason)}
      </div>`;
  }
  function refresh(m){
    const target=$('agent-strip');
    if(target)target.innerHTML=strip(m);
    const drawer=$('agent-drawer');
    if(drawer&&opened){
      const y=drawer.scrollTop;
      drawer.innerHTML=panel();
      if(selected)drawer.scrollTop=y;
    }
  }
  function reset(){
    opened=false;round=selected=0;message=null;
    $('agent-drawer')?.remove();
  }
  document.addEventListener('click',e=>{
    const btn=e.target.closest('button');
    if(!btn)return;
    if(btn.hasAttribute('data-agents')){
      let drawer=$('agent-drawer');
      if(!drawer){
        drawer=document.createElement('dialog');drawer.id='agent-drawer';
        drawer.setAttribute('aria-label','Subagents');document.body.append(drawer);
        drawer.onclose=()=>{opened=false;round=selected=0;refresh(message)};
        drawer.onclick=ev=>{if(ev.target===drawer&&ev.clientX<drawer.getBoundingClientRect().left)drawer.close()};
      }
      opened=true;refresh(message);drawer.showModal();
    }else if(btn.hasAttribute('data-agents-close'))$('agent-drawer').close();
    else if(btn.dataset.round!=null&&opened){round=Number(btn.dataset.round);selected=0;refresh(message)}
    else if(btn.dataset.pickAgent&&opened){round=snapshot(message).r;selected=Number(btn.dataset.pickAgent);refresh(message)}
  });
  return {strip,refresh,reset};
})();
