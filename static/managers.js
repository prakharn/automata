'use strict';
const Managers = (() => {
  const builtins = [
    ['library','Library','PDF suite, Gmail, Google Drive and Classroom'],
    ['hold','Hold Tray','Save selections and pin messages'],
    ['clean','Clean draft','Trim trailing spaces and extra blank lines'],
    ['json','Format JSON','Validate and indent a JSON draft'],
    ['quote','Quote draft','Format every line as a Markdown quotation']
  ];
  const enabled = key => localStorage.getItem('automata.addon.'+key)!=='off';
  const setVisibility = () => {
    for(const key of ['library','hold'])document.body.classList.toggle('without-'+key,!enabled(key));
  };
  setVisibility();
  const button=(action,label,id='')=>`<button type="button" class="btn flat" data-manage="${action}" data-key="${esc(id)}">${esc(label)}</button>`;
  const entries=()=>S.settings.extensions||[];
  function tab(kind){
    const skill=kind==='skill', label=skill?'skill':'add-on';
    const items=entries().filter(x=>x.kind===kind);
    return `<h3 class="section-title">${skill?'Skill':'Add-on'} manager</h3>
      <p class="muted">${skill?'Use @name in a PC chat or set keyword triggers. Up to three enabled skills apply per turn, with explicit mentions first. Only the first 2,000 characters are checked.':'Manage built-in tools in this browser and install draft templates on this PC. Use the tools button beside the composer to apply an action before sending.'}</p>
      ${skill?'':builtins.map(([id,name,desc])=>`<label class="manager-item switch"><input type="checkbox" data-builtin="${id}" ${enabled(id)?'checked':''}><span>${name}<small>${desc}</small></span></label>`).join('')}
      <div class="manager-actions">${button('new','New '+label)}${button('import',skill?'Import SKILL.md or JSON':'Import JSON')}
      <input hidden id="manager-import" type="file" accept="${skill?'.md,':''}.json"></div>
      <div id="manager-editor"></div>
      ${items.length?`<input id="manager-search" class="input" type="search" placeholder="Search installed ${label}s" aria-label="Filter installed items">`:''}
      ${items.map(x=>`<article class="manager-item" data-entry="${x.id}"><strong>${skill?'@':''}${esc(x.name)}</strong> · ${x.enabled?'Enabled':'Disabled'}
        <small>${esc(x.description)} ${skill?esc(x.keywords||'Manual only')+' · '+(x.cloud?'All routes':'Trusted local only'):''}</small>
        <div class="manager-actions">${button('toggle',x.enabled?'Disable':'Enable',x.id)}${button('edit','Edit',x.id)}${button('export','Export',x.id)}${button('delete','Remove',x.id)}</div></article>`).join('')}
      ${skill?'':connectors()}`;
  }
  function connectors(){
    const rows=S.settings.connectors;
    if(!rows)return '';
    const flag=(x,key,label)=>`<label class="switch"><input type="checkbox" data-connector-flag="${key}" data-key="${esc(x.id)}" ${x[key]?'checked':''}>${label}</label>`;
    return `<h3 class="section-title">Connectors</h3>
      <p class="muted">Connect a program that speaks MCP (Model Context Protocol) and its tools become available in PC chats. It runs on this PC as your user, so add only programs you trust. Your guardrail mode applies. Stay local, Code and phone chats can't use connectors.</p>
      ${rows.map(x=>`<article class="manager-item"><strong>${esc(x.name)}</strong> · ${plural(x.tools.length,'tool')}
        <small><code>${esc(masked(x.command))}</code></small>
        <details><summary>Tools</summary>${x.tools.map(t=>`<small><code>${esc(t.name)}</code> ${esc(t.description)}${t.read_only?' · Read only':''}</small>`).join('')}</details>
        ${flag(x,'enabled','Enabled')}
        ${flag(x,'cloud','Allow on cloud and untrusted routes · tool results go to that provider')}
        <div class="manager-actions">${button('connector-refresh','Refresh tools',x.id)}${button('connector-delete','Remove',x.id)}</div></article>`).join('')}
      <form id="market-form" class="manager-item">
        <label class="field">Find one in the MCP Registry<input class="input" type="search" name="query" required minlength="2" maxlength="60" placeholder="notion, arxiv, calendar"></label>
        <div class="manager-actions"><button class="btn">Search</button><span id="market-note" class="muted" role="status"></span></div></form>
      <div id="market-results"></div>
      <form id="connector-form" class="manager-item">
        <strong>Or enter a command yourself</strong>
        <label class="field">Name<input class="input" name="name" required maxlength="24" pattern="[A-Za-z0-9][A-Za-z0-9_\\-]*" placeholder="college"></label>
        <label class="field">Command<input class="input" name="command" required maxlength="1000" spellcheck="false" placeholder="python3 ~/my-connector/server.py"></label>
        <div class="manager-actions"><button class="btn hot">Connect</button><span id="connector-note" class="muted" role="status"></span></div></form>`;
  }
  // Values passed with `env NAME=value` are often keys, so lists show only their names.
  const masked=c=>c.replace(/^env((?:\s+[A-Za-z_]\w*=(?:'[^']*'|"[^"]*"|[^\s'"])*)+)/,(all,vars)=>
    'env'+vars.replace(/(\s+[A-Za-z_]\w*=)(?:'[^']*'|"[^"]*"|[^\s'"])*/g,'$1•••'));
  const quoted=s=>/^[\w@%+=:,.\/-]+$/.test(s)?s:/^Win/.test(navigator.platform)?`"${s}"`:`'${s.replace(/'/g,`'"'"'`)}'`;
  let found=[];
  function marketItem(x,i){
    return `<article class="manager-item" data-market="${i}"><strong>${esc(x.title)}</strong> · ${esc(x.publisher)}
      <small>${esc(x.description)}</small>
      <small><code>${esc(x.package)}</code> ${esc(x.version)} from ${esc(x.site)}${x.source?` · <a href="${esc(x.source)}" target="_blank" rel="noopener noreferrer">Source code</a>`:''}</small>
      ${x.missing?`<small>Needs ${esc(x.missing)}, which isn't installed on this PC.</small>`:`<div class="manager-actions">${button('market-setup','Set up',i)}</div>`}</article>`;
  }
  async function findConnectors(form){
    const note=$('market-note'),box=$('market-results'),go=form.querySelector('button');
    go.disabled=true;note.textContent='Searching…';box.replaceChildren();
    try{
      const {items,other,more}=await POST('/api/marketplace',{query:form.elements.query.value});
      if(!box.isConnected)return;
      found=items;
      note.textContent=items.length?'':'Nothing found that Automata can run.';
      box.innerHTML=(items.length?'<p class="muted">Anyone can publish here, and a listing isn\'t a safety check. The registry confirms the publisher shown, not what the program does.</p>':'')
        +items.map(marketItem).join('')
        +(other?`<p class="muted">${plural(other,'more match','more matches')} left out: online-only services, or programs that need setup Automata can't do.</p>`:'')
        +(more?'<p class="muted">There may be more. Add a word to narrow the search.</p>':'');
    }catch(e){note.textContent='';throw e;}
    finally{go.disabled=false;}
  }
  function setUp(i){
    const x=found[i],card=modal.querySelector(`[data-market="${i}"]`);
    $('market-setup')?.remove();
    const field=(n,k)=>`<label class="field">${esc(n.label)}${n.required?'':' (optional)'}<input class="input" name="in${k}" ${n.required?'required':''} type="${n.secret?'password':'text'}" autocomplete="off" spellcheck="false" maxlength="600" placeholder="${esc(n.hint)}"><small>${esc(n.description)}</small></label>`;
    const rows=x.inputs.map((n,k)=>[n,field(n,k)]),optional=rows.filter(([n])=>!n.required);
    card.insertAdjacentHTML('beforeend',`<form id="market-setup" data-key="${i}">
      <label class="field">Name<input class="input" name="name" required maxlength="24" pattern="[A-Za-z0-9][A-Za-z0-9_\\-]*" value="${esc(x.short)}"></label>
      ${rows.filter(([n])=>n.required).map(r=>r[1]).join('')}
      ${optional.length?`<details><summary>${plural(optional.length,'optional setting')}</summary>${optional.map(r=>r[1]).join('')}</details>`:''}
      <small>Connect downloads this program and runs it as your user, with access to your files:<br><code id="market-command"></code></small>
      ${x.inputs.some(n=>n.kind==='env')?'<small>Values you enter are saved unencrypted in Automata\'s data folder.</small>':''}
      <div class="manager-actions"><button class="btn hot">Connect</button>${button('market-cancel','Cancel')}<span id="market-status" class="muted" role="status"></span></div></form>`);
    const form=$('market-setup');
    const preview=()=>{$('market-command').textContent=masked(command(form));};
    form.oninput=preview;
    preview();
    form.elements.name.focus();
  }
  function command(form){
    const x=found[form.dataset.key],value=k=>form.elements['in'+k].value.trim();
    const vars=x.inputs.flatMap((n,k)=>n.kind==='env'&&value(k)?[n.label+'='+quoted(value(k))]:[]);
    return [...(vars.length?['env',...vars]:[]),...x.parts.map(p=>typeof p==='number'?quoted(value(p)):quoted(p))].join(' ');
  }
  async function connect(payload,note='',status=$('connector-note')){
    if(status)status.textContent=note;
    try{
      const {items}=await POST('/api/connectors',payload);
      if(S.settings)S.settings.connectors=items;
      if(S.dialog==='settings'&&S.settingsTab==='addons')renderSettings();
    }finally{if(status)status.textContent='';}
  }
  function editor(x={}){
    const skill=S.settingsTab==='skills';
    const box=$('manager-editor');
    box.innerHTML=`<form id="extension-form" class="manager-item" data-key="${esc(x.id)}">
      <label class="field">Name<input class="input" name="name" required maxlength="64" value="${esc(x.name)}" placeholder="${skill?'first-principles':'review-draft'}"></label>
      <label class="field">Description<input class="input" name="description" maxlength="320" value="${esc(x.description)}"></label>
      ${skill?`<label class="field">Optional triggers, separated by commas<input name="keywords" class="input" maxlength="240" value="${esc(x.keywords)}" placeholder="explain, derive"></label>`:''}
      <label class="field">${skill?'Instructions':'Template · include {{draft}} once'}<textarea name="body" class="input" required rows="7" maxlength="8000" placeholder="${skill?'Start with definitions and explain each step.':'Give feedback on the following draft: {{draft}}'}">${esc(x.body)}</textarea></label>
      ${skill?`<label class="switch"><input name="cloud" type="checkbox" ${x.cloud?'checked':''}>Allow instructions on cloud and untrusted routes</label>`:''}
      <label class="switch"><input name="enabled" type="checkbox" ${x.enabled?'checked':''}>Enabled</label>
      <div class="manager-actions"><button class="btn hot">Save</button>${button('cancel','Cancel')}</div></form>`;
    box.querySelector('input').focus();
  }
  async function change(payload){
    const {items}=await POST('/api/extensions',payload);
    if(S.settings)S.settings.extensions=items;
    if(S.dialog==='settings'&&['skills','addons'].includes(S.settingsTab))renderSettings();
  }
  function importText(text,file,kind){
    if(file.endsWith('.json')){
      const x=JSON.parse(text);
      if(x.kind!==kind)throw Error('Choose a matching Automata export.');
      return x;
    }
    if(kind!=='skill')throw Error('Choose an add-on JSON file.');
    const head=text.match(/^---\r?\n([\s\S]*?)\r?\n---(?:\r?\n|$)/);
    const field=k=>head?.[1].split(/\r?\n/).find(s=>s.startsWith(k+':'))?.slice(k.length+1).trim().replace(/^["']|["']$/g,'');
    return {name:field('name')||file.replace(/\.md$/i,''),description:field('description')||'',body:text.slice(head?.[0].length||0)};
  }
  document.addEventListener('change',async e=>{
    const t=e.target;
    if(t.dataset.connectorFlag){
      const value=t.checked;
      connect({action:t.dataset.connectorFlag,id:t.dataset.key,value}).catch(err=>{t.checked=!value;fail(err);});
      return;
    }
    if(t.dataset.builtin){
      if(t.dataset.builtin==='hold'&&!t.checked&&!Tray.close()){t.checked=true;return;}
      localStorage.setItem('automata.addon.'+t.dataset.builtin,t.checked?'on':'off');
      setVisibility();
    }
    if(t.id==='manager-import'&&t.files.length){
      try{
        const file=t.files[0],kind=S.settingsTab==='skills'?'skill':'addon';
        if(file.size>64000)throw Error('Choose a file under 64 KB.');
        const x=importText(await file.text(),file.name,kind);
        if(typeof x.body!=='string'||x.body.length>8000)throw Error('Use up to 8,000 characters of instructions or template text.');
        if(t.isConnected)editor({...x,id:'',enabled:false,cloud:false});
      }catch(err){fail(err);}
      t.value='';
    }
  });
  document.addEventListener('submit',e=>{
    const f=e.target;
    if(f.id==='market-form'){
      e.preventDefault();
      findConnectors(f).catch(fail);
      return;
    }
    if(f.id==='market-setup'){
      e.preventDefault();
      const go=f.querySelector('.hot');
      go.disabled=true;
      connect({action:'add',name:f.elements.name.value,command:command(f)},'Downloading and starting. This can take a minute…',$('market-status'))
        .then(()=>toast('Connected.')).catch(fail).finally(()=>{go.disabled=false;});
      return;
    }
    if(f.id==='connector-form'){
      e.preventDefault();
      const go=f.querySelector('.hot');
      go.disabled=true;
      connect({...Object.fromEntries(new FormData(f)),action:'add'},'Starting the program…').then(()=>toast('Connected.')).catch(fail).finally(()=>{go.disabled=false;});
      return;
    }
    if(f.id!=='extension-form')return;
    e.preventDefault();
    const fields=Object.fromEntries(new FormData(f));
    change({...fields,action:'save',kind:S.settingsTab==='skills'?'skill':'addon',id:f.dataset.key,
      enabled:!!fields.enabled,cloud:!!fields.cloud}).catch(fail);
  });
  document.addEventListener('input',e=>{
    if(e.target.id==='manager-search'){
      const q=e.target.value.toLowerCase();
      for(const el of modal.querySelectorAll('[data-entry]'))el.hidden=!el.textContent.toLowerCase().includes(q);
    }
    if(['memory-search','memory-filter'].includes(e.target.id))filterMemory();
  });
  function filterMemory(){
    const q=$('memory-search').value.toLowerCase(), mode=$('memory-filter').value;
    let count=0;
    for(const el of modal.querySelectorAll('[data-mid]')){
      const m=S.settings.memory.items.find(x=>x.id===el.dataset.mid);
      if(!m)continue;
      el.hidden=!((m.topic+' '+m.value).toLowerCase().includes(q)&&
        (mode==='all'||mode===m.state||(mode==='private'&&m.protected)||(mode==='learned'&&m.source)||(mode==='manual'&&!m.source)));
      if(!el.hidden)count++;
    }
    $('memory-count').textContent=count+' matching';
  }
  async function tools(){
    const {items}=await POST('/api/extensions',{action:'list'});
    if(!$('composer'))return;
    const actions=[
      ...builtins.slice(2).filter(([key])=>enabled(key)).map(([key,name,desc])=>({name,desc,key})),
      ...items.filter(x=>x.enabled).map(x=>({...x,desc:x.description}))
    ];
    showModal('drafttools',modalHead('Skills & add-ons')+`<div class="modal-body"><div class="pick-list">
      ${actions.map((x,i)=>`<button data-tool-index="${i}"><span class="grow"><strong>${x.kind==='skill'?'@':''}${esc(x.name)}</strong><small>${esc(x.desc)}${x.kind==='skill'&&!x.cloud?' · Trusted local only':''}</small></span></button>`).join('')}</div>
      ${button('skills','Manage skills')}${button('addons','Manage add-ons')}</div>`);
    for(const el of modal.querySelectorAll('[data-tool-index]'))el.onclick=()=>{
      const input=$('composer');
      if(!input)return;
      const x=actions[el.dataset.toolIndex],text=input.value;
      let next;
      try{
        if(x.key==='json')next=JSON.stringify(JSON.parse(text),null,2);
        else if(x.key==='clean')next=text.replace(/[ \t]+$/gm,'').replace(/\n{3,}/g,'\n\n').trim();
        else if(x.key==='quote')next=text.replace(/^/gm,'> ');
        else if(x.kind==='skill')next='@'+x.name+' '+text;
        else next=x.body.replace('{{draft}}',()=>text);
      }catch(err){fail(err);return;}
      closeModal();
      input.focus();
      input.setRangeText(next,0,text.length,'end');
      input.dispatchEvent(new Event('input',{bubbles:true}));
    };
  }
  document.addEventListener('click',async e=>{
    const b=e.target.closest('[data-manage]');
    if(!b)return;
    const {manage:action,key:id}=b.dataset;
    try{
      if(action==='tools')return await tools();
      if(['skills','addons'].includes(action))return openSettings(action);
      if(action==='flag'){
        const q=$('memory-search').value,mode=$('memory-filter').value;
        await changeMemory({action,id,state:b.dataset.flag});
        if($('memory-search')){$('memory-search').value=q;$('memory-filter').value=mode;filterMemory();}
        return;
      }
      if(action==='connector-refresh'){await connect({action:'refresh',id},'Reading tools…');toast('Tools refreshed.');return;}
      if(action==='connector-delete'){if(confirm('Remove this connector?'))await connect({action:'delete',id});return;}
      if(action==='market-setup'){setUp(+id);return;}
      if(action==='market-cancel'){$('market-setup').remove();return;}
      const x=entries().find(i=>i.id===id);
      if(action==='new')editor({enabled:true});
      if(action==='cancel')$('manager-editor').replaceChildren();
      if(action==='import')$('manager-import').click();
      if(action==='edit')editor(x);
      if(action==='export')downloadChat(x.name+'.json',JSON.stringify({...x,id:undefined},null,2),'application/json');
      if(action==='toggle'||(action==='delete'&&confirm('Remove '+x.name+'?')))await change({action,id});
    }catch(err){fail(err);}
  });
  return {tab,enabled};
})();
