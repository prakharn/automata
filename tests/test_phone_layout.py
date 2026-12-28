"""The phone screens in a real Chromium that says it is the Android app: drawer, sheets, swipes, Back,
the keyboard, and the size of everything there is to press."""
import unittest

from core.chromium import executable
from test_automata import Base

APP = ("Mozilla/5.0 (Linux; Android 15; Pixel 8; wv) AppleWebKit/537.36 (KHTML, like Gecko) "
       "Version/4.0 Chrome/138.0.0.0 Mobile Safari/537.36 AutomataApp/1")
SMALL = """() => [...document.querySelectorAll('button,[role=button],select,summary')].filter(e => {
    const r = e.getBoundingClientRect();
    return r.width && e.checkVisibility({opacityProperty: true, visibilityProperty: true}) && r.right > 0 && r.left < innerWidth
      && (r.width < 40 || r.height < 40);
  }).map(e => (e.getAttribute('aria-label') || e.innerText || e.className).trim().slice(0, 40)
    + ' ' + Math.round(e.getBoundingClientRect().width) + 'x' + Math.round(e.getBoundingClientRect().height))"""


@unittest.skipUnless(executable(), "No system Chromium")
class PhoneLayout(Base):
    def setUp(self):
        super().setUp()
        from playwright.sync_api import sync_playwright
        self.app.store.set_setting("auto_summary", False)
        self.app.store.set_setting("answer_quality", "fast")
        route = self.route()
        self.app.store.set_setting("default_profile", route["id"])
        self.cid = self.chat(route["id"])
        for n in range(6):
            self.say(self.cid, f"Question {n}")
        self.c.req("PATCH", f"/api/chats/{self.cid}", {"title": "Pasta without cream"})
        self.chat(route["id"])
        engine = sync_playwright().start()
        self.addCleanup(engine.stop)
        self.browser = engine.chromium.launch(executable_path=executable(), args=["--disable-gpu"])
        self.addCleanup(self.browser.close)
        self.errors = []
        self.page = self.phone()

    def tearDown(self):
        self.assertEqual(self.errors, [])
        super().tearDown()

    def phone(self, width=390, height=800, where="#/"):
        context = self.browser.new_context(viewport=dict(width=width, height=height), is_mobile=True, has_touch=True, user_agent=APP)
        page = context.new_page()
        page.set_default_timeout(8000)
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        page.goto(f"http://127.0.0.1:{self.app.port}/{where}")
        page.wait_for_selector("#composer")
        self.touch = context.new_cdp_session(page)
        return page

    def swipe(self, x, y, dx=0, dy=0):
        def send(kind, *at):
            self.touch.send("Input.dispatchTouchEvent", dict(type=kind, touchPoints=[dict(x=at[0], y=at[1])] if at else []))
        send("touchStart", x, y)
        for i in range(1, 9):
            send("touchMove", x + dx * i / 8, y + dy * i / 8)
            self.page.wait_for_timeout(40)
        send("touchEnd")

    def transcript(self):
        self.page.goto(f"http://127.0.0.1:{self.app.port}/#/chat/{self.cid}/transcript")
        self.page.wait_for_selector(".message")

    def open(self, on=True):
        self.page.wait_for_function("on => document.body.hasAttribute('data-drawer') === on", arg=on)

    def back(self):
        return self.page.evaluate("automataBack()")

    def test_drawer_goes_places(self):
        page = self.page
        self.assertTrue(page.evaluate("document.querySelector('.sidebar').inert"))
        page.tap("#choose")
        self.open()
        page.tap("#drawer-places [data-act=learn]")
        page.wait_for_selector(".learn-page")
        self.open(False)
        page.tap("#choose")
        self.assertEqual(page.locator("#drawer-places [aria-current]").inner_text().strip(), "Learn")
        page.fill("#search", "pasta")
        page.wait_for_function("() => document.querySelectorAll('#chats .chatitem').length === 1")
        page.tap("#chats .chatitem")
        page.wait_for_selector(".message")  # the conversation, not its summary
        self.assertTrue(page.evaluate("location.hash").endswith("/transcript"))
        self.open(False)
        page.tap("#choose")
        page.tap("#drawer-foot [data-act=settings]")
        page.wait_for_selector("dialog[open] .settings-nav")
        self.open(False)

    def test_swipes(self):
        page = self.page
        self.transcript()
        self.swipe(60, 400, dx=250)
        self.open()
        self.swipe(300, 400, dx=-250)
        self.open(False)
        self.swipe(200, 300, dx=30, dy=200)  # a scroll
        self.open(False)
        page.tap("#phone-more")
        page.wait_for_function("() => modal.open && !modal.getAnimations().length")
        head = page.locator(".modal-head h2").bounding_box()
        self.swipe(head["x"] + 20, head["y"] + 10, dy=30)
        self.assertTrue(page.evaluate("modal.open && !modal.style.transform"))
        self.swipe(head["x"] + 20, head["y"] + 10, dy=300)
        page.wait_for_function("() => !modal.open")

    def test_message_box_sheet(self):
        page = self.page
        page.tap(".plus-btn")
        rows = page.locator(".phone-rows strong").all_inner_texts()
        for name in ("Attach files", "Web research", "Commands"):
            self.assertIn(name, rows)
        page.locator(".phone-rows button", has_text="Web research").tap()
        page.wait_for_function("() => S.research === true")
        self.assertTrue(page.locator(".research-btn").is_visible())  # while it is on, it shows, and a tap turns it off
        page.tap(".research-btn")
        page.wait_for_function("() => S.research === false")
        self.assertFalse(page.locator(".research-btn").is_visible())
        page.tap(".plus-btn")
        page.locator(".phone-rows button", has_text="Commands").tap()
        page.wait_for_selector("#slash-list button")
        page.fill("#composer", "")
        page.tap(".plus-btn")
        with page.expect_file_chooser():
            page.locator(".phone-rows button", has_text="Attach files").tap()

    def test_message_actions(self):
        page = self.page
        self.transcript()
        page.evaluate("scrollTo(0, 1e6)")
        last = page.locator(".message.answer").last
        last.locator(".msg-more").tap()
        page.locator(".phone-rows button", has_text="Pin").tap()
        page.wait_for_function("() => document.querySelector('#pin-rail').children.length === 1")
        mine = page.locator(".message.question").last
        self.assertFalse(mine.locator(".meta").is_visible())
        mine.locator(".body").tap()
        self.assertTrue(mine.locator(".meta [data-act=copy]").is_visible())

    def test_chat_options_and_back(self):
        page = self.page
        self.assertFalse(self.back())  # nothing open on the first page: leave the app
        self.transcript()
        page.tap("#phone-more")
        page.tap(".quick-acts [data-to=summary]")
        page.wait_for_function("() => S.tab === 'summary'")
        page.tap("#phone-more")
        page.tap(".quick-acts [data-to=transcript]")
        page.wait_for_function("() => S.tab === 'transcript'")
        page.tap("#phone-more")
        self.assertTrue(self.back())
        self.assertFalse(page.evaluate("modal.open"))
        page.tap("#choose")
        self.assertTrue(self.back())
        self.open(False)
        self.assertTrue(self.back())
        page.wait_for_function("() => S.view === 'home'")
        self.assertFalse(self.back())

    def test_keyboard_keeps_the_end_in_view(self):
        page = self.page
        self.transcript()
        page.evaluate("scrollToEnd(false)")
        page.wait_for_function("() => Math.abs(scrollY - transcriptEnd()) < 2")
        for height in (460, 800):
            page.set_viewport_size(dict(width=390, height=height))
            page.wait_for_function("() => Math.abs(scrollY - transcriptEnd()) < 2")
            page.wait_for_function("h => Math.abs(document.querySelector('.composer').getBoundingClientRect().bottom - h) < 2", arg=height)

    def test_core_is_drawn_by_the_worker_in_the_app(self):
        page = self.page
        self.assertEqual(page.get_attribute("#core", "data-renderer"), "worker")
        page.wait_for_function("""() => { const c = document.createElement('canvas'); c.width = c.height = 60;
            const x = c.getContext('2d'); x.drawImage($('core'), 0, 0, 60, 60);
            return x.getImageData(0, 0, 60, 60).data.filter((v, i) => i % 4 === 3 && v).length > 200 }""")
        # A device that sends empty pictures gets the page's own drawing.
        page.add_init_script("""const real = CanvasRenderingContext2D.prototype.drawImage;
            CanvasRenderingContext2D.prototype.drawImage = function (what, ...rest) { if (!(what instanceof ImageBitmap)) real.call(this, what, ...rest) }""")
        page.reload()
        page.wait_for_function("() => $('core')?.dataset.renderer === 'local'")

    def test_home_scrolls_as_one_page(self):
        for _ in range(12):
            self.chat()
        page = self.page
        page.reload()
        page.wait_for_function("() => document.querySelectorAll('.home .rack .card').length === 12")
        spot = lambda what: page.locator(what).bounding_box()
        box, core = spot(".home .composer"), spot("#core")
        self.assertAlmostEqual(box["y"] + box["height"], 800, delta=1)
        self.swipe(200, 560, dy=-150)  # from the list
        moved = spot("#core")["y"]
        self.assertLess(moved, core["y"] - 80)
        self.swipe(200, spot(".title-plane")["y"] + 20, dy=-60)  # and from the title
        self.assertLess(spot("#core")["y"], moved - 20)
        page.evaluate("document.querySelector('.home').scrollTop = 1e6")
        self.assertLess(spot("#core")["y"] + core["height"], 0)
        self.assertAlmostEqual(spot(".home .composer")["y"], box["y"], delta=1)
        last = page.locator(".home .rack .card").last.bounding_box()
        self.assertLessEqual(last["y"] + last["height"], box["y"])
        at = page.evaluate("document.querySelector('.home').scrollTop")
        page.evaluate("render({keepScroll: true})")  # news from the PC leaves the page where it was
        self.assertEqual(page.evaluate("document.querySelector('.home').scrollTop"), at)
        page.tap("#composer")
        page.set_viewport_size(dict(width=390, height=460))
        page.wait_for_function("() => Math.abs(document.querySelector('.composer').getBoundingClientRect().bottom - 460) < 2")

    def test_short_chat_fills_the_screen(self):
        page = self.page
        short = self.chat()
        page.goto(f"http://127.0.0.1:{self.app.port}/#/chat/{short}/transcript")
        page.wait_for_function("id => S.data?.chat.id === id && S.tab === 'transcript'", arg=short)
        box = page.locator(".composer").bounding_box()
        self.assertEqual((box["x"], box["width"]), (0, 390))
        self.assertAlmostEqual(box["y"] + box["height"], 800, delta=1)

    def test_nothing_too_small_or_too_wide(self):
        for width in (340, 412):
            page = self.page = self.phone(width)
            page.wait_for_timeout(300)
            seen = {"home": page.evaluate(SMALL)}
            page.tap("#choose")
            page.wait_for_timeout(350)
            seen["drawer"] = page.evaluate(SMALL)
            page.evaluate("Phone.drawer(false)")
            for place in ("code", "lab", "learn", f"chat/{self.cid}", f"chat/{self.cid}/transcript"):
                page.goto(f"http://127.0.0.1:{self.app.port}/#/{place}")
                page.wait_for_timeout(400)
                seen[place] = page.evaluate(SMALL)
                self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth - innerWidth"), 0, (width, place))
            box = page.locator(".composer .send").bounding_box()
            self.assertLessEqual(box["x"] + box["width"], width)
            self.assertEqual({k: v for k, v in seen.items() if v}, {}, width)

    def test_agent_and_send_icons_are_drawn(self):
        page = self.page
        for place in ("", "lab"):
            page.goto(f"http://127.0.0.1:{self.app.port}/#/{place}")
            page.wait_for_function("on => !!S.labPage === (on === 'lab')", arg=place)
            self.assertTrue(page.locator(".composer .send .ic").is_visible(), place)
        # Faces are shapes: a character for an eye depends on the phone's fonts.
        page.wait_for_selector(".mini-core")
        self.assertEqual(page.evaluate("[...document.querySelectorAll('.mini-core')].map(e => e.textContent.trim()).join('')"), "")
        self.assertEqual(page.locator(".mini-core svg").count(), page.locator(".mini-core").count())

    def graph(self):
        """Chats that share a topic, one that shares nothing, and enough decisions to crowd a map."""
        chats = [self.chat() for _ in range(4)]
        for n, cid in enumerate(chats):
            title = f"A chat with quite a long title, number {n}"
            self.c.req("PATCH", f"/api/chats/{cid}", {"title": title})
        node = lambda kind, key, label, **more: dict(id=f"{kind[0]}:{key}", type=kind, label=label, **more)
        source = lambda n: dict(chat=chats[n], chat_title=f"Chat {n}", message="abc", note=False, text="### Plan **now**", at=1766700000)
        edge = lambda a, b, n: dict(a=a, b=b, sources=[source(n)])
        nodes = [node("chat", cid, f"A chat with quite a long title, number {n}", chat=cid, glyph="chats") for n, cid in enumerate(chats)]
        nodes += [node("topic", "a/b c", "Shared Topic")] + [node("topic", f"solo{n}", f"Topic Of Its Own {n}") for n in range(30)]
        nodes += [node("decision", n, f"Decision {n} that takes a few words to say", chat=chats[0]) for n in range(20)]
        edges = [edge(f"c:{chats[n]}", "t:a/b c", n) for n in range(3)] + [edge(f"c:{chats[n % 4]}", f"t:solo{n}", n % 4) for n in range(30)]
        edges += [e for n in range(20) for e in (edge(f"c:{chats[0]}", f"d:{n}", 0), edge(f"d:{n}", "t:a/b c", 0))]
        return dict(nodes=nodes, edges=edges)

    def open_graph(self, page):
        data = self.graph()
        page.route("**/api/graph", lambda route: route.fulfill(json=data))
        page.goto(f"http://127.0.0.1:{self.app.port}/#/graph")
        page.wait_for_selector("#graphlist .grow-row")
        return data

    CROWDED = """async () => { const bad = [];
        for (const id of [null, ...S.graph.nodes.map(n => n.id)]) {
          S.selected = id; render();
          const map = $('map'), W = map.clientWidth, H = map.clientHeight, at = [...map.querySelectorAll('.node')].map(e =>
            ({x: settled[e.dataset.id][0] * W / 100, y: settled[e.dataset.id][1] * H / 100, w: e.offsetWidth, h: e.offsetHeight}));
          at.forEach((a, i) => at.slice(i + 1).forEach(b => { if ((a.w + b.w) / 2 - Math.abs(a.x - b.x) > 1 && (a.h + b.h) / 2 - Math.abs(a.y - b.y) > 1) bad.push(['overlap', id]) }));
          if (at.some(a => a.x - a.w / 2 < 0 || a.x + a.w / 2 > W)) bad.push(['outside', id]);
          if (H > innerHeight) bad.push(['tall', id, H]);
          if (document.documentElement.scrollWidth > innerWidth) bad.push(['wide', id]);
        } return bad }"""

    def test_graph_can_be_read_and_followed(self):
        page = self.page
        self.open_graph(page)
        self.assertLessEqual(page.locator("#map .node").count(), 10)
        self.assertIn("3 chats", page.locator("#graphlist .grow-row").first.inner_text())  # most connected first
        self.assertEqual(page.evaluate(SMALL), [])
        page.fill("#graphfind", "own 17")
        self.assertEqual(page.locator("#graphlist .grow-row").all_inner_texts(), ["Topic Of Its Own 17\n1 chat"])
        page.fill("#graphfind", "")
        page.locator("#graphlist .grow-row", has_text="Shared Topic").tap()
        page.wait_for_selector(".graph-page.focused")
        self.assertEqual(page.locator("#details h2").inner_text(), "Shared Topic")
        self.assertEqual(page.evaluate("scrollY"), 0)
        self.assertEqual(page.evaluate(SMALL), [])
        self.assertNotIn("**", page.locator("#details").inner_text())
        page.locator("#details .grow-row[data-act=node]", has_text="number 1").tap()
        page.wait_for_function("() => document.querySelector('#details h2').innerText.endsWith('number 1')")
        self.assertIn("Both cover Shared Topic", page.locator("#details").inner_text())
        self.assertTrue(self.back())
        page.wait_for_selector("#graphlist")
        self.assertTrue(self.back())
        page.wait_for_function("() => S.view === 'home'")

    def test_graph_labels_never_overlap(self):
        self.open_graph(self.page)
        self.assertEqual(self.page.evaluate(self.CROWDED), [])
        page = self.browser.new_page(viewport=dict(width=1300, height=800))
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.open_graph(page)
        self.assertEqual([x for x in page.evaluate(self.CROWDED) if x[0] != "tall"], [])
        page.evaluate("go('#/graph')")
        page.wait_for_selector("#graphlist")
        page.hover("#map .node:has-text('Shared Topic')")
        self.assertEqual(page.locator(".wires .bright").count(), 3)
        page.click("#map .node:has-text('Shared Topic')")
        page.wait_for_selector(".graph-page.focused")
        page.go_back()
        page.wait_for_selector("#graphlist")

    def test_a_wide_screen_has_none_of_it(self):
        page = self.browser.new_page(viewport=dict(width=1300, height=800))
        page.goto(f"http://127.0.0.1:{self.app.port}/#/chat/{self.cid}/transcript")
        page.wait_for_selector(".message")
        for part in (".msg-more", ".drawer-places", ".drawer-foot", "#drawer-scrim", ".phone-tools"):
            self.assertFalse(page.locator(part).first.is_visible(), part)
        self.assertFalse(page.evaluate("document.querySelector('.sidebar').inert"))
        self.assertTrue(page.locator(".sidebar").is_visible())
        page.click(".chatitem")
        page.wait_for_function("() => S.tab === 'summary'")


if __name__ == "__main__":
    unittest.main()
