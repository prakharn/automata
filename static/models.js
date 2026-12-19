'use strict';

async function openModelManager() {
  const call = (action, data={}) => POST('/api/model-manager/'+action,data);
  const size = bytes => bytes ? (bytes/2**30).toFixed(1)+' GiB' : '0 GiB';
  const link = (url,label) => `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(label)} ↗</a>`;
  showModal('modelmanager',modalHead('Model install manager')+
    '<div class="modal-body" id="modelmgr">Checking hardware…</div><div class="modal-actions"><button class="btn" data-act="routes">Back to routes</button></div>',{wide:true});
  const root=$('modelmgr');
  let info;
  try { info=await call('inventory'); }
  catch(e){root.textContent=e.message;return;}
  if(!root.isConnected)return;
  const {hw,engines}=info;
  let engine=engines[0], sequence=0, timer;
  root.innerHTML=`<div class="mm-info"><strong>${esc(hw.cpu)}</strong>
    <small>${esc(hw.system)} · ${hw.ram?size(hw.ram):'Unknown'} RAM · ${size(info.free)} disk free</small>
    ${hw.devices.map(g=>`<p>${esc(g.name)} · ${size(g.memory)} VRAM</p>`).join('')||'<p>GPU memory unavailable. Using system RAM estimates.</p>'}</div>
    <div><div class="mm-line">${engines.map((e,i)=>`<button class="mm-engine" data-engine="${i}"><strong>${esc(e.label)}</strong>
      <small>${i===0?'Recommended · ':''}${e.binary?'Detected':'Get runtime'}</small></button>`).join('')}</div>
      <p id="mm-reason"></p></div>
    <details><summary id="mm-count"></summary><div id="mm-local"></div></details>
    <div id="mm-job" role="status"></div>
    <form class="mm-line" id="mm-form"><input class="input" id="mm-query" maxlength="100" placeholder="Search Hugging Face" aria-label="Search Hugging Face">
    <select class="input" id="mm-mode" aria-label="Model preference"><option value="balanced">Larger models</option><option value="speed">Faster inference</option></select>
    <button class="btn hot">Search</button><button class="btn" type="button" id="mm-refresh">Refresh</button></form>
    <small>Public, single-file models from Hugging Face. Rankings use file size, quantization and estimated memory headroom. Context length and engine support affect fit. Hardware details stay on this PC.</small>
    <div id="mm-results" aria-live="polite"></div>`;
  const results=$('mm-results'), jobBox=$('mm-job');
  function localFiles(){
    const local=$('mm-local');
    $('mm-count').textContent='Local files · '+info.local.length;
    local.innerHTML=`<small>Downloads go to ${esc(info.folder)}. Start a model in a terminal, then add its route on port 8091. Review any engine prompts before proceeding.</small>`+
      info.local.map((f,i)=>`<article><strong>${esc(f.name)}</strong> · ${size(f.size)}
      <code>${esc(f.command)}</code><div class="mm-line"><button class="btn" data-copy="${i}">Copy launch command</button>
      <button class="btn" data-connect="${i}">Add route</button></div></article>`).join('');
    local.onclick=ev=>{
      const {copy,connect}=ev.target.dataset;
      if(copy!==undefined)copyText(info.local[copy].command).catch(fail);
      if(connect!==undefined){
        S.routeForm={kind:'openai'};
        openRouteForm();
        const form=$('routeform').elements;
        form.name.value=info.local[connect].name.slice(0,60);
        form.base_url.value='http://127.0.0.1:8091/v1';
        form.model.value='';
        $('modelhint').textContent='Once the server is ready, click List models to pick its advertised ID.';
      }
    };
  }
  function showJob(j){
    clearTimeout(timer);
    if(!root.isConnected||!j.digest)return;
    jobBox.innerHTML=`<strong>${esc(j.state)}</strong> · ${esc(j.name)}
      <progress max="${j.size}" value="${j.done}"></progress><div class="mm-line">${size(j.done)} / ${size(j.size)}
      ${j.state==='Installed'?'See Local files above.':`<button class="btn">${j.active?'Pause':'Resume / retry'}</button>`}</div>`;
    const button=jobBox.querySelector('button');
    if(button)button.onclick=async()=>{
      button.disabled=true;
      try{showJob(await call(j.active?'pause':'download',{digest:j.digest}));}
      catch(e){button.disabled=false;fail(e);}
    };
    if(j.active)timer=setTimeout(async()=>{
      if(!root.isConnected)return;
      try{
        const next=await call('status');
        if(!root.isConnected)return;
        showJob(next);
        if(next.state==='Installed'){
          info=await call('inventory');
          if(root.isConnected){localFiles();root.querySelector('details').open=true;search();}
        }
      }catch(e){fail(e);}
    },1200);
  }
  async function search(refresh=false){
    const seq=++sequence;
    root.querySelectorAll('[data-engine]').forEach(b=>b.setAttribute('aria-pressed',engines[b.dataset.engine]===engine));
    $('mm-reason').innerHTML=esc(engine.reason)+' '+link(engine.url,engine.binary?'Releases':'Install '+engine.label);
    results.textContent='Checking current releases and file sizes…';
    try{
      const data=await call('search',{engine:engine.key,query:$('mm-query').value.trim(),mode:$('mm-mode').value,refresh});
      if(seq!==sequence||!root.isConnected)return;
      const top=data.items.find(f=>f.fits&&f.space&&engine.compatible);
      results.innerHTML=`<small>${data.stale?'Offline · cached':'Catalog'} · ${new Date(data.updated*1000).toLocaleString()} · refreshes hourly on use</small>`;
      if(!data.items.length)results.insertAdjacentHTML('beforeend','<p>No verified single-file matches. Try another search or engine.</p>');
      else if(!top)results.insertAdjacentHTML('beforeend','<p>No confident fit. Try llama.cpp or search for a smaller model.</p>');
      for(const f of data.items){
        const el=document.createElement('article');
        const local=info.local.some(x=>x.name===f.name.split('/').pop()&&x.size===f.size);
        el.innerHTML=`<div class="mm-line"><strong>${esc(f.name)}</strong><b>${size(f.size)}</b></div>
          ${link('https://huggingface.co/'+f.repo,f.repo)}
          <small>${f===top?'Recommended · ':''}${f.fits?f.tier:'Memory fit uncertain'} · ${esc(f.license)} · ${f.downloads.toLocaleString()} repo downloads</small>
          <button class="btn ${f===top?'hot':''}" ${local||!f.space?'disabled':''}>${local?'Found locally':f.space?(f.partial?'Resume · '+size(f.partial)+' saved':'Download'):'Not enough disk space'}</button>`;
        el.querySelector('button').onclick=async()=>{
          if(!confirm('Download '+f.repo+'/'+f.name+' ('+size(f.size)+') to '+info.folder+'?\n\nCheck the publisher, license and runtime compatibility on the model card before continuing.'))return;
          try{showJob(await call('download',{digest:f.digest}));jobBox.scrollIntoView({block:'nearest'});}
          catch(e){fail(e);}
        };
        results.append(el);
      }
    }catch(e){if(seq===sequence)results.textContent=e.message;}
  }
  root.querySelectorAll('[data-engine]').forEach(b=>b.onclick=()=>{engine=engines[b.dataset.engine];search();});
  $('mm-form').onsubmit=ev=>{ev.preventDefault();search();};
  $('mm-mode').onchange=()=>search();
  $('mm-refresh').onclick=()=>search(true);
  localFiles();
  showJob(info.job);
  search();
}
