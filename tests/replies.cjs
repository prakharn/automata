// Optional browser regression test. Run with Node, Playwright and Chromium:
// node tests/replies.cjs   (set CHROMIUM_PATH for a system browser)
const assert = require('node:assert/strict');
const {spawn} = require('node:child_process');
const {once} = require('node:events');
const {createInterface} = require('node:readline');
const {chromium} = require('playwright');

const code = 'def greet(name):\n    # **literal** & <tag>\n\n    return f"Hello, {name}"';
const answer = [
  '## Example', '', 'Keep `x_y` and **bold**.', '', 'Another paragraph.',
  '', '1. Define it', '', '   ```python', ...code.split('\n').map(l => '   ' + l),
  '   ```', '', '2. Run it', '', '~~~sh', 'echo ' + 'x'.repeat(150), '~~~',
  '', 'Done. <img src=x> [bad](javascript:alert(1))'
].join('\n');

async function run() {
  const server = spawn(process.env.PYTHON || 'python', ['-B', '-u', '-c', `
import json, tempfile
from core.server import App
with tempfile.TemporaryDirectory() as d:
    app = App(d, 0)
    cid = app.store.create_chat("Formatting")["id"]
    app.store.add_message(cid, "user", "Show an example")
    app.store.add_message(cid, "assistant", json.loads(input()), model="demo",
                          context_note="Check failed. Example <tag>.")
    app.start()
    try:
        print(f"http://localhost:{app.port}/#/chat/{cid}/transcript")
        input()
    finally:
        app.shutdown()
`], {cwd: __dirname + '/..', stdio: ['pipe', 'pipe', 'inherit']});
  let browser;
  try {
    const lines = createInterface({input: server.stdout});
    server.stdin.write(JSON.stringify(answer) + '\n');
    const [url] = await once(lines, 'line');
    browser = await chromium.launch({executablePath: process.env.CHROMIUM_PATH,
      args:process.env.SOFTWARE ? ['--disable-gpu','--disable-gpu-compositing','--disable-accelerated-2d-canvas'] : []});
    const page = await browser.newPage({permissions: ['clipboard-read', 'clipboard-write']});
    page.setDefaultTimeout(5000);
    if(process.env.FALLBACK)await page.addInitScript(()=>{
      // Simulate a worker load failure *after* control of the canvas transferred.
      window.Worker=class extends Worker {
        constructor(url,options) {
          super(url,options);
          setTimeout(()=>this.dispatchEvent(new Event('error',{cancelable:true})),0);
        }
      };
    });
    const errors = [];
    page.on('pageerror', err => errors.push(err.message));
    await page.goto(process.env.SOFTWARE ? url.replace('/#','/?software=1#') : url);
    const reply = page.locator('.message').last();
    const copy = reply.getByRole('button', {name: 'Copy answer'});
    const blocks = reply.locator('.body pre code');
    await copy.waitFor();
    assert.equal(await reply.locator('.answer-warning + .body').count(), 1);
    assert.equal(await reply.getByRole('alert').textContent(), 'Check failed. Example <tag>.');
    assert.equal(await blocks.count(), 2);
    assert.equal(await blocks.first().textContent(), code);
    assert.ok(await reply.locator('ol li .hljs-keyword').count());
    assert.equal(await reply.locator('.body img, .body a').count(), 0);
    assert.equal(await reply.locator('.body p + p').first().evaluate(p => parseFloat(getComputedStyle(p).marginTop) > 0), true);
    assert.equal(await copy.evaluate(b => getComputedStyle(b).opacity), '1');
    await copy.click();
    assert.equal(await page.evaluate(() => navigator.clipboard.readText()), answer);
    await reply.getByRole('button', {name: 'Copy code'}).first().click();
    assert.equal(await page.evaluate(() => navigator.clipboard.readText()), code);
    await page.setViewportSize({width: 375, height: 800});
    await page.reload();
    await copy.waitFor();
    assert.ok(await reply.locator('pre').last().evaluate(p => p.scrollWidth > p.clientWidth));
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    // Exercise the live redraw path with an unfinished fence, then close it.
    await page.evaluate(() => {
      const m = S.data.messages.at(-1);
      m.content = '```js\nconst x = 1;\n  // next';
      redrawLive(m);
    });
    await page.locator('.message.streaming .body pre').first().waitFor();
    assert.equal(await blocks.first().textContent(), 'const x = 1;\n  // next');
    assert.equal(await copy.count(), 0);
    await page.evaluate(() => {
      window.liveCode=document.querySelector('.message.streaming pre');
      const m=S.data.messages.at(-1);
      m.content+=' line';
      redrawLive(m);
    });
    await page.waitForFunction(()=>document.querySelector('.message.streaming pre').textContent.endsWith('next line'));
    assert.ok(await page.evaluate(()=>window.liveCode===document.querySelector('.message.streaming pre')));
    await page.evaluate(() => {
      const m = S.data.messages.at(-1);
      replaceMsg(m.id, {...m, content: m.content + '\n```\nAfter.'});
    });
    await copy.click();
    assert.equal(await page.evaluate(() => navigator.clipboard.readText()), '```js\nconst x = 1;\n  // next line\n```\nAfter.');
    // Longer fences, indented code and literal HTML must stay intact.
    const snippets = await page.evaluate(src => {
      const box = document.createElement('div');
      box.innerHTML = md(src);
      return [...box.querySelectorAll('pre code')].map(c => c.textContent);
    }, '~~~~unknown\n~~~\n<example>\n~~~~\n\n    a\n      b');
    assert.deepEqual(snippets, ['~~~\n<example>', 'a\n  b']);
    await page.evaluate(async () => {
      await navigator.serviceWorker.ready;
      for (const path of ['/markdown-it.min.js', '/highlight.min.js', '/katex.min.js']) {
        if (!await caches.match(path)) throw new Error('Missing offline asset ' + path);
      }
    });
    // Reading view should preserve prose, HTML safety and exact code, even around math.
    const sample = [
      '**Mutually exclusive** events cannot happen together. **Independent** events can happen together, and learning that one happened',
      'leaves the probability of the other unchanged.',
      '', '## One roll of a fair die', '',
      'Let $A$ mean “even” and $B$ mean “greater than four.” Both happen when you roll a six.',
      '', '$$', 'P(A \\cap B) = \\frac{1}{6} = \\frac{1}{2} \\times \\frac{1}{3}', '$$', '',
      'The probabilities multiply, so the events are independent. A roll of six also shows that they can happen together.',
      '', '## How to check on an exam', '',
      '| Question | What to check |', '| --- | --- |',
      '| Mutually exclusive? | Is the intersection empty? |',
      '| Independent? | Does \\(P(A \\cap B) = P(A)P(B)\\) hold? |',
      '', '1. Write down the possible outcomes.', '2. Compare the overlap with the product.',
      '', 'A deliberate break.  ', 'Next line.',
      '', 'Prices are $12 and $18. Keep `$literal$` as code.',
      '', '~~~js', 'const literal = "$x$";', '~~~'
    ].join('\n');
    await page.evaluate(text => {
      const m=S.data.messages.at(-1);
      replaceMsg(m.id,{...m, content:text, thinking:''});
      scrollTo(0,document.querySelector('.message.answer').getBoundingClientRect().top+scrollY-155);
    },sample);
    await reply.locator('.body .math-display math').waitFor();
    assert.equal(await reply.locator('.body math').count(),4);
    assert.equal(await reply.locator('.body math mfrac').count(),3);
    assert.equal(await reply.locator('.body br').count(),1);
    assert.equal(await reply.locator('.body pre code').textContent(),'const literal = "$x$";');
    assert.ok((await reply.locator('.body').textContent()).includes('Prices are $12 and $18.'));
    assert.equal(await reply.locator('.body p code').textContent(),'$literal$');
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    await copy.click();
    assert.equal(await page.evaluate(()=>navigator.clipboard.readText()),sample);
    const labels=await page.evaluate(()=>[
      mathLabel('Prove $f_1=O(g_1)\\Rightarrow f_2=O(g_2)$'),
      md('**Stability of e^{□/M²}** with K_max and ρ_crit',false,true),
      md('`K_max`',false,true), md('K_max'), mathLabel('<img src=x>')
    ]);
    assert.match(labels[0], /<msub>/);
    assert.equal(labels[1].split('<msup>').length-1,2);
    assert.equal(labels[1].split('<msub>').length-1,2);
    assert.doesNotMatch(labels.slice(2).join(''), /<math|<img/);
    const render = text=>page.evaluate(s=>md(s),text);
    assert.match(await render('\\[x^2 + y^2\\]'), /math-display/);
    assert.match(await render('\\$25 and \\$30'), /\$25 and \$30/);
    assert.doesNotMatch(await render('\\(\\href{javascript:alert(1)}{go}\\)'), /<a\b/);
    assert.doesNotMatch(await render('$\\unknown{<img src=x>}$'), /<img\b/);
    await reply.locator('.body').evaluate(el=>{
      el.insertAdjacentHTML('beforeend',md('Inline $'+ 'x+'.repeat(100)+'y$ and display math.\n\n$$'+'z+'.repeat(100)+'y$$'));
    });
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    await reply.locator('.body').evaluate(el=>el.innerHTML=md(S.data.messages.at(-1).content));
    for (const width of [375,1366]) {
      await page.setViewportSize({width,height:1024});
      await page.evaluate(async()=>{
        await document.fonts.ready;
        scrollTo(0,document.querySelector('.message.answer').getBoundingClientRect().top+scrollY-(innerWidth<600?185:130));
      });
      if(process.env.READING_SHOTS)await page.screenshot({path:process.env.READING_SHOTS+width+'.png'});
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    }
    await page.reload();
    await copy.waitFor();
    await automata(page);
    assert.deepEqual(errors, []);
    console.log('Reply, clipboard and Automata interaction checks passed.');
  } finally {
    server.stdin.end('\n');
    await browser?.close();
  }
}
run().catch(err => { console.error(err); process.exitCode = 1; });

