import unittest
from unittest.mock import patch
from core import workspace, browser
from test_workspace import FakeGen, scripted


class BrowserTests(unittest.TestCase):
    def test_chat_command(self):
        gen=FakeGen(workspace.validate({}))
        provider, seen=scripted([("text","Answer")])
        with patch.object(browser,"read",return_value="https://example.org/\nTitle\nDynamic data") as read:
            list(workspace.stream(gen,"system",[dict(role="user",content="/browse https://example.org/ summarize")],{},provider))
            read.assert_called_once()
        self.assertIn("Dynamic data",seen[0][1][-1]["content"])
        self.assertEqual(gen.activity[0]["tool"],"browser")

    def test_permissions(self):
        for cfg,private in [({},True),({"web":False},False),({"browser":False},False),({"guard":"locked"},False)]:
            self.assertNotIn("browser",workspace.capabilities(workspace.validate(cfg),private))
        with self.assertRaises(ValueError):
            browser.read({"arg":"https://127.0.0.1/"})

    def test_page(self):
        url="https://example.org/"
        js="""document.querySelector('button').onclick=()=>document.querySelector('p').innerText='Visible result';
              fetch('https://127.0.0.1/').catch(()=>{});
              fetch('/submit',{method:'POST'}).catch(()=>{});"""
        html='<title>Demo</title><p>Initial</p><button>Show</button><script src="/demo.js"></script><a href="/two">Next</a>'
        def hop(address,host,ip):
            self.assertEqual(host,"example.org")
            if address==url:
                return 200,{"content-type":"text/html"},html.encode(),False
            self.assertEqual(address,url+"demo.js")
            return 200,{"content-type":"application/javascript"},js.encode(),False
        req,error=workspace.parse_request('@tool {"tool":"browser","url":"https://example.org/","click":"Show"}')
        self.assertIsNone(error)
        with patch.object(workspace,"_hop",side_effect=hop) as fetch, patch.object(
                workspace.socket,"getaddrinfo",side_effect=lambda host,*a:[(0,0,0,0,(host if host=="127.0.0.1" else "93.184.215.14",443))]):
            result=browser.read(req)
        self.assertEqual(fetch.call_count,2)
        self.assertIn("Visible result",result)
        self.assertIn(url+"two",result)
