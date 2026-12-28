'use strict';
// Home scene. Keep motion outside the chat render and the model stream.
window.Automata = (() => {
  const root = document.documentElement;
  const system = matchMedia('(prefers-reduced-motion: reduce)');
  const reduced = () => system.matches || root.dataset.motion === 'reduce';
  const tau = Math.PI * 2;
  const showFps = new URLSearchParams(location.search).get('fps') === '1';
  // Sample three surfaces in model space. Project and shade points at draw time.
  function surface(shape) {
    const points = [];
    for (let i = 0; i < 64; i++) for (let j = 0; j < 28; j++) {
      const u = i * tau / 64, v = j * tau / 28;
      const c = Math.cos, s = Math.sin;
      if (shape === 0) {
        const r = .64 + .24 * c(v);
        points.push([r*c(u),r*s(u),.24*s(v)+.28*s(3*u)]);
      } else if (shape === 1) {
        const t = i / 16, a = (t % 1 - .5) * 1.2, y = (j/27-.5)*1.3;
        const [x,z] = [[a,.6],[.6,-a],[-a,-.6],[-.6,a]][Math.floor(t)];
        const twist = y*.58;
        points.push([x*c(twist)-z*s(twist),y,z*c(twist)+x*s(twist)]);
      } else {
        const r = .76 + .09*s(5*u+3*v);
        points.push([r*s(v/2)*c(u),r*c(v/2),r*s(v/2)*s(u)]);
      }
    }
    return points;
  }
  const surfaces = [];
  function drawShape(canvas, time) {
    const id = +canvas.dataset.shape;
    const ctx = canvas.getContext('2d',{willReadFrequently:true});
    if (!ctx) return;
    if (canvas.width !== 300 || canvas.height !== 300) canvas.width = canvas.height = 300;
    ctx.clearRect(0,0,300,300);
    const a = time * .28 + id * 1.12, b = id === 1 ? .46 : .8 + .28*Math.sin(time*.64);
    const ca = Math.cos(a), sa = Math.sin(a), cb = Math.cos(b), sb = Math.sin(b);
    ctx.fillStyle = root.dataset.tone === 'light' ? '#202128' : '#f8f8f6';
    const points=surfaces[id] ??= surface(id);
    for (let i=0;i<points.length;i+=3) {
      const [x,y,z]=points[i];
      const u = x*ca + z*sa, v = z*ca - x*sa, depth = v*cb + y*sb;
      const k = 132 / (1 - depth * .18);
      ctx.globalAlpha = Math.min(1,.12 + .62 * (depth + .8)**2);
      const size = 4.3 + 1.1 * depth;
      ctx.fillRect(150+u*k,150+(y*cb-v*sb)*k,size,size);
    }
  }

  // The dock survives message DOM replacements. Only phase and chunk lengths
  // reach the animation, never the model's thinking or answer text.
  let dispose = null, chat = null, scene = null;
  const labels = {idle:'Ready', waiting:'Waiting', thinking:'Thinking', writing:'Writing',
    stopped:'Stopped', error:'Error'};
  function reply(message, chars=0) {
    if (!chat || chat.id!==S.chatId) return;
    const status=message?.role==='assistant' ? message.status : null;
    const phase=status==='streaming' ? replyPhase(message)
      : status==='stopped'||status==='error' ? status : 'idle';
    if (chat.phase!==phase) {
      chat.phase=phase;
      $('companion').dataset.phase=phase;
      $('core-phase').textContent=labels[phase];
      chat.samples.fill(0);
      chat.incoming=0;
      trace(true);
    }
    chat.incoming=Math.min(80,chat.incoming+chars);
    chat.core.react(phase,chars);
  }
  function trace(force=false) {
    const now=performance.now();
    if(!force && (now-chat.sampleTime<90 || reduced())) return;
    chat.sampleTime=now;
    const bars=chat.samples;
    if (!force && !chat.incoming && !bars.some(Boolean)) return;
    bars.copyWithin(0,1);
    bars[bars.length-1]=Math.min(10,Math.sqrt(chat.incoming)*2.6);
    chat.incoming=0;
    let path='';
    bars.forEach((value,i)=>{
      const h=.35+value;
      path+='M'+(i*4+2)+' '+(12-h)+'v'+2*h;
    });
    $('core-wave').setAttribute('d',path);
  }
  // The title cycles through katakana in mismatched cut-out styles, then each
  // letter locks in from left to right and the pink block slams in.
  const GLYPHS='アイウエオカキクケコサシスセソタチツテトナニヌネノハヒフヘホマミムメモヤユヨラリルレロワンガギグゲゴザジズデドバビブベボパピプペポ自動人形機械心夢怪盗仮面反逆';
  let scrambling=null;
  function scramble(h1) {
    cancelAnimationFrame(scrambling);
    if (!h1 || reduced()) return;
    const slots=[...h1.querySelectorAll('.ch')];
    const lockAt=slots.map((_, i)=>520+i*90+Math.random()*70);
    const pick=()=>GLYPHS[Math.random()*GLYPHS.length|0];
    h1.classList.remove('landed');
    h1.classList.add('scrambling');
    let start=null, last=-1e9;
    const step=now=>{
      if (!h1.isConnected) return;
      start ??= now;
      const t=now-start, swap=t-last>60;
      if (swap) last=t;
      let open=0;
      slots.forEach((slot, i)=>{
        if (t>=lockAt[i]) { slot.classList.add('lock'); return; }
        open++;
        if (!swap) return;
        slot.dataset.g=pick()+(Math.random()<.18?pick():'');
        slot.dataset.v=Math.random()<.55?0:1+(Math.random()*3|0);
        slot.style.setProperty('--r',(Math.random()*24-12).toFixed(1)+'deg');
      });
      if (open) { scrambling=requestAnimationFrame(step); return; }
      slots.forEach(slot=>{ slot.classList.remove('lock'); delete slot.dataset.g; delete slot.dataset.v; slot.style.removeProperty('--r'); });
      h1.classList.remove('scrambling');
      h1.classList.add('landed');
    };
    scrambling=requestAnimationFrame(step);
  }
  function mount() {
    dispose?.();
    dispose=null;
    // Scramble a tagged title when it first appears, not when its page rerenders.
    const title=document.querySelector('h1.tagword'), word=title?.dataset.word || null;
    if (title && word!==mount.title) scramble(title);
    mount.title=word;
    const docked=S.view==='chat' && S.data;
    let canvas = docked ? $('chat-core') : $('core');
    // Keep rotation, pulse history and camera continuous across chat rerenders.
    if (chat && (!docked || chat.id!==S.chatId || chat.core.canvas!==canvas)) {
      chat.core.dispose();
      chat=null;
      if(docked)canvas=$('chat-core');
    }
    if (scene && scene.canvas!==canvas) {
      scene.core.dispose();
      scene=null;
    }
    if (!canvas) return;
    const abort=new AbortController(), opts={signal:abort.signal};
    const core=chat?.core || scene?.core || createCore(canvas), vista=document.querySelector('.vista');
    if(canvas.hasAttribute('data-study-core')){
      core.react('thinking');
      canvas.addEventListener('discovery',()=>{
        core.pulse();
      },opts);
    }
    if(!docked)scene ??= {canvas,core};
    if (docked) {
      chat ??= {core,id:S.chatId,samples:new Float32Array(24),incoming:0,sampleTime:0};
      reply(S.data.messages.at(-1));
    }
    const shapes=[...document.querySelectorAll('.rack canvas')];
    let frame=0, elapsed=0, last=null, nextCards=0, ticker, cardIndex=0;
    if(vista) {
      if (!mount.visited) { vista.parentElement.classList.add('enter'); mount.visited = true; }
      const clock=()=>{
        const date=new Date();
        $('local-time').textContent=date.toLocaleTimeString('en-GB');
        $('local-date').textContent=date.toLocaleDateString('en-GB',{weekday:'short',day:'2-digit',month:'short'});
      };
      clock(); ticker=setInterval(clock,1000);
      for (const key of document.querySelectorAll('.rack>button')) {
        key.onpointermove=e=>{
          if(reduced() || e.pointerType==='touch')return;
          const b=key.getBoundingClientRect();
          key.style.setProperty('--tiltY',((e.clientX-b.left)/b.width-.5)*17+'deg');
          key.style.setProperty('--tiltX',(.5-(e.clientY-b.top)/b.height)*17+'deg');
        };
      }
    }
    document.addEventListener('pointermove',e=>{
      if(!reduced() && !modal.open)core.point(e.clientX/innerWidth-.5,e.clientY/innerHeight-.5);
    },opts);
    $('composer')?.addEventListener('input',core.pulse,opts);
    // One core draw per browser refresh. Only the decorative card previews
    // have a separate cadence, so they don't take time from every core frame.
    const seen=new Set([canvas,...shapes]);
    // A phone draws the core 30 times a second, and not at all under a moving finger: the rest of
    // each frame belongs to scrolling. Its turning is slow enough that this can't be seen.
    const calm=matchMedia('(max-width:704px) and (pointer:coarse)').matches;
    let touched=0, wait=0;
    if(calm)for(const name of ['touchmove','scroll'])
      document.addEventListener(name,()=>{touched=performance.now()},{capture:true,passive:true,...opts});
    const meter=showFps ? document.createElement('span') : null;
    let sampleStart=null, draws=0;
    if (meter) {
      meter.className='core-fps';
      meter.setAttribute('aria-hidden','true');
      canvas.after(meter);
    }
    function measure(now) {
      if (sampleStart===null) {sampleStart=now;draws=0;return}
      draws++;
      const duration=now-sampleStart;
      if (duration>=1000) {
        meter.textContent=Math.round(1000*draws/duration)+' FPS';
        sampleStart=now;
        draws=0;
      }
    }
    function active() {
      return !document.hidden && !reduced() && !modal.open && seen.size>0;
    }
    function schedule() {
      if (meter && (!active() || !seen.has(canvas) || modal.open)) {
        sampleStart=null;
        meter.textContent=reduced() ? 'Motion reduced' : '';
      }
      if (active()) {
        if (calm) wait ||= setTimeout(()=>{wait=0;if(!frame)frame=requestAnimationFrame(tick)},26);
        else if (!frame) frame=requestAnimationFrame(tick);
      } else {
        cancelAnimationFrame(frame);
        clearTimeout(wait);
        frame=wait=0;
        last=null;
      }
    }
    function draw(dt,now=null) {
      if(modal.open)return;
      if(seen.has(canvas)) {
        core.render(dt,meter && now!==null ? ()=>measure(now) : null);
        if (docked) trace();
      }
      if (!shapes.length || (now!==null && elapsed<nextCards)) return;
      // Spread preview work across refreshes instead of spiking every other frame.
      if (now!==null && dt*shapes.length<=.034) {
        nextCards=elapsed+1/(30*shapes.length)-.0001;
        const card=shapes[cardIndex++ % shapes.length];
        if(seen.has(card))drawShape(card,elapsed);
        return;
      }
      nextCards=elapsed+1/30-.0001;
      for(const card of shapes) if(seen.has(card)) drawShape(card,elapsed);
    }
    function tick(now) {
      frame=0;
      if(!active()){last=null;return}
      if(calm && now-touched<120) {last=now;schedule();return}
      const dt=last===null ? 0 : Math.min(.08,(now-last)/1000);
      last=now;
      elapsed+=dt;
      draw(dt,now);
      schedule();
    }
    const observer=new IntersectionObserver(entries=>{
      for(const entry of entries)if(entry.isIntersecting)seen.add(entry.target);else seen.delete(entry.target);
      schedule();
    });
    observer.observe(canvas);shapes.forEach(c=>observer.observe(c));
    system.addEventListener('change',()=>{if(reduced())draw(0);schedule()},opts);
    document.addEventListener('visibilitychange',schedule,opts);
    const dialogObserver=new MutationObserver(schedule);
    dialogObserver.observe(modal,{attributes:true,attributeFilter:['open']});
    modal.addEventListener('close',()=>{draw(0);schedule()},opts);
    draw(0);schedule();
    dispose=()=>{
      cancelAnimationFrame(frame);
      clearTimeout(wait);
      clearInterval(ticker);
      abort.abort();
      observer.disconnect();
      dialogObserver.disconnect();
      meter?.remove();
      for(const card of shapes)if(!card.isConnected)card.width=card.height=0;
    };
  }
  return {mount,reply};
})();
