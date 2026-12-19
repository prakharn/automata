// End-to-end Code test using an isolated project and a scripted model.
const {chromium}=require('playwright');
const {spawn}=require('node:child_process');
const {once}=require('node:events');
const {createInterface}=require('node:readline');
const assert=require('node:assert/strict');
const fs=require('node:fs');
(async()=>{
const server=spawn(process.env.PYTHON||'python3',['-Bu','-c',String.raw`
import tempfile,json
from pathlib import Path
from core.server import App
from core import providers,workspace
def reply(profile,system,history,*args):
    assert "Fix addition" in system
    if "Plan mode." in system:
        assert "- edit:" not in system and "- shell:" not in system
        yield "text","- [ ] Fix sum\n- [ ] Verify output"
    elif "Exit 0" in history[-1]["content"]:
        yield "text","- [x] Fix sum\n- [x] Verify output"
    elif "Edited demo.py" in history[-1]["content"]:
        yield "text",'@tool {"tool":"shell","arg":"python3 demo.py"}'
    elif "return a-b" in history[-1]["content"]:
        yield "text",'@tool {"tool":"edit","arg":"demo.py","old":"return a-b","new":"return a+b"}'
    else:
        yield "text",'@tool {"tool":"read","arg":"demo.py"}'
providers.stream_chat=reply
with tempfile.TemporaryDirectory() as data, tempfile.TemporaryDirectory() as folder:
    app=App(data,0)
    app.store.save_profile(dict(name='Test',kind='ollama',model='mock',base_url='http://localhost:11434'))
    app.store.set_setting("auto_summary",False)
    app.store.set_setting("workspace",workspace.validate(dict(guard='${process.env.ASK?'ask':'auto'}',shell=True,folder=folder,commands='python3 demo.py',test_command='python3 demo.py',review_edits=${process.env.REVIEW ? "True":"False"})))
    Path(folder,'client.py').write_text('from demo import add\ndef run(): return add(1,2)')
    Path(folder,'demo.py').write_text('def add(a,b):\n    return a-b\nprint(add(1,2))\n')
    app.start()
    try:
        print(json.dumps([f'http://localhost:{app.port}/',folder]))
        input()
    finally:app.shutdown()
`],{stdio:['pipe','pipe','inherit']});
let b,p;
try{
 const [line]=await once(createInterface({input:server.stdout}),'line');
 const [url,folder]=JSON.parse(line);
 b=await chromium.launch({executablePath:process.env.CHROMIUM_PATH});
 p=await b.newPage({viewport:{width:1440,height:900}});
 const errors=[];
 p.on('pageerror',e=>{console.error(e);errors.push(e.message)});
 p.setDefaultTimeout(6500);
 const shot=async name=>{if(process.env.SHOTS)await p.screenshot({path:process.env.SHOTS+'/'+name+'.png'})};
 const send=async text=>{await p.fill('#composer',text);await p.press('#composer','Enter')};
 await p.goto(url);
 await p.click('#codebtn');
 await p.waitForSelector('.code-connect');
 await shot('code-off');
 await p.click('.code-connect button');
 await p.fill('#code-folder',folder);
 await p.selectOption('#code-access','write');
 await p.click('#code-form .hot');
 await p.waitForSelector('#composer');
 await p.click('[data-code="map"]');
 await p.click('[data-node]:has-text("demo.py")');
 await p.click('#cmap-detail [data-open]');
 await p.click('[data-node]:has-text("add")');
 await p.waitForSelector('#cmap-detail .micro:has-text("line 1")');
 await p.click('#cmap-detail [data-reveal]:has-text("client.py"):has-text("run")');
 await p.waitForSelector('#cmap-detail h2:has-text("run")');
 await p.click('[data-back]');
 await p.waitForSelector('#cmap-detail h2:has-text("add")');
 await p.click('[data-act="close"]');
 await p.fill('#composer','/pl');
 await p.evaluate(()=>render({keepScroll:true}));
 await p.press('#composer','Tab');
 assert.equal(await p.inputValue('#composer'),'/plan ');
 await p.fill('#composer','');
 await p.waitForTimeout(300);
 await shot('code-ready');
 await send('/goal Fix addition');
 await p.waitForFunction(()=>document.querySelector('.code-goal')?.textContent==='Fix addition');
 await send('/plan');
 await p.waitForSelector('[data-step="1"]');
 await shot('code-plan');
 await p.click('[data-code="build"]');
 if(process.env.ASK)await p.click('.tool-request .hot');
 if(process.env.ASK || process.env.REVIEW){
   await p.waitForSelector('.tool-request .added');
   await shot('code-approve');
   assert.match(fs.readFileSync(folder+'/demo.py','utf8'),/return a-b/);
   await p.click('.tool-request .hot');
 }
 if(process.env.ASK)await p.click('.tool-request .hot');
 await p.waitForSelector('[data-step="1"]:checked');
 assert.match(fs.readFileSync(folder+'/demo.py','utf8'),/return a\+b/);
 await p.locator('.activity summary').filter({hasText:'Project tests passed'}).waitFor();
 if(!process.env.ASK && !process.env.REVIEW){
   assert.equal(await p.locator('.tool-request').count(),0);
   await send('/test');
   await p.locator('.activity summary').filter({hasText:'Project tests passed'}).nth(1).waitFor();
   await p.locator('.composer button[type=submit]').waitFor();
   await p.locator('[data-code="access"]').last().click();
   assert.equal(await p.inputValue('#ws-guard'),'auto');
   assert.equal(await p.isChecked('#ws-review_edits'),false);
   assert.equal(await p.isChecked('#ws-verify'),true);
   await p.locator('#ws-review_edits').check();
   await p.locator('[data-act="saveworkspace"]').click();
   await p.getByText('Workspace settings saved.',{exact:true}).waitFor();
   await p.keyboard.press('Escape');
 }
 await p.reload();
 await p.waitForSelector('[data-step="1"]:checked');
 await send('/diff');
 await p.waitForSelector('.code-history');
 assert.match(await p.locator('.code-history').textContent(),/Exit 0\s+3/);
 await p.keyboard.press('Escape');
 await shot('code-done');
 for(const width of [360,768,1024,1440]){
   await p.setViewportSize({width,height:820});
   await shot('code-'+width);
   assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),String(width));
 }
 await p.click('[data-code="new"]');
 await p.waitForSelector('.code-intro');
 await p.click('.code-tasks a');
 await p.waitForSelector('[data-step="1"]:checked');
 assert.deepEqual(errors,[]);
 console.log('Code project, goals, read-only plan, approved edit, command, changes, reload and task navigation passed.');
} catch(e){console.error(e);if(p)console.error((await p.locator('body').innerText()).slice(-850));process.exitCode=1}
finally{await b?.close();server.stdin.end('\n')}
})()
