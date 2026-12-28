// Run with the same Playwright and Python environment as tests/replies.cjs.
const assert = require('node:assert/strict');
const {spawn} = require('node:child_process');
const {once} = require('node:events');
const {createInterface} = require('node:readline');
const {readFile} = require('node:fs/promises');
const {chromium} = require('playwright');

async function run() {
  const server = spawn(process.env.PYTHON || 'python', ['-B','-u','-c',`
from core.server import App
from core import providers
import tempfile,time
def generate(profile, system, history, cancel, options):
    yield 'text','Fresh answer '
    time.sleep(.7)
    yield 'text',str(len(history))
providers.stream_chat=generate
with tempfile.TemporaryDirectory() as folder:
    app=App(folder,0)
    profile=app.store.save_profile(dict(name='Test', kind='openai',model='demo',base_url='http://127.0.0.1:8080/v1'))
    app.store.set_setting('auto_summary',False)
    cid=app.store.create_chat('Export example',profile_id=profile['id'])['id']
    app.store.save_note(cid,'Saved note',None)
    for q in ('First prompt','Second prompt'):
        app.store.add_message(cid,'user',q)
        app.store.add_message(cid,'assistant','Original '+q,thinking='hidden trace')
    demo=app.store.create_chat('Demo',profile_id=profile['id'])['id']
    app.store.add_message(demo,'assistant','''$x^2$
~~~interactive
<button onclick="this.textContent=42">Run</button>
~~~
~~~svg
<svg viewBox="0 0 40 40"><circle cx="20" cy="20" r="14"/></svg>
~~~''',thinking='private trace')
    app.start()
    import core.server as server
    server.lan_addresses=lambda: ['127.0.0.1']
    app.store.set_setting('remote_enabled',True)
    app.remote_server=app.local_server
    app.remote_port=lambda: app.port
    try:
        print(f'http://localhost:{app.port}/#/chat/{cid}/transcript {demo}')
        input()
    finally:
        app.remote_server=None
        app.shutdown()
`], {cwd:__dirname+'/..',stdio:['pipe','pipe','inherit']});
  let browser;
  try {
    const [line]=await once(createInterface({input:server.stdout}),'line');
    const [url,demoId]=line.split(' ');
    browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH});
    const page=await browser.newPage();
    const errors=[];
    page.on('pageerror', e=>errors.push(e.message));
    page.setDefaultTimeout(7000);
    await page.goto(url);
    const click=async act=>page.locator('dialog [data-act="'+act+'"]').click();
    await page.locator('#chatopts').click();
    await click('sharechat');
    const preview=page.locator('#sharetext');
    const original=await preview.inputValue();
    assert.ok(original.includes('Original Second prompt'));
    assert.ok(!original.includes('Saved note') && !original.includes('hidden trace'));
    const edited='Only this <script>alert(1)</script>';
    await preview.fill(edited);
    const [file]=await Promise.all([page.waitForEvent('download'),page.click('#sharesave')]);
    assert.equal(await readFile(await file.path(),'utf8'),edited);
    await page.click('#makelink');
    const link=await page.locator('#sharelinks input').inputValue();
    const guest=await browser.newPage();
    const response=await guest.goto(link);
    assert.equal(response.status(),200);
    assert.equal(await guest.locator('pre').textContent(),edited);
    assert.equal(await guest.locator('script').count(),0);
    await page.click('#revokelink');
    await page.waitForSelector('#makelink');
    assert.equal((await guest.reload()).status(),404);
    await page.keyboard.press('Escape');
    for (const ext of ['md','html','json']){
      await page.locator('#chatopts').click();
      await click('exportchat');
      const [dl]=await Promise.all([page.waitForEvent('download'),click('download'+ext)]);
      assert.equal(dl.suggestedFilename(),'automata-Export-example.'+ext);
      const text=await readFile(await dl.path(),'utf8');
      if(ext!=='json'){
        assert.ok(text.includes('Original Second prompt'));
        assert.ok(!text.includes('hidden trace') && !text.includes('Saved note'));
      } else {
        const data=JSON.parse(text);
        assert.equal(data.chats.length,1);
        assert.equal(data.chats[0].messages.length,4);
        assert.equal(data.chats[0].note.body,'Saved note');
      }
    }
    await page.locator('#chatopts').click();
    await click('regeneratechat');
    await click('regenerateok');
    await page.getByText('Regenerating reply 1 of 2').waitFor();
    await page.getByText('Regenerating reply 2 of 2').waitFor();
    await page.getByText('Fresh answer 3',{exact:true}).waitFor();
    await page.getByText('Regenerated all 2 replies.',{exact:true}).waitFor();
    assert.notEqual(page.url(),url);
    assert.equal(await page.locator('.message').count(),4);
    await page.goto(url);
    await page.getByText('Original Second prompt',{exact:true}).waitFor();
    await page.setViewportSize({width:375,height:800});
    await page.locator('#phone-more').click();
    await click('regeneratechat');
    await click('regenerateok');
    await page.getByText('Regenerating reply 1 of 2').waitFor();
    await page.locator('.composer [data-act="stop"]').click();
    await page.locator('.message .msg-note').filter({hasText:'Stopped'}).waitFor();
    assert.equal(await page.locator('.message').count(),2);
    await page.setViewportSize({width:1280,height:850});
    await page.goto(url.replace(/chat\/[^/]+/, 'chat/'+demoId));
    await page.locator('iframe.live-frame').first().waitFor();
    await page.locator('#chatopts').click();
    await click('exportchat');
    const [demo]=await Promise.all([page.waitForEvent('download'),click('downloadhtml')]);
    const {mkdtemp,unlink,rmdir}=require('node:fs/promises');
    const dir=await mkdtemp(require('node:os').tmpdir()+'/automata-demo-');
    const path=dir+'/demo.html';
    await demo.saveAs(path);
    try {
      const offline=await browser.newPage({offline:true});
      offline.setDefaultTimeout(4000);
      await offline.goto('file://'+path);
      assert.equal(await offline.locator('math').count(),1);
      const button=offline.frameLocator('iframe').first().locator('button');
      await button.click();
      assert.equal(await button.innerText(),'42');
      await offline.frameLocator('iframe').last().locator('circle').waitFor();
      assert.ok(!(await readFile(path,'utf8')).includes('private trace'));
    } finally { await unlink(path); await rmdir(dir); }
    assert.deepEqual(errors,[]);
    console.log('Chat downloads, full regeneration, progress and mobile Stop passed.');
  } finally {
    await browser?.close();
    server.stdin.end('\n');
  }
}
run().catch(e=>{console.error(e);process.exitCode=1});
