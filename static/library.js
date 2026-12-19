'use strict';
(()=>{
  const services={gmail:'Gmail',drive:'Drive',classroom:'Classroom'};
  const google=data=>POST('/api/library/google',data);
  const btn=(a,label,hot=false)=>`<button type="button" class="btn ${hot?'hot':'flat'}" data-lib="${a}">${esc(label)}</button>`;
  let page='pdf',rows=[],files=[],course='',kind='courses',q='',next='',seq=0,output=null,url='',poll;
  const area=()=>$('lib-view');
  function release(){
    clearInterval(poll);URL.revokeObjectURL(url);url='';output=null;seq++;
  }
  modal.addEventListener('close',()=>{release();files=[];rows=[]});
  async function open(tab){
    release();page=tab;rows=[];q='';course='';kind='courses';
    showModal('library',modalHead('Library')+`<div class="modal-body library">
      <nav>${Object.entries({pdf:'PDF suite',...services,connect:'Connections'}).map(([k,v])=>btn(k,v,k===tab)).join('')}</nav>
      <div id="lib-view">Loading…</div><div role="alert" id="lib-error"></div></div>`,{wide:true});
    if(page==='pdf')return pdfView();
    const token=seq,status=await google({action:'status'});
    if(token!==seq||!area())return;
    if(tab==='connect'||!status.services.includes(tab)){
      area().innerHTML=`<h3>Google · read-only</h3><p>${status.services.length?'Connected to '+status.services.map(s=>services[s]).join(', '):'No services connected.'}</p>
      <p>In <a href="https://console.cloud.google.com/apis/dashboard" target="_blank" rel="noopener">Google Cloud</a>, enable the APIs you want, configure Google Auth Platform and add your account as a test user if needed. Create a <b>Desktop app</b> OAuth client and select its downloaded JSON here.</p>
      <input id="lib-client" type="file" accept=".json" aria-label="OAuth desktop client">
      <div class="lib-actions">${Object.entries(services).map(([k,v])=>`<label><input type="checkbox" name="scope" value="${k}" ${status.services.includes(k)||tab===k?'checked':''}> ${v}</label>`).join('')}</div>
      <p>Drive access is needed for Classroom files. Connecting replaces the current account. Credentials are saved in a private file on this PC. Disconnect removes the local credentials. Manage grants in <a href="https://myaccount.google.com/connections" target="_blank" rel="noopener">Google Account</a>.</p>
      <div class="lib-actions">${btn('authorize','Connect Google',true)}${status.services.length?btn('disconnect','Disconnect'):''}</div><p id="lib-wait"></p>`;
      return;
    }
    await list();
  }
  async function list(more=false){
    const token=++seq;
    area().innerHTML='<p>Reading '+services[page]+'…</p>';
    const result=await google({service:page,action:'list',q,course,kind,page:more?next:''});
    if(token!==seq)return;
    rows=more?[...rows,...result.rows]:result.rows;next=result.next;
    drawList();
  }
  function drawList(){
    const filters=page==='classroom'?(course?`<div class="lib-actions">${btn('courses','All courses')}${btn('courseWork','Assignments',kind==='courseWork')}${btn('courseWorkMaterials','Materials',kind==='courseWorkMaterials')}${btn('announcements','Announcements',kind==='announcements')}</div>`:'<h3>Courses</h3>'):
      `<form id="lib-search"><input class="input" placeholder="${page==='drive'?'Search file names':'Search mail, e.g. from:professor'}" value="${esc(q)}"><button class="btn hot">Search</button></form>`;
    area().innerHTML=filters+rows.map((r,i)=>`<button class="lib-result" data-lib="row-${i}"><strong>${esc(r.title)}</strong><small>${esc(r.detail||'')}</small></button>`).join('')+
      (!rows.length?'<p>No matches.</p>':'')+(next?btn('more','Load more'):'');
    if($('lib-search'))$('lib-search').onsubmit=e=>{e.preventDefault();q=e.target.querySelector('input').value;list().catch(error)};
  }
  function result(file,notice=''){
    URL.revokeObjectURL(url);url=URL.createObjectURL(file);output=file;
    const text=file.type==='text/plain';
    const holder=$('lib-output');
    holder.innerHTML=`<h3>${esc(file.name)}</h3><p>${esc(notice)} ${Math.ceil(file.size/1024)} KB</p><div class="lib-actions">
      <a class="btn hot" href="${url}" download="${esc(file.name)}">Download</a>
      ${file.type!=='application/zip'&&$('composer')&&!S.labPage?btn('attach','Attach to draft'):''}
      ${$('course-files')?btn('learn','Add to course'):''}
      ${file.type==='application/pdf'&&page!=='pdf'?btn('openpdf','Open in PDF suite'):''}</div>
      ${text?'<pre></pre>':file.type==='image/png'?`<img alt="Page preview" src="${url}">`:''}`;
    if(text)file.text().then(t=>{const pre=holder.querySelector('pre');if(pre)pre.textContent=t.slice(0,50000)});
  }
  function unpack(data){
    const ext=data.name.split('.').at(-1).toLowerCase();
    const type=({zip:'application/zip',jpg:'image/jpeg',jpeg:'image/jpeg',txt:'text/plain',pdf:'application/pdf',png:'image/png'})[ext]||'application/octet-stream';
    return new File([Uint8Array.from(atob(data.data),c=>c.charCodeAt(0))],data.name,{type});
  }
  async function read(r,service){
    if(page==='classroom'&&!course&&service==='classroom'){course=r.id;kind='courseWork';return list()}
    const token=++seq;
    area().innerHTML=btn('back','← Results')+'<div id="lib-output">Loading…</div>';
    const data=service==='classroom'?r:await google({action:'read',service,id:r.id});
    if(token!==seq)return;
    if(data.data)return result(unpack(data));
    const text=[data.title,data.detail,data.text,data.url].filter(Boolean).join('\n\n');
    result(new File([text],service+'-'+r.id+'.txt',{type:'text/plain'}));
    for(const f of data.attachments||[]){
      const b=document.createElement('button');b.className='lib-result';b.textContent='Attachment · '+f.title;
      b.onclick=async()=>{
        try{
          const file=await google({service:'gmail',action:'attachment',message:r.id,id:f.id,name:f.title});
          if(seq===token)result(unpack(file));
        }catch(err){error(err)}
      };
      area().append(b);
    }
    for(const f of data.materials||[]){
      const b=document.createElement('button');b.className='lib-result';b.textContent='Drive · '+f.title;
      b.onclick=()=>read(f,'drive').catch(error);area().append(b);
    }
  }
  function pdfView(){
    area().innerHTML=`<h3>Build a document</h3>
      <p>Choose PDFs in reading order. Leave the range blank for every page, or enter ranges such as 1-3,7,5-4. Originals stay unchanged.</p>
      <input type="file" id="pdf-files" multiple accept=".pdf" aria-label="Add PDFs">
      <div id="pdf-list"></div><div class="lib-actions">
      <select id="pdf-op" class="input" aria-label="Operation">
      <option value="merge">Merge, extract or reorder</option><option value="split">Split pages into ZIP</option><option value="compress">Lossless compression</option>
      <option value="text">Extract text</option><option value="image">First selected page as PNG</option>
      <option value="create">Text or Markdown to PDF</option></select>
      <select class="input" id="pdf-angle" aria-label="Rotate selected pages">${[0,90,180,270].map(v=>`<option value="${v}">Rotate ${v}°</option>`).join('')}</select></div>
      <textarea class="input" rows="6" hidden id="pdf-source" placeholder="Paste text or Markdown"></textarea>
      <p>Up to 20 files and 32 MB combined. Page export creates a new document without original bookmarks or forms. Compression savings vary.</p>
      ${btn('build','Generate file',true)}<div id="lib-output"></div>`;
    $('pdf-files').onchange=e=>{
      files.push(...Array.from(e.target.files).map(file=>({file,pages:''})));e.target.value='';pdfList();
    };
    $('pdf-op').onchange=e=>{
      const create=e.target.value==='create';
      for(const id of ['pdf-list','pdf-files','pdf-angle'])$(id).hidden=create;
      $('pdf-source').hidden=!create;
    };
    pdfList();
  }
  function pdfList(){
    $('pdf-list').innerHTML=files.map(({file,pages},i)=>`<div class="lib-file"><span>${esc(file.name)}</span>
      <input class="input" aria-label="Pages for file ${i+1}" value="${esc(pages)}" placeholder="All pages">
      ${i?btn('up-'+i,'↑'):''}${btn('remove-'+i,'Remove')}</div>`).join('');
    $('pdf-list').querySelectorAll('input').forEach((input,i)=>input.oninput=()=>files[i].pages=input.value);
  }
  async function generate(){
    const token=++seq, op=$('pdf-op').value;
    const payload={op,angle:Number($('pdf-angle').value),text:$('pdf-source').value,files:[]};
    $('lib-output').replaceChildren();
    if(op!=='create'){
      if(!files.length||files.length>20||files.reduce((a,f)=>a+f.file.size,0)>32*1024*1024)throw Error('Choose 1–20 PDFs, up to 32 MB combined.');
      for(const {file,pages} of files){
        const data=await new Promise((resolve,reject)=>{
          const r=new FileReader();r.onload=()=>resolve(r.result.split(',')[1]);r.onerror=()=>reject(Error('File read failed'));r.readAsDataURL(file);
        });
        payload.files.push({data,pages});
      }
    }
    const data=await POST('/api/library/pdf',payload);
    if(seq===token)result(unpack(data),data.notice);
  }
  function error(e){if($('lib-error'))$('lib-error').textContent=e.message;else fail(e)}
  async function act(a){
    if(a in services||a==='pdf'||a==='connect')return open(a);
    if(a==='disconnect'){await google({action:'disconnect'});return open('connect')}
    if(a==='authorize'){
      const file=$('lib-client').files[0];
      if(!file||file.size>32000)throw Error('Select the downloaded OAuth client JSON first.');
      const services=Array.from(area().querySelectorAll('input:checked'),b=>b.value);
      const client=JSON.parse(await file.text());
      const res=await google({action:'start',client,services});
      $('lib-wait').innerHTML=`<a target="_blank" rel="noopener" href="${esc(res.url)}">Continue to Google sign-in ↗</a> · Return here when finished.`;
      clearInterval(poll);
      const ticket=seq;
      poll=setInterval(async()=>{
        try{
          const info=await google({action:'status'});
          if(ticket===seq&&!info.pending)await open('connect');
        }catch(e){clearInterval(poll);error(e)}
      },2500);
      return;
    }
    if(a==='back'){seq++;return drawList()}
    if(a==='more')return list(true);
    if(a.startsWith('row-'))return read(rows[Number(a.slice(4))],page);
    if(['courses','courseWork','courseWorkMaterials','announcements'].includes(a)){
      kind=a;if(a==='courses')course='';return list();
    }
    if(a==='build')return generate();
    if(a.startsWith('up-')){const i=Number(a.slice(3));files.splice(i-1,0,files.splice(i,1)[0]);return pdfList()}
    if(a.startsWith('remove-')){files.splice(Number(a.slice(7)),1);return pdfList()}
    const file=output;
    if(a==='openpdf'){files=[{file,pages:''}];return open('pdf')}
    if(a==='attach'){closeModal();return Workspace.add([file])}
    if(a==='learn'){closeModal();return Learn.upload([file])}
  }
  $('open-library').onclick=()=>open('pdf').catch(error);
  modal.addEventListener('click',async e=>{
    const b=e.target.closest('[data-lib]');if(!b)return;
    $('lib-error').textContent='';b.disabled=true;
    try{await act(b.dataset.lib)}catch(err){error(err)}finally{b.disabled=false}
  });
})();
