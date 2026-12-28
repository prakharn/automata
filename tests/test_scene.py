"""The panel shown while Learn works: which snippets it gets, and how they move."""
import shutil
import unittest

from core import learn, sparks
from core.store import Store
from test_automata import Base

CHROME = shutil.which("chromium") or shutil.which("google-chrome")
try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

NOTES = r"""Using the Gauss-Bonnet Theorem we get $\Rightarrow \int K dA = 2\pi$ and $x$, so $\frac{1}{r}$.
See Algorithm 3. $[unclear] = 3$ and $\frac{a}{b = 2$ and $q =$
Stereographic Projection:
$P = (u, v, 0)$
Differentiating both sides we get
$\dot{P} = 0$
"""


class Findings(unittest.TestCase):
    def test_equations_go_with_the_topic_they_stand_under(self):
        self.assertEqual(sparks.sparks(NOTES, "Notes"), [
            ["Gauss-Bonnet Theorem", r"$\int K dA = 2\pi$"], ["Stereographic Projection", "$P = (u, v, 0)$"],
            ["Stereographic Projection", r"$\dot{P} = 0$"]])
        self.assertEqual(sparks.sparks("so $a = b$ holds", "Lecture 4"), [["Lecture 4", "$a = b$"]])
        self.assertEqual(sparks.sparks("This is the Heat Equation. The heat equation is hard."), [["Heat Equation", ""]])
        self.assertEqual(sparks.sparks("By D'Alembert's formula"), [["D'Alembert's formula", ""]])
        self.assertEqual(sparks.sparks("nothing here " * 50, "Notes"), [])

    def test_new_findings_go_first_and_the_list_stays_short(self):
        bits = []
        for i in range(9):
            bits = sparks.add(bits, " ".join(f"$b_{{{i}{j}}} = {j}$" for j in range(20)), "Notes")
        self.assertEqual((len(bits), bits[0]), (sparks.MOST, ["Notes", "$b_{80} = 0$"]))

    def test_only_a_running_job_gets_them(self):
        store = Store(":memory:")
        self.addCleanup(store.db.close)
        courses = learn.Courses(store)
        courses.found("x", ("a.pdf", NOTES))
        self.assertEqual(courses.jobs, {})
        courses.jobs["x"] = dict(busy=True, message="Reading")
        courses.found("x", ("My_notes.pdf", "$a = b$"))
        self.assertEqual(courses.jobs["x"], dict(busy=True, message="Reading", bits=[["My notes", "$a = b$"]]))


@unittest.skipUnless(CHROME and sync_playwright, "needs Chromium and Playwright")
class Board(Base):
    def open(self, p, cid, width=1400):
        browser = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
        page = browser.new_page(viewport=dict(width=width, height=800))
        self.errors = []
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        page.goto(f"http://127.0.0.1:{self.app.port}/#/learn/{cid}")
        page.wait_for_selector(".scene-dress svg")
        return browser, page

    def test_minutes_of_sorting_keep_the_board_tidy(self):
        cid = self.app.courses.create({"name": "Curves"})["id"]
        bits = sparks.sparks(NOTES) + [[f"Topic {i % 9}", f"$a_{{{i}}} = {i}$"] for i in range(24)]
        self.app.courses.jobs[cid] = dict(busy=True, importing=True, message="Reading 1 of 2: a.pdf", target="Curves", bits=bits)
        for width in (1400, 390):
            with self.subTest(width=width), sync_playwright() as p:
                browser, page = self.open(p, cid, width)
                page.wait_for_function("window.katex")
                # Three minutes at once, by driving a second scene with a made-up clock.
                seen = page.evaluate("""bits => {
                  const stage=document.querySelector('.study-stage').cloneNode(true), real=[requestAnimationFrame,ResizeObserver,IntersectionObserver];
                  stage.querySelectorAll('.scene-group,.scene-piece,.scene-lens,.scene-dress,.scene-wire,.scene-log').forEach(e=>e.remove());
                  document.querySelector('.learn-live').prepend(stage);
                  let next=null, resized;
                  window.requestAnimationFrame=f=>{next=f;return 1};
                  window.ResizeObserver=class{constructor(f){resized=f}observe(){}disconnect(){}};
                  window.IntersectionObserver=class{constructor(f){this.f=f}observe(){this.f([{isIntersecting:true}])}disconnect(){}};
                  const scene=createScene(stage,stage.querySelector('.study-pal'));
                  scene.wear('detective');scene.start();resized();scene.feed(bits);
                  const filed=new Set(), places=new Map(), start=performance.now(), box=stage.getBoundingClientRect();
                  let moved=0, covered=0, pieces=0, crowded=0, loose=0, slept=0, trodden=0, now=start;
                  while(now<start+180000){
                    const f=next;next=null;f(now+=16.7);
                    if(Math.round((now-start)/16.7)%20)continue;
                    const groups=[...stage.querySelectorAll('.scene-group:not(.scene-gone)')], pal=stage.querySelector('.study-pal');
                    pieces=Math.max(pieces,stage.querySelectorAll('.scene-piece').length);
                    loose=Math.max(loose,stage.querySelectorAll('.scene-square').length);slept+=pal.classList.contains('asleep');
                    const held=stage.querySelector('.scene-piece'), x=e=>+e.style.transform.match(/-?[\\d.]+/)[0];
                    if(held?.style.transform && x(held)<x(pal)+84 && x(held)+held.offsetWidth>x(pal)+24)trodden++;
                    const top=+pal.style.transform.match(/-?[\\d.]+/g)[1];
                    for(const g of groups){
                      if(places.has(g) && places.get(g)!==g.style.transform)moved++;
                      places.set(g,g.style.transform);
                      if(g.offsetTop+g.offsetHeight>top+14)covered++;
                      if(g.querySelectorAll('.scene-row').length>2)crowded++;
                      for(const r of g.querySelectorAll('.scene-row:not(.scene-gone)'))filed.add(r.textContent);
                    }
                  }
                  [window.requestAnimationFrame,window.ResizeObserver,window.IntersectionObserver]=real;
                  return {moved,covered,pieces,crowded,loose,slept,trodden,filed:filed.size,said:stage.querySelector('.scene-log').textContent};
                }""", bits)
                browser.close()
                self.assertEqual(self.errors, [])
                if width == 1400:  # a phone can be narrower than the core and a long equation together
                    self.assertEqual(seen["trodden"], 0)
                self.assertGreaterEqual(seen.pop("filed"), 15)
                self.assertTrue(seen.pop("said"))
                seen.pop("loose"), seen.pop("slept"), seen.pop("trodden")
                self.assertEqual(seen, dict(moved=0, covered=0, pieces=1, crowded=0))

    def test_the_outfit_matches_the_work(self):
        cid = self.app.courses.create({"name": "Curves"})["id"]
        jobs = [("detective", dict(importing=True, message="Looking through your Drive folders")),
                ("detective", dict(importing=True, message="Reading 2 of 9: a.pdf")),
                ("reader", dict(importing=True, message="Reading 2 of 9: a.pdf · Reading handwriting: 3 of 41")),
                ("scholar", dict(message="Reading the assessment plan and connecting topics")),
                ("scientist", dict(practice=True, message="Checking answer 1 of 3 with code"))]
        self.app.courses.jobs[cid] = dict(busy=True, target="Curves", **jobs[0][1])
        with sync_playwright() as p:
            browser, page = self.open(p, cid)
            for name, job in jobs:
                self.app.courses.jobs[cid] = dict(busy=True, target="Curves", **job)
                page.wait_for_selector(f".scene-dress[data-wear={name}]", timeout=5000)
            browser.close()
        self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
