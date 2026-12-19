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
    app.store.add_message(cid,'user','first question')
    app.store.add_message(cid,'assistant','**A held answer**')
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
    const hold=async a=>page.click('[data-hold="'+a+'"]');
    const lib=async a=>page.click('[data-lib="'+a+'"]');
    await page.locator('.message.answer').hover();
    await hold('hold');
    await page.getByText('A held answer',{exact:true}).last().waitFor();
    await page.waitForSelector('#hold-title');
    await hold('edit');
    await page.fill('#hold-edit','New passage');
    await hold('save');
    await page.getByText('New passage').waitFor();
    await hold('undo');
    await page.waitForSelector('#hold-tray strong:text("A held answer")');
    await hold('close');
    await page.locator('.message.question').hover();
    await page.click('.question [data-hold="pin"]');
    await page.waitForSelector('#pin-rail button');
    await page.reload();
    await hold('jump');
    await hold('toggle');
    await page.waitForSelector('#hold-title');
    await hold('delete');
    await page.waitForSelector('#hold-title',{state:'hidden'});
    await hold('undo');
    await page.waitForSelector('#hold-title');
    await hold('close');
    await page.click('#open-library');
    await lib('gmail');
    await page.waitForSelector('#lib-client');
    await lib('pdf');
    await page.selectOption('#pdf-op','create');
    await page.fill('#pdf-source','# Working document');
    await lib('build');
    await page.waitForSelector('#lib-output [download]');
    await lib('attach');
    await page.waitForSelector('.file-chip');
    assert.deepEqual(errors,[]);
    console.log('Hold, pin, reload, edit, undo, Google setup, PDF generation and attachment passed');
  } finally {
    await browser?.close();
    server.stdin.end('\n');
  }
}
run().catch(e=>{console.error(e);process.exitCode=1});
