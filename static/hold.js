'use strict';
(globalThis.Tray)=(()=>{
  const db=HoldStore, panel=$('hold-tray'), rail=$('pin-rail'), pick=$('hold-selection');
  const channel=typeof BroadcastChannel==='function'?new BroadcastChannel('automata-holds'):null;
  const uid=()=>Array.from(crypto.getRandomValues(new Uint32Array(4))).join('-');
  let current, picture, editing=false, selected, ticket=0, drag;
  const button=(act,label,id='')=>`<button type="button" data-hold="${act}" data-id="${esc(id)}">${esc(label)}</button>`;
  const title=text=>text.replace(/[#*`\n]+/g,' ').trim().slice(0,70)||'Untitled';
  function write(fn){
    const run=async()=>{await db.index(true);const result=await fn();channel?.postMessage('refresh');return result};
    return navigator.locks?navigator.locks.request('automata-holds',run):run();
  }
  async function pins(){
    const cid=S.chatId;
    if(!cid||S.tab!=='transcript'){rail.replaceChildren();return}
    const {items}=await db.pins(cid);
    if(cid!==S.chatId)return;
    rail.innerHTML=items.map(p=>`<div title="${esc(p.title)}">${button('jump',p.title,p.id)}<button data-hold="unpin" data-id="${p.id}" aria-label="Unpin">×</button></div>`).join('');
    for(const b of document.querySelectorAll('[data-hold=pin]')){
      b.textContent=items.some(p=>p.id===b.dataset.id)?'Unpin':'Pin';
    }
  }
  function jump(cid,id){
    const m=$('m-'+id);
    if(cid!==S.chatId || S.tab!=='transcript')return go(chatHash(cid,'transcript',id));
    if(!m)return toast('The original message is no longer available.',true);
    m.scrollIntoView({block:'center'});
    m.focus({preventScroll:true});
    m.animate([{outline:'2px solid currentColor'},{outline:'2px solid transparent'}],1500);
  }
  function close(){
    if(editing&&!confirm('Discard this passage edit?'))return false;
    editing=false;panel.hidden=true;ticket++;panel.replaceChildren();
    URL.revokeObjectURL(picture);return true;
  }
  async function show(id=current?.id){
    if(editing)return toast('Save or cancel your edit first.');
    const seq=++ticket;
    const {items,width}=await db.index(true);
    const item=await db.get(items.find(i=>i.id===id)?.id||items.at(-1)?.id||'-');
    if(ticket!==seq)return;
    current=item;panel.hidden=false;panel.style.width=width+'px';
    URL.revokeObjectURL(picture);
    if(item?.blob)picture=URL.createObjectURL(item.blob);
    panel.innerHTML=`<div class="hold-grip"></div><header><strong>Hold Tray · ${items.length}</strong>
       ${button('undo','Undo')}${button('close','Close')}</header>
       <input id="hold-paste" class="input" placeholder="Paste text or a screenshot" aria-label="Paste text or a screenshot">
       <nav>${items.map(i=>`<button data-hold="tab" data-id="${i.id}" draggable="true" aria-pressed="${i.id===item?.id}">${esc(i.title)}</button>`).join('')}</nav>
       ${item?`<input class="input" id="hold-title" maxlength="120" aria-label="Rename hold" value="${esc(item.title)}">
       <div class="hold-actions">${button('copy','Copy')}${item.cid?button('original','Original'):''}${item.blob?'':button('edit','Edit')}${button('float','Pop out')}${button('delete','Delete')}</div>
       <section class="message answer" tabindex="0"><div class="body">${item.blob?`<img alt="Held screenshot" src="${picture}">`:md(item.text)}</div></section>`:
       '<p>Choose Hold under a reply or select a passage in chat. Saved copies stay in this browser until removed.</p>'}`;
    panel.querySelector('[aria-pressed=true]')?.scrollIntoView({block:'nearest',inline:'nearest'});
    const grip=panel.querySelector('.hold-grip');
    grip.onpointerdown=e=>grip.setPointerCapture(e.pointerId);
    grip.onpointermove=e=>{if(grip.hasPointerCapture(e.pointerId))panel.style.width=Math.max(280,Math.min(760,innerWidth-e.clientX))+'px'};
    grip.onlostpointercapture=()=>write(()=>db.width(panel.offsetWidth)).catch(fail);
    if(item)$('hold-title').onchange=async e=>{
      const name=e.target.value.trim()||item.title;
      try{await write(()=>db.rename(item.id,name));panel.querySelector('[aria-pressed=true]').textContent=name}catch(err){fail(err)}
    };
  }
  async function add(text,mid,blob){
    if(editing)return toast('Finish your edit first.');
    const item={id:uid(),cid:mid?S.chatId:null,mid,site:'Automata',createdAt:Date.now(),
      kind:blob?'image':'text',title:blob?'Screenshot':title(text),text,blob};
    await write(()=>db.add(item));await show(item.id);
  }
  async function act(action,id){
    if(!Managers.enabled("hold"))return;
    const msg=S.data?.messages.find(m=>m.id===id),cid=S.chatId;
    if(action==='toggle')return panel.hidden?show():close();
    if(action==='close')return close();
    if(action==='save-selection'){pick.hidden=true;return add(selected.text,selected.id)}
    if(action==='hold'&&msg)return add(msg.content,id);
    if(action==='jump')return jump(cid,id);
    if(action==='pin'||action==='unpin'){
      await write(async()=>{
        const remove=action==='unpin'||(await db.pins(cid)).items.some(i=>i.id===id);
        return db.changePin(cid,remove?null:{id,title:title(msg.content),source:{messageId:id,role:msg.role}},remove?id:null);
      });
      return pins();
    }
    if(action==='tab')return show(id);
    if(action==='cancel'){editing=false;return show()}
    if(action==='save'){
      const text=$('hold-edit').value;
      if(!text.trim())return toast('Enter some text first.');
      await write(()=>db.edit(current.id,text,'',current.bodyRevision||0));editing=false;return show();
    }
    if(editing)return toast('Save or cancel your edit first.');
    if(action==='undo'){
      const change=await write(()=>db.undo());
      return change.changed?show(change.id):toast('Nothing to undo.');
    }
    if(!current)return;
    if(action==='edit'){
      editing=true;panel.querySelector('section').innerHTML=`<textarea class="input" id="hold-edit" aria-label="Edit passage">${esc(current.text)}</textarea>${button('save','Save changes')}${button('cancel','Cancel')}`;
      return $('hold-edit').focus();
    }
    if(action==='delete'){await write(()=>db.remove(current.id));return show()}
    if(action==='original'){close();return jump(current.cid,current.mid)}
    if(action==='copy'){
      if(!current.blob)return copyText(current.text);
      if(!navigator.clipboard?.write)throw Error('Image copy requires a secure browser context.');
      await navigator.clipboard.write([new ClipboardItem({'image/png':current.blob})]);return toast('Copied');
    }
    if(action==='float')window.open('/?hold='+current.id,'automata-hold','popup,width=540,height=750');
  }
  document.addEventListener('click',e=>{
    const b=e.target.closest('[data-hold]');
    if(b)act(b.dataset.hold,b.dataset.id).catch(fail);
  });
  document.addEventListener('selectionchange',()=>{
    const s=getSelection();pick.hidden=true;
    if(!Managers.enabled("hold")||!s.rangeCount||s.isCollapsed)return;
    const range=s.getRangeAt(0),body=range.startContainer.parentElement?.closest('#messages .body');
    if(!body||!body.contains(range.endContainer)||!s.toString().trim())return;
    const rect=range.getBoundingClientRect();
    selected={id:body.closest('article.message').id.slice(2),text:s.toString()};
    pick.style.left=Math.max(6,Math.min(innerWidth-90,rect.left))+'px';
    pick.style.top=Math.max(4,rect.top-40)+'px';pick.hidden=false;
  });
  pick.onpointerdown=e=>e.preventDefault();
  document.addEventListener('keydown',e=>{
    if(e.altKey&&e.shiftKey&&e.key.toLowerCase()==='h'){e.preventDefault();act('toggle').catch(fail)}
    if(panel.hidden)return;
    if(e.key==='Escape'&&panel.contains(e.target)){e.preventDefault();e.stopImmediatePropagation();close()}
    if((e.ctrlKey||e.metaKey)&&e.key==='z'&&!e.target.matches('input,textarea,[contenteditable]')){
      e.preventDefault();act('undo').catch(fail);
    }
    if(editing&&(e.ctrlKey||e.metaKey)&&e.key==='s'){e.preventDefault();act('save').catch(fail)}
  },true);
  panel.onpaste=async e=>{
    if(e.target.id!=='hold-paste')return;
    e.preventDefault();
    try{
      const file=e.clipboardData.files[0],text=e.clipboardData.getData('text/plain');
      if(file?.type.startsWith('image/')){
        const img=await createImageBitmap(file);
        if(img.width*img.height>20000000){img.close();throw Error('Screenshot too large.')}
        const c=document.createElement('canvas');c.width=img.width;c.height=img.height;
        c.getContext('2d').drawImage(img,0,0);img.close();
        await add('',null,await new Promise(resolve=>c.toBlob(resolve)));
      }else if(text.trim())await add(text);
    }catch(err){fail(err)}
  };
  panel.ondragstart=e=>{drag=e.target.closest('[data-hold=tab]')?.dataset.id};
  panel.ondragover=e=>{if(drag)e.preventDefault()};
  panel.ondragend=()=>{drag=null};
  panel.ondrop=e=>{
    if(!drag)return;
    e.preventDefault();const id=drag, before=e.target.closest('[data-hold=tab]')?.dataset.id||null;
    write(()=>db.move(id,before)).then(()=>show()).catch(fail);
  };
  if(channel)channel.onmessage=()=>{pins().catch(fail);if(!panel.hidden&&!editing&&!panel.contains(document.activeElement))show().catch(fail)};
  const pop=new URLSearchParams(location.search).get('hold');
  if(pop)show(pop).catch(fail);
  return {pins,close};
})();
