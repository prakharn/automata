'use strict';
/* Void: background assistants. This is the window that sets them up; their reports are chat messages. */
window.Voids=(()=>{
  const DAYS=['Mon','Tue','Wed','Thu','Fri','Sat','Sun'];
  const starters=[
    ['Morning brief','amber',{at:'08:00',days:[0,1,2,3,4,5,6]},true,'Every morning, give me a short brief: what is due or happening today and this week, anything in my mail or connected tools that needs me, and one or two pieces of news I would care about. Keep it under 150 words.','What is due, what needs you, and a little news'],
    ['Topic watcher','blue',{every:12},false,'Keep an eye on [topic]. Tell me only about real developments (new releases, papers, announcements), each with a link and one sentence on why it matters. Stay quiet when nothing important has happened.','Tells you when something new happens'],
    ['Study coach','green',{at:'18:00',days:[0,1,2,3,4,5,6]},true,'Help me stay ahead of my exams and deadlines. Each evening, look at what is coming up and suggest what to work on next and for how long. Remember what I say I have finished, and speak up early when something is at risk.','Plans around your exam dates'],
    ['Something else','violet',{at:'09:00',days:[0,1,2,3,4]},false,'','Start from an empty job']
  ];
  let data=null,view='list',id='',seq=0;
  const btn=(action,label,key='',hot=false)=>`<button type="button" class="btn ${hot?'hot':'flat'}" data-void="${action}" data-key="${esc(key)}">${esc(label)}</button>`;
  const mark=(color,extra='')=>`<span class="void-mark ${extra}" data-color="${esc(color)}" aria-hidden="true"></span>`;
  const area=()=>S.dialog==='voids'?$('voids-view'):null;
  const find=key=>data?.voids.find(d=>d.id===key);
  const post=async body=>{data=await POST('/api/voids',body);draw();};
  const said={report:'Reported',ask:'Asked you',quiet:'Nothing new',done:'Finished its job',error:'Failed',stopped:'Stopped',running:'Working'};

  // -- everywhere: the button's count, and marking a void's chat as read when it is looked at
  function nav(){
    const list=S.state?.voids||[],button=$('open-voids'),n=list.reduce((a,d)=>a+d.unread,0);
    button.hidden=!S.state?.on_pc||S.away;
    button.innerHTML='Void'+(n?`<b class="nav-count" aria-label="${plural(n,'new report')}">${n>99?'99+':n}</b>`:'');
    // The chat list is drawn right after this runs.
    queueMicrotask(()=>{for(const d of list){
      const row=[...$('chats').querySelectorAll(`[data-chat="${d.chat_id}"] strong`)][0];
      if(row&&!row.querySelector('.void-mark'))row.insertAdjacentHTML('afterbegin',mark(d.color,'small'+(d.enabled?'':' off')));
    }});
    read();
    if(area()&&view!=='edit')load().catch(fail);
  }
  function read(){
    const here=(S.state?.voids||[]).find(d=>d.unread&&d.chat_id===S.chatId);
    if(!here||S.view!=='chat'||S.tab!=='transcript'||document.hidden||S.away)return;
    here.unread=0;
    POST('/api/voids',{action:'seen',id:here.id}).catch(()=>{});
  }
  document.addEventListener('visibilitychange',()=>{if(!document.hidden&&S.state)read();});
  window.addEventListener('hashchange',()=>setTimeout(()=>S.state&&read(),400));

  // -- the window
  async function open(){
    view='list';data=null;
    showModal('voids',modalHead('Void')+'<div class="modal-body voids"><div id="voids-view">Loading…</div></div>',{wide:true});
    await load();
  }
  async function load(){
    const mine=++seq,fresh=await GET('/api/voids');
    if(mine!==seq||view==='edit'&&data)return;
    data=fresh;draw();
  }
  function draw(){
    if(!area()||!data)return;
    if(view==='edit')return;
    if(view==='activity'&&find(id))return activity(find(id));
    view='list';
    area().innerHTML=`<p>A void keeps at one job for you in the background. It works on a schedule, reads what you allow, and writes to its own chat when it has something to say. It can’t send, buy or change anything by itself: it asks you in the chat.</p>
      ${data.voids.map(card).join('')}
      <h3 class="section-title">New void</h3>
      <div class="void-starters">${starters.map((s,i)=>`<button type="button" data-void="new" data-key="${i}"><strong>${mark(s[1],'small')}${esc(s[0])}</strong><small>${esc(s[5])}</small></button>`).join('')}</div>
      <p class="muted">${data.background?'Voids also work while Automata is closed, when your hourly timer runs.':'Voids work while Automata is open. The guide explains how to run them while it’s closed.'} Each run uses your model like a chat reply does, so a void on a paid route costs money.</p>`;
  }
  const soon=d=>d.busy?'Working now':!d.enabled?'Paused':d.next*1000<=Date.now()?'Next run: any minute':'Next run: '+fmtDate(d.next).replace(/ \d{4}$/,'')+', '+fmtTime(d.next);
  function card(d){
    const last=d.runs.find(r=>r.status!=='running');
    return `<article class="void-card">${mark(d.color,(d.busy?'busy':'')+(d.enabled?'':' off'))}<div>
      <strong>${esc(d.name)}</strong>${d.unread?`<span class="void-tag">${d.runs[0]?.status==='ask'?'Needs you':'New'}</span>`:''}
      <small>Works ${esc(d.when)} · ${esc(soon(d))}</small>
      ${last?`<p class="void-last"><b>${said[last.status]}</b> ${fmtWhen(last.at)}${last.summary?': '+esc(last.summary):''}</p>`:''}
      <div class="void-actions">${btn('chat','Open chat',d.id,true)}${d.busy?btn('stop','Stop',d.id):btn('run','Run now',d.id)}${btn('activity','Activity',d.id)}${btn('edit','Edit',d.id)}${btn(d.enabled?'pause':'resume',d.enabled?'Pause':'Resume',d.id)}</div></div></article>`;
  }
  function activity(d){
    const used=a=>`${esc(a.tool)}${a.arg?': '+esc(a.title||a.arg):''}${a.ok===false?' (failed)':''}`;
    area().innerHTML=`${btn('back','← All voids')}<h3>${mark(d.color,'small')}${esc(d.name)} · activity</h3>
      ${d.runs.map(r=>`<div class="void-run"><b>${said[r.status]||esc(r.status)}</b> · ${fmtWhen(r.at)}${r.ended&&r.ended>r.at?' · '+Math.max(1,Math.round(r.ended-r.at))+' s':''}
        ${r.summary?`<small>${esc(r.summary)}</small>`:''}
        ${r.activity.length?`<details><summary>${plural(r.activity.length,'lookup')}</summary>${r.activity.map(a=>`<small>${used(a)}</small>`).join('')}</details>`:''}</div>`).join('')||'<p>It hasn’t worked yet.</p>'}
      <h3 class="section-title">What it remembers</h3><p class="void-notes">${esc(d.notes)||'<span class="muted">Nothing yet.</span>'}</p>
      <p class="muted">You can correct this under Edit, or just tell the void in its chat.</p>`;
  }
  function edit(d,starter){
    view='edit';
    const x=d||{id:'',name:starter[0]==='Something else'?'':starter[0],color:starter[1],schedule:starter[2],calendar:starter[3],job:starter[4],web:true,connectors:[],profile_id:'',notes:''};
    const s=x.schedule,days=s.days||[0,1,2,3,4,5,6];
    const routes=S.state.profiles.filter(p=>p.model);
    area().innerHTML=`${btn('back','← All voids')}<form id="void-form" data-key="${esc(x.id)}">
      <label class="field"><span>Name</span><input class="input" name="name" required maxlength="40" value="${esc(x.name)}" placeholder="Scout"></label>
      <div class="void-colors" role="radiogroup" aria-label="Color">${data.colors.map(c=>`<label title="${c}"><input type="radio" name="color" value="${c}" aria-label="${c}" ${c===x.color?'checked':''}>${mark(c)}</label>`).join('')}</div>
      <label class="field"><span>Its job</span><textarea class="input" name="job" required rows="6" maxlength="4000" placeholder="What should it keep an eye on or work toward, and when should it speak up?">${esc(x.job)}</textarea></label>
      <fieldset><legend>When it works</legend><div class="void-when">
        <select class="input" name="every" aria-label="How often">${[1,2,3,6,12,24].map(h=>`<option value="${h}" ${s.every===h?'selected':''}>Every ${h===1?'hour':h+' hours'}</option>`).join('')}<option value="at" ${s.at?'selected':''}>At a set time</option></select>
        <input class="input" type="time" name="at" value="${esc(s.at||'08:00')}" aria-label="Time"></div>
        <div class="void-days">${DAYS.map((n,i)=>`<label><input type="checkbox" name="day" value="${i}" ${days.includes(i)?'checked':''}> ${n}</label>`).join('')}</div></fieldset>
      <fieldset><legend>What it can read</legend>
        <label class="switch"><input type="checkbox" name="web" ${x.web?'checked':''} ${data.web?'':'disabled'}>The web${data.web?'':' · turned off in Tools & context'}</label>
        <label class="switch"><input type="checkbox" name="calendar" ${x.calendar?'checked':''}>Exam and deadline dates from Learn</label>
        ${data.connectors.map(c=>`<label class="switch"><input type="checkbox" name="connector" value="${esc(c.id)}" ${x.connectors.includes(c.id)?'checked':''} ${c.reads?'':'disabled'}>${esc(c.name)} · ${c.reads?plural(c.reads,'read-only tool'):'no read-only tools'}${c.cloud?'':' · trusted local models only'}</label>`).join('')}
        <p class="muted">Only lookups, never changes. Once a run has read a connector it can’t use the web until the next run, so nothing in your mail can make it send data out.</p></fieldset>
      <label class="field"><span>Model</span><select class="input" name="profile_id"><option value="">Same as its chat</option>${routes.map(p=>`<option value="${esc(p.id)}" ${p.id===x.profile_id?'selected':''}>${esc(routeLabel(p))}</option>`).join('')}</select></label>
      ${x.id?`<label class="field"><span>What it remembers</span><textarea class="input" name="notes" rows="4" maxlength="2000">${esc(x.notes)}</textarea></label>`:''}
      <div class="void-actions"><button class="btn hot">${x.id?'Save':'Create and start'}</button>${btn('back','Cancel')}${x.id?btn('delete','Remove',x.id):''}</div></form>`;
    const form=$('void-form'),timed=()=>{const at=form.elements.every.value==='at';form.elements.at.hidden=!at;form.querySelector('.void-days').hidden=!at;};
    form.elements.every.onchange=timed;timed();
    form.elements[x.name?'job':'name'].focus();
  }
  async function submit(form){
    const f=form.elements,go=form.querySelector('.hot');
    const picked=name=>[...form.querySelectorAll(`[name=${name}]:checked`)].map(e=>e.value);
    const body={action:'save',id:form.dataset.key||undefined,name:f.name.value,color:picked('color')[0],job:f.job.value,
      schedule:f.every.value==='at'?{at:f.at.value,days:picked('day').map(Number)}:{every:Number(f.every.value)},
      web:f.web.checked,calendar:f.calendar.checked,connectors:picked('connector'),profile_id:f.profile_id.value};
    if(f.notes)body.notes=f.notes.value;
    go.disabled=true;
    try{
      const next=await POST('/api/voids',body);
      data=next;view='list';draw();
      toast(body.id?'Saved.':body.name.trim()+' is starting. Its first report lands in its chat.');
    }finally{go.disabled=false;}
  }
  document.addEventListener('submit',e=>{if(e.target.id==='void-form'){e.preventDefault();submit(e.target).catch(fail);}});
  document.addEventListener('click',e=>{
    if(e.target.closest('#open-voids')){open().catch(fail);return;}
    const b=e.target.closest('[data-void]');
    if(!b||!data)return;
    const {void:action,key}=b.dataset,d=find(key);
    if(action==='new')edit(null,starters[key]);
    else if(action==='edit')edit(d);
    else if(action==='back'){view='list';load().catch(fail);draw();}
    else if(action==='activity'){view='activity';id=key;draw();if(d.unread)post({action:'seen',id:key}).catch(fail);}
    else if(action==='chat'){
      if(d.chat_id&&chatById(d.chat_id)){closeModal();go(chatHash(d.chat_id,'transcript'));}
      else toast('Its chat was deleted. It gets a new one at its next run.');
    }
    else if(action==='delete'){if(confirm('Remove '+d.name+'? Its chat stays.')){view='list';post({action,id:key}).catch(fail);}}
    else if(action==='pause'||action==='resume')post({action:'enabled',id:key,value:action==='resume'}).catch(fail);
    else post({action,id:key}).catch(fail);
  });
  if(S.state)nav();  // the page may have drawn its bar before this file arrived
  return {nav,open};
})();
