// Run with the same Playwright and Python environment as tests/replies.cjs.
const assert = require('node:assert/strict');
const {spawn} = require('node:child_process');
const {once} = require('node:events');
const {createInterface} = require('node:readline');
const {chromium} = require('playwright');

async function run() {
  const server = spawn(process.env.PYTHON || 'python', ['-B','-u','-c',`
from core.server import App
from core import providers
import tempfile,time
def generate(profile, system, history, cancel, options):
    time.sleep(.06)
    if system.startswith('Swarm coordinator'):
        yield 'text','{"analyst":"constraints","solver":"implementation"}'
    elif system.startswith('Swarm '):
        yield 'text',profile["model"]+' proposal'
    else:
        yield 'text','Combined answer' if 'tiny proposal' in history[-1]['content'] else 'Solo answer'
providers.stream_chat=generate
with tempfile.TemporaryDirectory() as folder:
    app=App(folder,0)
    profile=app.store.save_profile(dict(name='Test', kind='openai',model='demo',base_url='http://127.0.0.1:8080/v1'))
    app.store.set_setting('auto_summary',False)
    app.store.save_profile(dict(name='Small', kind='openai',model='tiny',base_url='http://localhost:8000/v1'))
    app.store.set_setting('answer_quality','fast')
    cid=app.store.create_chat('Swarm test',profile_id=profile['id'])['id']
    app.start()
    try:
        print(f'http://localhost:{app.port}/#/chat/{cid}/transcript')
        input()
    finally:
        app.shutdown()
`], {cwd:__dirname+'/..',stdio:['pipe','pipe','inherit']});
  let browser;
  try {
    const [url]=await once(createInterface({input:server.stdout}),'line');
    browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH});
    const page=await browser.newPage();
    const errors=[];
    page.on('pageerror', e=>errors.push(e.message));
    page.setDefaultTimeout(7000);
    await page.goto(url);
    const click=async act=>page.locator('dialog [data-act="'+act+'"]').click();
    const button=page.locator('.swarm-btn');
    const state=()=>button.getAttribute('aria-pressed');
    assert.equal(await state(),'false');
    await page.locator('#settingsbtn').click();
    await page.locator('[data-act="settab"][data-id="swarm"]').click();
    await page.locator('[data-setting="analyst"]').selectOption({label:'Small · tiny'});
    await page.locator('[data-setting="solver"]').selectOption({label:'Small · tiny'});
    await page.locator('[data-setting="adaptive"]').check();
    await click('savesettings');
    await page.locator('.swarm-btn[aria-pressed="mixed"]').waitFor();
    await page.keyboard.press('Escape');
    await page.reload();
    assert.equal(await state(),'mixed');
    await button.click();
    assert.equal(await state(),'true');
    await page.locator('.research-btn').click();
    assert.equal(await state(),'false');
    await button.click();
    assert.equal(await page.locator('.research-btn').getAttribute('aria-pressed'),'false');
    const send=async question=>{
      await page.locator('#composer').fill(question);
      await page.locator('.composer .send').click();
      await page.locator('.composer button[type="submit"]').waitFor();
    };
    await send('Hello');
    await page.getByText('Combined answer',{exact:true}).waitFor();
    assert.equal(await state(),'true');  // it stays on in this chat
    const activity=page.locator('.activity');
    await activity.locator('summary').click();
    assert.match(await activity.innerText(),/Analyst · tiny/);
    assert.match(await activity.innerText(),/Critic · demo/);
    await page.setViewportSize({width:375,height:800});
    assert.ok(await page.locator('.composer-bar').evaluate(e=>e.scrollWidth<=e.clientWidth+1));
    await button.click();
    assert.equal(await state(),'false');
    await send('Prove that sqrt(2) is irrational.');
    await page.getByText('Solo answer',{exact:true}).waitFor();
    assert.equal(await state(),'false');
    assert.deepEqual(errors,[]);
    console.log('Swarm settings, per-chat overrides, mixed models, activity and narrow composer passed.');
  } finally {
    await browser?.close();
    server.stdin.end('\n');
  }
}
run().catch(e=>{console.error(e);process.exitCode=1});
