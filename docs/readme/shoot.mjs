// Recreates docs/readme/shots/*.png and the frames behind hero.gif from a running demo instance:
//   python automata.py --no-browser --port 8796 --data /tmp/automata-demo   (then POST /api/samples)
//   node docs/readme/shoot.mjs http://localhost:8796/ /tmp/automata-shots
// hero.gif: ffmpeg -f concat -i frames/list.txt (built from frames/times.json), fps=20, crop=1440:520:0:60, scale=960

// Screenshots and a screencast of the demo instance through the Chrome DevTools Protocol.
// node shoot.mjs <app url> <out dir>
import {spawn} from 'node:child_process';
import {writeFileSync, mkdirSync, rmSync} from 'node:fs';

const [APP, OUT] = process.argv.slice(2);
const PORT = 9333, sleep = ms => new Promise(r => setTimeout(r, ms));
mkdirSync(OUT + '/frames', {recursive: true});
rmSync(OUT + '/prof', {recursive: true, force: true});
const chrome = spawn('chromium', ['--headless=new', `--remote-debugging-port=${PORT}`, `--user-data-dir=${OUT}/prof`,
  '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--hide-scrollbars', '--window-size=1440,900',
  '--force-color-profile=srgb', 'about:blank'], {stdio: 'ignore'});
let list;
for (let i = 0; i < 50 && !list; i++) { await sleep(200); try { list = await (await fetch(`http://127.0.0.1:${PORT}/json/list`)).json(); } catch {} }
const ws = new WebSocket(list.find(t => t.type === 'page').webSocketDebuggerUrl);
await new Promise(r => ws.onopen = r);
let id = 0; const waiting = new Map(), listeners = [];
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && waiting.has(m.id)) { waiting.get(m.id)(m); waiting.delete(m.id); } else listeners.forEach(f => f(m)); };
const send = (method, params = {}) => new Promise(r => { const n = ++id; waiting.set(n, r); ws.send(JSON.stringify({id: n, method, params})); }).then(m => { if (m.error) throw new Error(method + ': ' + m.error.message); return m.result; });
const evaluate = async expr => (await send('Runtime.evaluate', {expression: expr, awaitPromise: true, returnByValue: true})).result.value;
const until = async (expr, ms = 15000) => { const t = Date.now(); while (Date.now() - t < ms) { if (await evaluate(expr)) return true; await sleep(150); } console.log('timed out:', expr); return false; };
const shot = async name => { const {data} = await send('Page.captureScreenshot', {format: 'png'}); writeFileSync(`${OUT}/${name}.png`, Buffer.from(data, 'base64')); console.log('shot', name); };
const open = async hash => { await evaluate(`location.hash=${JSON.stringify(hash)}`); await sleep(2500); };

await send('Page.enable'); await send('Runtime.enable');
await send('Emulation.setDeviceMetricsOverride', {width: 1440, height: 900, deviceScaleFactor: 1, mobile: false});
await send('Page.navigate', {url: APP});
await until(`document.readyState==='complete'`);
await evaluate(`localStorage.setItem('automata.prefs', JSON.stringify({theme:'dark'})), 1`);

// Screencast: the title scrambling in and the core turning.
const frames = [];
listeners.push(m => {
  if (m.method !== 'Page.screencastFrame') return;
  const {data, metadata, sessionId} = m.params;
  frames.push(metadata.timestamp);
  writeFileSync(`${OUT}/frames/${String(frames.length).padStart(4, '0')}.jpg`, Buffer.from(data, 'base64'));
  send('Page.screencastFrameAck', {sessionId});
});
await send('Page.navigate', {url: APP});
await until(`!!document.querySelector('h1.tagword')`);
await send('Page.startScreencast', {format: 'jpeg', quality: 92, maxWidth: 1440, maxHeight: 900, everyNthFrame: 1});
await sleep(6500);
await send('Page.stopScreencast');
writeFileSync(`${OUT}/frames/times.json`, JSON.stringify(frames));
console.log('frames', frames.length);

await until(`document.querySelector('h1.tagword')?.classList.contains('landed')`);
await sleep(600);
await shot('home');
const chats = await evaluate(`fetch('/api/state',{headers:{'X-Automata':'1'}}).then(r=>r.json()).then(s=>(s.chats||[]).map(c=>[c.id,c.title]))`);
console.log(chats);
const pick = chats.find(c => /design/i.test(c[1])) || chats[0];
await open(`#/chat/${pick[0]}`); await shot('chat');
await open(`#/chat/${pick[0]}/transcript`); await shot('transcript');
await open('#/graph'); await sleep(1500); await shot('graph');
await open('#/learn'); await shot('learn');
await open('#/code'); await shot('code');
ws.close(); chrome.kill();
