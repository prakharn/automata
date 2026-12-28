"""The to-do list a model keeps during bigger tasks: what it is told, how it is saved, and how it looks."""
import json
import threading
import unittest
from unittest.mock import patch

from core import providers, todo, workspace
from core.chromium import executable
from test_automata import wait_for
from test_chat_commands import Menu as Browser, Served as Commands

MAKE = '@tool {"tool":"todo","intro":"I\'ll tidy the folder.","steps":["Look at the files","Make the note","Report"]}'
DONE = '@tool {"tool":"todo","done":"all"}'
ANSWER = "The folder is tidy now and the note is in hello.txt.\n"


def call(tool, **more):
    return "@tool " + json.dumps(dict(tool=tool, **more))


class Reading(unittest.TestCase):
    def test_which_messages_look_big(self):
        for words in ("build me a snake game in html", "/build", "research batteries, then make a to-do list",
                      "compare the two phones, find current prices for both, and write a recommendation",
                      "please do these:\n- rename the files\n- sort imports\n- run tests"):
            self.assertTrue(todo.big(words), words)
        for words in ("hi", "what is a monad", "how do I build a website, add a login and test it?", "write a poem about rain",
                      "fix the typo", "make a list of fruits", "continue"):
            self.assertFalse(todo.big(words), words)

    def test_the_ways_models_write_it(self):
        want = [dict(text="a", done=False), dict(text="b", done=True)]
        for raw in ('@tool {"tool":"todo","steps":["a","[x] b"]}', '{"tool":"todo_write","todos":[{"content":"a","status":"pending"},'
                    '{"content":"b","status":"completed"}]}', '@tool {"tool":"todo","steps":"1. a\\n2. [x] b"}',
                    '<tool_call><function=todo><parameter=steps>["a", "[x] b"]</parameter></function></tool_call>',
                    '{"name":"update_plan","arguments":{"plan":[{"step":"a"},{"step":"b","done":true}]}}'):
            self.assertTrue(workspace.CALL.match(raw), raw)
            request, problem = workspace.parse_request(raw)
            self.assertIsNone(problem, raw)
            self.assertEqual(request["steps"], want, raw)
        self.assertEqual(todo.ticks("1, 3"), {1, 3})
        self.assertEqual(todo.ticks([2, "4"]), {2, 4})
        self.assertEqual(todo.ticks("all"), "all")
        self.assertIsNone(todo.ticks({"a": 1}))
        self.assertIsNotNone(workspace.parse_request('@tool {"tool":"todo"}')[1])
        self.assertIsNone(workspace.CALL.search("def f():\n    pass\n@todo tidy this up"))  # a code comment, not a request

    def test_ticks_never_reach_a_connected_program(self):
        connected = {"box.save": dict(name="save", args={"text": {}}), "box.end": dict(name="end", args={"done": {}})}
        left, did = workspace._ticks('@tool {"tool":"box.save","arguments":{"text":"x"},"done":[1]}', connected)
        self.assertEqual((json.loads(left[6:]), did), ({"tool": "box.save", "arguments": {"text": "x"}}, {1}))
        self.assertEqual(workspace._ticks('@tool {"tool":"box.end","done":true}', connected)[1], None)

    def test_backups_keep_only_real_lists(self):
        good = dict(tool="todo", arg="Go", steps=[dict(text="a", done=True, extra=1)], url="http://x")
        self.assertEqual(json.loads(todo.clean(json.dumps([dict(tool="web"), good]))),
                         [dict(tool="todo", arg="Go", ok=True, steps=[dict(text="a", done=True)])])
        for bad in (None, "x", "5", "{}", json.dumps([dict(tool="todo", steps=[{"text": 5}])]), json.dumps([dict(tool="todo", steps="a")])):
            self.assertEqual(todo.clean(bad), "", bad)


