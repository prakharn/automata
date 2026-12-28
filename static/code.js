'use strict';
const CodeMode=(()=>{
  const commands=[
    ['goal','Work until a goal is reached'],['plan','Investigate and make a checklist'],
    ['build','Implement the plan or a new request'],['review','Review code without editing'],
    ['map','Explore dependencies'],['test','Run project tests'],['diff','Show changes and command output'],
    ['new','Start a new task'],['project','Connect a folder'],['stop','Stop the current run'],
    ['model','Choose a model'],['permissions','Configure tools and commands'],
    ['compact','Compact, and say what must stay'],['help','List commands']
  ];
  // Ordinary chats have the same commands. Those about a project's files use the connected one.
  const chatCommands=[
    ['goal','Work until a goal is reached'],['plan','Plan first, without changing anything'],
    ['build','Carry out the plan'],['review','Check the work for mistakes'],
    ['persona','Choose who answers'],['council','Ask several personas at once'],
    ['use','Work through a website for you'],['map','Explore the connected project'],
    ['test','Run project tests in Code'],['diff','Show commands run and files made'],
    ['new','Start a new chat'],['project','Connect a project in Code'],['stop','Stop the current reply'],
    ['model','Choose a model'],['permissions','Choose tools and permissions'],
    ['compact','Compact, and say what must stay'],['help','List commands']
  ];
  const onHost=new Set(['use','project','permissions']), withCode=new Set(['map','test','diff']);
  const listed=()=>S.coding?commands:S.labPage?[]:chatCommands.filter(([name])=>
    S.away?['goal','new','stop','model','help'].includes(name)
      :S.state.on_pc||!onHost.has(name)&&(modesOn()||!withCode.has(name)));
  const project=()=>S.state.code || {};
  const task=()=>project().tasks?.[S.chatId];
  const key=()=>S.chatId || project().folder || '';
  const modes=new Map();
  const planning=()=>modes.get(key()) ?? store.get('plan.'+key(),false);
  function mode(value) {
    modes.set(key(),value);
    store.set('plan.'+key(),value);
    const el=$('code-mode');
    if(el)el.value=value?'plan':'build';
  }
  const button=(action,title,mark='')=>`<button type="button" data-code="${action}">${mark?icon(mark):''}${esc(title)}</button>`;
  function modalForm(title,body,ok,save){
    showModal('code',modalHead(title)+`<form id="code-form"><div class="modal-body">${body}</div>
      <div class="modal-actions"><button type="button" class="btn flat" data-act="close">Cancel</button>
      <button class="btn hot">${ok}</button></div></form>`);
    $('code-form').onsubmit=async e=>{
      e.preventDefault();
      const submit=e.currentTarget.querySelector('.hot');
      submit.disabled=true;
      try{await save()}catch(error){fail(error)}finally{submit.disabled=false}
    };
  }
  async function connect(){
    if(!S.state.on_pc){
      showModal('code',`${modalHead('Connect project')}<div class="modal-body"><p>Connect a project and choose its tools on the PC, in Code or Tools &amp; context. Its tasks then show up here.</p></div>`);
      return;
    }
    const settings=await GET('/api/settings'),cfg=settings.workspace;
    modalForm('Connect project',`<label class="field">Project folder<input autofocus required id="code-folder" class="input" placeholder="/home/user/my-project" value="${esc(cfg.folder)}"></label>
      <label class="field">File access<select id="code-access" class="input">
      <option value="read">Read only</option><option value="write" ${cfg.files!=='read'?'selected':''}>Read, create and edit</option></select></label>
      <label class="switch"><input id="code-verify" type="checkbox" ${cfg.verify?'checked':''}>Test changes and repair failures</label>
      <label class="field">Project test command<input class="input" id="code-tests" placeholder="Detect automatically" value="${esc(cfg.test_command)}"></label>
      <p>Project tests run as your user, independently of the shell tool. This folder and its file access are shared with Workspace. ${cfg.computer?'Computer-wide file access is enabled.':''} File contents and test output go to the selected model.</p>
      <p>${cfg.guard==='locked'?'Tools are locked. Unlock them in Tools & context to connect.':cfg.guard==='auto'?(cfg.review_edits?'Code asks before edits. Other actions run automatically.':'Guardrails are off. Edits and checks run automatically.'):cfg.guard==='readonly'?'The read-only guardrail blocks changes.':'Automata will ask before each tool call.'}</p>
      ${cfg.shell?`<p>${cfg.commands.trim()&&!cfg.terminal?'Listed commands':'Any command'} can run as your user and change files outside this folder.</p>${cfg.terminal?'':`<pre>${esc(cfg.commands)}</pre>`}`:''}
      <button type="button" class="textlink" data-act="context">Tools &amp; context</button>`, 'Connect', async()=>{
        if(cfg.guard==='locked')return openSettings('workspace');
        const folder=$('code-folder').value.trim(),files=$('code-access').value;
        const verify=$('code-verify').checked, test_command=$('code-tests').value.trim();
        const saved=await PUT('/api/workspace',{...cfg,folder,files,verify,test_command});
        closeModal();
        await loadState();
        if(saved.folder!==cfg.folder||!task())go('#/code');else render({keepScroll:true});
      });
    $('code-folder').addEventListener('input',()=>{
      if($('code-folder').value.trim()!==cfg.folder && $('code-tests').value===cfg.test_command) $('code-tests').value='';
    });
  }
  function controls(){
    if(!S.coding)return '<div id="slash-list" hidden></div>';
    return `<select id="code-mode" aria-label="Agent mode"><option value="build">Build</option><option value="plan" ${planning()?'selected':''}>Plan</option></select>
      <div id="slash-list" hidden></div>`;
  }
  function view(){
    const p=project(),t=task(),name=p.folder?.split(/[\\/]/).filter(Boolean).at(-1)||p.folder;
    const tasks=S.state.chats.filter(c=>p.tasks?.[c.id]);
    const steps=t?.steps||[], done=steps.filter(s=>s.done).length;
    const empty=!S.data?.messages.length;
    const linked=p.folder && (!S.chatId||t);
    const read=p.files!=='write'||p.guard==='readonly';
    return `<div class="code-layout">
      <aside class="code-tasks"><div class="code-caption">Project</div>
        <button class="code-project" data-code="project" title="${esc(p.folder||'Connect a folder')}">${icon('folder')}<strong>${esc(name||'Connect project')}</strong>${icon('down')}</button>
        <button type="button" class="sheet-btn" data-act="sheet" data-sheet="code" aria-expanded="${S.sheet==='code'}">${icon('layers')}Goal &amp; plan${steps.length?` <span>${done}/${steps.length}</span>`:''}</button>
        <div class="code-access">${button('access',p.folder?(p.computer?'All files · ':'')+(read?'Read only':p.guard==='auto'&&!p.review_edits?'Auto edits':'Review edits')+' · '+(p.shell&&p.guard!=='readonly'&&!S.data?.chat.stay_local?'Shell enabled':'Shell off'):'Tools & context','lock')}</div>
        ${p.folder?`<div class="code-access">${button('map','Project map','layers')}</div>`:''}
        <div class="code-caption">Tasks ${button('new','New task','plus')}</div>
        <nav>${tasks.map(c=>`<a href="#/code/${c.id}" ${S.chatId===c.id?'aria-current="page"':''}>${icon(S.state.generating.includes(c.id)?'spark':'chats')}<span>${esc(c.title)}</span></a>`).join('')||'<p>Tasks for this project will appear here.</p>'}</nav>
      </aside>
      <section class="code-main" id="content">
        ${empty?`<div class="code-intro">
          <button class="code-sculpture" aria-label="Expand core"><canvas id="core"></canvas></button>
          <div class="code-caption">Automata &nbsp; / &nbsp; Code</div>
          <h1>What should we build?</h1></div>`:`<div class="code-title"><h1>${esc(S.data.chat.title)}</h1>${button('diff','Changes','layers')}<button class="round" data-act="chatopts" aria-label="Chat options">${icon('more')}</button></div>`}
        ${!linked?`<div class="code-connect">${button('project',S.chatId?'Reconnect the original project':'Connect project','folder')}<p>Choose a local folder to start working with your model.</p></div>`:''}
        ${!empty?transcript():''}
        ${linked?composer(S.data?.chat||null):''}
        ${empty&&linked?`<div class="code-ideas">${button('suggest-plan','Plan a feature','layers')}${button('suggest-review','Review code','search')}${button('suggest-test','Run tests','check')}</div>`:''}
      </section>
      <aside class="code-progress${S.sheet==='code'?' open':''}" aria-label="Goal and plan">
        <div class="sheet-head"><strong>Goal &amp; plan</strong><button type="button" class="round" data-act="sheet" data-sheet="code" aria-label="Close">${icon('close')}</button></div>
        <div class="code-caption">Goal ${button('goal',t?.goal?'Edit':'Set goal','plus')}</div>
        <p class="code-goal">${esc(t?.goal||'Set a goal, and the model works until it is reached.')}</p>
        <div class="code-caption">Plan ${steps.length?`<span>${done} / ${steps.length}</span>`:''}</div>
        ${steps.map((s,i)=>`<label><input type="checkbox" data-step="${i}" ${s.done?'checked':''}><span>${esc(s.text)}</span></label>`).join('')}
        <div class="code-row">${button('steps',steps.length?'Edit plan':'Add steps')}${steps.length?button('build','Build plan','arrow'):button('plan','Ask for plan','spark')}</div>
        <div class="code-caption">Verification</div>
        ${button('access',p.verify?'Auto checks on':'Auto checks off','check')}
        <div id="code-checklist" aria-live="polite">${verificationList(acts(S.data?.messages.findLast(m=>m.role==='assistant')||{}))}</div>
        <div class="code-caption">Run history</div>
        ${button('diff','Changes & checks','layers')}
        ${t?`<div class="code-caption">Stats</div>${Stats.panel('compact')}`:''}
      </aside>${S.sheet==='code'?'<button type="button" class="sheet-scrim" data-act="sheet" data-sheet="code" aria-label="Close"></button>':''}</div>`;
  }
  async function update(data){
    if(!S.chatId){
      if(!project().folder)return connect();
      const r=await POST('/api/chats',{project:project().folder,title:(data.goal||data.steps?.[0]?.text||'New task').slice(0,100),profile_id:S.newRoute||undefined,model:S.newModel||undefined,...(data.goal?{goal:data.goal}:{})});
      if(data.steps)await PATCH('/api/code/'+r.chat.id,data);
      const draft=draftKey();
      Workspace.move(draft,r.chat.id);
      S.drafts[r.chat.id]=S.drafts[draft]||'';
      delete S.drafts[draft];saveDrafts();
      await loadState();
      go('#/code/'+r.chat.id);
    }else{
      await PATCH('/api/code/'+S.chatId,data);
      await loadState();render({keepScroll:true});
    }
  }
  function edit(which){
    if(!project().folder || (S.chatId&&!task()))return connect();
    const goal=which==='goal',t=task();
    const value=goal?t?.goal?.replace(/^Reached: /,''):t?.steps.map(s=>(s.done?'[x] ':'')+s.text).join('\n');
    modalForm(goal?'Task goal':'Edit plan',`<label class="field">${goal?'The model works until this is reached. Say how to tell, such as “all tests pass”. Clear it to remove the goal.':'One step per line. Start finished steps with [x].'}
      <textarea class="input" id="task-text" autofocus rows="${goal?4:9}" maxlength="${goal?2000:15000}">${esc(value||'')}</textarea></label>`,goal?'Save and start':'Save',async()=>{
      const text=$('task-text').value.trim();
      if(goal&&text){closeModal();mode(false);return startGoal(text)}
      await update(goal?{goal:text}:{steps:text.split('\n').map(x=>x.trim()).filter(Boolean).map(x=>({done:/^\[x\]/i.test(x),text:x.replace(/^\[[x ]\]\s*/i,'')}))});
      closeModal();
    });
  }
  // A chat's goal is the first line of its notepad, which every reply reads and the user can edit.
  const GOAL=/^Goal: ([^\n]*)\n*/;
  async function setGoal(text){
    text=text.replace(/\s+/g,' ').trim().slice(0,2000);
    if(!S.chatId){
      if(!text)return;
      if(S.away)return toast('Send a message first, then set a goal for that chat.');
      const {chat}=await POST('/api/chats',{title:text.slice(0,90),profile_id:S.newRoute||S.state.default_profile||undefined,model:S.newModel||undefined,persona_id:S.newPersona||undefined});
      S.newPersona=null;
      await PUT('/api/chats/'+chat.id+'/note',{body:'Goal: '+text,version:0});
      const draft=draftKey();
      Workspace.move(draft,chat.id);
      moveModes(draft,chat.id);
      S.drafts[draft]='';saveDrafts();
      await loadState();
      go(chatHash(chat.id,'transcript'));
    }else{
      const rest=(S.notes[S.chatId]?.value||'').replace(GOAL,'');
      const value=text?'Goal: '+text+(rest?'\n\n'+rest:''):rest;
      noteInput(value);
      if($('notetext'))$('notetext').value=value;
      await saveNote(S.chatId);
    }
    toast(text?'Goal saved at the top of this chat’s notepad.':'Goal cleared.');
  }
  // Sends the goal like a typed message, which saves it and starts the work. The user's draft stays.
  async function startGoal(text){
    const box=$('composer'), draft=box?.value||'';
    if(!box)return S.coding?update({goal:text}):setGoal(text);
    text=text.replace(/\s+/g,' ').trim();
    fill('/goal '+text);
    await send();
    if(draft&&$('composer')&&!$('composer').value)fill(draft);
  }
  function chatGoal(){
    const now=(S.chatId&&S.notes[S.chatId]?.value||'').match(GOAL)?.[1]||'';
    modalForm('Chat goal',`<label class="field">The model works until this is reached. Say how to tell, such as “five sources agree”. It is kept at the top of this chat’s notepad. Clear it to remove the goal.
      <textarea class="input" id="task-text" autofocus rows="4" maxlength="2000">${esc(now)}</textarea></label>`,'Save and start',async()=>{
      const text=$('task-text').value;
      closeModal();
      await(text.trim()&&!S.away?startGoal(text):setGoal(text));
    });
  }
  function diffHTML(value){
    return value.split('\n').map(line=>`<span class="${line.startsWith('+')?'added':line.startsWith('-')?'removed':''}">${esc(line)}</span>`).join('\n');
  }
  // The project map as a knowledge graph: one level at a time, with links drawn between the parts,
  // a side panel for the selected part, and questions answered from the map by the user's model.
  async function projectMap(){
    if(!project().folder)return connect();
    showModal('code',modalHead('Project map')+'<div class="modal-body cmap" id="cmap">Reading project…</div>',{wide:true});
    modal.classList.add('mapview');
    const el=$('cmap');
    let graph;
    try{graph=await GET('/api/code/map')}catch(e){el.textContent=e.message;return}
    if(!el.isConnected)return;
    const {nodes,edges,skipped,limited,files}=graph;
    const children=new Map(), incoming=new Map(), outgoing=new Map();
    function group(map,key){
      if(!map.has(key))map.set(key,new Set());
      return map.get(key);
    }
    function chain(i){
      const list=[];
      for(;i>=0;i=nodes[i].parent)list.unshift(i);
      return list;
    }
    const chains=nodes.map((n,i)=>chain(i));
    nodes.forEach((n,i)=>group(children,n.parent).add(i));
    // Collapse cross-boundary edges at every ancestor, down to the common parent.
    function connectEdge(map,a,b,kind){
      const left=chains[a],right=chains[b];
      let k=0;
      while(k<Math.min(left.length,right.length)&&left[k]===right[k])k++;
      for(let j=k;j<left.length;j++){
        const target=right[Math.min(j,right.length-1)];
        if(!map.has(left[j]))map.set(left[j],new Map());
        group(map.get(left[j]),target).add(kind);
      }
    }
    for(const [a,b,kind] of edges){
      connectEdge(outgoing,a,b,kind);
      connectEdge(incoming,b,a,kind);
    }
    // Paths as the server writes them for the model: folder/file.py:Class.method
    const paths=[];
    nodes.forEach((n,i)=>{
      if(n.parent<0)return paths.push(n.name);
      const kind=nodes[n.parent].kind;
      paths.push(paths[n.parent]+(kind==='folder'?'/':kind==='file'?':':'.')+n.name);
    });
    const byPath=new Map(paths.map((p,i)=>[p,i]));
    const label=i=>i<0?'Project':nodes[i].name;
    const kindOf=i=>i<0?'project':nodes[i].kind;
    const glyph={project:'layers',folder:'folder',file:'note',class:'layers',function:'dot'};
    const degree=i=>(outgoing.get(i)?.size||0)+(incoming.get(i)?.size||0);
    const LIMIT=60;
    let at=-1, sel=null, cited=new Set(), history=[], busy=false, watch=null;
    const trail=[];

    function render(){
      const typed=$('cmap-q')?.value||'', sought=$('cmap-find')?.value||'';
      el.innerHTML=`<nav class="cmap-trail">${trail.length?'<button type="button" data-back>← Back</button>':''}
          ${[-1,...(at<0?[]:chains[at])].map(j=>`<button type="button" data-open="${j}">${esc(label(j))}</button>`).join('<span>/</span>')}
          <label class="cmap-find">${icon('search')}<input id="cmap-find" type="search" placeholder="Find in map" aria-label="Find in map" autocomplete="off"></label></nav>
        <div class="cmap-main">
          <div class="graph cgraph" id="cgraph"><svg class="wires" id="cwires" aria-hidden="true"><defs><marker id="carrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0L8 4L0 8z"/></marker></defs><g></g></svg></div>
          <aside class="cmap-side"><div id="cmap-detail"></div>
            <form id="cmap-ask"><label class="micro" for="cmap-q">Ask about this map</label>
              <textarea class="input" id="cmap-q" rows="2" maxlength="2000" placeholder="What depends on the PDF code? Where does a chat reply start?"></textarea>
              <div class="spread"><small id="cmap-scope"></small><button class="btn hot" id="cmap-go">${icon('spark')}Ask</button></div></form>
            <div id="cmap-answers" aria-live="polite"></div></aside>
        </div>
        <p class="cmap-foot">Static scan · Python and estimated JS/TS links · ${files} files · ${edges.length} links${skipped?' · '+skipped+' unreadable':''}${limited?' · partial scan, size limit reached':''} · Questions send names and links only, never file contents</p>`;
      drawLevel();drawDetail();drawAnswers();
      $('cmap-q').value=typed;$('cmap-find').value=sought;
      if(sought)find();
      $('cmap-find').oninput=find;
      $('cmap-ask').onsubmit=ask;
      $('cmap-q').onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();$('cmap-ask').requestSubmit()}};
    }
    // Spread a level's parts with a small force layout: linked parts pull together, all repel.
    function place(ids,links){
      const hash=s=>{let h=2166136261;for(const ch of String(s))h=Math.imul(h^ch.charCodeAt(0),16777619);return((h>>>0)%1000)/1000};
      const W=1.6, index=new Map(ids.map((id,i)=>[id,i]));
      const P=ids.map(id=>{const a=hash(paths[id])*Math.PI*2, r=.2+hash(paths[id]+'r')*.25;return[W/2+Math.cos(a)*r,.5+Math.sin(a)*r*.7]});
      const E=links.map(([a,b])=>[index.get(a),index.get(b)]);
      const n=ids.length;
      for(let it=0;it<300;it++){
        const cool=1-it/300, F=P.map(()=>[0,0]);
        for(let i=0;i<n;i++)for(let j=i+1;j<n;j++){
          let dx=P[i][0]-P[j][0], dy=(P[i][1]-P[j][1])*1.8, d2=dx*dx+dy*dy;
          if(d2<1e-6){dx=hash(i+':'+j)-.5;dy=.01;d2=.001}
          const f=Math.min(.004/d2,.2), d=Math.sqrt(d2);
          F[i][0]+=dx/d*f;F[i][1]+=dy/d*f;F[j][0]-=dx/d*f;F[j][1]-=dy/d*f;
        }
        for(const [a,b] of E){
          const dx=P[b][0]-P[a][0], dy=P[b][1]-P[a][1], d=Math.hypot(dx,dy)||1e-3, f=(d-.28)*.08;
          F[a][0]+=dx/d*f;F[a][1]+=dy/d*f;F[b][0]-=dx/d*f;F[b][1]-=dy/d*f;
        }
        for(let i=0;i<n;i++){
          F[i][0]+=(W/2-P[i][0])*.014;F[i][1]+=(.5-P[i][1])*.022;
          const step=.9*cool+.05;
          P[i][0]+=Math.max(-.05,Math.min(.05,F[i][0]*step));
          P[i][1]+=Math.max(-.05,Math.min(.05,F[i][1]*step));
        }
      }
      const xs=P.map(p=>p[0]), ys=P.map(p=>p[1]);
      const [x0,x1,y0,y1]=[Math.min(...xs),Math.max(...xs),Math.min(...ys),Math.max(...ys)];
      return new Map(ids.map((id,i)=>[id,n===1?[50,50]:[12+(P[i][0]-x0)/((x1-x0)||1)*76,9+(P[i][1]-y0)/((y1-y0)||1)*82]]));
    }
    // The part of this level that holds node i, if any.
    const holder=i=>{if(i==null||i<0)return null;const c=chains[i], k=at<0?0:chains[at].length;return c.length>k&&(at<0||c[k-1]===at)?c[k]:null};
    function drawLevel(){
      const box=$('cgraph');
      const all=[...(children.get(at)||[])];
      const ids=all.sort((a,b)=>degree(b)-degree(a)||label(a).localeCompare(label(b))).slice(0,LIMIT);
      const shown=new Set(ids);
      const links=[];
      for(const a of ids)for(const [b,kinds] of outgoing.get(a)||[])if(shown.has(b))links.push([a,b,[...kinds]]);
      const pos=place(ids,links);
      const near=new Set(sel!=null&&shown.has(sel)?[sel]:[]);
      if(near.size)links.forEach(([a,b])=>{if(a===sel)near.add(b);if(b===sel)near.add(a)});
      const lit=new Set([...cited].map(holder).filter(i=>i!=null));
      box.insertAdjacentHTML('beforeend',ids.map(i=>{
        const kind=kindOf(i), parts=children.get(i)?.size||0, [x,y]=pos.get(i);
        const cls=kind==='folder'?'chatnode':kind==='file'?'':'decision';
        return `<button type="button" class="node ${cls} ${near.size&&!near.has(i)?'dim':''} ${lit.has(i)?'cited':''}" data-node="${i}" aria-pressed="${i===sel}" style="--x:${x.toFixed(2)}%;--y:${y.toFixed(2)}%" title="${esc(paths[i])}">${icon(glyph[kind]||'dot')}<span>${esc(label(i))}${parts?`<small>${parts}</small>`:''}</span></button>`;
      }).join('')+(all.length>LIMIT?`<p class="cmap-more">Showing the ${LIMIT} most connected of ${all.length}. Find the rest with the search.</p>`:'')+
        (ids.length?'':'<p class="cmap-more">Nothing inside.</p>'));
      // Once drawn, push apart boxes that overlap, preferring the roomier direction, and keep them inside.
      const untangle=()=>{
        const frame=box.getBoundingClientRect(), W=frame.width, H=frame.height;
        const items=[...box.querySelectorAll('[data-node]')].map(n=>{const r=n.getBoundingClientRect();
          return {n,x:r.left-frame.left+r.width/2,y:r.top-frame.top+r.height/2,w:r.width/2+7,h:r.height/2+5}});
        for(let it=0;it<240;it++){
          let moved=false;
          for(let i=0;i<items.length;i++)for(let j=i+1;j<items.length;j++){
            const A=items[i],B=items[j], ox=A.w+B.w-Math.abs(A.x-B.x), oy=A.h+B.h-Math.abs(A.y-B.y);
            if(ox<=0||oy<=0)continue;
            moved=true;
            if(ox/(A.w+B.w)<oy/(A.h+B.h)){const d=(A.x<B.x?-1:1)*ox/2;A.x+=d;B.x-=d}
            else{const d=(A.y<B.y?-1:1)*oy/2;A.y+=d;B.y-=d}
          }
          for(const A of items){A.x=Math.max(A.w,Math.min(W-A.w,A.x));A.y=Math.max(A.h,Math.min(H-A.h,A.y))}
          if(!moved)break;
        }
        for(const A of items){A.n.style.setProperty('--x',(A.x/W*100).toFixed(2)+'%');A.n.style.setProperty('--y',(A.y/H*100).toFixed(2)+'%')}
      };
      const wire=()=>{
        if(!box.isConnected)return;
        untangle();
        const frame=box.getBoundingClientRect(), rect=new Map();
        box.querySelectorAll('[data-node]').forEach(n=>{const r=n.getBoundingClientRect();rect.set(+n.dataset.node,[r.left-frame.left+r.width/2,r.top-frame.top+r.height/2,r.width/2+3,r.height/2+3])});
        // Where the line from a box's centre towards (x,y) leaves the box.
        const exit=([cx,cy,hw,hh],x,y)=>{const dx=x-cx,dy=y-cy,t=Math.min(hw/Math.abs(dx||1e-9),hh/Math.abs(dy||1e-9),1);return[cx+dx*t,cy+dy*t]};
        const svg=$('cwires');
        svg.setAttribute('viewBox',`0 0 ${frame.width} ${frame.height}`);
        svg.querySelector('g').innerHTML=links.map(([a,b,kinds])=>{
          const A=rect.get(a),B=rect.get(b);if(!A||!B)return'';
          const [x1,y1]=exit(A,B[0],B[1]),[x2,y2]=exit(B,A[0],A[1]);
          const on=a===sel||b===sel;
          return `<path class="${on?'bright':''} ${kinds.includes('imports')?'':'calls'}" marker-end="url(#carrow)" d="M${x1.toFixed(1)} ${y1.toFixed(1)}L${x2.toFixed(1)} ${y2.toFixed(1)}"><title>${esc(label(a))} ${kinds.join(' + ')} ${esc(label(b))}</title></path>`;
        }).join('');
      };
      requestAnimationFrame(wire);
      document.fonts?.ready.then(wire);
      watch?.disconnect();
      if('ResizeObserver' in window){watch=new ResizeObserver(wire);watch.observe(box)}
    }
    const jump=(i,detail='')=>`<button type="button" class="cmap-link" data-reveal="${i}">${esc(paths[i])}${detail?`<small>${esc(detail)}</small>`:''}</button>`;
    function drawDetail(){
      const i=sel??at, n=nodes[i], subs=[...(children.get(i)||[])];
      const list=(map,title)=>{const rows=[...(map.get(i)||[])];return`<div class="group"><span class="micro">${title} · ${rows.length}</span>${rows.slice(0,40).map(([j,kinds])=>jump(j,[...kinds].join(' + '))).join('')||'<small>None found</small>'}${rows.length>40?`<small>+${rows.length-40} more</small>`:''}</div>`};
      $('cmap-detail').innerHTML=`<span class="micro">${esc(kindOf(i))}${n?.line?' · line '+n.line:''}${subs.length?' · '+subs.length+' parts':''}</span>
        <h2>${esc(label(i))}</h2>${i>=0?`<small class="cmap-path">${esc(paths[i])}</small>`:`<small class="cmap-path">${files} files</small>`}
        ${sel!=null&&subs.length?`<button type="button" class="quiet-action" data-open="${sel}">${icon('layers')}Open ${esc(label(sel))}</button>`:''}
        ${i>=0?list(outgoing,'Uses')+list(incoming,'Used by'):''}`;
      $('cmap-scope').textContent='About '+(i<0?'the whole project':paths[i]);
    }
    function drawAnswers(){
      const box=$('cmap-answers');
      box.innerHTML=history.map((t,k)=>t.role==='user'?`<p class="cmap-q">${esc(t.content)}</p>`:
        `<div class="cmap-a ${t.error?'error':''}">${t.error?esc(t.content):md(t.content)}${t.model?`<small class="micro">${esc(t.model)}</small>`:''}</div>`).join('')+
        (busy?'<p class="cmap-a micro">Reading the map…</p>':'');
      // Paths in an answer become links to that part of the map.
      box.querySelectorAll('.cmap-a code').forEach(code=>{
        const text=code.textContent.trim().replace(/\/$/,'');
        let i=byPath.get(text);
        if(i===undefined){const ends=paths.map((p,j)=>[p,j]).filter(([p])=>p.endsWith('/'+text)||p.endsWith(':'+text)||p.endsWith('.'+text));if(ends.length===1)i=ends[0][1]}
        if(i===undefined)return;
        const b=document.createElement('button');b.type='button';b.className='cmap-cite';b.dataset.reveal=i;b.textContent=code.textContent;b.title='Show in the map';
        code.replaceWith(b);
      });
      box.scrollTop=box.scrollHeight;
    }
    function citations(text){
      const found=new Set();
      for(const m of text.matchAll(/`([^`\n]+)`/g)){const i=byPath.get(m[1].trim().replace(/\/$/,''));if(i!==undefined)found.add(i)}
      return found;
    }
    async function ask(e){
      e.preventDefault();
      const input=$('cmap-q'), question=input.value.trim();
      if(!question||busy)return;
      const sent=history.filter(t=>!t.error).map(({role,content})=>({role,content}));
      history.push({role:'user',content:question});busy=true;input.value='';
      drawAnswers();$('cmap-go').disabled=true;
      const chat=S.data?.chat;
      try{
        const r=await POST('/api/code/map/ask',{question,focus:sel??(at>=0?at:-1),history:sent,
          profile_id:(chat?.profile_id)||S.newRoute||undefined,model:(chat?chat.model:S.newModel)||undefined});
        history.push({role:'assistant',content:r.answer,model:r.model});
        cited=citations(r.answer);
      }catch(err){history.push({role:'assistant',content:err.message,error:true})}
      busy=false;
      if(!el.isConnected)return;
      render();$('cmap-q').focus();
    }
    function find(){
      const q=$('cmap-find').value.trim().toLowerCase();
      if(!q)return drawDetail();
      const hits=paths.map((p,i)=>[p,i]).filter(([p,i])=>label(i).toLowerCase().includes(q)||p.toLowerCase().includes(q))
        .sort((a,b)=>(label(a[1]).toLowerCase().startsWith(q)?0:1)-(label(b[1]).toLowerCase().startsWith(q)?0:1)||a[0].length-b[0].length).slice(0,30);
      $('cmap-detail').innerHTML=`<span class="micro">Find · ${hits.length===30?'first 30':hits.length} matches</span>${hits.map(([,i])=>jump(i,kindOf(i))).join('')||'<small>No matches</small>'}`;
    }
    function go(next,select=null){
      if(next!==at)trail.push([at,sel]);
      at=next;sel=select;render();
    }
    el.onclick=e=>{
      const t=e.target;
      if(t.closest('[data-back]')){[at,sel]=trail.pop();return render()}
      const open=t.closest('[data-open]');
      if(open)return go(+open.dataset.open);
      const reveal=t.closest('[data-reveal]');
      if(reveal){const i=+reveal.dataset.reveal;return go(nodes[i].parent,i)}
      const node=t.closest('[data-node]');
      if(node){
        const i=+node.dataset.node;
        if(sel===i&&children.has(i))return go(i);  // a second click opens it
        sel=sel===i?null:i;render();
      }
    };
    el.ondblclick=e=>{const node=e.target.closest('[data-node]');if(node&&children.has(+node.dataset.node))go(+node.dataset.node)};
    render();
  }
  function chatChanges(){
    const rows=(S.chatId&&S.data?.messages||[]).flatMap(m=>acts(m)).filter(a=>['shell','create','edit'].includes(a.tool)).slice(-30).reverse()
      .map((a,i)=>`<details ${i?'':'open'}><summary>${esc(a.tool)} · ${esc(a.arg)}${a.ok?'':' · failed'}</summary><pre class="code-diff">${esc(a.output||a.detail||'No output was kept for this one.')}</pre></details>`).join('');
    showModal('code',modalHead('Commands & files')+`<div class="modal-body code-history">${rows||'<p>No commands run or files made in this chat.</p>'}</div>`,{wide:true});
  }
  async function changes(){
    if(!S.coding)return chatChanges();
    const events=S.chatId?(await GET('/api/code/'+S.chatId)).events:[];
    const cid=S.chatId;
    const rows=events.map((e,i)=>{
      const key=e.tool==='test' && S.state.on_pc && e.detail.match(/Screenshot saved locally in checks\/[0-9a-f]+\/([0-9a-f]{24})\.png$/)?.[1];
      const body=['shell','test'].includes(e.tool)?esc(e.detail):diffHTML(e.detail);
      return `<details ${i?'':'open'}><summary>${esc(e.tool)} · ${esc(e.arg)}</summary><pre class="code-diff">${body}</pre>
        ${key?`<button type="button" class="btn" data-check-shot="${key}">View screenshot</button>`:''}</details>`;
    }).join('');
    showModal('code',modalHead('Changes & checks')+`<div class="modal-body code-history">${rows||'<p>No file changes or commands recorded for this task.</p>'}</div>`,{wide:true});
    modal.querySelectorAll('[data-check-shot]').forEach(btn=>btn.onclick=async()=>{
      try{
        const result=await GET('/api/code/'+cid+'/checks/'+btn.dataset.checkShot);
        const image=new Image();
        image.alt='Local browser verification';
        image.style.width='100%';
        image.src='data:image/png;base64,'+result.png;
        btn.replaceWith(image);
      }catch(e){fail(e)}
    });
  }
  function fill(value){
    const el=$('composer');
    if(!el)return;
    el.value=value;el.focus();el.dispatchEvent(new Event('input',{bubbles:true}));
  }
  function help(){
    showModal('code',modalHead(S.coding?'Code commands':'Chat commands')+`<div class="modal-body code-help">${listed().map(([name,label])=>button('choose-'+name,'/'+name+'   '+label)).join('')}
      <p>Put <b>ultrathink</b> anywhere in a message for the most thinking the model can do. It is slower and costs more on paid models.</p></div>`);
  }
  async function action(name){
    if(name==='project')return connect();
    if(name==='access'||name==='permissions')return openSettings('workspace');
    if(name==='model')return openPickRoute();
    if(name==='compact'){
      return Stats.open();
    }
    if(name==='goal'&&!S.coding)return chatGoal();
    if(name==='goal'||name==='steps')return edit(name);
    if(name==='map')return projectMap();
    if(name==='diff')return changes();
    if(name==='new')return S.coding?go('#/code'):$('newchat').click();
    if(name==='test'&&!S.coding)return testInCode();
    if(name==='stop')return stopReply();
    if(name==='help')return help();
    if(!$('composer'))return connect();
    if(name==='slash'){
      const el=$('composer');
      if(el.value && !el.value.startsWith('/')){
        menu({value:'/'});
        el.focus();
        return;
      }
      return fill('/');
    }
    if(name.startsWith('choose-')) {
      closeModal();
      return fill('/'+name.slice(7)+' '+$('composer').value.replace(/^\/\S*\s*/,''));
    }
    if(name.startsWith('suggest-'))return fill('/'+name.slice(8)+' '+$('composer').value);
    fill('/'+name+' '+$('composer').value);
    if(S.coding&&(name==='build'||task()?.goal))await send();
  }
  function testInCode(){
    if(!project().folder)return connect();
    S.drafts['code:'+project().folder]='/test ';saveDrafts();
    go('#/code');
  }
  // Commands in an ordinary chat. Plan, build and review go with the message, and the server reads
  // them there. Anything else that starts with a slash, such as a file path, is just text.
  async function prepareChat(raw){
    if(raw==='/'){help();return null}
    const match=raw.match(/^\/([a-z]+)(?=\s|$)\s*([\s\S]*)$/i);
    const name=match?.[1].toLowerCase(), arg=match?.[2]||'';
    if(!match||!listed().some(c=>c[0]===name))return raw;
    if(name==='use'){
      if(arg)return raw;
      toast('Add a site and what to do there, such as /use https://example.org find the opening hours.');return null;
    }
    const fallback={plan:'Make a plan for what we have been discussing.',build:'Carry out the plan above.',review:'Check the answers in this chat for mistakes and gaps.'}[name];
    if(fallback){
      if(!arg&&!(S.view==='chat'&&S.data?.messages.length)){toast('Add a request after /'+name+'.');return null}
      return '/'+name+' '+(arg||fallback);
    }
    if(name==='persona'){fill(arg);Personas.open('one');return null}
    if(name==='council'){
      fill(arg);
      if(arg)return Personas.ask()?arg:null;
      Personas.open('council');
      return null;
    }
    if(name==='goal'&&arg&&!S.away)return '/goal '+arg;  // the server saves it and starts working (core/goals.py)
    if(name==='goal'&&arg){
      fill('');
      try{await setGoal(arg)}catch(e){fill(raw);throw e}
      return null;
    }
    fill(name==='new'?'':arg);  // what follows a command that takes no text stays in the box
    if(name==='new'&&arg){S.drafts.new=arg;saveDrafts()}
    await action(name);
    return null;
  }
  // "/compact keep the API design", or the same in plain words: "compact this chat, but keep the API design".
  function compactRequest(raw){
    if(S.labPage||raw.length>2000||!listed().some(c=>c[0]==='compact'))return null;
    const slash=raw.match(/^\/compact(?=\s|$)\s*([\s\S]*)$/i);
    if(slash)return slash[1];
    const said=raw.match(/^(?:please\s+|(?:can|could)\s+you\s+)?compact(?:\s+(?:this|the|our|my))?(?:\s+(?:whole|entire))?\s+(?:chat|conversation|context|history|messages)(?:\s+(?:now|please))?\s*(?:$|[.!?]\s*$|(?=[,;:.\u2013\u2014-]|(?:but|and|while|without|except|keep|keeping|preserve|preserving|remember)\b))([\s\S]*)$/i);
    return said?said[1].replace(/^[\s,;:.\u2013\u2014-]+/,'').replace(/^(?:but|and|while)\s+/i,'').trim():null;
  }
  async function prepare(raw){
    const keep=compactRequest(raw);
    if(keep!==null){
      if(!S.chatId){toast(S.coding?'Start a task first.':'Start the chat first.');return null}
      if(!keep){fill('');Stats.open();return null}
      fill('');  // first: what was kept opens only over an empty box
      try{await Stats.start(keep.replace(/^(?:please\s+)?(?:keep|keeping|preserve|preserving|remember|remembering)\s+/i,''))}
      catch(e){fill(raw);throw e}
      return null;
    }
    if(!S.coding)return prepareChat(raw);
    const match=raw.match(/^\/(\S*)\s*([\s\S]*)$/);
    if(!match)return raw;
    const [,name,arg]=match;
    if(['plan','build','review','test'].includes(name)){
      mode(name==='plan'||name==='review');
      const fallback={plan:'Plan the work needed to achieve the goal.',build:'Implement the current plan and verify the result.',review:'Review this project for bugs and missing tests. Cite files and lines.',test:'Run available tests and report results.'};
      if(!arg && !task()?.goal && !task()?.steps.length && ['plan','build'].includes(name)){
        toast('Add a request after /'+name+' or set a goal first.');return null;
      }
      return (name==='review'?'Review without making changes. ':name==='test'?'Run the approved checks. ':'')+(arg||fallback[name]);
    }
    if(!commands.some(c=>c[0]===name)){help();return null}
    if(name==='goal'&&arg){mode(false);return '/goal '+arg}
    fill('');
    await action(name);
    return null;
  }
  let selected=0, matches=[];
  function menu(el){
    const list=$('slash-list');
    if(!list)return;
    selected=0;
    matches=/^\/\w*$/.test(el.value)?listed().filter(([cmd])=>cmd.startsWith(el.value.slice(1))):[];
    list.hidden=!matches.length;
    list.innerHTML=matches.map(([cmd,label],i)=>`<button type="button" data-code="choose-${cmd}" aria-selected="${!i}"><b>/${cmd}</b>${label}</button>`).join('');
  }
  document.addEventListener('keydown',e=>{
    const list=$('slash-list');
    if(e.target.id!=='composer'||!list||list.hidden||e.isComposing)return;
    if(!['ArrowUp','ArrowDown','Enter','Tab','Escape'].includes(e.key))return;
    if(e.key==='Enter'&&'/'+matches[selected]?.[0]===e.target.value){list.hidden=true;return}
    e.preventDefault();e.stopImmediatePropagation();
    if(e.key==='Escape'){list.hidden=true;return}
    if(['Tab','Enter'].includes(e.key))return list.children[selected].click();
    list.children[selected].setAttribute('aria-selected','false');
    selected=(selected+(e.key==='ArrowUp'?-1:1)+matches.length)%matches.length;
    list.children[selected].setAttribute('aria-selected','true');
    list.children[selected].scrollIntoView({block:'nearest'});
  });
  document.addEventListener('input',e=>{if(e.target.id==='composer')menu(e.target)});
  document.addEventListener('click',e=>{
    const name=e.target.closest('[data-code]')?.dataset.code;
    if(name)action(name).catch(fail);
    else if($('slash-list')&&e.target.id!=='composer')$('slash-list').hidden=true;
  });
  document.addEventListener('change',e=>{
    if(e.target.id==='code-mode')mode(e.target.value==='plan');
    if(e.target.dataset.step!==undefined)update({steps:task().steps.map((s,i)=>i===+e.target.dataset.step?{...s,done:e.target.checked}:s)}).catch(err=>{e.target.checked=!e.target.checked;fail(err)});
  });
  return {view,controls,commands:()=>action('slash'),prepare,planning,mode,diffHTML,menu};
})();
