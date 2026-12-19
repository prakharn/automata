// Run with node tests/pacing.cjs. Drive real animation scheduling with simulated
// frame timestamps, independently of the refresh rate of the machine running CI.
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const source = fs.readFileSync(__dirname + '/../static/automata.js','utf8');

for (const hz of [60,144,300]) {
  const frames = new Map(), draws = [], events = {};
  let id = 0, meter;
  const canvas = {after(el){meter = el}};
  const document = {
    documentElement:{dataset:{}}, hidden:false,
    querySelector(){return null}, querySelectorAll(){return []},
    addEventListener(name,fn){events[name]=fn},
    createElement(){return {setAttribute(){}}}
  };
  const observer = class {observe(){}};
  const context = {
    window:{}, document, S:{view:'home'}, modal:{open:false,addEventListener(){}},
    URLSearchParams, location:{search:'?fps=1'}, AbortController,
    IntersectionObserver:observer, MutationObserver:observer,
    matchMedia:()=>({matches:false,addEventListener(){}}),
    $:name=>name==='core' ? canvas : null,
    createCore:()=>({render:(dt,done)=>{draws.push(dt);done?.()}}),
    requestAnimationFrame(fn){frames.set(++id,fn);return id},
    cancelAnimationFrame(key){frames.delete(key)}
  };
  vm.runInNewContext(source,context);
  context.window.Automata.mount();
  function step(ts) {
    assert.equal(frames.size,1);
    const [key,fn]=frames.entries().next().value;
    frames.delete(key);
    fn(ts);
  }
  step(0);
  draws.length=0;
  for(let i=1;i<=hz;i++)step(i*1000/hz);
  assert.equal(draws.length,hz);
  assert.ok(Math.abs(draws.reduce((a,b)=>a+b,0)-1)<1e-8);
  assert.equal(meter.textContent,hz+' FPS');
  document.hidden=true;
  events.visibilitychange();
  assert.equal(frames.size,0);
  document.hidden=false;
  events.visibilitychange();
  step(30000);
  assert.equal(draws.at(-1),0);
}
console.log('Core drew once per simulated frame at 60, 144 and 300 Hz and resumed without jumping.');

// Simulate a slow renderer. No frame backlog, even at 300 Hz, and the last
// reduced-motion update must make it through without another animation tick.
{
  const packets=[];
  let worker, acknowledgements=0, terminated=false;
  class Worker {
    constructor(){worker=this}
    postMessage(packet){packets.push(packet)}
    terminate(){terminated=true}
  }
  class HTMLCanvasElement {
    id='chat-core'; clientWidth=250; clientHeight=170; dataset={};
    closest(){return null}
    transferControlToOffscreen(){return {}}
    addEventListener(){}
    removeEventListener(){}
  }
  const context={
    window:{},document:{documentElement:{dataset:{}}},Worker,HTMLCanvasElement,
    devicePixelRatio:2,OffscreenCanvas:class {},S:{state:{generating:[]}},
    ResizeObserver:class {observe(){} disconnect(){}},matchMedia:()=>({matches:false})
  };
  vm.runInNewContext(fs.readFileSync(__dirname+'/../static/core.js','utf8'),context);
  const core=context.window.createCore(new HTMLCanvasElement());
  assert.equal(packets.length,2); // transferred canvas and first draw
  core.react('thinking',12);
  for(let i=0;i<12;i++)core.render(1/300,()=>acknowledgements++);
  assert.equal(packets.length,2);
  worker.onmessage();
  assert.equal(packets.length,3);
  const combined=packets.at(-1);
  assert.equal(combined.phase,'thinking');
  assert.ok(combined.busy && combined.chars>0 && combined.width<=360);
  assert.ok(Math.abs(combined.dt-.04)<1e-8);
  assert.equal(acknowledgements,0);
  context.document.documentElement.dataset.motion='reduce';
  core.react('idle');
  worker.onmessage();
  assert.equal(acknowledgements,1);
  assert.equal(packets.length,4);
  assert.ok(packets.at(-1).paused && !packets.at(-1).busy);
  core.dispose();
  assert.ok(terminated);
  worker.onmessage();
  assert.equal(packets.length,4);
}
console.log('Worker backpressure, inference activity, reduced motion and disposal passed.');
