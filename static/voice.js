'use strict';
const Voice=(()=>{
  const get=(key,d)=>localStorage.getItem('voice.'+key)??d;
  const list=()=>S.settings?.voices||[];
  // The user's choice, or the best voice installed (the PC picks it when none is named).
  const chosen=()=>{const v=get('name','');return v||list()[0]?.[0]||'';};
  const voiceName=()=>chosen()==='system'?'System':list().find(([id])=>id===chosen())?.[1]||'Neural voice';
  let current=null;
  function settings(){
    const select=(key,label,options,d)=>`<label class="field"><span>${label}</span><select class="input" data-speech="${key}">${options.map(([value,name])=>`<option value="${value}" ${value===get(key,d)?'selected':''}>${name}</option>`).join('')}</select></label>`;
    return `<div id="voice-settings"><h3 class="section-title">Voice conversations</h3>
      <p>Use Voice beside the message box to chat hands-free. English speech recognition and playback run on the Automata PC. Transcripts go to your chosen model and are saved like typed messages.</p>
      ${select('name','Speaking voice',[...list(),['system','System · eSpeak']],chosen())}
      <label class="field"><span>Speed · <output id="voice-rate">${esc(get('rate','1'))}×</output></span><input type="range" min=".7" max="1.5" step=".05" value="${esc(get('rate','1'))}" data-speech="rate"></label>
      ${select('delay','Wait after you stop speaking',[['700','Short · 0.7 seconds'],['1150','Normal · 1.15 seconds'],['1850','Long · 1.85 seconds']],'1150')}
      <label class="switch"><input type="checkbox" data-speech="barge" ${get('barge','0')==='1'?'checked':''}>Interrupt by speaking · headphones recommended</label>
      <p class="muted">Use Interrupt at any time. With voice interruption off, the microphone ignores speech while a reply plays. Voice mode requires localhost or HTTPS.</p>
      <button class="btn" data-voice="preview">Preview voice</button></div>`;
  }
  document.addEventListener('input',e=>{
    const el=e.target,k=el.dataset?.speech;
    if(!k)return;
    localStorage.setItem('voice.'+k,el.type==='checkbox'?Number(el.checked):el.value);
    if(k==='rate')$('voice-rate').textContent=el.value+'×';
  });
  function clean(text){
    return text.replace(/(?:`{3}|~{3})[^\n]*\n[\s\S]*?(?:`{3}|~{3}|$)/g,' Code shown in chat. ')
      .replace(/!?\[([^\]]+)\]\([^)]+\)/g,'$1').replace(/https?:\/\/\S+/g,'link')
      .replace(/^\s*(?:#{1,6}|>|[-*])\s+/gm,'').replace(/[*_`~|$]/g,' ')
      .replace(/\\(?:left|right|begin|end)\b/g,'').replace(/\\([a-zA-Z]+)/g,' $1 ')
      .replace(/[{}]/g,' ').replace(/\s+/g,' ').trim();
  }
  function chunks(text){
    const parts=[];
    while(text.length>340){
      const i=text.lastIndexOf(' ',340);
      const n=i>100?i:340;
      parts.push(text.slice(0,n));text=text.slice(n).trim();
    }
    if(text)parts.push(text);
    return parts;
  }
  function paint(s,label){
    if(current!==s)return;
    s.phase=label;
    s.strip.querySelector('strong').textContent=label;
    s.strip.querySelector('small').textContent=s.chat?(s.muted?'Microphone muted':s.transcript||'English · local mic'):voiceName()+' · '+get('rate','1')+'×';
    s.strip.querySelector('[data-voice=interrupt]').hidden=!s.chat||!s.turn;
    s.strip.querySelector('[data-voice=pause]').hidden=s.chat&&!s.source;
    s.strip.querySelector('[data-voice=finish]').hidden=!s.chat||!s.recording;
  }
  function end(){
    const s=current;
    if(!s)return;
    current=null;
    s.stream?.getTracks().forEach(t=>t.stop());
    s.node?.disconnect();
    s.finishAudio?.();
    s.abort.abort();
    s.strip.remove();
    if(s.ctx.state!=='closed')s.ctx.close().catch(()=>{});
  }
  function error(s,e){
    if(current!==s)return;
    end();fail(e);
  }
  async function audio(s,text){
    const voice=chosen(),rate=Number(get('rate','1'));
    let bytes;
    if(voice!=='system'&&!s.fallback){
      const res=await fetch('/api/voice/speak',{method:'POST',headers:{'Content-Type':'application/json','X-Automata':'1'},
        signal:s.abort.signal,body:JSON.stringify({voice,speed:rate,text})});
      if(res.ok)bytes=await res.arrayBuffer();
      else {s.fallback=true;toast('Using system speech. Neural voice unavailable.');}
    }
    if(!bytes){
      const {wav}=await api('POST','/api/learn/speak',{text},s.abort.signal);
      bytes=Uint8Array.from(atob(wav),c=>c.charCodeAt(0)).buffer;
    }
    return s.ctx.decodeAudioData(bytes);
  }
  function settle(s,t){
    if(current!==s||s.turn!==t||t.running||t.queue.length)return;
    if(!t.complete){paint(s,'Thinking');return;}
    if(!s.chat)return end();
    s.turn=null;
    s.frames=[];s.loud=s.quiet=0;
    s.ignoreUntil=performance.now()+350;
    paint(s,s.muted?'Muted':'Listening');
  }
  async function pump(s,t){
    if(t.running||!t.queue.length)return;
    t.running=true;
    try{
      let pending;
      while(current===s&&s.turn===t&&(pending||t.queue.length)){
        const buffer=await (pending||audio(s,t.queue.shift()));
        if(current!==s||s.turn!==t)return;
        pending=t.queue.length?audio(s,t.queue.shift()):null;
        pending?.catch(()=>{});
        const src=s.source=s.ctx.createBufferSource();
        src.buffer=buffer;
        if(chosen()==='system'||s.fallback)src.playbackRate.value=Number(get('rate','1'));
        const meter=s.ctx.createAnalyser();
        meter.fftSize=256;
        src.connect(meter).connect(s.ctx.destination);
        paint(s,'Speaking');
        const data=new Uint8Array(256);
        const interval=setInterval(()=>{
          meter.getByteTimeDomainData(data);
          s.strip.style.setProperty('--level',Math.min(1,.15+(Math.max(...data)-128)/55));
        },80);
        try{
          await new Promise(resolve=>{src.onended=resolve;s.finishAudio=resolve;src.start();});
        }finally{clearInterval(interval);meter.disconnect();}
        if(s.source===src){s.source=null;s.finishAudio=null;}
      }
    }catch(e){if(s.turn===t)error(s,e);}
    finally{t.running=false;settle(s,t);}
  }
  function newTurn(s){
    const t=s.turn={queue:[],raw:'',offset:0,running:false,complete:false};
    return t;
  }
  function enqueue(s,t,text){
    if(current!==s||s.turn!==t)return;
    t.queue.push(...chunks(clean(text)));
    pump(s,t);
  }
  function interrupt(s){
    if(!s.turn)return;
    if(s.turn.generating&&S.stream)stopReply();
    s.turn=null;
    s.source?.stop();
    s.finishAudio?.();
    s.source=null;
    s.abort.abort();s.abort=new AbortController();
    s.ctx.resume().catch(()=>{});
    s.strip.querySelector('[data-voice=pause]').textContent='Pause';
    paint(s,'Listening');
  }
  async function answer(s,text){
    if(!$('composer')||$('composer').value.trim()||Workspace.chips()||S.stream||S.data?.generating){
      throw Error('Voice paused to protect your draft or current reply. Finish it and start Voice again.');
    }
    s.transcript=text;
    const t=newTurn(s);
    t.generating=true;
    paint(s,'Thinking');
    const el=$('composer');
    el.value=text;
    el.dispatchEvent(new Event('input',{bubbles:true}));
    let final;
    await send(false,{
      delta(piece){
        if(s.turn!==t)return;
        t.raw+=piece;
        const rest=t.raw.slice(t.offset);
        if(rest.includes('```')||rest.includes('~~~'))return;
        const boundary=rest.match(/[.!?](?:["']?)(?=\s)/);
        if(boundary){
          const n=boundary.index+boundary[0].length;
          enqueue(s,t,rest.slice(0,n));
          t.offset+=n;
        }
      },
      reset(){
        if(s.turn!==t)return;
        t.raw='';t.offset=0;t.queue.length=0;
        s.source?.stop();
      },
      done(m){final=m;}
    });
    if(current!==s||s.turn!==t)return;
    t.generating=false;
    if(!final||final.status!=='ok')throw Error('Voice stopped. Check the chat for the reply status.');
    enqueue(s,t,final.content.startsWith(t.raw.slice(0,t.offset))?final.content.slice(t.offset):final.content);
    t.complete=true;
    settle(s,t);
  }
  async function finish(s){
    if(!s.recording||s.busy||current!==s)return;
    s.busy=true;
    s.recording=false;
    paint(s,'Transcribing');
    const frames=s.frames;
    s.frames=[];s.quiet=s.loud=0;
    let raw='';
    for(const frame of frames)raw+=String.fromCharCode(...new Uint8Array(frame.buffer));
    let result;
    try{result=await api('POST','/api/learn/transcribe',{audio:btoa(raw)},s.abort.signal);}
    catch(e){
      if(current!==s)return;
      if(!/No speech detected/i.test(e.message))return error(s,e);
      paint(s,'Listening');
    }finally{s.busy=false;}
    if(current===s&&result?.text)answer(s,result.text).catch(e=>error(s,e));
  }
  function frame(s,samples){
    if(current!==s||s.busy||s.muted||performance.now()<s.ignoreUntil)return;
    if(s.turn&&get('barge','0')!=='1')return;
    let energy=0;
    for(const n of samples)energy+=n*n;
    const rms=Math.sqrt(energy/samples.length)/32768;
    if(!s.source)s.strip.style.setProperty('--level',Math.min(1,.15+rms*13));
    s.frames.push(samples);
    const loud=rms>(s.turn? .045 : .014);
    s.loud=loud?s.loud+1:0;
    s.quiet=loud?0:s.quiet+1;
    if(!s.recording){
      if(s.frames.length>10)s.frames.shift();
      if(s.loud<(s.turn?6:3))return;
      if(s.turn)interrupt(s);
      s.recording=true;
      paint(s,'Hearing you');
    }
    if(s.frames.length>=1800||s.quiet*50>=Number(get('delay','1150')))finish(s);
  }
  async function start(chat,text){
    end();
    if(chat){
      if(!pickerTarget().pid)return openPickRoute();
      if(!navigator.mediaDevices?.getUserMedia||!window.AudioWorkletNode)throw Error('Voice requires microphone access on localhost or HTTPS.');
      if(S.stream||S.data?.generating||$('composer')?.value.trim()||Workspace.chips())throw Error('Finish your current message or draft before starting Voice.');
    }
    const strip=document.createElement('aside');
    strip.id='voice-strip';
    strip.innerHTML=`<div class="voice-meter" aria-hidden="true">${[9,17,28,19,32,24,13,20,10].map(h=>`<i style="--bar:${h}px"></i>`).join('')}</div>
      <div><strong role="status"></strong><small></small></div>
      ${chat?'<button data-voice="mute">Mute</button>':''}
      <button data-voice="finish" hidden>Send now</button><button data-voice="interrupt" hidden>Interrupt</button>
      <button data-voice="pause">Pause</button><button data-voice="end">${chat?'End voice':'Stop'}</button>`;
    const ctx=new AudioContext(chat?{sampleRate:16000}:undefined);
    const s=current={ctx,chat,strip,abort:new AbortController(),frames:[],loud:0,quiet:0,ignoreUntil:0};
    document.body.append(strip);
    paint(s,chat?'Opening mic':'Preparing audio');
    try{
      await ctx.resume();
      if(!chat){
        const t=newTurn(s);
        enqueue(s,t,text);t.complete=true;settle(s,t);return;
      }
      await ctx.audioWorklet.addModule('/mic.js');
      if(current!==s)return;
      const stream=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true,autoGainControl:true,channelCount:1}});
      if(current!==s){stream.getTracks().forEach(t=>t.stop());return;}
      s.stream=stream;
      stream.getAudioTracks().forEach(t=>t.enabled=!s.muted);
      stream.getAudioTracks()[0].onended=()=>{if(current===s)end();};
      const node=s.node=new AudioWorkletNode(ctx,'automata-mic');
      node.port.onmessage=e=>frame(s,e.data);
      ctx.createMediaStreamSource(stream).connect(node).connect(ctx.destination);
      paint(s,'Listening');
    }catch(e){error(s,e);}
  }
  document.addEventListener('click',async e=>{
    const b=e.target.closest('[data-voice]');
    if(!b)return;
    const s=current;
    try{
      switch(b.dataset.voice){
        case 'read':return await start(false,S.data.messages.find(m=>m.id===b.dataset.mid).content);
        case 'preview':closeModal();return await start(false,'Hello. This is how I sound. What would you like to explore today?');
        case 'chat':if(s?.chat)return end();return await start(true);
        case 'end':return end();
        case 'interrupt':return interrupt(s);
        case 'pause':
          if(s.ctx.state==='running'){await s.ctx.suspend();b.textContent='Resume';paint(s,'Paused');}
          else{await s.ctx.resume();b.textContent='Pause';paint(s,'Speaking');}
          break;
        case 'finish':return finish(s);
        case 'mute':
          s.muted=!s.muted;
          s.stream?.getAudioTracks().forEach(t=>t.enabled=!s.muted);
          s.frames=[];s.recording=false;s.loud=s.quiet=0;
          b.textContent=s.muted?'Unmute':'Mute';
          paint(s,s.turn?s.phase:s.muted?'Muted':'Listening');
      }
    }catch(err){fail(err);}
  });
  addEventListener('hashchange',end);
  addEventListener('pagehide',end);
  document.addEventListener('visibilitychange',()=>{if(document.hidden&&current?.chat)end();});
  return {settings};
})();
