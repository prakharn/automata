'use strict';
// Learn's desk (exam dates, updates, sources), its calendar, and the assistant beside every Learn page.
const Study = (() => {
  let plan=null, version=-1, month=null, editing=null, courseName='', told=null;
  const canFind=()=>S.state.on_pc && !S.away;
  const note=text=>`<p class="study-note">${esc(text)}</p>`;
  const btn=(act,text,value='',cls='')=>`<button type="button" class="btn ${cls}" data-plan="${act}" data-value="${esc(value)}">${esc(text)}</button>`;
  const iso=d=>`${d.getFullYear()}-${pad2(d.getMonth()+1)}-${pad2(d.getDate())}`;
  const day=value=>new Date(value+'T00:00');
  const daysTo=e=>Math.round((day(e.date)-day(iso(new Date())))/864e5);
  const inDays=n=>n===0?'today':n===1?'tomorrow':`in ${n} days`;
  const nice=e=>day(e.date).toLocaleDateString([],{weekday:'short',day:'numeric',month:'short'})+(e.start?', '+e.start+(e.finish?'–'+e.finish:''):/^(Fore|After)noon$/.test(e.notes)?', '+e.notes.toLowerCase():'');
  const label=e=>(e.course_name?e.course_name+' · ':'')+e.title;
  const upcoming=()=>(plan?.events||[]).filter(e=>daysTo(e)>=0);
  const kinds={exam:'Exam',quiz:'Quiz',deadline:'Deadline',other:'Other'};
  const every={0:'Never',1:'Every hour',3:'Every 3 hours',6:'Every 6 hours',12:'Twice a day',24:'Once a day'};
  const newsKinds={announcement:'Post',post:'Post',mail:'Mail',file:'File',date:'Date',deadline:'Deadline',assignment:'Deadline'};

  async function load(){
    if(S.away || !modesOn())return;
    version=S.state.version;
    plan=await GET('/api/learn/plan');
  }
  // The state changed while a Learn page was open: a check finished or a date moved.
  function fresh(){
    if(plan && version!==S.state.version && !S.away)load().then(()=>S.view==='learn'&&!Learn.here().course&&!typing()&&Learn.paint()).catch(()=>{});
  }
  const typing=()=>main.contains(document.activeElement) && /INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName);
  async function act(data,message=''){
    plan=await POST('/api/learn/plan',data);
    version=S.state.version;
    if(message)toast(message);
  }
  function nav(){
    if(!ready)start();
    const n=S.state.learn_unread||0, old=$('learnbtn').querySelector('.nav-count');
    if(old)old.remove();
    if(n)$('learnbtn').insertAdjacentHTML('beforeend',`<b class="nav-count" aria-label="${plural(n,'unread update')}">${n>99?'99+':n}</b>`);
    if(told!==null && n>told && !document.hidden)toast(`Learn: ${plural(n-told,'new update')}`);
    told=n;
  }

  // ---- the home page
  function createForm(){
    const find=canFind() && plan?.sources;
    return `<form id="course-create"><label for="course-name">Course name</label>
      <div class="study-row"><input class="input" id="course-name" required maxlength="140" placeholder="${find?'e.g. Topology, or MATH F311':'e.g. Linear Algebra'}" value="${esc(courseName)}">
      ${find?`<button class="btn hot" value="find">Find my material ${icon('arrow')}</button><button class="btn" value="empty">Empty course</button>`
        :`<button class="btn hot">Create course ${icon('arrow')}</button>`}</div>
      ${find?note('Searches your LMS, Classroom, mail and Drive folders, imports the files, finds the exam dates and builds the map.'):''}</form>`;
  }
  const newsRow=n=>`<li class="${n.seen?'':'unseen'}"><small>${esc(newsKinds[n.kind]||n.kind)} · ${esc(n.course_name||'')}${n.at?' · '+fmtWhen(n.at):''}</small>
    ${n.body?`<details><summary>${esc(n.title)}</summary><p>${esc(n.body)}</p>${n.url?`<a href="${esc(n.url)}" target="_blank" rel="noopener noreferrer">Open</a>`:''}</details>`
      :n.url?`<a href="${esc(n.url)}" target="_blank" rel="noopener noreferrer">${esc(n.title)}</a>`:`<span>${esc(n.title)}</span>`}</li>`;
  // Mail, sorted into what needs action, what's good to know and the rest.
  const mailMove=(m,to,text)=>btn('mail',text,m.id+' '+to);
  const mailLine=m=>`<small>${esc(m.sender.replace(/\s*<.*>$/,'')||m.sender)} · ${fmtWhen(m.at)}${m.url?` · <a href="${esc(m.url)}" target="_blank" rel="noopener noreferrer">Open mail</a>`:''}</small>`;
  const mailRow=(m,buttons)=>`<li class="${m.sort==='action'&&!m.seen&&!m.done?'unseen':''}"><div><strong>${esc(m.task||m.title)}</strong>
    ${m.deadline?`<b class="mail-due">By ${esc(nice({...m,date:m.deadline}))}${daysTo({date:m.deadline})>=0?' · '+inDays(daysTo({date:m.deadline})):''}</b>`:''}
    ${m.task?`<small>${esc(m.title)}</small>`:''}${m.warning?`<b class="mail-due">${esc(m.warning)}</b>`:''}<p>${esc(m.summary)}</p>${mailLine(m)}</div><div class="study-row">${buttons}</div></li>`;
  function mailbox(){
    const m=plan.mail, about=m.allowed?(m.local?`${m.model} sorts it, a local route.`:`${m.model} sorts it, so mail text goes to its provider. You allowed that for the ${m.connector} connector.`)
      :`Simple rules on this PC sort it, because ${m.model||'no model'} isn’t allowed to read mail. ${m.connector&&m.model?`For better sorting, allow cloud routes for ${m.connector} in Settings → Add-ons → Connectors, or choose a local model below.`:''}`;
    if(!m.on)return m.available&&canFind()?`<section class="plan-mail"><div class="spread"><h2>Important mail</h2>${btn('mail-on','Turn on','','hot')}</div>
      ${note('Sorts new inbox mail into needs action, good to know and ignore, and puts deadlines on your calendar. It only reads: nothing is sent, deleted or marked as read.')}${note(about)}</section>`:'';
    const more=(rows,title,buttons)=>rows.length?`<details data-mail="${title}" ${openMail.has(title)?'open':''}><summary>${title} (${rows.length})</summary><ul class="plan-mails">${rows.map(r=>mailRow(r,buttons(r))).join('')}</ul></details>`:'';
    const first=!m.checked&&(plan.check.mailing||plan.check.busy);
    return `<section class="plan-mail"><h2>Important mail</h2>
      ${first?`<div class="learn-busy" role="status"><i></i>Reading the last two weeks of mail…</div>`
        :m.action.length?`<ul class="plan-mails">${m.action.map(r=>mailRow(r,mailMove(r,'done','Done')+mailMove(r,'know','No action needed'))).join('')}</ul>`:note(m.checked?'Nothing needs action.':'Mail hasn’t been read yet. Choose Check now below.')}
      ${more(m.know,'Good to know',r=>mailMove(r,'action','Needs action')+mailMove(r,'ignore','Ignore'))}
      ${more(m.ignore,'Ignored',r=>mailMove(r,'action','Needs action')+mailMove(r,'know','Good to know'))}
      ${more(m.done,'Done',r=>mailMove(r,'action','Put back'))}
      ${canFind()?note(about):''}</section>`;
  }
  const openMail=new Set();
  function desk(){
    if(!plan)return '';
    const next=upcoming().slice(0,6), unread=plan.news.some(n=>!n.seen)||plan.mail.action.some(m=>!m.seen), c=plan.check;
    return `${mailbox()}<div class="learn-columns plan-desk">
      <section><div class="spread"><h2>Updates</h2><div class="study-row">${unread?btn('seen','Mark all read'):''}${canFind()&&plan.sources?btn('check',c.busy?'Checking…':'Check now'):''}</div></div>
        ${c.problems.map(p=>`<div class="learn-alert">${esc(p)}</div>`).join('')}
        ${plan.news.length?`<ul class="plan-news">${plan.news.slice(0,30).map(newsRow).join('')}</ul>`:note(plan.sources?'New posts, mail, files and exam dates for your courses show up here.':'Connect your LMS, Google or both in Settings → Add-ons → Connectors to see posts, mail and new files here.')}
        ${c.at?note('Last checked '+fmtWhen(c.at)+'. '+(c.background?'Checks also run when Automata is closed.':'Checks run while Automata is open.')):''}</section>
      <section><div class="spread"><h2>Coming up</h2><a class="btn" href="#/learn/calendar">Calendar</a></div>
        ${next.length?`<ul class="plan-events">${next.map(e=>`<li><strong>${esc(label(e))}</strong><small>${esc(nice(e))} · ${inDays(daysTo(e))}</small></li>`).join('')}</ul>`:note('No exam dates yet. They are read from handouts, posts and mail, or you can add them in the calendar.')}
        ${canFind()?folder()+sources():''}</section></div>`;
  }
  // Papers saved to one folder on this PC, sorted into courses by code or name.
  function folder(){
    const f=plan.folder;
    if(!f)return '';
    const pick=r=>`<li class="folder-ask"><span>${esc(r.path)}<small>${r.code?`Says ${esc(r.code)}, which doesn’t match one course here`:'No course code or name found'}</small></span>
      <select class="input" data-folder-file="${esc(r.path)}" aria-label="Course for ${esc(r.path)}"><option value="" selected disabled>Choose a course</option>${f.courses.map(c=>`<option value="${c.id}">${esc(c.name)}</option>`).join('')}<option value="-">Leave out</option></select></li>`;
    return `<details class="plan-sources plan-folder" ${!f.path||f.ask.length||f.problem?'open':''}><summary>Watched folder${f.ask.length?` · ${f.ask.length} to sort`:''}</summary>
      ${f.path?`<ul class="lms-links"><li><span>${esc(f.path)}<small>${f.busy?'Reading new files…':'Looked at every minute'}</small></span>${btn('unfolder','Stop watching')}</li></ul>`
        :`${note('Save past papers, handouts or notes to one folder and they join the right course by themselves, matched by course code or name.')}
      <form id="plan-folder" class="study-row"><input class="input" id="plan-folder-path" required aria-label="Folder to watch" value="~/Downloads/h4u"><button class="btn">Watch folder</button></form>`}
      ${f.problem?`<div class="learn-alert">${esc(f.problem)}</div>`:''}
      ${f.ask.length?`<ul class="lms-links">${f.ask.map(pick).join('')}</ul>`:''}
      ${f.failed.length?`<ul class="lms-links">${f.failed.map(r=>`<li><span>${esc(r.path)}<small>Not added: ${esc(r.note)}</small></span></li>`).join('')}</ul>`:''}
      ${f.added.length?`<ul class="lms-links">${f.added.slice(0,6).map(r=>`<li><span>${esc(r.path)}<small>${esc(r.course)} · ${r.state==='here'?'already there':esc(r.kind)}</small></span></li>`).join('')}</ul>`:''}</details>`;
  }
  function sources(){
    const s=plan.settings, check=(key,text,off='')=>`<label class="switch"><input type="checkbox" data-plan-set="${key}" ${s[key]?'checked':''} ${off}>${esc(text)}</label>`;
    return `<details class="plan-sources" ${s.drives.length?'':'open'}><summary>Drive folders and checks</summary>
      ${s.drives.length?`<ul class="lms-links">${s.drives.map((d,i)=>`<li><span>${esc(d.name)}<small>${esc(d.url)}</small></span><button type="button" class="textlink" data-plan="undrive" data-value="${i}">Remove</button></li>`).join('')}</ul>`:''}
      <form id="plan-drive" class="study-row"><input class="input" id="plan-drive-link" type="url" required aria-label="Drive folder link" placeholder="https://drive.google.com/drive/folders/…"><button class="btn">Add folder</button></form>
      ${s.google?'':note('Reading Drive, Gmail and Classroom needs the Google connector (Settings → Add-ons → Connectors).')}
      <label>Check for updates<select class="input" data-plan-set="every">${Object.entries(every).map(([v,t])=>`<option value="${v}" ${Number(v)===s.every?'selected':''}>${t}</option>`).join('')}</select></label>
      <label>Model for checks and new courses<select class="input" data-plan-set="profile"><option value="">Default route</option>${S.state.profiles.map(p=>`<option value="${p.id}" ${s.profile===p.id?'selected':''}>${esc(routeLabel(p))}</option>`).join('')}</select></label>
      ${check('notify','Desktop notifications')}${check('auto_add','Add new files to my courses by themselves')}
      ${s.mail||plan.mail.available?check('mail','Sort new mail by importance'):''}
      ${check('google_calendar','Copy exam dates to Google Calendar',s.google?'':'disabled')}</details>`;
  }
  const nextExam=cid=>{
    const e=upcoming().find(e=>e.course===cid);
    return e?`<a class="plan-next" href="#/learn/calendar">${icon('timeline')}<span><strong>${esc(e.title)}</strong> ${esc(nice(e))} · ${inDays(daysTo(e))}</span></a>`:'';
  };

  // ---- the calendar page
  function calendar(){
    if(!plan)return note('The calendar needs the PC.');
    const now=new Date();
    month??=new Date(now.getFullYear(),now.getMonth(),1);
    const first=new Date(month), lead=(first.getDay()+6)%7, count=new Date(first.getFullYear(),first.getMonth()+1,0).getDate();
    const cells=[];
    for(let i=0;i<Math.ceil((lead+count)/7)*7;i++){
      const d=new Date(first.getFullYear(),first.getMonth(),i-lead+1), key=iso(d), rows=plan.events.filter(e=>e.date===key);
      cells.push(`<div class="cal-day${d.getMonth()!==first.getMonth()?' out':''}${key===iso(now)?' today':''}"><button type="button" data-plan="new" data-value="${key}" aria-label="Add on ${esc(d.toDateString())}">${d.getDate()}</button>
        ${rows.map(e=>`<button type="button" class="cal-event ${e.kind}" data-plan="edit" data-value="${e.id}" title="${esc(label(e)+' · '+nice(e))}">${e.start?`<small>${e.start}</small> `:''}${esc(e.title)}${e.course_name?`<small>${esc(e.course_name)}</small>`:''}</button>`).join('')}</div>`);
    }
    const next=upcoming();
    return `<div class="learn-title"><h1>Calendar</h1><div class="study-row">${btn('new','Add a date','','hot')}<a class="btn" href="/api/learn/calendar.ics" download>Download .ics</a></div></div>
      ${editing?eventForm():''}
      <div class="learn-columns calendar-columns"><section><div class="spread"><h2>${esc(first.toLocaleDateString([],{month:'long',year:'numeric'}))}</h2>
        <div class="study-row">${btn('month','←','-1')}${btn('month','Today','0')}${btn('month','→','1')}</div></div>
        <div class="cal"><div class="cal-week" aria-hidden="true">${['Mon','Tue','Wed','Thu','Fri','Sat','Sun'].map(d=>`<span>${d}</span>`).join('')}</div><div class="cal-grid">${cells.join('')}</div></div></section>
      <section><h2>Coming up</h2>${next.length?`<ul class="plan-events">${next.map(e=>`<li><button type="button" data-plan="edit" data-value="${e.id}"><strong>${esc(label(e))}</strong>
        <small>${esc(nice(e))} · ${inDays(daysTo(e))}${e.place?' · '+esc(e.place):''}</small><small>${e.source==='You'?'Added by you':e.source?'From '+esc(e.source):''}${e.edited&&e.source!=='You'?' · changed by you':''}</small></button></li>`).join('')}</ul>`:note('Nothing yet.')}</section></div>`;
  }
  function eventForm(){
    const e=editing, courses=(S.state.learn_courses||[]);
    return `<form id="plan-event" class="study-panel plan-event"><div class="spread"><h2>${e.id?'Change this date':'Add a date'}</h2></div>
      <div class="plan-fields"><label>Title<input class="input" name="title" required maxlength="140" value="${esc(e.title||'')}" placeholder="Midsem"></label>
      <label>Type<select class="input" name="kind">${Object.entries(kinds).map(([k,t])=>`<option value="${k}" ${k===(e.kind||'exam')?'selected':''}>${t}</option>`).join('')}</select></label>
      ${e.id?'':`<label>Course<select class="input" name="course"><option value="">None</option>${courses.map(c=>`<option value="${c.id}">${esc(c.name)}</option>`).join('')}</select></label>`}
      <label>Date<input class="input" type="date" name="date" required value="${esc(e.date||'')}"></label>
      <label>Starts<input class="input" type="time" name="start" value="${esc(e.start||'')}"></label><label>Ends<input class="input" type="time" name="finish" value="${esc(e.finish||'')}"></label>
      <label>Place<input class="input" name="place" maxlength="140" value="${esc(e.place||'')}"></label><label class="wide">Notes<input class="input" name="notes" maxlength="400" value="${esc(e.notes||'')}"></label></div>
      ${e.quote?note(`${e.source}: “${e.quote}”`):''}${e.url?`<p><a href="${esc(e.url)}" target="_blank" rel="noopener noreferrer">Open the source</a></p>`:''}
      <div class="study-row"><button class="btn hot">Save</button>${btn('cancel','Cancel')}${e.id?btn('remove','Remove',e.id,'danger'):''}</div></form>`;
  }

  // ---- the assistant
  const chat={cid:'',data:null,open:false,sending:false,draft:new Map(),timer:0};
  const box=document.createElement('div');
  box.id='learn-chat';
  const url=()=>`/api/learn/${chat.cid||'home'}/chat`;
  function starters(){
    const {course,topic,section}=Learn.here();
    if(topic)return ['Explain this topic from the start','Give me a harder problem like this one','Quiz me on this'];
    if(section==='cards')return ['Explain this card','Make this card clearer'];
    if(course)return ['What should I study first?','When are my exams?','What’s new in this course?'];
    return [...(canFind()?['Make a course for ']:[]),'When are my exams?','What’s new?'];
  }
  const bubble=m=>m.role==='user'?`<div class="lc-user">${esc(m.content)}</div>`
    :`<div class="lc-reply body">${md(m.content,false,true)}${m.changes.length?`<div class="lc-changes"><ul>${m.changes.map(c=>`<li>${esc(c)}</li>`).join('')}</ul>${m.undo?`<button type="button" class="btn" data-lc="undo" data-value="${m.id}">Undo</button>`:''}</div>`:''}</div>`;
  function draw(){
    const visible=S.view==='learn' && modesOn() && !S.away;
    box.hidden=!visible;
    document.body.toggleAttribute('data-learn-chat',visible && chat.open);
    if(!visible)return;
    if(!chat.open){
      box.innerHTML=`<button type="button" class="btn hot lc-open" data-lc="toggle">${icon('spark')}Ask AI</button>`;
      return;
    }
    const {course,topic}=Learn.here(), job=chat.data?.job||{}, list=chat.data?.messages||[];
    if(!box.querySelector('.lc-panel')){
      box.innerHTML=`<section class="lc-panel" aria-label="Learn assistant"><header><div><strong>Ask AI</strong><small id="lc-about"></small></div>
        <button type="button" class="textlink" data-lc="clear">Clear</button><button type="button" class="round" data-lc="toggle" aria-label="Close">${icon('close')}</button></header>
        <div id="lc-list" aria-live="polite"></div>
        <form id="lc-form"><textarea class="input" id="lc-text" rows="1" maxlength="8000" aria-label="Message" placeholder="Ask, or say what to change"></textarea><button class="btn hot" id="lc-go"></button></form></section>`;
      $('lc-text').value=chat.draft.get(chat.cid)||'';
    }
    $('lc-about').textContent=topic?topic.name:course?course.name:'All courses';
    const el=$('lc-list'), end=el.scrollHeight-el.scrollTop-el.clientHeight<80;
    el.innerHTML=list.map(bubble).join('')
      +(job.busy?`<div class="lc-reply body">${job.text?md(job.text,true,true):''}<div class="learn-busy" role="status"><i></i>${esc(job.step?job.step[0].toUpperCase()+job.step.slice(1)+'…':job.text?'Writing…':'Thinking…')}</div></div>`:'')
      +(job.error?`<div class="learn-alert" role="alert">${esc(job.error)}</div>`:'')
      +(!list.length&&!job.busy?`${note('Ask about anything on this page, or say what to change: topics, cards, problems, sources or exam dates. You can undo the latest change.')}<div class="lc-starters">${starters().map(s=>`<button type="button" class="btn" data-lc="starter" data-value="${esc(s)}">${esc(s.trim())}</button>`).join('')}</div>`:'');
    if(end || chat.sending)el.scrollTop=el.scrollHeight;
    $('lc-go').innerHTML=job.busy?icon('stop'):icon('send');
    $('lc-go').setAttribute('aria-label',job.busy?'Stop':'Send');
  }
  async function open(cid){
    if(!ready)start();
    clearTimeout(chat.timer);
    if(cid!==chat.cid){chat.cid=cid;chat.data=null;box.innerHTML='';}
    if(chat.open && modesOn() && !S.away)await fetchChat();
    queueMicrotask(draw);
  }
  async function fetchChat(){
    const cid=chat.cid;
    try{
      const [data]=await Promise.all([GET(url()),loadMath()]);
      if(cid!==chat.cid)return;
      chat.data=data;
      if(data.job.busy)poll();
    }catch(e){if(cid===chat.cid)chat.data={messages:[],job:{error:e.message}};}
  }
  function poll(){
    clearTimeout(chat.timer);
    const cid=chat.cid;
    chat.timer=setTimeout(async()=>{
      try{
        const data=await GET(url());
        if(cid!==chat.cid)return;
        chat.data=data;
        draw();
        if(data.job.busy)return poll();
        if(data.job.open)go('#/learn/'+data.job.open);
        else if(data.job.changed)await Learn.reload();
      }catch{if(cid===chat.cid)poll();}
    },document.hidden?3000:450);
  }
  async function send(text){
    if(!text.trim())return;
    chat.sending=true;
    try{
      chat.data=await POST(url(),{action:'send',text,...Learn.context()});
      chat.draft.delete(chat.cid);
      $('lc-text').value='';
      size();
      draw();
      poll();
    }catch(e){toast(e.message,true)}
    finally{chat.sending=false}
  }
  function size(){const t=$('lc-text');if(t){t.style.height='auto';t.style.height=Math.min(160,t.scrollHeight+2)+'px'}}
  // app.js loads after this file, so its helpers are only there once the page starts.
  let ready=false;
  function start(){
    ready=true;
    chat.open=store.get('learn-chat',false);
    document.body.append(box);
    box.addEventListener('click',async event=>{
      const el=event.target.closest('[data-lc]');
      if(!el)return;
      const {lc,value}=el.dataset;
      try{
        if(lc==='toggle'){
          chat.open=!chat.open;
          store.set('learn-chat',chat.open);
          box.innerHTML='';
          if(chat.open)await fetchChat();
          draw();
          if(chat.open)$('lc-text').focus({preventScroll:true});
          else box.querySelector('.lc-open')?.focus({preventScroll:true});
        }
        if(lc==='starter'){
          if(value.endsWith(' ')){$('lc-text').value=value;chat.draft.set(chat.cid,value);$('lc-text').focus();}
          else await send(value);
        }
        if(lc==='clear'&&confirm('Clear this conversation? Changes it made stay.')){chat.data=await POST(url(),{action:'clear'});draw();}
        if(lc==='undo'){chat.data=await POST(url(),{action:'undo',id:value});draw();await Learn.reload();toast('Undone.');}
      }catch(e){toast(e.message,true)}
    });
    box.addEventListener('submit',event=>{
      event.preventDefault();
      if(chat.data?.job?.busy)POST(url(),{action:'stop'}).catch(e=>toast(e.message,true));
      else send($('lc-text').value);
    });
    box.addEventListener('input',event=>{if(event.target.id==='lc-text'){chat.draft.set(chat.cid,event.target.value);size()}});
    box.addEventListener('keydown',event=>{
      if(event.key==='Enter'&&!event.shiftKey&&event.target.id==='lc-text'&&!event.isComposing&&matchMedia('(pointer:fine)').matches){event.preventDefault();$('lc-form').requestSubmit();}
      if(event.key==='Escape'){event.stopPropagation();box.querySelector('[data-lc=toggle]').click();}
    });

    // ---- actions on the desk and calendar
    const doing=task=>Learn.perform(task);
    main.addEventListener('click',event=>{
      const el=event.target.closest('[data-plan]');
      if(!el)return;
      const {plan:what,value}=el.dataset;
      if(what==='check')doing(async()=>{el.textContent='Checking…';el.disabled=true;await act({action:'check'});toast(plan.news.some(n=>!n.seen)||plan.mail.action.some(m=>!m.seen)?'Checked. New updates are listed.':'Nothing new.')});
      if(what==='seen')doing(async()=>{await act({action:'seen'});await loadState();renderNav();});
      if(what==='mail-on')doing(()=>act({action:'settings',mail:true},'Reading your mail. This can take a minute.'));
      if(what==='mail'){const [id,to]=value.split(' ');doing(async()=>{await act({action:'mail',id,to});await loadState();renderNav();});}
      if(what==='undrive')doing(()=>act({action:'settings',drives:plan.settings.drives.filter((_,i)=>i!==Number(value))}));
      if(what==='unfolder')doing(()=>act({action:'settings',folder:''},'Stopped watching. Files already added stay in your courses.'));
      if(what==='month'){month=value==='0'?null:new Date(month.getFullYear(),month.getMonth()+Number(value),1);Learn.paint();}
      if(what==='new'||what==='edit'){
        doing(async()=>{
          if(what==='new')S.state.learn_courses=(await GET('/api/learn')).courses;
          editing=what==='edit'?{...plan.events.find(e=>e.id===value)}:{date:value};
          queueMicrotask(()=>{const f=$('plan-event');f?.scrollIntoView({block:'nearest'});f?.elements.title.focus({preventScroll:true})});
        });
      }
      if(what==='cancel'){editing=null;Learn.paint();}
      if(what==='remove'&&confirm('Remove this date from the calendar?'))doing(async()=>{await act({action:'remove-event',id:value},'Removed.');editing=null;});
    });
    main.addEventListener('toggle',event=>{
      const name=event.target.dataset?.mail;
      if(name)openMail[event.target.open?'add':'delete'](name);
    },true);
    main.addEventListener('change',event=>{
      const file=event.target.dataset.folderFile;
      if(file){
        const course=event.target.value==='-'?'':event.target.value;
        event.target.disabled=true;
        return doing(()=>act({action:'folder-file',path:file,course},course?'Added to the course.':'Left out.'));
      }
      const key=event.target.dataset.planSet;
      if(!key)return;
      const value=event.target.type==='checkbox'?event.target.checked:key==='every'?Number(event.target.value):event.target.value;
      doing(()=>act({action:'settings',[key]:value},'Saved.'));
    });
    main.addEventListener('input',event=>{if(event.target.id==='course-name')courseName=event.target.value});
    main.addEventListener('submit',event=>{
      if(event.target.id==='plan-drive'){
        event.preventDefault();
        const link=$('plan-drive-link').value.trim();
        doing(()=>act({action:'drive',url:link},'Folder added.'));
      }
      if(event.target.id==='plan-folder'){
        event.preventDefault();
        const folder=$('plan-folder-path').value.trim();
        doing(()=>act({action:'settings',folder},'Watching the folder.'));
      }
      if(event.target.id==='plan-event'){
        event.preventDefault();
        const data=Object.fromEntries(new FormData(event.target));
        doing(async()=>{await act({action:'event',...data,...(editing.id?{id:editing.id}:{})},'Saved.');editing=null;});
      }
    });
  }
  return {load,fresh,nav,desk,calendar,createForm,nextExam,open,draw,created:()=>{courseName=''}};
})();