class Served(Commands):
    def setUp(self):
        super().setUp()
        self.app.store.set_setting("answer_quality", "fast")

    def list_of(self, reply):
        found = [a for a in json.loads(reply["activity"] or "[]") if a["tool"] == "todo"]
        self.assertLessEqual(len(found), 1)
        return found[0] if found else None

    def ticked(self, reply):
        return [s["done"] for s in self.list_of(reply)["steps"]]

    def project(self):
        _, made = self.c.post("/api/chats", dict(project=str(self.folder), profile_id=self.app.store.chat(self.cid)["profile_id"]))
        self.cid = made["chat"]["id"]

    def panel(self):
        return json.loads(self.app.store._row("SELECT steps FROM code_tasks WHERE chat_id=?", (self.cid,))["steps"])

    def test_works_through_a_list(self):
        self.script = ["On it.\n" + MAKE, call("list", arg="."), call("create", arg="hello.txt", text="hi", done=[1]), ANSWER + DONE]
        reply = self.ask("build me a small website in this folder")
        self.assertEqual(reply["content"], "On it.\n\n" + ANSWER.strip())
        self.assertEqual(self.ticked(reply), [True] * 3)
        self.assertEqual(self.list_of(reply)["arg"], "I'll tidy the folder.")
        self.assertEqual((self.folder / "hello.txt").read_text(), "hi")
        self.assertEqual(len(self.calls), 4)  # the ticks cost no extra turns
        self.assertIn(todo.BIG, self.calls[0][0])
        self.assertIn("Now do step 1.", "".join(m["content"] for m in self.calls[-1][1]))
        self.assertIn('"done": [1]', self.calls[-1][1][-2]["content"])

    def test_small_talk_has_no_list(self):
        reply = self.ask("hi there")
        self.assertIsNone(self.list_of(reply))
        self.assertEqual(len(self.calls), 1)
        self.assertNotIn(todo.BIG, self.calls[0][0])

    def test_reminded_of_open_steps(self):
        self.script = [MAKE, call("list", arg="."), ANSWER, call("todo", done=[1, 2, 3])]
        reply = self.ask("tidy up")
        self.assertEqual(reply["content"], ANSWER.strip())  # shown once, and the reminder leaves no trace
        self.assertEqual(self.ticked(reply), [True] * 3)
        self.assertIn("still has open steps", self.calls[-1][1][-1]["content"])

        self.script = [MAKE, "Which name should the note have?", "WAIT"]
        reply = self.ask("tidy up again")
        self.assertEqual(reply["content"], "Which name should the note have?")
        self.assertEqual(self.ticked(reply), [False] * 3)

        self.script = [MAKE, "Half of it is done now.", call("list", arg=".", done=[1]), "The rest is done as well, so that is all of it.\n" + DONE]
        reply = self.ask("tidy up once more")
        self.assertEqual(reply["content"], "Half of it is done now.\n\nThe rest is done as well, so that is all of it.")
        self.assertEqual(self.ticked(reply), [True] * 3)

    def test_carries_on_in_the_next_message(self):
        self.script = [MAKE, "I did the first one. More?" + "\n" + call("todo", done=1), "What should the note say?", "WAIT"]
        self.assertEqual(self.ticked(self.ask("tidy up")), [True, False, False])
        self.script = ["Nothing to do with it."]
        self.assertIsNone(self.list_of(self.ask("what is 2+2 in words")))
        self.assertIn("2. [ ] Make the note", self.calls[0][0])
        # only the reply just before counts, so an old list doesn't follow the chat around
        self.ask("and in French?")
        self.assertNotIn("2. [ ] Make the note", self.calls[0][0])

        self.script = [MAKE, "Shall I?", "WAIT"]
        self.ask("tidy up")
        self.script = [ANSWER + DONE]
        reply = self.ask("Continue with the to-do list.")
        self.assertEqual(self.ticked(reply), [True] * 3)
        self.assertEqual(reply["content"], ANSWER.strip())

    def test_mistakes_are_handed_back(self):
        self.script = [call("todo", done=[1]), call("todo", steps=["Only one"]), MAKE, call("todo", done=[1, 9]), ANSWER + DONE]
        reply = self.ask("tidy up")
        self.assertEqual(reply["content"], ANSWER.strip())
        said = "".join(m["content"] for m in self.calls[-1][1])
        for words in ("no to-do list yet", "single step", "There is no step 9."):
            self.assertIn(words, said)

    def test_a_model_that_only_updates_its_list_stops(self):
        self.script = [MAKE] * (todo.CALLS * 5)
        self.ask("tidy up")
        self.assertLessEqual(len(self.calls), todo.CALLS * 2 + 5)  # an empty reply is asked for once more

    def test_an_open_list_has_no_tool_limit(self):
        self.app.store.set_setting("workspace", workspace.validate(dict(folder=str(self.folder), files="read")))
        for n in range(40):
            (self.folder / f"f{n}.txt").write_text(f"file {n}")
        reads = [call("read", arg=f"f{n}.txt") for n in range(40)]
        for first, limit in (([], workspace.MAX_TOOL_REQUESTS), ([MAKE], 40)):
            self.script = first + reads[:limit if first else limit + 1] + [ANSWER + DONE]
            reply = self.ask("tidy up")
            self.assertEqual(sum(a["tool"] == "read" for a in json.loads(reply["activity"])), limit)
            self.assertEqual(reply["content"], ANSWER.strip())

    def test_requests_that_bring_nothing_new_end_the_reply(self):
        self.script = [MAKE] + [call("list", arg="."), call("grep", arg="x"), call("list", arg="docs")] * 20
        with patch.object(providers, "stream_chat", self.until(lambda history: "No more" in history[-1]["content"] or "Don't request any more" in history[-1]["content"])):
            reply = self.ask("tidy up")
        self.assertLess(len(self.calls), 25)
        self.assertIn("I had to stop", reply["content"])

    def until(self, over):
        def reply(profile, system, history, cancel=None, options=None):
            self.calls.append((system, history, options or {}))
            yield "text", "I had to stop here with some steps open." if over(history) else self.script.pop(0)
        return reply

    def test_reminded_as_long_as_there_is_progress(self):
        steps = [f"Read part {n}" for n in range(1, 9)]
        self.script = [call("todo", steps=steps)]
        for n in range(1, 9):
            self.script += [f"Part {n} is read.", call("todo", done=[n])]
        reply = self.ask("tidy up")
        self.assertEqual(self.ticked(reply), [True] * 8)
        self.assertIn("Part 8 is read.", reply["content"])

    def test_reminders_end_without_progress(self):
        self.script = [MAKE] + [f"I could still do thing {n}." for n in range(30)]
        reply = self.ask("tidy up")
        self.assertEqual(len(self.calls), 2 + todo.REMINDERS)
        self.assertEqual(self.ticked(reply), [False] * 3)
        self.assertIn("Stopped with 3 of 3 steps open", reply["context_note"])

    def test_long_work_fits_a_small_window(self):
        self.app.store.set_setting("workspace", workspace.validate(dict(folder=str(self.folder), files="read", window=8192)))
        for n in range(30):
            (self.folder / f"f{n}.txt").write_text(f"file {n} " + "words and more words " * 150)
        self.script = [MAKE] + [call("read", arg=f"f{n}.txt") for n in range(30)] + [ANSWER + DONE]
        reply = self.ask("tidy up")
        self.assertEqual(reply["content"], ANSWER.strip())
        self.assertEqual(self.ticked(reply), [True] * 3)
        self.assertEqual(sum(a["tool"] == "read" for a in json.loads(reply["activity"])), 30)
        system, history, _ = self.calls[-1]
        self.assertLessEqual(workspace.estimate(system, history), 8192)
        self.assertEqual(history[0]["content"][-7:], "tidy up")
        said = "".join(m["content"] for m in history)
        self.assertIn("Untrusted record of the tool requests", said)
        self.assertIn("2. [ ] Make the note", said)
        self.assertIn("file 29", said)

    def test_who_gets_one(self):
        self.ask("/plan build a website")
        self.assertNotIn("# To-do list", self.calls[0][0])
        self.ask("/build")
        self.assertIn(todo.BUILD, self.calls[0][0])
        self.app.store._exec("UPDATE profiles SET model='tiny:3b'")
        self.app.store.update_chat(self.cid, model=None)
        self.ask("build me a website")
        self.assertNotIn("# To-do list", self.calls[0][0])

    def test_code_fills_the_plan(self):
        self.project()
        self.script = [MAKE, call("list", arg=".", done=[1]), "Stopping here for now, tell me the name.", "WAIT"]
        self.ask("tidy up")
        self.assertEqual([s["done"] for s in self.panel()], [True, False, False])
        self.assertNotIn("Report completed steps as", self.calls[0][0])
        self.script = [ANSWER + DONE]
        self.assertEqual(self.ticked(self.ask("continue")), [True] * 3)
        self.assertEqual([s["done"] for s in self.panel()], [True] * 3)

    def test_code_keeps_the_users_own_plan(self):
        self.project()
        mine = [dict(text="My own step", done=False)]
        self.c.req("PATCH", f"/api/code/{self.cid}", dict(steps=mine))
        self.script = [MAKE, ANSWER + DONE]
        self.assertEqual(self.ticked(self.ask("tidy up")), [True] * 3)
        self.assertEqual(self.panel(), mine)

    def test_code_checks_still_run(self):
        self.project()
        (self.folder / "test_a.py").write_text("import unittest\nclass T(unittest.TestCase):\n def test_a(self): pass\n")
        self.script = [MAKE, call("create", arg="b.py", text="x = 1\n", done=[1]), ANSWER + DONE, "All tests pass."]
        reply = self.ask("add b.py, write tests and check them")
        self.assertIn("test", [a["tool"] for a in json.loads(reply["activity"])])
        self.assertEqual(self.ticked(reply), [True] * 3)


