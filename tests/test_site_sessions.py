import tempfile
import threading
import unittest
from unittest.mock import patch,Mock
from urllib.parse import urlsplit
from core import site_sessions as sites,workspace
from test_workspace import FakeGen,scripted


class Profiles(unittest.TestCase):
    def test_fill_chat(self):
        gen=FakeGen(workspace.validate({}))
        gen.app.sessions=Mock()
        gen.app.sessions.visit.side_effect=["Available fields: Name","Filled 1 field."]
        provider,seen=scripted([("text",'@tool {"tool":"fill","fields":{"Name":"Test"}}')],[("text","Ready for review.")])
        chunks=list(workspace.stream(gen,"system",[dict(role="user",content="/fill https://example.org/ Name Test")],{},provider))
        self.assertEqual(gen.approved[-1]["fields"],{"Name":"Test"})
        self.assertEqual(gen.app.sessions.visit.call_count,2)
        self.assertIn("Ready for review.","".join(v for _,v in chunks))

    def test_form(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path="/usr/bin/chromium",chromium_sandbox=True)
            page=browser.new_page()
            site="https://test.invalid"
            page.route("**/*",lambda r:r.fulfill(content_type="text/html",body="""<form onsubmit="event.preventDefault();document.title='Sent'">
            <label>Full name<input value="old value"></label>
            <label>Notes<textarea></textarea></label>
            <label>City<select><option>Delhi</option><option>Pune</option></select></label>
            <label>Updates<input type=checkbox></label>
            <label>Verification code<input autocomplete=one-time-code></label>
            <button>Submit</button></form>"""))
            page.goto(site)
            known=sites.fields(page)
            self.assertEqual(len(known),4)
            self.assertNotIn("old value",str(known))
            sites.apply(page,site,known,{"Full name":"Example","Notes":"hello","City":"Pune","Updates":True})
            self.assertEqual(page.get_by_label("Full name").input_value(),"Example")
            self.assertEqual(page.get_by_label("City").input_value(),"Pune")
            self.assertTrue(page.get_by_label("Updates").is_checked())
            self.assertNotEqual(page.title(),"Sent")
            with self.assertRaises(ValueError):
                sites.apply(page,"https://another.invalid",known,{"Full name":"Wrong"})
            page.set_content('<input type=password>')
            with self.assertRaises(ValueError):
                sites.fields(page)
            browser.close()

    def test_open_page_with_frames(self):
        """PeopleSoft-style site: signed in only while the window is open, content in frames."""
        from playwright.sync_api import BrowserType
        real,contexts=BrowserType.launch_persistent_context,[]
        site="https://test.invalid"
        pages={"/":"Signed out <iframe src=/hidden style='display:none'></iframe>",
               "/portal":"<p>Student Center</p><iframe src=/schedule></iframe><iframe src=https://ads.invalid/x></iframe>"
                         "<iframe src=/hidden style='display:none'></iframe>",
               "/schedule":"<b>CS F214</b> MWF 10:00 <input value=typed>","/hidden":"hidden frame","/x":"other site",
               "/locked":"<iframe src=/signin></iframe>","/signin":"<input type=password>"}
        def launch(engine,*args,**kwargs):
            ctx=real(engine,*args,**{**kwargs,"headless":True})
            ctx.route("**/*",lambda r:r.fulfill(content_type="text/html",body=pages[urlsplit(r.request.url).path]))
            contexts.append(ctx)
            return ctx
        with tempfile.TemporaryDirectory() as tmp,patch.object(BrowserType,"launch_persistent_context",launch),patch.object(
                sites,"origin",lambda url:"https://"+urlsplit(url).hostname):
            sessions=sites.Sessions(tmp)
            sessions.visit(site+"/portal","login")
            text=sessions.visit(site+"/","read")
            self.assertIn("/portal",text.split("\n")[0])
            for word in ("Student Center","CS F214","MWF 10:00"):
                self.assertIn(word,text)
            for word in ("Signed out","hidden frame","other site","typed"):
                self.assertNotIn(word,text)
            # An exact address still opens that page.
            self.assertIn("CS F214",sessions.visit(site+"/schedule","read"))
            with self.assertRaisesRegex(ValueError,"Sign in"):
                sessions.visit(site+"/locked","read")
            sessions.visit(site+"/","login")
            self.assertEqual(len(contexts),1)
            worker=next(t for t in threading.enumerate() if getattr(t,"_target",None)==sessions.worker)
            with patch.object(sites,"showing",side_effect=RuntimeError("stop the worker")):
                with self.assertRaises(ValueError):
                    sessions.visit(site+"/","read")
            worker.join(10)
            self.assertFalse(worker.is_alive())

    def test_persistent_profile(self):
        from playwright.sync_api import BrowserType
        real=BrowserType.launch_persistent_context
        pages=[]
        def launch(engine,*args,**kwargs):
            kwargs["headless"]=True
            ctx=real(engine,*args,**kwargs)
            ctx.route("**/*",lambda r:r.fulfill(content_type="text/html",body="""<body><script>
            if(location.pathname==='/login')document.cookie='fixture=yes; max-age=3600; secure; path=/';
            document.body.innerText=document.cookie.includes('fixture=yes')?'Welcome':'Guest'</script></body>"""))
            pages.append(ctx)
            return ctx
        with tempfile.TemporaryDirectory() as tmp,patch.object(BrowserType,"launch_persistent_context",launch),patch.object(
                workspace,"_public",return_value=("example.invalid","93.184.215.14")):
            profiles=sites.Sessions(tmp)
            site="https://example.invalid"
            folder=profiles.folder(site)
            folder.mkdir(parents=True)
            (folder/"site.txt").write_text(site)
            from test_automata import wait_for
            self.assertIn("Welcome",profiles.visit(site+"/login","read"))
            wait_for(lambda:not profiles.active)
            self.assertIn("Welcome",profiles.visit(site+"/account","read"))
            wait_for(lambda:not profiles.active)
            profiles.forget(site)
            self.assertFalse(profiles.list())
            self.assertEqual(len(pages),2)