// Use the temporary, single-chat server above. Never touch a real chat database.
async function automata(page) {
  await page.setViewportSize({width: 1280, height: 800});
  await page.locator('#choose').click();
  const core=page.locator('.sculpture');
  await core.waitFor();
  const capture=()=>page.locator('#core').evaluate(el=>el.toDataURL());
  const before=await capture();
  await core.click();
  assert.equal(await core.getAttribute('aria-pressed'),'true');
  await page.waitForFunction(old=>document.querySelector('#core').toDataURL()!==old,before);
  assert.ok(await page.evaluate(async()=>{
    const canvas=document.getElementById('core');
    await refresh();
    return canvas===document.getElementById('core') && canvas.width>0 &&
      canvas.closest('button').getAttribute('aria-pressed')==='true';
  }));
  assert.equal(await page.locator('#core').getAttribute('data-renderer'),process.env.FALLBACK?'local':'worker');
  if(process.env.FALLBACK)assert.ok(await page.evaluate(()=>
    document.querySelector('#core').getContext('2d').getContextAttributes().willReadFrequently));
  if(process.env.SOFTWARE)assert.ok(await page.evaluate(()=>document.querySelector('#core').width<=720));
  await page.emulateMedia({reducedMotion:'reduce'});
  await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve()))));
  const still=await capture();
  await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve()))));
  assert.ok(still===await capture());
  await core.press('Enter');
  await page.waitForFunction(old=>document.querySelector('#core').toDataURL()!==old,still);
  await page.fill('#composer','Keep this draft');
  await page.press('#composer','Enter');
  await page.locator('dialog[open]').waitFor();
  await page.keyboard.press('Escape');
  assert.equal(await page.inputValue('#composer'),'Keep this draft');
  assert.equal(await page.getByRole('button',{name:'Spatial view'}).count(),0);
  await page.getByRole('button',{name:/All chats ·/}).click();
  await page.locator('dialog .chatitem').first().waitFor();
  await page.keyboard.press('Escape');
  await page.locator('.rack .card').first().click();
  await page.locator('#transcript').waitFor();
  assert.equal(await page.locator('.primary [data-act=graph]').count(),0);
  await page.click('#settingsbtn');
  await page.getByRole('button',{name:'Memory',exact:true}).click();
  const editor=page.getByLabel('Memory text');
  await editor.fill('My editor is NeoVim <example>.');
  await page.getByRole('button',{name:'Add memory'}).click();
  await page.getByText('My editor is NeoVim <example>.',{exact:true}).waitFor();
  await page.locator('[data-act=memedit]').click();
  await editor.fill('I use VS Code.');
  await page.getByRole('button',{name:'Save changes'}).click();
  await page.getByText('I use VS Code.',{exact:true}).waitFor();
  const learn=page.locator('[data-memory=memory_learn]');
  await learn.uncheck();
  await page.waitForFunction(()=>!document.querySelector('[data-memory=memory_learn]').disabled);
  await page.keyboard.press('Escape');
  await page.click('#settingsbtn');
  await page.getByRole('button',{name:'Memory',exact:true}).click();
  assert.equal(await learn.isChecked(),false);
  await page.locator('[data-act=memforget]').click();
  await page.locator('.memory-entry').waitFor({state:'detached'});
  await page.getByRole('button',{name:'Open knowledge graph'}).click();
  await page.locator('#map').waitFor();
  await page.locator("#map [data-act=samples]").click();
  await page.locator('#depth').press('End');
  assert.equal(await page.locator('#map').evaluate(el=>el.style.getPropertyValue('--depth')),'1');
  for (const width of [360,768,1366]) {
    await page.setViewportSize({width,height:800});
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  }
  await page.setViewportSize({width:375,height:800});
  await page.click('#choose');
  await page.locator('#core').waitFor();
  await page.click('#choose');  // on a phone, Settings is in the drawer
  await page.click('#drawer-foot [data-act=settings]');
  await page.getByRole('button',{name:'Memory',exact:true}).click();
  await page.getByRole('button',{name:'Open knowledge graph'}).click();
  await page.locator('#map').waitFor();
  await page.evaluate(async()=>{
    await navigator.serviceWorker.ready;
    for(const file of ['core.js','automata.js','automata.css','cormorant-500.woff2']) {
      if(!await caches.match('/'+file))throw new Error('Missing offline resource '+file);
    }
  });
}
