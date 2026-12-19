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
import sys
sys.path.insert(0,'tests')
import test_lab
def generate(profile,system,history,cancel,options):
    if cancel.wait(.24):
        return
    yield from test_lab.generate(profile,system,history,cancel,options)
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
    await page.locator('#labbtn').click();
    await page.locator('#lab-hint').waitFor();
    await page.click('[data-act="lab-setup"]');
    await page.selectOption('#lab-count','6');
    await page.fill('#lab-ideas','Try a lookup table');
    await page.getByText('7 approaches in the first round').waitFor();
    await page.click('#lab-save');
    await page.fill('#composer','Compare designs');
    await page.click('.composer .send');
    await page.getByText('Candidate approaches',{exact:true}).waitFor();
    await page.locator('#lab-board').getByText('Try a lookup table',{exact:true}).waitFor();
    await page.getByText('Report Try a lookup table',{exact:true}).waitFor();
    await page.click('.lab-panel [data-id="pause"]');
    await page.locator('.lab-panel [data-id="resume"]').waitFor();
    await page.reload();
    await page.click('.lab-panel [data-id="steer"]');
    await page.fill('#lab-direction','Favor simplicity');
    await page.click('#lab-form button');
    await page.locator('.lab-panel [data-id="pause"]').waitFor();
    await page.click('.lab-panel [data-id="steer"]');
    await page.fill('#lab-direction','Respect budget');
    await page.click('#lab-form button');
    await page.getByText('Respect budget',{exact:true}).first().waitFor();
    await page.click('.lab-panel [data-id="finish"]');
    await page.getByText('Final solution Favor simplicity Respect budget').waitFor();
    assert.equal(await page.locator('.lab-panel').count(),0);
    assert.equal(await page.locator('.message.answer').count(),1);
    await page.click('#labbtn');
    await page.fill('#composer','Run all three rounds');
    await page.click('.composer .send');
    await page.locator('#lab-board').getByText('Round 3 · 1 kept / 1 dropped').waitFor({timeout:20000});
    await page.getByText('Recommendation',{exact:true}).waitFor();
    await page.reload();
    await page.locator('#lab-board').getByText('Round 1 · 1 kept / 4 dropped').click();
    await page.locator('.lab-round').first().getByText('Higher cost').waitFor();
    await page.locator('.lab-round').first().getByText('Simpler').waitFor();
    assert.equal(await page.locator('.lab-round').count(),3);
    assert.deepEqual(errors,[]);
    console.log('Research Lab pause, reload, resume, steering and early synthesis passed.');
  } finally {
    await browser?.close();
    server.stdin.end('\n');
  }
}
run().catch(e=>{console.error(e);process.exitCode=1});
