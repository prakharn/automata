// Adapted from Hold Tray 1.8.7 common/store.js for device-local Automata storage.
/* Native transactional storage. Only the selected snapshot enters a reader. */
"use strict";
globalThis.HoldStore = (() => {
  const DB = 'automata-hold-tray';
  let ready, cachedIndex;
  const request = r => new Promise((resolve,reject) => {r.onsuccess=()=>resolve(r.result);r.onerror=()=>reject(r.error);});
  const completed = tx => new Promise((resolve,reject) => {tx.oncomplete=resolve;tx.onerror=()=>reject(tx.error);tx.onabort=()=>reject(tx.error || new Error('Storage transaction was cancelled.'));});
  function pngBlob(data) {
    const bytes=atob(data.slice(data.indexOf(',')+1)), array=new Uint8Array(bytes.length);
    for(let i=0;i<bytes.length;i++)array[i]=bytes.charCodeAt(i);
    return new Blob([array],{type:'image/png'});
  }
  function normalize(item) {
    const next={...item};
    if(next.kind==='image' && typeof next.image==='string') {next.blob=pngBlob(next.image);delete next.image;}
    return next;
  }
  function bytes(item) {
    const {blob,...plain}=item;
    return new TextEncoder().encode(JSON.stringify(plain)).length+(blob?.size || 0);
  }
  function summary(item) {
    const {id,title,site,createdAt,kind,width,height}=item;
    return {id,title,site,createdAt,kind:kind || 'text',bodyRevision:item.bodyRevision||0,...(kind==='image'?{width,height}:{}),bytes:bytes(item)};
  }
  async function init() {
    const open=indexedDB.open(DB,2);
    open.onupgradeneeded=()=>{const db=open.result;if(!db.objectStoreNames.contains('items'))db.createObjectStore('items',{keyPath:'id'});if(!db.objectStoreNames.contains('meta'))db.createObjectStore('meta');if(!db.objectStoreNames.contains('undo'))db.createObjectStore('undo',{keyPath:'key'});};
    const db=await request(open);
    db.onversionchange=()=>{db.close();ready=null;cachedIndex=null;};
    try{
    const tx=db.transaction('meta','readwrite'), done=completed(tx);
    const meta=tx.objectStore('meta');
    const existing=await request(meta.get('index'));
    cachedIndex=existing || {schema:2,revision:1,width:430,items:[]};
    if(!existing)meta.put(cachedIndex,'index');
    await done;
    return db;
    }catch(error){db.close();throw error;}
  }
  function db() {if(!ready)ready=init().catch(error=>{ready=null;throw error;});return ready;}
  async function index(force=false) {
    const database=await db();
    if(!cachedIndex || force) cachedIndex=await request(database.transaction('meta').objectStore('meta').get('index'));
    return cachedIndex;
  }
  async function get(id) {return request((await db()).transaction('items').objectStore('items').get(id));}
  // Three inverse operations, not three complete tray snapshots. Deleted image
  // Blobs stay in IndexedDB; only a selected undo record is read into memory.
  async function commit(current,next,change,inverse){
    const key=Array.from(crypto.getRandomValues(new Uint32Array(4))).join("-"),keys=[...(current.undoKeys||[]),key],expired=keys.slice(0,-3);
    next={...next,undoKeys:keys.slice(-3),undoDepth:Math.min(3,keys.length)};
    const tx=(await db()).transaction(['items','meta','undo'],'readwrite'),done=completed(tx);
    change(tx.objectStore('items'));tx.objectStore('undo').put({key,...inverse});
    for(const id of expired)tx.objectStore('undo').delete(id);
    tx.objectStore('meta').put(next,'index');await done;cachedIndex=next;return next;
  }
  async function add(raw) {
    const item=normalize(raw),current=await index();
    if(current.items.length>=150)throw new Error('Your tray has 150 items. Remove an old hold first.');
    const meta=summary(item);
    if(current.items.reduce((n,i)=>n+i.bytes,0)+meta.bytes>8000000)throw new Error('Your tray is full. Save and remove a few holds first.');
    const next=await commit(current,{...current,revision:current.revision+1,items:[...current.items,meta]},store=>store.add(item),{type:'remove',id:item.id});
    return {index:next,item:meta};
  }
  async function rename(id,title) {
    const current=await index(),metadata=current.items.find(i=>i.id===id);
    if(!metadata)throw new Error('This held item was removed.');
    if(metadata.title===title)return {index:current,changed:false};
    const old=await get(id);if(!old)throw new Error('This held item was removed.');
    const item={...old,title},meta=summary(item);
    const next=await commit(current,{...current,revision:current.revision+1,items:current.items.map(i=>i.id===id?meta:i)},store=>store.put(item),{type:'rename',id,title:old.title});
    return {index:next,changed:true};
  }
  async function remove(id) {
    const current=await index(),position=current.items.findIndex(i=>i.id===id);
    if(position<0)throw new Error('This held item was removed.');
    const item=await get(id);if(!item)throw new Error('This held item was removed.');
    return commit(current,{...current,revision:current.revision+1,items:current.items.filter(i=>i.id!==id)},store=>store.delete(id),{type:'restore',item,position});
  }
  async function undo(){
    const current=await index(),keys=current.undoKeys||[],key=keys.at(-1);
    if(!key)return {index:current,changed:false};
    const database=await db(),entry=await request(database.transaction('undo').objectStore('undo').get(key));
    if(!entry)throw new Error('This undo step is no longer available.');
    let items=[...current.items],item,id=entry.id,operation;
    if(entry.type==='restore'){item=entry.item;id=item.id;items.splice(Math.min(entry.position,items.length),0,summary(item));operation='add';}
    else if(entry.type==='remove'){items=items.filter(i=>i.id!==id);operation='remove';}
    else if(entry.type==='edit'){const old=await get(id);if(!old)throw new Error('This held item was removed.');item={...old,text:entry.text,html:entry.html,bodyRevision:(old.bodyRevision||0)+1};items=items.map(i=>i.id===id?summary(item):i);operation='edit';}
    else if(entry.type==='move'){const order=new Map(entry.order.map((id,i)=>[id,i]));items.sort((a,b)=>(order.get(a.id)??Infinity)-(order.get(b.id)??Infinity));operation='move';}
    else {const old=await get(id);if(!old)throw new Error('This held item was removed.');item={...old,title:entry.title};items=items.map(i=>i.id===id?summary(item):i);operation='rename';}
    const next={...current,revision:current.revision+1,items,undoKeys:keys.slice(0,-1),undoDepth:keys.length-1};
    const tx=database.transaction(['items','meta','undo'],'readwrite'),done=completed(tx);
    if(item)tx.objectStore('items').put(item);else if(operation==='remove')tx.objectStore('items').delete(id);
    tx.objectStore('undo').delete(key);tx.objectStore('meta').put(next,'index');await done;cachedIndex=next;
    return {index:next,changed:true,id,operation};
  }
  async function edit(id,text,html,expected){
    const current=await index(),old=await get(id);
    if(!old)throw new Error('This hold was removed. Copy your edits before closing.');
    if(old.kind==='image')throw new Error('Only text holds can be edited.');
    if((old.bodyRevision||0)!==expected)throw new Error('This hold changed in another window. Your draft is still here; copy it before cancelling to load the newer version.');
    if(old.text===text&&old.html===html)return {index:current,changed:false};
    const item={...old,text,html,bodyRevision:(old.bodyRevision||0)+1},meta=summary(item);
    if(current.items.reduce((n,i)=>n+i.bytes,0)-(current.items.find(i=>i.id===id)?.bytes||0)+meta.bytes>8000000)throw new Error('Your tray is full. Shorten this edit or remove another hold.');
    const next=await commit(current,{...current,revision:current.revision+1,items:current.items.map(i=>i.id===id?meta:i)},store=>store.put(item),{type:'edit',id,text:old.text,html:old.html});
    return {index:next,changed:true};
  }
  async function move(id,beforeId){
    const current=await index(),item=current.items.find(i=>i.id===id);if(!item)throw new Error('This hold was removed.');
    if(beforeId===id)return {index:current,changed:false};
    const items=current.items.filter(i=>i.id!==id),at=beforeId===null?items.length:items.findIndex(i=>i.id===beforeId);
    if(at<0)throw new Error('The destination tab was removed. Try dragging again.');
    items.splice(at,0,item);
    if(items.every((v,i)=>v.id===current.items[i].id))return {index:current,changed:false};
    const next=await commit(current,{...current,revision:current.revision+1,items},()=>{},{type:'move',id,order:current.items.map(i=>i.id)});
    return {index:next,changed:true};
  }
  async function width(value){
    const current=await index(),width=Math.round(Math.max(280,Math.min(760,Number(value)||430)));
    if(current.width===width)return current;
    const next={...current,width},tx=(await db()).transaction('meta','readwrite'),done=completed(tx);
    tx.objectStore('meta').put(next,'index');await done;cachedIndex=next;return next;
  }
  // Small per-conversation records. No copied message bodies, expiry, or global pin index.
  async function pins(conversation){return await request((await db()).transaction('meta').objectStore('meta').get('pins:'+conversation)) || {revision:0,items:[]};}
  async function changePin(conversation,pin,removeId){
    const current=await pins(conversation);
    let items=current.items;
    if(removeId){items=items.filter(p=>p.id!==removeId);if(items.length===current.items.length)return current;}
    else {
      const same=items.find(p=>{const a=p.source,b=pin.source;if(a.role!==b.role)return false;for(const field of ['messageId','turnId','elementId','turnKey'])if(a[field]&&b[field])return a[field]===b[field];return a.excerpt===b.excerpt;});
      if(same)return current;
      if(items.length>=3)throw new Error('This chat already has 3 pins. Unpin one from the top row first.');
      items=[...items,pin];
    }
    const next={...current,revision:current.revision+1,items},tx=(await db()).transaction('meta','readwrite'),done=completed(tx);
    tx.objectStore('meta').put(next,'pins:'+conversation);await done;return next;
  }
  async function updatePins(conversation,patch){
    const current=await pins(conversation);let next={...current};
    if('position' in patch)next.position=patch.position;
    else {const pin=current.items.find(p=>p.id===patch.id);if(!pin)throw new Error('This pin was removed.');next.items=current.items.map(p=>p.id===patch.id?{...p,title:patch.title}:p);}
    if(JSON.stringify(current)===JSON.stringify(next))return current;
    next.revision=current.revision+1;
    const tx=(await db()).transaction('meta','readwrite'),done=completed(tx);tx.objectStore('meta').put(next,'pins:'+conversation);await done;return next;
  }
  return {index,get,add,rename,remove,width,undo,pins,changePin,updatePins,edit,move};
})();
