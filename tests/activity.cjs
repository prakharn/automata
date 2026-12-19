// Run with the same Node + Playwright setup as replies.cjs. All data is temporary.
const assert = require('node:assert/strict');
const {spawn} = require('node:child_process');
const {once} = require('node:events');
const {createInterface} = require('node:readline');
const {chromium} = require('playwright');

async function run() {
  const server = spawn(process.env.PYTHON || 'python', ['-B','-u','-c',`
import sys, tempfile
sys.path.insert(0, 'tests')
import fake_provider as provider
from core.server import App
stream = provider.H.stream
provider.H.stream = lambda self, ctype, chunks, delay: stream(self, ctype, chunks, .16 if delay > .1 else delay)
provider.chat_reply = lambda system, messages: "A little movement goes a long way.\\n\\n**At rest**, let the shapes drift slowly. As a new message arrives, bring them into focus one layer at a time.\\n\\nKeep the text still so the reader never loses their place."
ordinary = provider.chat_reply
def answer(system, messages):
    last = messages[-1]["content"]
    if "Review your last answer" in last:
        return "~~~python\\ndef add(a, b):\\n    return a + b\\n~~~"
    if last == "Syntax test":
        return "~~~python\\ndef add(a, b)\\n    return a + b\\n~~~"
    return ordinary(system, messages)
provider.chat_reply = answer
fake = provider.serve()
with tempfile.TemporaryDirectory() as d:
    app = App(d, 0)
    p = app.store.save_profile(dict(name='Simulated model',kind='ollama',model='demo',base_url='http://127.0.0.1:%s'%fake.server_address[1]))
    app.store.set_setting('auto_summary', False)
    cid = app.store.create_chat('Motion studies',p['id'])['id']
    app.store.create_chat('Other conversation',p['id'])
    for i in range(10):
        app.store.add_message(cid,'user','How should the workspace move?')
        app.store.add_message(cid,'assistant','Let the interface react to the conversation. Keep the reading area quiet and use the core to show activity.')
    app.start()
    try:
        print(f'http://localhost:{app.port}/#/chat/{cid}/transcript')
        input()
    finally:
        app.shutdown()
        fake.shutdown()
`],{cwd:__dirname+'/..',stdio:['pipe','pipe','inherit']});
  let browser;
  try {
    const [url] = await once(createInterface({input:server.stdout}),'line');
    browser = await chromium.launch({executablePath:process.env.CHROMIUM_PATH});
    const page = await browser.newPage({viewport:{width:1366,height:820}});
    page.setDefaultTimeout(14000);
    const errors=[];
    page.on('pageerror',e=>errors.push(e.message));
    const phase = name => page.locator('#companion[data-phase="'+name+'"]').waitFor();
    const pinned=async()=>{
      const box=await page.locator('#chat-core').boundingBox();
      assert.ok(box && box.width>=68 && box.height>40 && box.y>=0 && box.y+box.height<=page.viewportSize().height);
      assert.ok(await page.locator('#chat-core').evaluate(el=>{
        const r=el.getBoundingClientRect();
        return document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)===el;
      }));
    };
    const send=async text=>{
      await page.fill('#composer',text);
      await page.click('#composer-form .send');
    };
    await page.goto(url);
    await phase('idle');
    await pinned();
    assert.ok(await page.evaluate(()=>scrollY>500));
    await page.evaluate(()=>{
      const dock=document.getElementById('companion');
      window.phases=[];
      new MutationObserver(changes=>{
        for (const change of changes) window.phases.push(change.oldValue);
      }).observe(dock,{attributes:true,attributeOldValue:true,attributeFilter:['data-phase']});
    });
    await send('How would you design a slow transition?');
    await phase('thinking');
    assert.equal(await page.locator('#chat-core').getAttribute('data-renderer'),'worker');
    await page.waitForFunction(()=>/v[1-9]/.test(document.getElementById('core-wave').getAttribute('d')));
    await page.evaluate(()=>scrollTo(0,0));
    await pinned();
    await page.evaluate(()=>scrollTo(0,document.body.scrollHeight));
    await phase('writing');
    await pinned();
    await page.setViewportSize({width:390,height:844});
    await page.evaluate(()=>scrollToEnd(false));
    await page.waitForFunction(()=>Math.abs(document.getElementById('content').getBoundingClientRect().bottom-innerHeight)<2);
    await pinned();
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    await phase('idle');
    await page.locator('.message:last-child [data-act=copy]').waitFor();
    assert.deepEqual(await page.evaluate(()=>window.phases),['idle','waiting','thinking','writing']);
    await page.click('.companion-core');
    await page.locator('.companion-core[aria-pressed=true]').waitFor();
    await page.emulateMedia({reducedMotion:'reduce'});
    await send('Another slow example');
    await phase('thinking');
    await pinned();
    await page.waitForFunction(()=>Math.abs(document.getElementById('content').getBoundingClientRect().bottom-innerHeight)<2);
    await page.click('[data-act=stop]');
    await phase('stopped');
    await page.locator('.message:last-child .msg-note').waitFor();
    await page.click('.message:last-child [data-act=retry]');
    await phase('thinking');
    await page.locator('.companion-core[aria-pressed=true]').waitFor();
    await page.keyboard.press('Control+k');
    await page.locator('dialog .chatitem').filter({hasText:'Other conversation'}).click();
    await page.getByRole('heading',{name:'Other conversation'}).waitFor();
    await phase('idle');
    await pinned();
    await page.locator('.companion-core[aria-pressed=false]').waitFor();
    await page.goto(url);
    await page.reload();
    await phase('writing');
    await page.click('[data-act=stop]');
    await phase('stopped');
    await send('Syntax test');
    await page.getByText('Answer revised after model review.',{exact:false}).waitFor();
    const lastCode=page.locator('.message:last-child .body pre code');
    assert.match(await lastCode.textContent(),/def add\(a, b\):/);
    await page.reload();
    await lastCode.waitFor();
    assert.match(await lastCode.textContent(),/def add\(a, b\):/);
    await page.click('#settingsbtn');
    await page.getByRole('button',{name:'Replies',exact:true}).click();
    const quality=page.locator('[data-setting="answer_quality"]');
    assert.equal(await quality.inputValue(),'auto');
    await quality.selectOption('fast');
    await page.click('[data-act=savesettings]');
    await page.getByText('Settings saved.',{exact:true}).waitFor();
    assert.equal(await quality.inputValue(),'fast');
    assert.deepEqual(errors,[]);
    console.log('Live activity, pinned core, mobile, stop, retry, isolation and follow passed.');
  } finally {
    await browser?.close();
    server.stdin.end('\n');
  }
}
run().catch(e=>{console.error(e);process.exitCode=1});
