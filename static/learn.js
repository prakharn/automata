'use strict';
const Learn = (() => {
  // Each course lists its own assessments, read from the handout or changed by the student.
  const exams=()=>(course?.assessments||[]).map(a=>a.name);
  const rel=t=>t.relevance?.[exam]??0;
  const AUTO='Auto';
  const kinds=['Handout','PYQ','Tutorial','Lab sheets','Slides','Notes','Textbook','Reference book'];
  const uploadKinds=[AUTO,...kinds];
  const kindLabels={[AUTO]:'Auto · AI categorizes'};
  // Mirrors core/learn.py: books and archives may be up to 160 MB.
  const books=['Textbook','Reference book'];
  const maxMB=(kind,name='')=>kind===AUTO||/\.(zip|rar|7z)$/i.test(name)||books.includes(kind)?160:32;
  const dropText={
    Auto:['Dump files or a .zip — AI categorizes each one','PDF, DOCX, PPT/PPTX, images, text, or .zip/.rar/.7z · up to 160 MB'],
    PYQ:['Add past papers','PDF, DOCX, PPT/PPTX, images, text, or .zip/.rar/.7z · 32 MB each'],
    'Lab sheets':['Add lab sheets','PDF, DOCX, PPT/PPTX, images, text, or .zip/.rar/.7z · 32 MB each'],
    Slides:['Add lecture slides','PPT, PPTX, PDF, images, text, or .zip/.rar/.7z · 32 MB each'],
    Textbook:['Add a textbook','PDF, DOCX, text, or .zip/.rar/.7z · up to 160 MB · its chapters shape the concept map'],
    'Reference book':['Add a reference book','PDF, DOCX, text, or .zip/.rar/.7z · up to 160 MB · searched for lessons and checks, never drives the map'],
  };
  const tabs=[['map','Concept map'],['cards','Flashcards'],['stats','Stat wheel'],['materials','Materials']];
  const outcomes={solved:'Solved',missed:'Missed',stuck:'Need help',easy:'Too easy'};
  let course, library=[], section, topic, sequence=0, timer, busy=false, error='', progress='';
  let exam='', index=0, revealed=false, flipped=false, scale=1, selectedCard, focusAfter='';
  // On a phone a page's long side panel opens as a sheet; keyed by section so changing page closes it.
  let sheet='';
  const sheetOpen=name=>sheet===section+':'+name;
  const sheetBtn=(name,text)=>`<button type="button" class="sheet-btn" data-study="sheet" data-value="${name}" aria-expanded="${sheetOpen(name)}">${icon('layers')}${esc(text)}</button>`;
  const sheetHead=(name,title)=>`<div class="sheet-head"><strong>${esc(title)}</strong><button type="button" class="round" data-study="sheet" data-value="${name}" aria-label="Close">${icon('close')}</button></div>`;
  const sheetScrim=name=>sheetOpen(name)?`<button type="button" class="sheet-scrim" data-study="sheet" data-value="${name}" aria-label="Close"></button>`:'';
  const inputs=new Map();
  // Import from linked sources (LMS, Classroom, Drive). `lms` is the open picker.
  let lms=null;
  const canImport=()=>S.state.on_pc && !S.away;
  const fileSize=n=>n>=1048576?(n/1048576).toFixed(1)+' MB':Math.max(1,Math.round(n/1024))+' KB';
  const lmsStates={updated:'Updated',added:'Added',passed:'Left out before',removed:'Removed from this course',here:'Same name already here',notice:'Looks like a notice or mark list',unreadable:'Can’t be read',skipped:'Couldn’t be read'};
  const lmsPost=data=>POST(apiPath(course.id)+'/lms',data);
  function lmsPanel(){
    if(!canImport())return '';
    const links=course.links||[], off=course.job.busy||busy?'disabled':'';
    const act=(a,text,cls='')=>`<button type="button" class="btn ${cls}" data-study="${a}" ${off}>${esc(text)}</button>`;
    let body;
    if(lms?.files){
      const sections=Map.groupBy(lms.files,f=>f.section||'Files');
      body=`${info(lms.pick.name)}<div class="study-row">${act('lms-all','Select all')}${act('lms-none','Select none')}</div>
        <div class="lms-files">${[...sections].map(([name,files])=>`<h3>${esc(name)}</h3>${files.map(f=>`<label>
          <input type="checkbox" data-lms-file="${esc(f.id)}" ${lms.picked.has(f.id)?'checked':''} ${f.state==='unreadable'?'disabled':''}>
          <span>${esc(f.name)}<small>${fileSize(f.size)}${f.item&&!f.name.startsWith(f.item)?' · '+esc(f.item):''}${lmsStates[f.state]?' · '+lmsStates[f.state]:''}${f.error?' · '+esc(f.error):''}</small></span></label>`).join('')}`).join('')||info('This course has no files.')}</div>
        ${info(profileById(draft().profile)?'Files are sorted into categories with '+routeLabel(profileById(draft().profile))+', which sees their names and an excerpt.':'Files are sorted into categories by name. Choose a route under Generate with to sort them with AI.')}
        <div class="study-row"><button type="button" class="btn hot" data-study="lms-import" id="lms-go" ${off||!lms.picked.size?'disabled':''}>Add ${plural(lms.picked.size,'file')}</button>${act('lms-close','Cancel')}</div>`;
    }else if(lms?.courses){
      body=lms.courses.length?`<label>Course<select class="input" id="lms-course">${lms.courses.map((c,i)=>`<option value="${i}">${esc(c.name)} · ${esc(c.connector)}</option>`).join('')}</select></label>
        <div class="study-row">${act('lms-files','Show files','hot')}${act('lms-close','Cancel')}</div>`
        :info(lms.problems?.length?lms.problems.join(' '):lms.connected?'No courses found.':'No connector offers course files yet. Add one in Settings → Add-ons → Connectors. If yours is already there, click Refresh tools.')+act('lms-close','Close');
    }else body=`${links.length?`<ul class="lms-links">${links.map((x,i)=>`<li><span>${esc(x.name)}<small>${esc(x.connector)}${x.course==='mail'?' · mail and dates only':''}</small></span>
          ${x.course==='mail'?'':`<button type="button" class="textlink" data-study="lms-files" data-value="${i}" ${off}>Files</button>`}
          <button type="button" class="textlink" data-study="lms-unlink" data-value="${i}" ${off} aria-label="Unlink ${esc(x.name)}">Unlink</button></li>`).join('')}</ul>`
        :info('Automata can look for this course in your LMS, Classroom, mail and Drive folders, import its files and find the exam dates.')}
      <div class="study-row">${act('lms-find',links.length?'Look for more':'Find my material',links.length?'':'hot')}${act('lms-courses','Pick a course')}</div>
      <form id="lms-folder" class="study-row"><input class="input" id="lms-folder-link" type="url" required aria-label="Drive folder link" placeholder="https://drive.google.com/drive/folders/…"><button class="btn" ${off}>Open Drive folder</button></form>`;
    return `<section class="lms-import"><h2>Linked sources</h2>${body}</section>`;
  }
  async function pickFiles(pick){
    const cid=course.id;
    progress='Listing files in '+pick.name+'…';paint();
    const {files}=await lmsPost({action:'files',connector:pick.connector,course:pick.id});
    if(course?.id!==cid)return;
    lms={cid,pick,files,picked:new Set(files.filter(f=>['new','updated'].includes(f.state)).map(f=>f.id))};
  }
  async function lmsAction(action,value){
    const cid=course.id, current=()=>course?.id===cid;
    if(action==='stop')await lmsPost({action});
    if(action==='close')lms=null;
    if(action==='courses'){
      progress='Asking your sources for your courses…';paint();
      const found=await lmsPost({action});
      if(current())lms={cid,...found};
    }
    if(action==='files'){
      const x=course.links[Number(value)];
      await pickFiles(lms?.courses?lms.courses[Number($('lms-course').value)]:{connector:x.connector,id:x.course,name:x.name});
    }
    if(action==='folder'){
      progress='Opening the folder…';paint();
      const pick=await lmsPost({action,link:value});
      if(current())await pickFiles(pick);
    }
    if(action==='find'){
      const profile=draft().profile;
      await POST('/api/learn/plan',{action:'create',course:cid,name:course.name,profile,build:!course.topics.length});
      if(current())setCourse(await GET(apiPath(cid)));
    }
    if(action==='all'||action==='none')lms.picked=new Set(action==='all'?lms.files.filter(f=>f.state!=='unreadable').map(f=>f.id):[]);
    if(action==='import'){
      const c=await lmsPost({action,connector:lms.pick.connector,course:lms.pick.id,name:lms.pick.name,files:[...lms.picked],passed:lms.files.filter(f=>!lms.picked.has(f.id)).map(f=>f.id),profile:draft().profile,revision:course.revision});
      if(current()){lms=null;setCourse(c);}
    }
    if(action==='unlink'&&confirm('Unlink this source? Files you added stay, and Automata stops checking it.')){
      const x=course.links[Number(value)];
      const c=await lmsPost({action,connector:x.connector,course:x.course});
      if(current())setCourse(c);
    }
  }
  const draft=()=>inputs.get(course.id);
  const path=(tab='',id='')=>'#/learn'+(course?'/'+course.id:'')+(tab?'/'+tab:'')+(id?'/'+id:'');
  const apiPath=id=>'/api/learn/'+id;
  const link=(t,tab,id='',cls='')=>`<a class="${cls}" href="${path(tab,id)}">${tab==='topic'?mathLabel(t):esc(t)}</a>`;
  const button=(act,text,value='',cls='')=>`<button type="button" class="btn ${cls}" data-study="${act}" data-value="${esc(value)}">${act==='type'?mathLabel(text):esc(text)}</button>`;
  const last=q=>q.attempts.at(-1);
  const cards=()=>course.topics.flatMap(t=>t.cards.map(c=>({...c,topic:t}))).sort((a,b)=>a.due-b.due);
  const due=()=>cards().filter(c=>c.due<=Date.now()/1000);
  const info=text=>`<p class="study-note">${esc(text)}</p>`;
  const date=n=>new Date(n*1000).toLocaleString([],{day:'numeric',month:'short',hour:'numeric',minute:'2-digit'});
  const listing=()=>'<a class="study-back" href="#/learn">← All courses</a>';
  const courseLink=t=>link(t.name,'topic',t.id,'study-link');
  const math = text => md(text,false,true);
  function options(values,current,labels={}){
    return values.map(v=>`<option value="${esc(v)}" ${v===current?'selected':''}>${esc(labels[v]||v)}</option>`).join('');
  }
  function setCourse(c) {
    if(c && c.id!==lms?.cid)lms=null;
    course=c;
    topic=c?.topics.find(t=>t.id===parseHash().topic);
    if(c && !inputs.has(c.id)) inputs.set(c.id,{profile:c.profile||defaultProfile()?.id||'',scope:c.scope,kind:AUTO,notes:'',name:'',update:''});
    if(c && !exams().includes(exam)){
      const saved=store.get('exam.'+c.id,'');
      exam=[saved,saved==='Compre'?'Finals':''].find(e=>e&&exams().includes(e))||exams()[0]||'';
    }
  }
  async function load(route) {
    clearTimeout(timer);
    const seq=++sequence;
    focusAfter='';
    error=''; revealed=flipped=false; index=0; selectedCard=null; scale=1;
    section=route.section;
    setCourse(null);
    Study.open(route.course==='calendar'?'':route.course||'');
    if(!modesOn())return;
    try{
      if(route.course==='calendar'){
        section='calendar';
        await Study.load();
      }else if(route.course){
        const [c]=await Promise.all([GET(apiPath(route.course)),loadMath()]);
        if(sequence!==seq)return;
        setCourse(c);
        if(!section || !c.topics.length || section==='topic' && !topic)section=c.topics.length?'map':'materials';
        if(section==='topic' && topic){
          index=Math.max(0,topic.problems.findIndex(q=>route.problem?q.id===route.problem:!last(q)));
        }
      }else{
        [{courses:library}]=await Promise.all([GET('/api/learn'),Study.load()]);
      }
    }catch(e){error=e.message}
  }
  // After the assistant changed something: fetch it again and stay on the same page.
  async function reload(){
    if(S.view!=='learn')return;
    const seq=sequence;
    try{
      if(!course){
        const [{courses}]=await Promise.all([GET('/api/learn'),Study.load()]);
        if(seq===sequence)library=courses;
      }else{
        const c=await GET(apiPath(course.id));
        if(seq!==sequence)return;
        const problem=topic?.problems[index]?.id;
        setCourse(c);
        if(section==='topic'&&!topic)section='map';
        if(!c.topics.length)section='materials';
        if(topic)index=Math.max(0,topic.problems.findIndex(q=>q.id===problem));
      }
    }catch(e){error=e.message}
    if(seq===sequence)paint();
  }
  const context=()=>course?{section,topic:topic?.id||'',problem:section==='topic'?topic?.problems[index]?.id||'':'',card:section==='cards'?selectedCard||'':''}:{section:section||'home'};
  const here=()=>({course,topic:section==='topic'?topic:null,section});
  function paint(){
    if(S.view!=='learn')return;
    const previous=main.querySelector('.map-scroll');
    main.innerHTML=view();
    const map=main.querySelector('.map-scroll');
    if(previous && map)map.scrollTo(previous.scrollLeft,previous.scrollTop);
    window.Automata?.mount();
    mount();
  }
  function mount(){
    clearTimeout(timer);
    if(!course){Study.fresh();return}
    const map=main.querySelector('.map-scroll');
    if(map && scale===1 && !map.dataset.fitted){
      const surface=map.querySelector('.map-surface');
      const fit=Math.min(1,map.clientWidth/surface.offsetWidth);
      if(fit>=.65 && fit<1){
        scale=fit;
        surface.style.transform='scale('+fit+')';
        surface.parentNode.style.width=surface.offsetWidth*fit+'px';
        surface.parentNode.style.height=surface.offsetHeight*fit+'px';
        main.querySelector('[data-study=zoom][data-value="0"]').textContent=Math.round(fit*100)+'%';
      }
      map.dataset.fitted='1';
    }
    if(course.job.busy){
      const current=sequence;
      const url=apiPath(course.id);
      const panel=main.querySelector('.learn-live');
      const active=()=>current===sequence && S.view==='learn' && panel?.isConnected;
      const scene=panel && createScene(panel.querySelector('.study-stage'),panel.querySelector('.study-pal'));
      scene?.wear(outfit(course.job),jobFile(course.job));scene?.feed(sceneBits(course.job));scene?.start();
      async function tick(){
        if(!active())return;
        try{
          const job=await GET(url+'/job');
          if(!active())return;
          if(job.busy){
            if(JSON.stringify(job)!==JSON.stringify(course.job)){
              course.job=job;
              panel.querySelector('.study-draft').innerHTML=draftPreview(job);
              panel.querySelector('canvas')?.dispatchEvent(new Event('discovery'));
              scene?.wear(outfit(job),jobFile(job));scene?.feed(sceneBits(job));
            }
            timer=setTimeout(tick,document.hidden?4000:850);
            return;
          }
          const result=await GET(url);
          if(!active())return;
          if(current!==sequence || S.view!=='learn')return;
          const revised=course.job.revise, imported=course.job.importing;
          setCourse(result);
          // A change can rewrite the scope; keep the build form in step so a rebuild doesn't undo it.
          if(revised && !result.job.error)draft().scope=result.scope;
          if(!revised && !imported && !result.job.busy && !result.job.error && section==='materials' && result.topics.length){
            go(path('map'));return;
          }
          if(!result.job.busy && focusAfter && topic){
            index=Math.max(0,topic.problems.findIndex(q=>!last(q) && q.exam===exam && (focusAfter==='*'||q.kind===focusAfter)));
            focusAfter='';
          }
          paint();
        }catch(e){if(current===sequence){error=e.message;paint()}}
      }
      timer=setTimeout(tick,850);
    }else if(section==='cards' && !due().length && cards().length){
      timer=setTimeout(()=>{if(S.view==='learn')paint()},Math.min(60000,Math.max(400,cards()[0].due*1000-Date.now()+200)));
    }
  }
  function home(){
    return `<div class="learn-intro">
      <div><h1 class="tagword" data-word="Learn">${tagWord('Learn',2)}</h1><p>Turn course material into a concept map, practice problems and spaced reviews.</p>
        ${Study.createForm()}</div>
      <button class="sculpture" aria-label="Expand the learning core"><canvas id="core"></canvas></button>
    </div>
    ${library.length?`<h2>My courses</h2><div class="learn-library">${library.map(c=>`<a href="#/learn/${c.id}" data-course="${c.id}" title="Right-click for options">${icon('folder')}<strong>${esc(c.name)}</strong>${icon('chevron')}</a>`).join('')}</div>`:''}
    ${Study.desk()}`;
  }
  function draftPreview(job){
    const {topics=0,problems=0,cards=0}=job.counts||{};
    return `<div class="study-kicker">${job.importing?'Finding material':'Live draft'} · ${esc(job.target||'Learn')}</div>
      <strong role="status">${esc(job.message)}</strong>
      ${job.revise||job.importing?'':`<div class="study-note">${job.practice?problems+' problems':topics+' topics'} · ${cards} recall cards</div>`}
      ${(job.rows||[]).slice().reverse().map((row,i)=>`<div class="draft-item">
        ${row.links.map(x=>mathLabel(x)).join(' + ')}${row.links.length?' → ':''}<b>${mathLabel(row.title)}</b>
        ${!i&&row.detail?`<div class="study-note">${mathLabel(row.detail)}</div>`:''}</div>`).join('')}`;
  }
  // What the core has to sort, as [topic, what belongs to it]: draft topics, then findings from the material.
  function sceneBits(job){
    const file=jobFile(job);
    const drafts=(job.rows||[]).filter(r=>r.title.length<=60).map(r=>[r.title,r.links[0] ? 'builds on '+r.links[0] : '']);
    const found=[...drafts,...(job.bits||[]).filter(Array.isArray)];
    return found.length ? found : [[course.name,file||''],...course.topics.slice(0,12).map(t=>[t.name,''])];
  }
  const jobFile=job=>job.message?.match(/^Reading \d+ of \d+: (.+?)(?: · |$)/)?.[1].split('/').pop().replace(/\.\w{2,5}$/,'').replace(/_/g,' ')||'';
  // What the core wears says which kind of work is going on.
  function outfit(job){
    const now=job.message||'';
    if(job.practice||/problem|answer/i.test(now))return 'scientist';
    if(/handwriting|scanned|^(?:Sorting|Indexing|Outlin|Consolidat|Reading course)/i.test(now))return 'reader';
    return job.importing||/^(?:Looking|Listing|Searching|Finding)/.test(now) ? 'detective' : 'scholar';
  }
  function workshop(job){
    return `<section class="learn-live">
      <div class="study-stage" aria-hidden="true"><div class="study-pal"><canvas id="core" data-study-core></canvas><span></span><i><b></b></i></div></div>
      <div class="study-draft">${draftPreview(job)}</div>${job.importing&&canImport()?button('lms-stop','Stop'):''}</section>`;
  }
  function view(){
    if(!modesOn())return '<div class="learn-page">Learn is off for phones. Turn it on in Settings → Phone access on the PC.</div>';
    const notice=error||course?.job.error;
    const message=progress||course?.job.message;
    let content;
    if(!course)content=section==='calendar'?listing()+Study.calendar():home();
    else{
      const views={materials,stats,cards:review,topic:lesson,map:conceptMap};
      const body=Object.hasOwn(views,section)?views[section]():materials();
      content=`${listing()}<div class="learn-title"><h1>${esc(course.name)}</h1>
        ${course.topics.length&&exams().length?`<div class="exam-switch" aria-label="Assessment">${course.assessments.map(a=>`<button data-study="exam" data-value="${esc(a.name)}" aria-pressed="${a.name===exam}" ${a.weight||a.coverage?`title="${esc([a.weight,a.coverage].filter(Boolean).join(' · '))}"`:''}>${esc(a.name)}</button>`).join('')}</div>`:''}</div>
        ${course.topics.length?`<nav class="learn-tabs">${tabs.map(([id,name])=>`<a href="${path(id)}" ${(section==='topic'?'map':section)===id?'aria-current="page"':''}>${name}${id==='cards' && due().length?` <b>${due().length}</b>`:''}</a>`).join('')}</nav>`:''}
        ${Study.nextExam(course.id)}
        ${course.job.notice?info(course.job.notice):''}
        ${course.dirty?info('Source list changed. Rebuild the map in Materials to refresh its references.'):''}
        ${body}`;
    }
    return `<section class="learn-page">${notice?`<div role="alert" class="learn-alert">${esc(notice)}</div>`:''}
      ${course?.job.busy?workshop(course.job):message?`<div class="learn-busy" role="status"><i></i>${esc(message)}</div>`:''}${content}</section>`;
  }
  function materials(){
    const d=draft();
    const routes=S.state.profiles;
    const profile=profileById(d.profile);
    const list=course.materials.map(m=>`<div class="material-row">
      <button data-study="source" data-value="${m.id}"><strong>${esc(m.name)}</strong>
        <small>${m.kind}${m.kind==='Reference book'?' · lookup only':''} · ${m.size.toLocaleString()} characters${m.scanned?' · OCR':''}</small></button>
      <select class="input material-kind" aria-label="Category for ${esc(m.name)}" data-retype="${m.id}">${options(kinds,m.kind)}</select>
      <button aria-label="Remove ${esc(m.name)}" data-study="remove" data-value="${m.id}">${icon('trash')}</button></div>`).join('');
    return `<div class="learn-columns">
      <div><div class="spread"><h2>Course materials</h2><select aria-label="Material type" data-lesson-input="kind" class="input">${options(uploadKinds,d.kind,kindLabels)}</select></div>
        <label class="dropzone" id="study-drop">${icon('plus')}<strong>${dropText[d.kind]?.[0]||'Add '+d.kind.toLowerCase()+' files'}</strong>
        <small>Drop files or browse · ${dropText[d.kind]?.[1]||'PDF, DOCX, PPTX, images, text, or .zip/.rar/.7z · 32 MB each'}</small>
        <input type="file" multiple id="course-files" aria-label="Upload course materials"></label>
        ${lmsPanel()}
        <details class="paste-material" ${d.notes?'open':''}><summary>Paste material</summary>
        <input class="input" data-lesson-input="name" placeholder="Source title" value="${esc(d.name)}">
        <textarea class="input" rows="5" data-lesson-input="notes" placeholder="Paste your handout, questions or notes…">${esc(d.notes)}</textarea>
        ${button('paste','Add text')}</details>
        <div class="sheet-row">${sheetBtn('files',`Your files · ${course.materials.length}`)}${sheetBtn('build',(course.topics.length?'Rebuild':'Generate')+' map')}</div>
        <div class="learn-sheet${sheetOpen('files')?' open':''}">${sheetHead('files','Your files')}${list||info('Files you add appear here.')}
        <button class="textlink danger" data-study="delete">Delete course</button></div>${sheetScrim('files')}
        ${coursePlan()}</div>
      <div class="study-panel build-panel learn-sheet${sheetOpen('build')?' open':''}">${sheetHead('build','Build the concept map')}<h2>Assessment scope</h2>
        <label>Coverage and exclusions <small>Optional</small><textarea rows="5" class="input" data-lesson-input="scope" maxlength="4000" placeholder="Quiz 1 covers units 1–2. Midsem ends at eigenvectors. Finals include the full course.">${esc(d.scope)}</textarea></label>
        <label>Generate with<select class="input" data-lesson-input="profile"><option value="">Choose a route</option>${routes.map(p=>`<option value="${p.id}" ${d.profile===p.id?'selected':''}>${esc(routeLabel(p))}</option>`).join('')}</select></label>
        ${profile?info('Course text goes to '+routeLabel(profile)+(profile.local?' on this PC.':' at '+profile.base_url+'.')):'<button class="btn" data-act="routes">Manage model routes</button>'}
        <button class="btn hot" data-study="build" ${!profile||!course.materials.length||course.job.busy||busy?'disabled':''}>${course.topics.length?'Rebuild':'Generate'} concept map ${icon('arrow')}</button>
        ${course.topics.length?info('Rebuilding retains practice and cards for topics with matching names.'):''}
      </div>${sheetScrim('build')}</div><button class="textlink danger desk-only" data-study="delete">Delete course</button>`;
  }
  function coursePlan(){
    const d=draft(), plan=course.assessments||[], updates=course.updates||[];
    const profile=profileById(course.profile);
    const how=!course.topics.length
      ?'Saved with the course and read with your handout when you build the map.'
      :profile?'Updates the assessments, coverage and topic odds with '+routeLabel(profile)+'. Your map, practice and cards stay.'
      :'Build the map with a model route first.';
    return `<section class="course-plan"><h2>Assessments</h2>
      ${plan.length?`<ul class="plan-list">${plan.map(a=>`<li><strong>${esc(a.name)}</strong>${a.weight?`<small>${esc(a.weight)}</small>`:''}
        ${a.coverage?`<p>${esc(a.coverage)}</p>`:''}</li>`).join('')}</ul>`
        :info('Read from the evaluation scheme in your handout when you build the map. Without one, Learn uses Quiz, Midsem and Finals.')}
      <label>Tell Automata about a change <small>Optional</small><textarea class="input" rows="3" maxlength="2000" data-lesson-input="update"
        placeholder="There are no quizzes this semester. Midsem now covers up to Chapter 5. A lab exam worth 20% was added.">${esc(d.update||'')}</textarea></label>
      ${info(how)}
      <button class="btn" data-study="revise" ${course.job.busy||busy||(course.topics.length&&!profile)?'disabled':''}>${course.topics.length?'Apply change':'Save change'} ${icon('arrow')}</button>
      ${updates.length?`<details class="plan-updates"><summary>Your changes · ${updates.length}</summary>
        ${updates.slice().reverse().map(u=>`<div><small>${date(u.at)}</small><p>${esc(u.text)}</p>${u.summary?info(u.summary):''}</div>`).join('')}</details>`:''}
    </section>`;
  }
  function conceptMap(){
    const topics=course.topics;
    const levels=[],columns=[];
    topics.forEach((t,i)=>{
      const level=Math.max(0,...t.prerequisites.map(n=>levels[n]+1));
      levels.push(level);
      (columns[level]??=[]).push(i);
    });
    if(columns.length===1 && topics.length>3){
      const all=columns.pop();
      while(all.length) columns.push(all.splice(0,3));
    }
    const height=Math.max(380,Math.max(...columns.map(c=>c.length))*151+40);
    const width=columns.length*265+16;
    const nodes=[];
    columns.forEach((col,x)=>col.forEach((n,y)=>{
      nodes[n]={x:28+x*265,y:Math.round(height/2+(y-(col.length-1)/2)*151-54)};
    }));
    const edges=[],seen=new Set();
    function connect(a,b,related){
      const key=[a,b].sort().join('-');
      if(seen.has(key))return;
      seen.add(key);
      const start=nodes[a],end=nodes[b],same=start.x===end.x;
      const x1=start.x+207,x2=end.x+(same?207:0),y1=start.y+54,y2=end.y+54;
      const mid=same?x1+36:(x1+x2)/2;
      const line=`M${x1} ${y1} C${mid} ${y1} ${mid} ${y2} ${x2} ${y2}`;
      edges.push(`<path class="${related?'is-related':'is-prereq'}" data-edge="${a} ${b}" d="${line}" ${related?'':'marker-end="url(#arrow-tip)"'}/>`);
    }
    topics.forEach((t,i)=>t.prerequisites.forEach(n=>connect(n,i,false)));
    topics.forEach((t,i)=>t.related.forEach(n=>connect(Math.min(i,n),Math.max(i,n),true)));
    const format=course.formats?.[exam];
    const ordered=[...topics].sort((a,b)=>rel(b)-rel(a));
    return `<div class="map-toolbar"><div class="map-key"><span>Prerequisite →</span><span>┄ Related</span></div>${sheetBtn('relevance',exam+' relevance')}
      <div class="zoom-actions">${button('zoom','−','-1')}${button('zoom',Math.round(scale*100)+'%','0')}${button('zoom','+','1')}</div></div>
      <div class="learn-columns map-columns"><div class="map-scroll" tabindex="0" aria-label="Scrollable concept map">
      <div style="width:${width*scale}px;height:${height*scale}px"><div class="map-surface" style="width:${width}px;height:${height}px;transform:scale(${scale})">
      <svg width="${width}" height="${height}" aria-hidden="true"><defs><marker id="arrow-tip" markerWidth="7" markerHeight="7" refX="6" refY="3.5" orient="auto"><path fill="var(--violet-ink)" d="M0 0L7 3.5L0 7Z"/></marker></defs>${edges.join('')}</svg>
      ${topics.map((t,i)=>`<a class="topic-node" data-node="${i}" href="${path('topic',t.id)}" style="left:${nodes[i].x}px;top:${nodes[i].y}px" title="${esc(t.name)}"><strong>${mathLabel(t.name)}</strong>
        <div><span>Difficulty ${t.difficulty}/10</span><b>${rel(t)}%</b></div><progress value="${rel(t)}" max="100"></progress></a>`).join('')}
      </div></div></div>
      <aside class="study-panel priority learn-sheet${sheetOpen('relevance')?' open':''}">${sheetHead('relevance',exam+' relevance')}<h2>${esc(exam)} relevance</h2>${info('Estimated chance of appearing at least once. Topics can overlap.')}
      ${format&&format!=='Unknown'?`<details><summary>Question formats</summary>${info(format)}</details>`:''}
      ${ordered.map(t=>`<a href="${path('topic',t.id)}"><span>${mathLabel(t.name)}</span><strong>${rel(t)}%</strong></a>`).join('')}</aside>${sheetScrim('relevance')}</div>`;
  }
  function sources(t){
    if(course.dirty)return '';
    return t.sources.map(n=>course.materials[n-1]).filter(Boolean).map(m=>button('source',m.name,m.id,'source-btn')).join('');
  }
  function readings(t){
    if(course.dirty || !t.readings?.length)return '';
    const pages=p=>p.length?(p[0]===p[1]?' · p. '+p[0]:' · pp. '+p[0]+'–'+p[1]):'';
    return `<details class="study-evidence study-readings"><summary>Read in your books</summary>
      ${t.readings.map(r=>`<div class="reading"><button type="button" class="btn source-btn" data-study="source" data-value="${esc(r.id)}">${esc(r.name)}${pages(r.pages)}</button>
        <p>${mathLabel(r.excerpt)}…</p></div>`).join('')}</details>`;
  }
  function lesson(){
    const t=topic;
    const pre=t.prerequisites.map(i=>course.topics[i]);
    const next=course.topics.filter(x=>x.prerequisites.includes(course.topics.indexOf(t)));
    const links=(title,items)=>items.length?`<h3>${title}</h3>${items.map(courseLink).join('')}`:'';
    return `${link('← Concept map','map','','study-back')}<div class="learn-columns lesson-grid">
      <article><div class="study-kicker">Difficulty ${t.difficulty}/10 · ${esc(exam)} relevance ${rel(t)}%</div>
      <h2 class="lesson-title">${mathLabel(t.name)}</h2><div class="body">${math(t.explanation)}</div>
      <details class="study-evidence"><summary>Why this estimate?</summary>${info(t.evidence)}${sources(t)}</details>
      ${readings(t)}
      ${exercise(t)}</article>
      <aside class="study-panel"><h2>Problem types</h2>${info('Select a type to practise it or generate new variants.')}
      ${t.types.map((kind,i)=>button('type',kind,i,'type-btn')).join('')}
      ${links('Prerequisites',pre)}${links('Leads to',next)}${links('Related',t.related.map(i=>course.topics[i]))}
      ${t.cards.length?link('Review topic cards · '+t.cards.length,'cards',t.id,'study-link'):''}
      </aside></div>`;
  }
  // Keep the student's drafts on this device until Check answer is pressed.
  const responses=new Map();
  let recording=null, playback=null, speechId=0;
  function response(q) {
    if(!responses.has(q.id))responses.set(q.id,{text:'',image:'',voice:false,result:null,turns:[],follow:''});
    return responses.get(q.id);
  }
  function silence(){
    speechId++;
    window.speechSynthesis?.cancel();
    playback?.pause();
    playback=null;
  }
  function speak(text) {
    silence();
    const id=speechId;
    const voice=window.speechSynthesis?.getVoices().find(v=>v.localService && v.lang.startsWith('en'));
    let rest=text.replace(/[$*_#]/g,' ').trim();
    async function next(){
      if(id!==speechId || !rest)return;
      // Queue one passage at a time so Stop can cancel the rest of a long lesson.
      let end=rest.length;
      if(end>900){
        const part=rest.slice(0,900);
        const boundary=Math.max(part.lastIndexOf('. '),part.lastIndexOf('? '),part.lastIndexOf('\n'));
        end=boundary>450?boundary+1:part.lastIndexOf(' ')+1 || 900;
      }
      const passage=rest.slice(0,end);
      rest=rest.slice(end).trimStart();
      if(voice){
        const utterance=new SpeechSynthesisUtterance(passage);
        utterance.voice=voice;
        utterance.onend=next;
        speechSynthesis.speak(utterance);
        return;
      }
      try{
        const {wav}=await POST('/api/learn/speak',{text:passage});
        if(id!==speechId)return;
        const bytes=Uint8Array.from(atob(wav),c=>c.charCodeAt(0));
        const url=URL.createObjectURL(new Blob([bytes],{type:'audio/wav'}));
        playback=new Audio(url);
        playback.onpause=()=>URL.revokeObjectURL(url);
        playback.onended=()=>{URL.revokeObjectURL(url);next()};
        await playback.play();
      }catch(e){if(id===speechId)toast(e.message,true)}
    }
    return next();
  }
  function stopAudio(){
    silence();
    if(recording){recording.discard=true;recording.stop()}
  }
  addEventListener('hashchange',stopAudio);
  addEventListener('pagehide',stopAudio);
  async function dictate(q){
    if(recording){recording.stop();return}
    if(!navigator.mediaDevices?.getUserMedia||!window.MediaRecorder)
      throw Error('Microphone recording requires localhost or HTTPS and a compatible browser.');
    const seq=sequence;
    silence();
    const stream=await navigator.mediaDevices.getUserMedia({audio:true});
    const release=()=>stream.getTracks().forEach(track=>track.stop());
    if(seq!==sequence || S.view!=='learn'){release();return}
    const parts=[];
    let recorder;
    try{recorder=new MediaRecorder(stream);recorder.start()}catch(e){release();throw e}
    const session={stop(){
      if(recorder.state!=='inactive')recorder.stop();
      release();
    }};
    recording=session;
    const limit=setTimeout(()=>session.stop(),118000);
    recorder.ondataavailable=e=>parts.push(e.data);
    recorder.onstop=async()=>{
      clearTimeout(limit);
      release();
      recording=null;
      if(session.discard||seq!==sequence)return;
      await perform(async()=>{
        progress='Transcribing on this PC…';paint();
        const ctx=new OfflineAudioContext(1,1,16000);
        const audio=await ctx.decodeAudioData(await new Blob(parts).arrayBuffer());
        const samples=audio.getChannelData(0);
        const pcm=new Int16Array(samples.length);
        for(let i=0;i<samples.length;i++)pcm[i]=Math.max(-32768,Math.min(32767,samples[i]*32768));
        const bytes=new Uint8Array(pcm.buffer);
        let raw='';
        for(let i=0;i<bytes.length;i+=16000)raw+=String.fromCharCode(...bytes.subarray(i,i+16000));
        const transcript=await POST('/api/learn/transcribe',{audio:btoa(raw)});
        const draft=response(q);
        const field=draft.result?'follow':'text';
        draft[field]=(draft[field]+' '+transcript.text).trim();
        draft.voice=true;
      });
    };
  }
  async function photo(file,q){
    const url=URL.createObjectURL(file);
    try{
      const image=new Image();
      image.src=url;
      await image.decode();
      response(q).image=Workspace.jpeg(image);
    }finally{URL.revokeObjectURL(url)}
  }
  function entry(q){
    const r=response(q);
    const fmt=q.format||'written';
    if(r.result){
      const titles={solved:'Correct',missed:'Needs work',unclear:'Unable to grade'};
      return `<div class="worked body"><h3>${titles[r.result.verdict]}</h3>
        ${r.text?`<p class="study-note">Your answer · ${esc(r.text)}</p>`:''}
        ${math(r.result.feedback)}
        <div class="study-row">${button('retry-answer','Try again')}${button('listen','Read feedback')}${button('silence','Stop audio')}</div>
        <div class="study-conversation">${r.turns.map(turn=>`<p><strong>${turn.role==='user'?'You':'Tutor'}</strong></p>${math(turn.content)}`).join('')}</div>
        <textarea class="input" id="study-follow" maxlength="4000" rows="2" placeholder="Ask about a step or explain your reasoning…" aria-label="Ask the tutor">${esc(r.follow)}</textarea>
        <div class="study-row">${button('voice',recording?'Stop recording':'Speak follow-up','',recording?'recording':'')}${button('discuss','Ask tutor')}</div></div>`;
    }
    if(revealed)return '';
    if(fmt==='mcq'){
      return `<fieldset class="answer-options"><legend class="sr-only">Select one answer</legend>${q.choices.map((choice,i)=>
        `<label><input type="radio" name="learn-choice" value="${i}" ${r.text===choice?'checked':''}><span>${String.fromCharCode(65+i)}</span><div class="body">${math(choice)}</div></label>`).join('')}</fieldset>`;
    }
    if(fmt==='blank')return `<input class="input study-blank" id="study-answer" aria-label="Fill in the blank" placeholder="Fill in the blank" value="${esc(r.text)}">`;
    return `<textarea class="input" rows="4" id="study-answer" maxlength="16000" aria-label="Written answer" placeholder="Type your reasoning or record an answer…">${esc(r.text)}</textarea>
      ${r.image?`<div class="answer-photo"><img src="data:image/jpeg;base64,${r.image}" alt="Your handwritten answer">${button('remove-photo','Remove photo')}</div>`:''}
      <div class="study-row answer-tools">
      <label class="btn">Attach photo<input type="file" accept="image/*" id="study-photo"></label>
      ${button('voice',recording?'Stop recording':'Speak answer','',recording?'recording':'')}
      ${button('listen','Read question')}</div>
      ${info(recording?'Listening · stop to transcribe locally.':r.voice?'Edit the transcript before sending. Feedback will be read aloud.':r.image?'Your photo will go to '+routeLabel(profileById(course.profile))+'. Use a vision model.':'English voice input is transcribed on this PC.')}`;
  }
  async function discuss(q){
    const r=response(q);
    if(!r.follow.trim())throw Error('Record or type a follow-up first.');
    const first=[{role:'user',content:r.text||'I submitted a handwritten answer.'},
                 {role:'assistant',content:r.result.feedback}];
    const answer=r.follow.trim();
    const seq=sequence;
    progress='Asking the tutor…';
    paint();
    const result=await POST(apiPath(course.id),{action:'discuss',topic:topic.id,id:q.id,
      revision:course.revision,answer,turns:[...first,...r.turns]});
    if(sequence!==seq||S.view!=='learn')return;
    r.turns.push({role:'user',content:answer},{role:'assistant',content:result.reply});
    r.follow='';
    if(r.voice)speak(result.reply);
  }
  async function checkAnswer(q){
    const r=response(q);
    if(!r.text.trim()&&!r.image)throw Error('Enter an answer first.');
    const seq=sequence;
    progress='Checking your answer…';
    paint();
    const checked=await POST(apiPath(course.id),{action:'check',topic:topic.id,id:q.id,revision:course.revision,
      answer:r.text.trim(),image:r.image});
    if(sequence!==seq||S.view!=='learn')return;
    setCourse(checked.course);
    r.result=checked.result;
    revealed=checked.result.verdict!=='unclear';
    if(r.voice)speak(checked.result.feedback);
  }
  function exercise(t){
    const q=t.problems[index];
    if(course.job.busy)return '';
    if(!q)return `<div class="study-panel practice"><h2>Practice</h2>${info('Generate '+exam+' problems, worked solutions and extra flashcards with '+routeLabel(profileById(course.profile))+'.')}${button('practice','Generate practice','','hot')}</div>`;
    const r=response(q);
    const format={mcq:'Multiple choice',blank:'Fill in the blank',written:'Written response'}[q.format]||'Written response';
    return `<div class="study-panel practice">
      <div class="spread"><h2>Practice</h2><select aria-label="Select problem" data-problem class="input">
        ${t.problems.map((p,i)=>`<option value="${i}" ${index===i?'selected':''}>${i+1} / ${t.problems.length} · ${last(p)?outcomes[last(p)]:'Untried'}</option>`).join('')}</select></div>
      <div class="study-kicker">${mathLabel(q.kind)} · ${q.difficulty}/10 · ${format} · ${esc(q.exam||exam)} · ${q.check==='passed'?'<span title="A separate solution in Python reached the same answer">Answer checked</span>':'<span title="No program has confirmed this answer. Proofs and definitions can’t be checked this way">Not checked</span>'}</div><div class="body">${math(q.question)}</div>
      ${entry(q)}
      <details><summary>Hint</summary><div class="body">${math(q.hint)}</div></details>
      ${revealed || (r.result && r.result.verdict!=='unclear')?`<div class="worked body"><h3>Solution</h3>${math(q.solution)}</div>
      ${r.result && r.result.verdict!=='unclear'?button('next','Next problem →','','hot'):
        `<div class="study-row">${button('attempt','I missed it','missed')}${button('attempt','Solved','solved','hot')}</div>`}`:
      `<div class="study-row">${r.result?'':button('check','Check answer','','hot')}${button('answer','Show solution')}${button('attempt','I’m stuck','stuck')}${button('attempt','Too easy','easy')}</div>`}
      <div class="practice-foot">${button('prev','← Previous')}${button('practice','More problems')}${button('next','Next →')}</div></div>`;
  }
  function review(){
    const deck=cards().filter(c=>!topic||c.topic.id===topic.id);
    const ready=deck.filter(c=>c.due<=Date.now()/1000);
    const c=ready.find(c=>c.id===selectedCard)||ready[0];
    if(c && c.id!==selectedCard){flipped=false;selectedCard=c.id}
    return `<div class="study-review"><div class="spread"><h2>${topic?mathLabel(topic.name):'All topics'}</h2>
      <span class="study-kicker">FSRS · ${ready.length} due / ${deck.length}</span></div>
      ${topic?link('All cards','cards','','study-link'):''}
      ${c?`<section class="study-panel flash"><div class="study-kicker">${mathLabel(c.topic.name)}</div>
        <div class="body prompt">${math(c.front)}</div>
        ${flipped?`<div class="body worked">${math(c.back)}</div><div class="study-row">${['Again','Hard','Good','Easy'].map((name,i)=>button('rate',name,i+1,i===2?'hot':'')).join('')}</div>`:button('flip','Reveal answer','','hot')}</section>`:
        info(deck.length?'All caught up. Next review '+date(deck[0].due)+'.':'Generate practice for a topic to add recall cards.')}
      <details><summary>Review schedule</summary>${deck.map(card=>`<p>${mathLabel(card.front)} · ${card.due?date(card.due):'New'}</p>`).join('')}</details></div>`;
  }
  function stats(){
    const values=course.topics.map(t=>{
      const results=t.problems.flatMap(p=>p.attempts);
      const tally=key=>results.filter(r=>r===key).length;
      const solved=tally('solved'), scored=solved+tally('missed');
      return {t,solved,scored,stuck:tally('stuck'),easy:tally('easy'),rate:scored?solved/scored:0};
    });
    // A triangle is the smallest grid. With one or two topics the remaining
    // vertices stay unlabelled at the baseline until more topics are added.
    const sides=Math.max(3,values.length);
    const axes=Array.from({length:sides},(_,i)=>i);
    function at(i,radius){
      const angle=i*2*Math.PI/sides;
      return [180+Math.sin(angle)*radius,180-Math.cos(angle)*radius];
    }
    const vertex=(i,rate)=>at(i,24+115*rate).join(',');
    const grid=[0,.25,.5,.75,1].map(rate=>
      `<polygon points="${axes.map(i=>vertex(i,rate)).join(' ')}"/>`).join('');
    const outline=axes.map(i=>vertex(i,values[i]?.rate||0)).join(' ');
    const total=values.reduce((n,v)=>n+v.scored,0);
    const solved=values.reduce((n,v)=>n+v.solved,0);
    const overall=total?Math.round(100*solved/total)+'%':'—';
    return `<div class="learn-columns stats-columns"><div class="radar-panel">
      <div class="radar-summary"><strong>${overall}</strong> accuracy · ${solved} of ${total} solved</div>${sheetBtn('practice','Practice by topic')}
      <svg class="stat-wheel" viewBox="0 0 360 360" aria-label="Self-graded accuracy by topic">
      <g class="radar-grid">${grid}${axes.map(i=>`<path d="M180,180 L${vertex(i,1)}"/>`).join('')}</g>
      <polygon class="radar-score" points="${outline}"/>
      ${values.map((v,i)=>{
        const [x,y]=at(i,161);
        const [px,py]=at(i,24+115*v.rate);
        const label=v.scored?Math.round(v.rate*100)+'%':'Unscored';
        return `<a href="${path('topic',v.t.id)}" data-spoke="${i}" aria-label="${esc(v.t.name)} · ${label}">
          <title>${esc(v.t.name)} · ${label} · ${v.solved}/${v.scored} solved</title>
          <path class="spoke-hit" d="M${vertex(i,0)} L${x},${y}"/>
          <circle class="${v.scored?'measured':'unscored'}" cx="${px}" cy="${py}" r="3.7"/>
          <text x="${x}" y="${y}">${pad2(i+1)}</text></a>`;
      }).join('')}</svg>
      ${info('Each ring adds 25 percentage points. Hollow dots mark unscored topics. Skips are tracked separately.')}</div>
      <div class="learn-sheet${sheetOpen('practice')?' open':''}">${sheetHead('practice','Practice by topic')}<h2>Practice by topic</h2><div class="wheel-list"><div><span>Topic</span><span>Solved</span><span>Stuck</span><span>Easy</span></div>
      ${values.map((v,i)=>`<a href="${path('topic',v.t.id)}" data-spoke="${i}"><span>${pad2(i+1)} · ${mathLabel(v.t.name)}</span><span>${v.scored?v.solved+'/'+v.scored:'—'}</span><span>${v.stuck}</span><span>${v.easy}</span></a>`).join('')}</div>
      <h3>Revisit</h3>${course.topics.flatMap(t=>t.problems.filter(q=>['missed','stuck'].includes(last(q))).map(q=>button('revisit',t.name+' · '+q.kind,q.id,'type-btn'))).join('')||info('Missed and stuck problems appear here.')}</div>${sheetScrim('practice')}</div>`;
  }
  async function change(data){
    const cid=course.id, seq=sequence;
    const c=await POST(apiPath(cid),{...data,revision:course.revision});
    if(seq!==sequence||S.view!=='learn')return null;
    if(data.action!=='delete')setCourse(c);
    return c;
  }
  async function perform(task){
    if(busy)return;
    busy=true;
    const seq=sequence;
    error='';
    try{await task()}
    catch(e){
      if(seq===sequence){
        error=e.message;
        toast(error,true);
      }
    }finally{
      busy=false;
      progress='';
      if(seq===sequence && S.view==='learn'){
        paint();
        main.querySelector('.learn-live')?.scrollIntoView({block:'nearest'});
      }
    }
  }
  function readBase64(file){
    return new Promise((resolve,reject)=>{
      const reader=new FileReader();
      reader.onload=()=>resolve(reader.result.split(',')[1]);
      reader.onerror=()=>reject(reader.error);
      reader.readAsDataURL(file);
    });
  }
  async function upload(files){
    const seq=sequence, d=draft(), kind=d.kind;
    if(!files.length)return;
    if(kind===AUTO && !d.profile)
      throw Error('Choose a model route under Generate with for AI auto-categorization, or pick a material type.');
    const failures=[], valid=[];
    for(const file of files){
      const mb=file.size/1024/1024, limit=maxMB(kind,file.name);
      if(mb>limit){
        failures.push(file.name+' · '+(limit===160
          ?`${Math.round(mb)} MB is over the 160 MB limit. Upload it in parts.`
          :`${Math.round(mb)} MB is over the 32 MB limit. Split it, or use Auto / Textbook / Reference book.`));
      }else valid.push(file);
    }
    const batches=[];
    let current=[], bytes=0;
    const BATCH_BYTES=48*1024*1024, BATCH_COUNT=25;
    for(const file of valid){
      if(current.length && (current.length>=BATCH_COUNT || bytes+file.size>BATCH_BYTES)){
        batches.push(current);
        current=[]; bytes=0;
      }
      current.push(file); bytes+=file.size;
    }
    if(current.length)batches.push(current);
    for(const batch of batches){
      if(seq!==sequence || S.view!=='learn')return;
      const label=batch.length===1?batch[0].name:batch.length+' files';
      const hasZip=batch.some(f=>/\.(zip|rar|7z)$/i.test(f.name));
      const big=batch.some(f=>f.size>=8*1024*1024);
      progress='Reading '+label;
      paint();
      try{
        const payloadFiles=[];
        for(const file of batch){
          const content=await readBase64(file);
          if(seq!==sequence || S.view!=='learn')return;
          payloadFiles.push({name:file.name,file:content});
        }
        if(kind===AUTO){
          progress=`Extracting${hasZip?' zips':''} and auto-categorizing ${label}…`;
          paint();
        }else if(hasZip||big||books.includes(kind)){
          progress=`Extracting ${hasZip?'archive ':''}${label} on this PC${big?' · long files can take a minute or two':''}…`;
          paint();
        }
        const updated=await change({action:'add',kind,profile:d.profile,files:payloadFiles});
        if(!updated)return;
        if(updated.skipped?.length)failures.push(...updated.skipped);
      }catch(e){failures.push(label+' · '+e.message)}
    }
    error=failures.join(' / ');
  }
  async function run(action,value){
    const d=draft();
    const q=topic?.problems[index];
    if(recording && action!=='voice')throw Error('Stop the recording before continuing.');
    if(action.startsWith('lms-'))return lmsAction(action.slice(4),value);
    switch(action){
      case 'voice': await dictate(q); break;
      case 'silence': silence();break;
      case 'discuss': await discuss(q);break;
      case 'listen': speak(response(q).result?.feedback||q.question);break;
      case 'remove-photo': response(q).image='';break;
      case 'check': await checkAnswer(q);break;
      case 'retry-answer': responses.delete(q.id);revealed=false;break;
      case 'source': {
        const source=await GET(apiPath(course.id)+'/source/'+value);
        showModal('study-source',modalHead(esc(source.name))+'<div class="modal-body"><pre class="source-text">'+esc(source.body)+'</pre></div>',{wide:true});
        break;
      }
      case 'delete':
        if(confirm('Delete '+course.name+' and all its materials, cards and practice history?')){
          if(await change({action:'delete'})){
            course.topics.forEach(t=>t.problems.forEach(q=>responses.delete(q.id)));
            inputs.delete(course.id);
            go('#/learn');
          }
        }
        break;
      case 'remove':
        if(confirm('Remove this source from the course?'))await change({action:'remove',id:value});
        break;
      case 'paste':
        if(!d.notes.trim())throw Error('Paste some course material first.');
        if(d.kind===AUTO && !d.profile)
          throw Error('Choose a model route under Generate with for AI auto-categorization, or pick a material type.');
        if(await change({action:'add',name:d.name.trim()||(d.kind===AUTO?'Source':d.kind)+' '+(course.materials.length+1),text:d.notes,kind:d.kind,profile:d.profile})){
          d.notes='';d.name='';
        }
        break;
      case 'build':
        if(course.topics.length && !confirm('Rebuild this map? Only topics with matching names will retain practice and cards.'))return;
        await change({action:'build',scope:d.scope.trim(),profile:d.profile});
        break;
      case 'revise': {
        const text=(d.update||'').trim();
        if(!text)throw Error('Describe what changed first, for example "Quiz 2 is cancelled".');
        if(!await change({action:'revise',text}))return;
        d.update='';
        if(!course.topics.length)toast('Saved. It will be applied when you build the map.');
        break;
      }
      case 'exam':
        exam=value;store.set('exam.'+course.id,exam);
        if(topic && section==='topic'){
          const first=topic.problems.findIndex(q=>q.exam===exam);
          if(first>=0){index=first;revealed=false}
        }
        break;
      case 'sheet':
        sheet=sheetOpen(value)?'':section+':'+value;
        break;
      case 'zoom':
        scale=value==='0'?1:Math.min(1.6,Math.max(.35,scale+Number(value)*.15));
        break;
      case 'type': {
        const kind=topic.types[Number(value)];
        const i=topic.problems.findIndex(q=>q.kind===kind&&q.exam===exam&&!last(q));
        if(i>=0){index=i;revealed=false;break}
        focusAfter=kind;revealed=false;
        await change({action:'practice',exam,topic:topic.id,focus:kind});
        break;
      }
      case 'practice':
        focusAfter='*';revealed=false;
        await change({action:'practice',exam,topic:topic.id});
        break;
      case 'answer':revealed=true;break;
      case 'prev':case 'next':
        silence();
        index=(index+topic.problems.length+(action==='next'?1:-1))%topic.problems.length;
        revealed=false;
        break;
      case 'attempt': {
        silence();
        const q=topic.problems[index];
        if(!await change({action:'attempt',topic:topic.id,id:q.id,result:value}))return;
        const questions=topic.problems;
        let next=-1;
        if(value==='easy')next=questions.findIndex(p=>!last(p)&&p.difficulty>q.difficulty);
        if(value==='stuck')next=questions.findLastIndex(p=>!last(p)&&p.difficulty<q.difficulty);
        if(next<0)next=questions.findIndex((p,i)=>i>index&&!last(p));
        if(next<0)next=questions.findIndex(p=>!last(p));
        if(next<0){
          toast('Set complete. Review missed questions in Stat wheel.');
          index=(index+1)%questions.length;
        }else{
          index=next;
          if(value==='stuck')toast('Saved for review in Stat wheel.');
          if(value==='easy')toast('Skipped as too easy.');
        }
        revealed=false;break;
      }
      case 'flip':flipped=true;break;
      case 'rate': {
        const card=cards().find(c=>c.id===selectedCard);
        if(!card||!flipped)return;
        if(await change({action:'review',topic:card.topic.id,id:card.id,rating:Number(value)})){
          toast('Next review '+date(cards().find(c=>c.id===card.id).due));
          selectedCard=null;flipped=false;
        }
        break;
      }
      case 'revisit': {
        const t=course.topics.find(t=>t.problems.some(q=>q.id===value));
        go(path('topic',t.id)+'/'+value);
        break;
      }
    }
  }
  document.addEventListener('submit',event=>{
    if(event.target.id==='lms-folder'){
      event.preventDefault();
      const link=$('lms-folder-link').value.trim();
      if(link)perform(()=>lmsAction('folder',link));
      return;
    }
    if(event.target.id!=='course-create')return;
    event.preventDefault();
    const name=$('course-name').value.trim(), find=event.submitter?.value==='find';
    if(name)perform(async()=>{
      const c=await (find?POST('/api/learn/plan',{action:'create',name}):POST('/api/learn',{name}));
      Study.created();
      if(S.view==='learn')go('#/learn/'+c.id+'/materials');
    });
  });
  document.addEventListener('click',event=>{
    const target=event.target.closest('[data-study]');
    if(target && course)perform(()=>run(target.dataset.study,target.dataset.value));
  });
  document.addEventListener('input',event=>{
    if(event.target.id==='study-follow')response(topic.problems[index]).follow=event.target.value;
    if(event.target.id==='study-answer')response(topic.problems[index]).text=event.target.value;
    const key=event.target.dataset.lessonInput;
    if(key&&course)draft()[key]=event.target.value;
  });
  document.addEventListener('change',event=>{
    const el=event.target;
    if(el.dataset.lmsFile&&lms?.picked){
      lms.picked[el.checked?'add':'delete'](el.dataset.lmsFile);
      $('lms-go').textContent='Add '+plural(lms.picked.size,'file');
      $('lms-go').disabled=!lms.picked.size;
    }
    if(el.id==='study-photo' && el.files[0])perform(()=>photo(el.files[0],topic.problems[index]));
    if(el.name==='learn-choice'){
      const q=topic.problems[index];
      response(q).text=q.choices[Number(el.value)];
    }
    if(el.id==='course-files'){const picked=Array.from(el.files);el.value='';perform(()=>upload(picked));}
    if(el.dataset.retype)perform(()=>change({action:'retype',id:el.dataset.retype,kind:el.value}));
    if(el.dataset.lessonInput && el.tagName==='SELECT'){draft()[el.dataset.lessonInput]=el.value;paint()}
    if(el.hasAttribute('data-problem')){stopAudio();index=Number(el.value);revealed=false;paint()}
  });
  for(const eventName of ['dragover','drop'])document.addEventListener(eventName,event=>{
    if(!event.target.closest('#study-drop'))return;
    event.preventDefault();
    if(eventName==='drop')perform(()=>upload(Array.from(event.dataTransfer.files)));
  });
  for(const event of ['pointerover','pointerout','focusin','focusout']){
    document.addEventListener(event,e=>{
      const item=e.target.closest?.('[data-spoke],[data-node]');
      if(!item || item.contains(e.relatedTarget))return;
      const active=event==='pointerover'||event==='focusin';
      const selector=item.hasAttribute('data-spoke')
        ? '[data-spoke="'+item.dataset.spoke+'"]'
        : '[data-edge~="'+item.dataset.node+'"]';
      main.querySelectorAll(selector).forEach(el=>el.classList.toggle('study-highlight',active));
    });
  }
  // My courses: right-click, long-press or the menu key on a course opens its menu.
  const courseMenu=id=>`<button type="button" data-learn-menu="open" data-value="${id}">${icon('folder')}Open</button>
    <hr><button type="button" class="danger" data-learn-menu="delete" data-value="${id}">${icon('trash')}Delete course…</button>`;
  document.addEventListener('contextmenu',event=>{
    const tile=event.target.closest('.learn-library a[data-course]');
    if(!tile || S.away || S.view!=='learn' || course)return;
    event.preventDefault();
    // The menu key reports no pointer position, so anchor to the tile.
    openPopover(tile,courseMenu(tile.dataset.course),event.clientX||event.clientY?[event.clientX,event.clientY]:undefined);
  });
  document.addEventListener('click',event=>{
    const item=event.target.closest('#popover [data-learn-menu]');
    if(!item)return;
    closePopover();
    const id=item.dataset.value;
    if(item.dataset.learnMenu==='open')go('#/learn/'+id);
    else perform(()=>deleteCourse(id));
  });
  async function deleteCourse(id){
    // The list has no revision, and the server refuses a delete without the current one.
    const c=await GET(apiPath(id));
    if(!confirm('Delete '+c.name+' and all its materials, cards and practice history?'))return;
    await POST(apiPath(id),{action:'delete',revision:c.revision});
    c.topics.forEach(t=>t.problems.forEach(q=>responses.delete(q.id)));
    inputs.delete(id);
    library=library.filter(x=>x.id!==id);
    toast('Deleted '+c.name);
  }
  return {view,load,mount,upload,paint,perform,reload,context,here};
})();
