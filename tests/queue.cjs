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
    text=history[-1]["content"]
    yield 'thinking','Checking'
    if cancel.wait(.6):return
    yield 'text','Result '+text
    if cancel.wait(12 if text=='long' else .5):return
    yield 'text',' done'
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
    page.on('pageerror', e=>{console.error(e);errors.push(e.message)});
    page.setDefaultTimeout(7000);
    await page.goto(url);
    const click=async act=>page.click('[data-act="'+act+'"]');
    const enter=async text=>{
      await page.fill('#composer',text);
      await page.press('#composer','Enter');
    };
    await page.click('#settingsbtn');
    await page.click('[data-key="thinkingAnimation"][data-value="abstract"]');
    await page.keyboard.press('Escape');
    await page.reload();
    await page.waitForSelector('html[data-thinking-animation=abstract] #chat-core',{state:'visible'});
    assert.equal(await page.locator('.simple-dots').count(),0);
    await enter('long');
    await page.waitForSelector('#companion[data-phase=thinking] #chat-core');
    if(process.env.PREVIEW){await page.waitForTimeout(280);await page.locator('#chat-core').screenshot({path:process.env.PREVIEW})}
    await enter('later');
    await page.getByText('1 · later').waitFor();
    await enter('remove me');
    await page.getByText('2 · remove me').waitFor();
    await page.locator('[data-act="unqueue"]').last().click();
    await page.getByText('2 · remove me').waitFor({state:'hidden'});
    await page.getByText('Result long',{exact:true}).waitFor();
    await page.fill('#composer','urgent');
    await click('interrupt');
    try { await page.getByText('Result later done',{exact:true}).waitFor(); }
    catch(e){
      console.error(await page.locator('#messages').innerText(),await page.locator('#queued-turns').innerText());
      console.error(await page.evaluate(async()=>{const v=await GET('/api/chats/'+S.chatId);return [v.messages.map(m=>[m.content,m.status]),v.queue,S.stream,S.following,$('composer').value]}));
      throw e;
    }
    await page.waitForSelector('.queue-actions',{state:'hidden'});
    assert.deepEqual(await page.locator('.message.question .body').allTextContents(),['long','urgent','later']);
    assert.deepEqual((await page.locator('.message.answer .body').allTextContents()).map(t=>t.trim()),['Result long','Result urgent done','Result later done']);
    await page.click('#settingsbtn');
    await page.click('[data-key="thinkingAnimation"][data-value="core"]');
    await page.keyboard.press('Escape');
    await page.waitForSelector('html[data-thinking-animation=core] #chat-core',{state:'visible'});
    assert.deepEqual(errors,[]);
    console.log('Monochrome orb, reload, queue, remove, interrupt, FIFO delivery and restored core passed.');
  } finally {
    await browser?.close();
    server.stdin.end('\n');
  }
}
run().catch(e=>{console.error(e);process.exitCode=1});