@unittest.skipUnless(executable(), "No system Chromium")
class Screen(Browser):
    def test_card(self):
        page, go = self.page, threading.Event()
        self.addCleanup(go.set)
        self.app.store.set_setting("answer_quality", "fast")
        turns = [MAKE, call("list", arg=".", done=[1]), "Which name do you want for the note?", "WAIT", ANSWER + DONE]

        def reply(profile, system, history, cancel=None, options=None):
            if len(turns) == 3:
                go.wait(10)
            yield "text", turns.pop(0)
        with patch.object(providers, "stream_chat", reply):
            self.open("#/")
            self.enter("tidy up the folder")
            page.wait_for_selector(".todo.live li.now >> text=Make the note")
            self.assertEqual(page.locator(".todo summary span").inner_text(), "I'll tidy the folder.")
            self.assertEqual(page.evaluate("[...document.querySelectorAll('.todo li')].map(l => l.className.split(' ')[0])"), ["done", "now", "open"])
            self.assertEqual(page.locator(".todo").count(), 1)
            self.assertFalse(page.locator("[data-act=continuetodo]").is_visible())
            go.set()
            page.wait_for_function("() => !S.stream && S.data?.messages.at(-1)?.status === 'ok'")
            self.assertEqual(page.locator(".todo li.now").count(), 0)
            page.locator(".todo summary").click()
            self.assertIsNone(page.locator(".todo").get_attribute("open"))
            page.locator(".todo summary").click()
            page.locator("[data-act=continuetodo]").click()
            page.wait_for_function("() => !S.stream && S.data?.messages.length === 4 && S.data.messages.at(-1).status === 'ok'")
            self.assertEqual(page.locator(".todo").last.locator("li.done").count(), 3)
            self.assertEqual(page.locator("[data-act=continuetodo]").count(), 0)
            self.assertEqual(page.locator(".activity").count(), 1)  # the list isn't counted as a tool
        page.set_viewport_size(dict(width=375, height=800))
        self.assertFalse(page.evaluate("document.documentElement.scrollWidth > innerWidth"))


for name in [n for n in vars(Commands) if n.startswith("test_")]:
    setattr(Served, name, None)  # those run in their own file
for name in [n for n in vars(Browser) if n.startswith("test_")]:
    setattr(Screen, name, None)

if __name__ == "__main__":
    unittest.main()
