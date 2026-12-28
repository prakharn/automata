'use strict';
// The panel shown while Learn works: the core sorts what has been found in the course so far.
// It reads one finding at a time, thinks about where it goes, and files it under its topic. What is
// already filed keeps still, so the board can be read. Nothing runs while the panel is out of sight.
// One or two flat shapes each, in the core's box. "wear-look" parts follow the eyes.
const SceneOutfits={
  detective:'<path d="M35 26 38 12h20l3 14Z"/><path class="line" d="M24 27h48"/>',
  reader:'<g class="wear-look"><g class="wear-specs"><circle class="line" cx="40.7" cy="48" r="7.6"/><circle class="line" cx="55.7" cy="48" r="7.6"/></g></g>',
  scholar:'<path d="M48 8 74 18 48 28 22 18Z"/><path class="line" d="M63 22v10"/><path d="M60.5 32h5v5h-5Z"/>',
  scientist:'<g class="wear-look"><g class="wear-specs"><rect class="line" x="29" y="39" width="38" height="18"/><path class="line" d="M29 48h-8M67 48h8"/></g></g><path class="white" d="M36 68 47 74 40 86ZM60 68 49 74 56 86Z"/>'
};
function createScene(stage,pal) {
  const {random,min,max,sin,exp}=Math, HALF=54, LOG=22;
  const clamp=(v,a,b)=>max(a,min(b,v)), ease=k=>k*k*(3-2*k);
  const still=()=>reduced() || document.documentElement.dataset.motion==='reduce';
  const eyes=pal.querySelector('span'), dots=pal.querySelector('i');
  const make=(name,html='')=>{const el=document.createElement('div');el.className=name;el.innerHTML=html;return el};
  const dress=make('scene-dress'), lens=make('scene-lens','<svg viewBox="0 0 40 40"><circle cx="16" cy="16" r="12"/><path d="M24.500 24.500 36 36"/></svg>'.replaceAll('.500','.5'));
  const wire=make('scene-wire','<svg><path></path></svg>'), thread=wire.querySelector('path'), log=make('scene-log');
  pal.append(dress);stage.append(wire,lens,log);
  const glass={x:0,y:0};
  let worn='', looks=[], source='', filed=0, words='', saidAt=0, shown=-1, trail=0;
  const one=list=>list[Math.floor(random()*list.length)];
  const plain=t=>/[$\\]/.test(t) ? 'This' : t.length>34 ? t.slice(0,33)+'…' : t;
  const say=text=>{words=text;saidAt=clock;shown=-1};   // one quiet line about what it is doing
  const jump=(force=1)=>{core.rise=150*force};
  function square(x,y,size=9) {
    const el=make('scene-square');
    el.style.width=el.style.height=size+'px';
    stage.insertBefore(el,pal);
    const it={el,x,y,turn:0,put(){el.style.transform=`translate(${(it.x-size/2).toFixed(1)}px,${(it.y-size/2).toFixed(1)}px) rotate(${it.turn.toFixed(0)}deg)`}};
    it.put();
    return it;
  }
  function flick(x,y,dx,dy) {  // a small square that flies off and is gone
    const it=square(x,y,4), at=it.el.style.transform;
    it.el.animate([{transform:at,opacity:1},{transform:`translate(${x+dx}px,${y+dy}px) rotate(90deg)`,opacity:0}],
      {duration:420,easing:'cubic-bezier(.1,.7,.4,1)',fill:'forwards'}).onfinish=()=>it.el.remove();
  }
  function link(group,sure) {  // a hairline from the core to a topic: dashed while it wonders, solid when it's right
    wire.className='scene-wire'+(group ? sure ? ' on sure' : ' on' : '');
    if(group){const x=group.x+30;thread.setAttribute('d',`M${core.x.toFixed()} ${(core.y-HALF+4).toFixed()}V${(height-LOG-2*HALF-4).toFixed()}H${x.toFixed()}V${group.el.offsetTop+group.el.offsetHeight+3}`)}
  }
  const core={x:0,y:0,nod:0,tilt:0,pace:0,squash:0,high:0,rise:0,lookX:0,lookY:0,gaze:null};
  const groups=[], seen=new Set();   // groups are kept oldest first
  let waiting=[], known=[], width=0, height=0, columns=0, frame=0, last=0, clock=0, visible=true, act=null, rest=.4, ended=false;
  const lane=()=>height-LOG-HALF-2;      // the core walks below the board and never covers it
  const key=find=>find.join('\n');

  // ---- the board
  function text(kind,value) {
    const el=document.createElement('div');
    el.className=kind;
    el.innerHTML=mathLabel(value);
    return el;
  }
  const typeset=value=>!value.includes('$') || !!window.katex;
  // An equation that can't be typeset would show its source, so leave it out.
  const broken=(el,value)=>!el.querySelector('math') && /[$\\]/.test(value);
  function groupOf(topic) {return groups.find(g=>g.key===topic.toLowerCase())}
  function open(topic) {
    let column=0;
    while(groups.some(g=>g.column===column))column++;
    if(column>=columns) {  // full: the oldest one makes room
      const old=groups.shift();
      column=old.column;old.el.classList.add('scene-gone');
      setTimeout(()=>old.el.remove(),still() ? 0 : 450);
    }
    const el=document.createElement('div');
    el.className='scene-group scene-gone';
    el.append(text('scene-topic',topic));
    const group={key:topic.toLowerCase(),name:topic,el,column,rows:[]};
    place(group);
    stage.insertBefore(el,pal);
    groups.push(group);
    return group;
  }
  function place(group) {
    group.x=group.column*width/columns;
    group.el.style.width=width/columns+'px';
    group.el.style.transform=`translateX(${group.x}px)`;
  }
  // Adds a line, hidden until the core has set it down.
  function line(group,value) {
    if(group.rows.length>=2) {
      const old=group.rows.shift();
      old.remove();
    }
    const row=text('scene-row',value);
    row.classList.add('scene-gone');
    group.el.append(row);group.rows.push(row);
    return row;
  }
  const middle=group=>clamp(group.x+min(width/columns/2,90),HALF,width-HALF);
  function fits(find) {
    if(!typeset(find[1]) || !typeset(find[0]))return false;
    if(!find[1])return true;
    const probe=text('scene-piece',find[1]);
    stage.append(probe);
    const good=!broken(probe,find[1]) && probe.offsetWidth<=width/columns-24;
    probe.remove();
    return good;
  }
  function next() {
    for(let i=0;i<waiting.length;i++) {
      if(!window.katex && waiting[i].join('').includes('$'))continue;
      const [find]=waiting.splice(i--,1);
      if(seen.has(key(find)))continue;
      seen.add(key(find));
      if(fits(find) && (find[1] || !groupOf(find[0])))return find;
    }
  }
  function put([topic,value]) {  // without any show: for a panel that opens midway, or reduced motion
    const group=groupOf(topic) || open(topic);
    if(value)line(group,value).classList.remove('scene-gone');
    group.el.classList.remove('scene-gone');
  }

  // ---- what the core does. Generators, resumed once a frame with the time that passed.
  function* during(time,step) {
    for(let t=0;t<time;){t+=yield;step?.(min(1,t/time))}
  }
  function* walk(x,step) {
    const from=core.x, far=Math.abs(x-from);
    if(far<4)return;
    const way=Math.sign(x-from);
    if(far>260) {  // a long way: crouch, dash, skid
      yield* during(.22,k=>{core.squash=.2*k;core.tilt=-way*6*k});
      core.pace=way*2.4;
      yield* during(clamp(far/1300,.3,.65),k=>{
        core.x=from+(x-from)*(1-(1-k)**2.4);core.squash=-.07;step?.(k);
        if(Math.abs(core.x-trail)>60){trail=core.x;flick(core.x-way*34,core.y+random()*30-8,-way*30,0)}
      });
      core.pace=0;core.squash=.16;core.tilt=-way*8;
      yield* during(.2);
    } else {
      core.pace=way;
      yield* during(clamp(far/230,.3,1.2),k=>{core.x=from+(x-from)*ease(k);step?.(k)});
      core.pace=0;
    }
  }
  const lit=(group,on)=>group.el.classList.toggle('lit',on);
  function* study(find) {
    const [topic,value]=find, el=make('scene-piece');
    el.append(text('scene-word',value||topic));
    el.style.opacity=0;
    stage.insertBefore(el,pal);
    const wide=el.offsetWidth, tall=el.offsetHeight, side=core.x+HALF+wide+24<width ? 1 : -1;
    const piece={x:0,y:0};
    const show=()=>{el.style.transform=`translate(${piece.x.toFixed(1)}px,${piece.y.toFixed(1)}px)`};
    const hold=()=>{piece.x=clamp(side>0 ? core.x+HALF+8 : core.x-HALF-8-wide,2,max(2,width-wide-2));show()};
    act.el=el;
    // It comes up from the page being read.
    if(side<0 && core.x-HALF-wide<10)yield* walk(min(width-HALF,HALF+wide+14));
    say(source ? 'Reading '+plain(source) : 'Reading');
    core.gaze={x:core.x+side*70,y:height};
    yield* during(.5,k=>{piece.y=lane()-tall/2+(1-ease(k))*34;el.style.opacity=k;hold()});
    yield* during(.25);
    // It comes as blocks, which clear as it is read.
    pal.classList.add('reading');
    yield* during(clamp(wide/120,.8,1.8),k=>{el.style.setProperty('--open',k);core.gaze={x:piece.x+wide*k,y:piece.y+tall/2}});
    pal.classList.remove('reading');
    // Think: compare it with what is on the board.
    let group=groupOf(topic);
    const others=groups.filter(g=>g!==group).sort(()=>random()-.5).slice(0,2);
    dots.classList.add('on');
    core.gaze={x:core.x+20,y:0};
    yield* during(.5);
    for(const g of [...others,...(group ? [group] : [])]) {
      g.el.classList.add('maybe');core.gaze={x:middle(g),y:10};link(g,g===group);
      say(plain(g.name)+(g===group ? '? Yes.' : '? No.'));
      yield* during(g===group ? .6 : .7);
      g.el.classList.remove('maybe');
    }
    link();dots.classList.remove('on');
    if(!group)say('Something new: '+plain(topic));
    jump(.7);yield* during(.3);
    // File it.
    const fresh=!group;
    group ??= open(topic);
    core.gaze={x:middle(group),y:20};
    // Stop where the words still fit beside it, and throw the rest of the way.
    const room=HALF+wide+12;
    yield* walk(side>0 ? min(middle(group),width-room) : max(middle(group),room),hold);
    const row=value ? line(group,value) : group.el.firstChild;
    if(fresh && value)group.el.classList.remove('scene-gone');
    lit(group,true);
    const box=stage.getBoundingClientRect(), to=row.getBoundingClientRect(), from={...piece};
    const goal={x:to.left-box.left+(value ? 17 : 5),y:to.top-box.top+to.height/2};
    // It folds up into one square, gets tossed into place, and unfolds there.
    const start={x:side>0 ? from.x+4 : from.x+wide-4,y:from.y+tall/2};
    el.classList.add('folding');
    yield* during(.32,k=>{el.style.setProperty('--open',1-k);el.style.setProperty('--fold',k);if(side<0)el.style.setProperty('--from','100%')});
    el.remove();
    const it=square(start.x,start.y);
    act.extra=[it.el];core.gaze=it;
    yield* during(.14,k=>{core.squash=.18*k});
    jump(1.15);core.squash=-.12;
    yield* during(.55,k=>{
      it.x=start.x+(goal.x-start.x)*k;it.y=start.y+(goal.y-start.y)*k-sin(k*3.1416)*26;it.turn=360*ease(k);it.put();
    });
    it.el.remove();
    group.el.classList.remove('scene-gone');row.classList.remove('scene-gone');
    row.animate?.([{clipPath:'inset(-4px 100% -4px 0)'},{clipPath:'inset(-4px -4px -4px 0)'}],{duration:320,easing:'ease-out'});
    filed++;
    say(plain(topic)+one([`. ${filed} sorted.`,'. Done.',', filed.']));
    yield* during(1);
    lit(group,false);
  }
  // With nothing new, it goes back over something it filed.
  function* check(group) {
    say('Checking '+plain(group.name));
    core.gaze={x:middle(group),y:20};
    yield* walk(middle(group));
    lit(group,true);pal.classList.add('reading');
    for(const row of [group.el.firstChild,...group.rows]) {
      const y=4+row.offsetTop+row.offsetHeight/2;
      yield* during(.8,k=>{core.gaze={x:group.x+min(row.offsetWidth,width/columns)*k,y}});
    }
    core.nod=.7;pal.classList.remove('reading');
    yield* during(.5);
    lit(group,false);
  }
  // Dozes off, until something comes in or a square lands on its head.
  function* doze() {
    pal.classList.add('asleep');core.gaze={x:core.x,y:height};say('…');
    yield* during(1);
    for(let i=0;i<4 && !waiting.length;i++){flick(core.x+30,core.y-34,16,-26);yield* during(.9)}
    const it=square(core.x,-10), top=core.y-HALF*.72;
    act.extra=[it.el];
    yield* during(.36,k=>{it.y=-10+(top+10)*k*k;it.turn=90*k;it.put()});
    core.squash=.3;pal.classList.remove('asleep');core.gaze=it;say(waiting.length ? 'Back to work' : 'Awake');
    jump(.9);
    yield* during(.6,k=>{it.x=core.x+44*k;it.y=top+(lane()+HALF-6-top)*k*k;it.turn=90+270*k;it.put()});
    yield* during(.9);
    it.el.style.opacity=0;
    yield* during(.4);
  }
  // Lines up some loose squares. One won't sit right, until it does.
  function* tidy() {
    const way=core.x<width/2 ? 1 : -1, floor=lane()+HALF-8, first=core.x+way*(HALF+14);
    const loose=[0,1,2,3,4].map(()=>square(first+way*random()*110,floor-random()*46));
    act.extra=loose.map(s=>s.el);say('Tidying up');
    for(const s of loose)s.turn=random()*90;
    loose.forEach(s=>s.put());
    yield* during(.7);
    for(const [i,s] of loose.entries()) {
      const x=s.x, y=s.y, turn=s.turn, odd=i===4;
      core.gaze=s;jump(.3);
      yield* during(.32,k=>{const e=ease(k);s.x=x+(first+way*i*17-x)*e;s.y=y+(floor-y)*e;s.turn=turn+((odd ? 14 : 0)-turn)*e;s.put()});
      yield* during(.1);
    }
    yield* during(1.1);
    say('Almost');core.squash=.1;
    yield* during(.7);
    loose[4].turn=0;loose[4].put();jump(.8);say('There');
    yield* during(1.2);
    for(const s of loose)s.el.style.opacity=0;
    yield* during(.4);
  }
  function begin(run) {
    act={};act.run=run;act.run.next();
  }
  function finish() {
    act?.el?.remove();for(const el of act?.extra||[])el.remove();
    link();pal.classList.remove('asleep');act=null;core.gaze=null;core.pace=0;
    dots.classList.remove('on');pal.classList.remove('reading');
    for(const g of groups)g.el.classList.remove('lit','maybe','scene-gone');
    for(const g of groups)for(const r of g.rows)r.classList.remove('scene-gone');
  }

  // ---- one frame
  function move(dt) {
    clock+=dt;
    if(act) {
      if(act.run.next(dt).done){finish();rest=waiting.length ? .5+random()*.6 : 3+random()*4}
    } else if((rest-=dt)<0) {
      const find=next();
      if(find)begin(study(find));
      else if(groups.length){const dice=random();begin(dice<.45 ? check(one(groups)) : dice<.75 ? tidy() : doze())}
      else rest=1;
    }
    core.nod*=exp(-dt*5);
    core.squash*=exp(-dt*8);
    core.high=max(0,core.high+core.rise*dt);core.rise=core.high>0 || core.rise>0 ? core.rise-640*dt : 0;
    core.y=lane()-core.high+(core.high ? 0 : sin(clock*1.6)*1.5);
    core.tilt+=(core.pace*6-core.tilt)*min(1,dt*9);
    const typed=min(words.length,Math.floor((clock-saidAt)*45));
    if(typed!==shown){shown=typed;log.textContent=words.slice(0,typed)}
    // The magnifying glass is at its side, or over whatever it is reading.
    const near=pal.classList.contains('reading') && core.gaze, k=min(1,dt*(near ? 14 : 9));
    glass.x+=((near ? near.x : core.x+42)-glass.x)*k;glass.y+=((near ? near.y : core.y+22)-glass.y)*k;
    const at=core.gaze || {x:core.x+sin(clock*.6)*60,y:core.y-20}, dx=at.x-core.x, dy=at.y-core.y, d=Math.hypot(dx,dy)||1;
    core.lookX+=(dx/d*min(5,d/12)-core.lookX)*min(1,dt*9);
    core.lookY+=(dy/d*min(4,d/12)-core.lookY)*min(1,dt*9);
  }
  function draw() {
    pal.style.transform=`translate(${(core.x-HALF).toFixed(1)}px,${(core.y-HALF+core.nod*5).toFixed(1)}px) rotate(${core.tilt.toFixed(1)}deg) scale(${(1+core.squash*.6).toFixed(3)},${(1-core.squash).toFixed(3)})`;
    const look=`${core.lookX.toFixed(1)}px ${core.lookY.toFixed(1)}px`;
    eyes.style.translate=look;
    for(const part of looks)part.style.translate=look;
    if(worn==='detective')lens.style.transform=`translate(${(glass.x-16).toFixed(1)}px,${(glass.y-16).toFixed(1)}px)`;
  }
  // About 60 times a second even on faster screens, and 30 on a phone, like the core itself.
  const gap=matchMedia('(max-width:704px) and (pointer:coarse)').matches ? 30 : 14;
  function tick(now) {
    frame=0;
    if(!stage.isConnected)return end();
    if(now-last>=gap) {
      if(!document.querySelector('dialog[open]')){move(min(.05,(now-last)/1000));draw()}
      last=now;
    }
    run();
  }
  function run() {if(!frame && !ended && visible && !still())frame=requestAnimationFrame(tick)}
  function pause() {cancelAnimationFrame(frame);frame=0}
  function end() {ended=true;pause();sizes.disconnect();sight.disconnect()}
  // The first findings are there at once if there are plenty; the rest are sorted one by one.
  function fill() {
    if(!width)return;
    if(!still() && (groups.length || act || waiting.length<9))return;
    for(let find;groups.length<(still() ? columns : Math.ceil(columns/2)) && (find=next());)put(find);
    core.y=lane();draw();
  }
  const sizes=new ResizeObserver(()=>{
    const old=columns, first=!width;
    width=stage.clientWidth;height=stage.clientHeight;
    columns=clamp(Math.floor(width/230),2,7);
    if(first){core.x=width/2;glass.x=core.x+42;glass.y=lane()+22}
    core.x=clamp(core.x,HALF,max(HALF,width-HALF));
    if(act)finish();
    if(old && old!==columns) {
      while(groups.length>columns)groups.shift().el.remove();
      groups.forEach((g,i)=>{g.column=i});
    }
    groups.forEach(place);
    fill();core.y=lane();draw();
  });
  const sight=new IntersectionObserver(([e])=>{visible=e.isIntersecting;last=performance.now();if(visible)run();else pause()});
  stage.onclick=e=>{  // point at a topic and the core goes over it
    const el=e.target.closest('.scene-group'), group=groups.find(g=>g.el===el);
    if(group && !still() && !act)begin(check(group));
  };

  return {
    wear(name,file='') {
      source=file;
      if(worn===name || !SceneOutfits[name])return;
      worn=dress.dataset.wear=name;
      dress.innerHTML='<svg viewBox="0 0 96 96">'+SceneOutfits[name]+'</svg>';
      looks=[...dress.querySelectorAll('.wear-look')];
      lens.classList.toggle('on',name==='detective');
    },
    feed(finds) {
      const old=new Set(known.map(key));
      const added=finds.filter(f=>!old.has(key(f)));
      known=[...added,...known].slice(0,200);
      waiting=[...added,...waiting].slice(0,40);
      if(!window.katex)loadMath()?.then(fill);
      fill();
    },
    start() {sizes.observe(stage);sight.observe(stage)},
    end
  };
}
