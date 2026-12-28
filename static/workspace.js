'use strict';
const Workspace = (() => {
  const drafts = new Map();
  const files = key => drafts.get(key) || [];
  const enabled = () => S.state?.on_pc && !S.away;
  const contextUrl = () => '/api/chats/' + S.chatId + '/context';

  function controls() {
    if (!enabled()) return '';
    return `<input type="file" id="upload-files" multiple hidden>
      <button type="button" class="tool access-btn" data-act="attach" aria-label="Attach files" title="Attach photos, video, PDF, DOCX, PPTX or text (up to 50 MB each)">${icon('plus')}</button>
      <button type="button" class="tool access-btn" data-act="context" aria-label="Context window" title="Context window and tools">${icon('cpu')}</button>`;
  }
  function chips() {
    return files(draftKey()).map((item,i)=>`<button type="button" class="file-chip" data-act="unfile" data-id="${i}" title="Remove ${esc(item.name)}">${item.images.length?'<img alt="" src="data:image/jpeg;base64,'+item.images[0]+'">':''}${esc(item.name)} · ${item.pending?'Reading':esc(item.detail)+(item.long?' · read in parts':'')} ×</button>`).join('');
  }
  function update() {
    if ($('attachments')) $('attachments').innerHTML=chips();
  }
  function remove(index) {
    files(draftKey()).splice(index,1);
    update();
  }
  function jpeg(source) {
    const canvas=document.createElement('canvas');
    const w=source.videoWidth || source.naturalWidth, h=source.videoHeight || source.naturalHeight;
    if (!w || !h) throw Error('Unable to decode media.');
    const ratio=Math.min(1,1440/Math.max(w,h));
    canvas.width=Math.max(1,Math.round(w*ratio));
    canvas.height=Math.max(1,Math.round(h*ratio));
    const ctx=canvas.getContext('2d');
    ctx.fillStyle='#fff';
    ctx.fillRect(0,0,canvas.width,canvas.height);
    ctx.drawImage(source,0,0,canvas.width,canvas.height);
    return canvas.toDataURL('image/jpeg',.85).split(',')[1];
  }
  function waitFor(video,event) {
    return new Promise((resolve,reject)=>{
      const stop=new AbortController();
      const finish=ok=>{
        clearTimeout(timer);
        stop.abort();
        if(ok) resolve(); else reject(Error('Unable to decode video. Try WebM or MP4.'));
      };
      const timer=setTimeout(()=>finish(false),15000);
      video.addEventListener(event,()=>finish(true),{signal:stop.signal});
      video.addEventListener('error',()=>finish(false),{signal:stop.signal});
    });
  }
  async function prepare(file,item) {
    if(file.type.startsWith('image/') || file.type.startsWith('video/')) {
      const url=URL.createObjectURL(file);
      try {
        if(file.type.startsWith('image/')) {
          const img=new Image();
          img.src=url;
          await img.decode();
          item.images=[jpeg(img)];
          item.detail='Photo';
        } else {
          const video=document.createElement('video');
          video.muted=true;
          const ready=waitFor(video,'loadeddata');
          video.src=url;
          await ready;
          if(!Number.isFinite(video.duration)) throw Error('Video length unavailable.');
          for(let i=0;i<6;i++){
            const seek=waitFor(video,'seeked');
            video.currentTime=video.duration*(i+.5)/6;
            await seek;
            item.images.push(jpeg(video));
          }
          item.detail='6 frames · no audio';
        }
      } finally { URL.revokeObjectURL(url); }
    } else {
      if(file.size>LIMITS.fileMB*2**20) throw Error(`is ${Math.round(file.size/2**20)} MB; attachments can be up to ${LIMITS.fileMB} MB.`);
      let pages=0;
      if(/\.(pdf|docx|pptx)$/i.test(file.name)){
        const data=await new Promise((resolve,reject)=>{
          const reader=new FileReader();
          reader.onload=()=>resolve(reader.result.split(',')[1]);
          reader.onerror=()=>reject(Error('could not be read from disk.'));
          reader.readAsDataURL(file);
        });
        const r=await POST('/api/extract',{name:file.name,data});
        item.text=r.text; pages=r.pages;
      } else {
        try { item.text=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer()); }
        catch { throw Error("isn't UTF-8 text. Attach text, PDF, DOCX, PPTX, photos or video."); }
        if(item.text.includes('\0')) throw Error("isn't a text file. Attach text, PDF, DOCX, PPTX, photos or video.");
      }
      if(item.text.length>LIMITS.docChars) throw Error(`has ${item.text.length.toLocaleString()} characters of text; one file can have up to ${LIMITS.docChars.toLocaleString()}. Split it into parts.`);
      item.detail=[pages?pages+' pages':'', item.text.length.toLocaleString()+' chars'].filter(Boolean).join(' · ');
      item.long=item.text.length>inlineRoom();
    }
    item.pending=false;
  }
  async function add(list) {
    if(!enabled())return;
    const key=draftKey(), group=files(key);
    drafts.set(key,group);
    for(const file of Array.from(list)){
      if(group.length>=LIMITS.files) {toast(`Up to ${LIMITS.files} files per message.`,true);break}
      const item={name:file.name,images:[],text:'',pending:true};
      group.push(item);
      update();
      try {await prepare(file,item)}
      catch(e){
        if(group.includes(item))group.splice(group.indexOf(item),1);
        toast(file.name+' '+e.message.replace(/^Couldn't read .+?: /,"couldn't be read: "),true);
      }
      update();
    }
  }
  // The same limits the server checks (core/workspace.py, ATTACH_*). Long text isn't a limit:
  // what doesn't fit in the message is kept as a document the model reads in parts.
  const LIMITS={fileMB:50, files:12, frames:12, docChars:8000000, message:200000};
  function inlineRoom() {
    const w=S.settings?.workspace?.window||32768, out=S.settings?.max_tokens||Math.min(2048,Math.floor(w/4));
    return Math.max(0,Math.floor((w-out)*4*.35));
  }
  function payload(text) {
    const group=files(draftKey());
    if(group.some(item=>item.pending))throw Error('Wait for attachments to finish loading.');
    const images=group.flatMap(item=>item.images);
    if(text.length>LIMITS.message)
      throw Error(`Messages can be up to ${LIMITS.message.toLocaleString()} characters; this one has ${text.length.toLocaleString()}. Attach long text as a file instead.`);
    if(images.length>LIMITS.frames)
      throw Error(`Up to ${LIMITS.frames} photos or video frames per message; this has ${images.length} (a video counts as 6). Remove some.`);
    const shown=[text,...group.map(item=>'['+item.name+' · '+item.detail+']')].filter(Boolean).join('\n\n');
    return {content:text,images,files:group.map(item=>({name:item.name,detail:item.detail,text:item.text})),shown};
  }
  function tab() {
    const c=S.settings.workspace;
    if(!c)return '<p>Manage access on the host PC.</p>';
    const field=(label,html)=>`<label class="field"><span>${label}</span>${html}</label>`;
    const select=(k,choices)=>`<select class="input" id="ws-${k}">${choices.map(([v,l])=>`<option value="${v}" ${c[k]===v?'selected':''}>${l}</option>`).join('')}</select>`;
    const check=(k,l)=>`<label class="switch"><input type="checkbox" id="ws-${k}" ${c[k]?'checked':''}>${l}</label>`;
    const input=(k,type='text')=>`<input class="input" id="ws-${k}" type="${type}" value="${esc(String(c[k]))}">`;
    const area=k=>`<textarea class="input" rows="3" id="ws-${k}">${esc(c[k])}</textarea>`;
    return `<div class="workspace-fields">
      <h3>Context window</h3>
      <div id="usage"></div>
      <div class="ws-pair">${field('Window · tokens',input('window','number'))}${field('Auto threshold · %',input('threshold','number'))}</div>
      ${check('auto','Auto-compact older messages')}
      <p>Usage estimates include instructions and reserve space for replies. Automatic compacting leaves out older messages and searches them for passages matching your question. Compact… has the model write a summary and keeps what you name word for word. The transcript stays intact. Match the window to your model.</p>
      <h3>Guardrails</h3>
      ${field('Guardrail mode',select('guard',[['auto','Off · run automatically'],['ask','Ask before each action'],['readonly','Read only · ask each time'],['locked','Block tools']]))}
      <p id="ws-auto-warn" ${c.guard==='auto'?'':'hidden'}>Enabled tools run without confirmation. The model can change files and run enabled commands as your user. Tool output goes to your selected model.</p>
      ${check('review_edits','Require a diff review before file edits, even in automatic mode')}
      ${check('connector_guard','Ask before risky actions after reading connector data, even in automatic mode')}
      <p>Mail and other connector data can contain text meant to trick the model. When on, a reply that has read any asks before it goes online, runs a command, changes a file or uses a connector tool that isn’t read-only.</p>
      ${field('Additional model instructions',area('instructions'))}
      <h3>Access on this PC</h3>
      ${check('web','Search the web and read public HTTPS pages')}
      ${check('browser','Headless Chromium · render JavaScript pages')}
      <p>Requires web access. Use /browse https://example.org in chat, or let Automata retry script-heavy pages. Ordinary /browse visits are anonymous.</p>
      <h3>Website sessions</h3>
      <p>Enter a public HTTPS address and sign in directly in Chromium. Each site has a separate local profile. Use the site’s remember-me option if available. Close its windows before forgetting a profile.</p>
      <div class="manager-actions"><input class="input" id="ws-site-url" type="url" placeholder="https://example.org/login" aria-label="Website sign-in URL"><button class="btn hot" data-site="login">Open sign-in</button><button class="btn flat" data-site="list">Refresh</button></div>
      <div id="ws-sites" role="status"></div>
      <p>In a PC Workspace chat use <code>/session https://example.org/account summarize</code> or <code>/fill https://example.org/form</code> followed by your instructions. With the sign-in window open, a bare site address reads the page you’re on. Visible page text or form labels go to the selected model. Never enter passwords or login codes in chat. Review proposed values before filling, then submit yourself in Chromium.</p>
      <p><code>/use https://example.org find last year’s papers</code> goes further: Automata opens pages, presses links and searches in a Chromium window you can watch. After the first visit a site’s name is enough, such as <code>/use example …</code>. It asks you before sending a form or pressing anything that looks like it changes something, whatever the guardrail mode. It stops at bot checks and stays off sites that turn AI tools away.</p>
      ${field('Search server · SearXNG address, blank for DuckDuckGo',`<input class="input" id="ws-search" type="text" placeholder="http://127.0.0.1:8888" value="${esc(String(c.search??''))}">`)}
      ${field('Workspace folder · absolute path',input('folder'))}
      ${field('Files',select('files',[['off','Disabled'],['read','List and read'],['write','Read, create and edit']]))}
      ${check('computer','Computer-wide file access · Workspace and Code')}
      <p>When enabled, file tools accept absolute paths across mounted drives under your account. The workspace folder remains the base for relative paths, project maps and tests. File content goes to the selected model. With Auto, edits can run without confirmation.</p>
      ${check('python','Run Python in a sandbox · for exact counting, maths and testing code')}
      <p>Programs the model writes run isolated with bubblewrap: no network, no access to your files, 20 seconds at most. Off in Block all tools.</p>
      <h3>Code verification</h3>
      ${check('verify','Run checks after edits and repair failures')}
      ${field('Project test command · leave blank to detect',input('test_command'))}
      <p>Code runs this command in your project as your user, independently of general shell access. Automatic detection supports common Python, Node, Rust and Go projects. If no suite is found, Automata can generate isolated checks for standalone Python functions. Related edits are checked together. Code retries failures and stops on repeated failures, cancellation or its work limit. Browser access enables offline Chromium checks for static pages. Screenshots stay in the local data folder under checks.</p>
      <h3>General shell access</h3>
      ${check('shell','Let the model run commands')}
      ${check('terminal','Full terminal · any command, any folder, with sudo')}
      <p>Gives the model a real shell on this PC: pipes, scripts, installs and up to 10 minutes per command. It can read, change or delete anything you can${c.guard==='auto'?', and with guardrails Off it runs without asking':''}. For sudo, a window on this PC shows the command and asks for your password each time. The model never sees it.</p>
      ${field('Optional command limits · one exact command per line',area('commands'))}
      <p>The list doesn’t apply to Full terminal. Without it, leave the list empty to allow any single command without pipes or scripts, up to 15 seconds. Commands run as your user and can access files outside this folder. Stay local disables web access, shell commands and host project tests.</p>
      <div class="ws-save"><button class="btn hot" data-act="saveworkspace">Save settings</button></div></div>`;
  }
  async function usage(action='view'){
    const el=$('usage');
    if(!el)return;
    if(!S.chatId || S.view!=='chat'){el.textContent='Open a conversation to inspect its usage.';return}
    try{
      const r=await POST(contextUrl(),{action});
      el.innerHTML=`<progress max="${Math.max(1,r.budget)}" value="${r.used}"></progress>
        <p>≈ ${r.used.toLocaleString()} / ${r.budget.toLocaleString()} input tokens · ${r.count} messages compacted${r.raw>r.used?" · ≈ "+(r.raw-r.used).toLocaleString()+" saved":""}</p>
        <button class="btn" data-compact="open">Compact…</button>
        ${r.manual?'<button class="btn" data-act="restore">Undo compacting</button>':''}`;
    }catch(e){el.textContent=e.message}
  }
  async function save(){
    const data={};
    for(const key of Object.keys(S.settings.workspace)){
      const el=$('ws-'+key);
      data[key]=el.type==='checkbox'?el.checked:el.type==='number'?Number(el.value):el.value;
    }
    if(data.folder.trim()!==S.settings.workspace.folder && data.test_command===S.settings.workspace.test_command) data.test_command='';
    S.settings.workspace=await PUT('/api/workspace',data);
    await loadState();
    render({keepScroll:true});
    renderSettings();
    toast('Workspace settings saved.');
  }
  // The reply went on without this page: another page answered, or it was stopped.
  function answered(){
    document.querySelectorAll('dialog.tool-request[data-asked]').forEach(d=>{d.dataset.over='1';d.close()});
  }
  function approval(data){
    answered();
    const dialog=document.createElement('dialog');
    dialog.className='tool-request';
    dialog.dataset.asked=data.id;
    dialog.innerHTML=modalHead('Allow this action?')+`<div class="modal-body"><p>Output goes to ${esc(data.route)}.</p>
      <p>${esc(data.folder)}</p><pre></pre></div>
      <div class="modal-actions"><button class="btn" autofocus>Deny</button><button class="btn hot">Allow once</button></div>`;
    const pre=dialog.querySelector('pre');
    if(data.request.diff!==undefined){
      dialog.classList.add('wide');
      dialog.querySelector('h2').textContent='Review '+data.request.arg;
      dialog.querySelector('.hot').textContent='Apply change';
      pre.className='code-diff';
      pre.innerHTML=CodeMode.diffHTML(data.request.diff)||'Create empty file';
    }else if(data.request.tool==='shell'){
      dialog.classList.add('wide');
      dialog.querySelector('h2').textContent='Run this command?';
      dialog.querySelector('.hot').textContent='Run';
      pre.style.whiteSpace='pre-wrap';
      pre.textContent=data.request.arg+(data.request.notice?'\n\n'+data.request.notice:'');
    }else if(data.request.tool==='site'){
      pre.style.whiteSpace='pre-wrap';
      pre.textContent=data.request.arg+(data.request.notice?'\n\n'+data.request.notice:'');
    }else if(data.request.tool==='image_search'){
      dialog.querySelector('h2').textContent='Search the web for this picture?';
      dialog.querySelector('.hot').textContent='Send to Bing';
      dialog.querySelector('.modal-body').innerHTML=`<img class="ask-picture" alt="The picture to search for" src="data:image/jpeg;base64,${esc(data.request.picture)}">
        <p>Automata uploads this picture to Bing (Microsoft) to find pages that show it. The matches go to ${esc(data.route)}.</p>`;
    }else pre.textContent=JSON.stringify(data.request,null,2);
    dialog.querySelectorAll('button').forEach(b=>{
      b.removeAttribute('data-act');
      b.onclick=()=>dialog.close(b.classList.contains('hot')?'yes':'no');
    });
    const timer=data.patient?0:setTimeout(()=>dialog.close(),119000);  // work on a goal or list waits for the answer
    dialog.onclose=()=>{
      clearTimeout(timer);
      dialog.remove();
      if(dialog.dataset.over)return;
      POST('/api/approval',{id:data.id,chat:data.chat,allow:dialog.returnValue==='yes'}).catch(fail);
    };
    document.body.append(dialog);
    dialog.addEventListener('keydown',event=>event.stopPropagation());
    dialog.showModal();
  }
  document.addEventListener('change',e=>{
    if(e.target.id==='upload-files'){add(Array.from(e.target.files));e.target.value=''}
    if(e.target.id==='ws-terminal'&&e.target.checked)$('ws-shell').checked=true;
    if(e.target.id==='ws-shell'&&!e.target.checked)$('ws-terminal').checked=false;
    if(e.target.id==='ws-guard'&&$('ws-auto-warn'))$('ws-auto-warn').hidden=e.target.value!=='auto';
  });
  document.addEventListener('paste',e=>{if(enabled() && e.target.id==='composer' && e.clipboardData.files.length){e.preventDefault();add(e.clipboardData.files)}});
  async function sites(payload={action:'list'}){
    const el=$('ws-sites');
    if(!el)return;
    el.textContent=payload.action==='login'?'Opening Chromium…':'Checking profiles…';
    try{
      const {sites}=await POST('/api/site-sessions',payload);
      el.innerHTML=sites.map(x=>`<div class="manager-actions"><strong class="grow">${esc(x.site)}</strong>
        <button class="btn flat" data-site="login" data-url="${esc(x.site)}">Open</button>
        <button class="btn flat" data-site="forget" data-url="${esc(x.site)}">Forget</button></div>`).join('')||'No profiles saved yet.';
      if(payload.action==='login')toast('Complete sign-in in the Chromium window.');
    }catch(err){el.textContent=err.message;}
  }
  document.addEventListener('click',e=>{
    const b=e.target.closest('[data-site]');
    if(!b)return;
    const url=b.dataset.url||$('ws-site-url').value.trim();
    if(b.dataset.site==='forget'){
      if(confirm('Remove the local browser profile and site data for '+url+'?'))sites({action:'forget',site:url});
    }else if(b.dataset.site==='list')sites();
    else sites({action:'login',url});
  });
  return {sites,add,controls,chips,remove,payload,tab,save,usage,approval,answered,jpeg,clear:key=>drafts.delete(key),
    move(from,to){if(drafts.has(from)){drafts.set(to,drafts.get(from));drafts.delete(from)}}};
})();
