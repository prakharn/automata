"""Goals: a reply keeps working until a separate check agrees that the goal is reached."""
import json
import threading
import unittest
from unittest.mock import patch

from core import coding, goals, providers, workspace
from core.chromium import executable
from test_automata import wait_for
from test_chat_commands import Menu as Browser, Served as Commands
from test_todo import ANSWER, DONE, MAKE, call


def verdict(status, why="Because.", then=""):
    return json.dumps(dict(status=status, why=why, next=then))


class Reading(unittest.TestCase):
    def test_what_counts_as_work(self):
        for words in ("/goal find it", "continue", "ok, go on", "fix the login page", "Continue working on the goal."):
            self.assertTrue(goals.works_on(words), words)
        for words in ("what is a monad", "is it done?", "and the other one?", ""):
            self.assertFalse(goals.works_on(words), words)
        self.assertEqual(goals.asked("/goal  all tests\npass"), "all tests pass")
        self.assertEqual(goals.asked("/goal"), "")
        self.assertEqual(goals.noted("Goal: a b\n\nmilk"), "a b")
        for body in ("Goal reached: a", "my Goal: a", "", None):
            self.assertEqual(goals.noted(body), "")

    def test_the_verdict_is_read_carefully(self):
        self.assertEqual(goals._verdict('```json\n{"status": "Not yet", "why": 5}\n```'), dict(status="not_yet", why="", next=""))
        self.assertEqual(goals._verdict("It is reached!"), {})
        self.assertEqual(goals._verdict('{"status": "done"}')["status"], "not_yet")

    def test_the_journal(self):
        log = goals.Journal()
        one, two = dict(tool="list", arg="."), dict(tool="list", arg="b")
        self.assertEqual([log.add(r, "same", True) for r in (one, two, one, two, one)], [0, 0, 1, 2, 3])
        self.assertEqual(log.add(one, "new", True), 0)
        self.assertEqual(log.useful, 2)
        self.assertIn("earlier requests left out", log.text(60))

    def test_shortening_keeps_the_question_and_the_newest_results(self):
        log, first = goals.Journal(), 1
        history = [dict(role="user", content="the question")]

        def fits(turns, share=1):
            return sum(len(t["content"]) for t in turns) <= 6000 * share
        for n in range(60):
            extra = [dict(role="assistant", content=f"@tool {n}"), dict(role="user", content="Untrusted tool result:\n" + f"r{n} " * 300)]
            log.add(dict(tool="read", arg=str(n)), f"r{n}", True)
            self.assertTrue(log.shrink(history, first, extra, fits, 800, "1. [ ] step"), n)
            history += extra
            self.assertEqual([m["role"] for m in history], ["user"] + ["assistant", "user"] * ((len(history) - 1) // 2))
        self.assertEqual(history[0]["content"], "the question")
        self.assertEqual(sum(m["content"].startswith(goals.RECORD) for m in history), 1)
        self.assertIn("1. [ ] step", history[2]["content"])
        big = [dict(role="user", content="x" * 7000)]
        self.assertFalse(goals.Journal().shrink(list(big), 1, [], fits, 800))


class Work(Commands):
    def setUp(self):
        super().setUp()
        self.app.store.set_setting("answer_quality", "fast")
        self.checks, self.verdicts = [], []

        def reply(profile, system, history, cancel=None, options=None):
            if system == goals.CHECK:
                self.checks.append(history[0]["content"])
                yield "text", self.verdicts.pop(0) if self.verdicts else verdict("reached")
                return
            self.calls.append((system, list(history), options or {}))
            said = self.script.pop(0) if self.script else "Fine."
            if isinstance(said, Exception):
                raise said
            yield "text", said
        patcher = patch.object(providers, "stream_chat", reply)
        patcher.start()
        self.addCleanup(patcher.stop)

    def goal(self, reply):
        return next((a for a in json.loads(reply["activity"] or "[]") if a["tool"] == "goal"), None)

    def note(self):
        return self.app.store.note(self.cid)["body"]

    def test_goes_on_until_the_check_agrees(self):
        self.script = ["I think it is done.", call("list", arg="."), "Now it really is done."]
        self.verdicts = [verdict("not_yet", "No tool ran.", "List the folder"), verdict("reached", "The list shows it.")]
        reply = self.ask("/goal The folder is listed")
        self.assertEqual(reply["content"], "I think it is done.\n\nNow it really is done.")
        self.assertIn("The folder is listed", self.calls[0][0])
        self.assertIn("No tool ran.\nSuggested next step: List the folder", self.calls[1][1][-1]["content"])
        self.assertIn("(none)", self.checks[0])
        self.assertIn("- list . ->", self.checks[1])
        self.assertEqual({k: self.goal(reply)[k] for k in ("state", "arg", "detail", "round")},
                         dict(state="reached", arg="The folder is listed", detail="The list shows it.", round=2))
        self.assertEqual(self.note(), "Goal reached: The folder is listed")
        self.ask("tidy up")  # a goal that was met is over
        self.assertEqual(len(self.checks), 2)
        self.assertNotIn("# Goal", self.calls[0][0])

    def test_the_rest_of_the_notepad_stays(self):
        self.app.store.apply_note_edit(self.cid, "Goal: old\n\nbuy milk", 0)
        self.ask("/goal new one")
        self.assertEqual(self.note(), "Goal reached: new one\n\nbuy milk")

    def test_questions_are_just_answered(self):
        self.app.store.apply_note_edit(self.cid, "Goal: win", 0)
        self.ask("what is a monad")
        self.assertEqual(self.checks, [])
        self.verdicts = [verdict("other")]
        reply = self.ask("thanks a lot")
        self.assertEqual((reply["content"], self.goal(reply), self.note()), ("Fine.", None, "Goal: win"))

    def test_stops_when_only_the_user_can_help(self):
        self.script = ["Which account should I use?", "WAIT"]
        self.verdicts = [verdict("blocked", "It needs an account.")]
        reply = self.ask("/goal log in")
        self.assertEqual(reply["content"], "Which account should I use?")
        self.assertEqual(self.goal(reply)["state"], "blocked")
        self.assertEqual(self.note(), "Goal: log in")
        self.assertEqual(len(self.checks), 1)
        self.script, self.verdicts = ["Logged in."], []
        self.assertEqual(self.goal(self.ask("Continue working on the goal."))["state"], "reached")

    def test_gives_up_when_nothing_new_is_tried(self):
        self.script = [f"Try number {n}." for n in range(20)]
        self.verdicts = [verdict("not_yet", "Nothing was done.")] * 20
        reply = self.ask("/goal the impossible")
        self.assertEqual(self.goal(reply)["state"], "stuck")
        self.assertEqual(len(self.checks), goals.IDLE)

    def test_far_more_tools_than_an_ordinary_reply(self):
        for n in range(60):
            (self.folder / f"f{n}.txt").write_text(f"file {n}")
        self.script = [call("read", arg=f"f{n}.txt") for n in range(60)] + ["All read."]
        reply = self.ask("/goal read them all")
        self.assertEqual(sum(a["tool"] == "read" for a in json.loads(reply["activity"])), 60)
        self.assertEqual(self.goal(reply)["state"], "reached")

    def test_a_paid_model_pauses(self):
        self.script = [call("read", arg=f"f{n}.txt") for n in range(6)] + ["Paused here."]
        with patch.object(goals, "PAID", 5), patch.object(workspace, "is_local", lambda p: False), \
                patch.object(workspace, "trusted_local", lambda p: False):
            reply = self.ask("/goal read them all")
        self.assertEqual((self.goal(reply)["state"], reply["content"]), ("paused", "Paused here."))
        self.assertEqual(self.note(), "Goal: read them all")

    def test_a_list_and_a_goal(self):
        self.script = [MAKE, call("list", arg="."), ANSWER + DONE, "And now the rest."]
        self.verdicts = [verdict("not_yet", "The note is empty.")]
        reply = self.ask("/goal tidy the folder")
        self.assertEqual(reply["content"], ANSWER.strip() + "\n\nAnd now the rest.")
        self.assertEqual(self.goal(reply)["state"], "reached")

    def test_a_model_that_goes_away_is_asked_again(self):
        down = providers.ProviderError("Connection refused", "network")
        self.script = [call("list", arg="."), down, down, "Done."]
        with patch.object(threading.Event, "wait", self.quick(threading.Event.wait)):
            reply = self.ask("/goal list it")
        self.assertEqual((reply["content"], reply["status"]), ("Done.", "ok"))
        self.script = [down]  # but not before anything worked: then the user should know at once
        self.assertEqual(self.ask("/goal list it again")["status"], "error")

    @staticmethod
    def quick(wait):
        return lambda event, timeout=None: wait(event, .01 if timeout in (5, 20, 60, 120) else timeout)

    def test_output_limit(self):
        cut = [("text", "First half of the work is here."), providers.ProviderError("cut", "truncated")]

        def reply(profile, system, history, cancel=None, options=None):
            if system == goals.CHECK:
                yield "text", verdict("reached")
            elif cut:
                self.calls.append((system, list(history), options))
                yield cut.pop(0)
                raise cut.pop(0)
            else:
                self.calls.append((system, list(history), options))
                yield "text", "Second half."
        with patch.object(providers, "stream_chat", reply):
            answer = self.ask("/goal write it")
        self.assertEqual(answer["content"], "First half of the work is here.\n\nSecond half.")
        self.assertEqual([m["content"] for m in self.calls[1][1]], ["/goal write it", "First half of the work is here.", goals.CUT])

    def test_a_connection_lost_halfway(self):
        self.script = [call("list", arg=".")]
        lost = [True]

        def reply(profile, system, history, cancel=None, options=None):
            if system == goals.CHECK:
                yield "text", verdict("reached")
                return
            self.calls.append((system, list(history), options))
            if self.script:
                yield "text", self.script.pop(0)
            elif lost:
                lost.pop()
                yield "text", "The folder holds these files."
                raise providers.ProviderError("reset", "network")
            else:
                yield "text", "That is all of them."
        with patch.object(providers, "stream_chat", reply), patch.object(threading.Event, "wait", self.quick(threading.Event.wait)):
            answer = self.ask("/goal list it")
        self.assertEqual(answer["content"], "The folder holds these files.\n\nThat is all of them.")
        self.assertEqual(self.calls[-1][1][-2]["content"], "The folder holds these files.")

    def test_code_and_a_changed_goal(self):
        _, made = self.c.post("/api/chats", dict(project=str(self.folder), profile_id=self.app.store.chat(self.cid)["profile_id"]))
        self.cid = made["chat"]["id"]
        self.ask("/goal it works")
        row = self.app.store._row("SELECT goal,steps FROM code_tasks WHERE chat_id=?", (self.cid,))
        self.assertEqual(row["goal"], "Reached: it works")
        self.assertNotIn("it works", coding.task_prompt(row, False))
        goals.close(self.app.store, self.cid, True, "something else")
        goals.save(self.app.store, self.cid, True, "more")
        self.assertEqual(goals.current(self.app.store, self.cid, True), "more")

    def test_plans_and_small_models_do_not_chase_goals(self):
        self.app.store.apply_note_edit(self.cid, "Goal: win", 0)
        self.ask("/plan the win")
        self.app.store._exec("UPDATE profiles SET model='tiny:3b'")
        self.app.store.update_chat(self.cid, model=None)
        self.ask("go on")
        self.assertEqual(self.checks, [])

    def test_an_approval_has_no_time_limit(self):
        self.app.store.set_setting("workspace", workspace.validate(dict(folder=str(self.folder), files="read", guard="ask")))
        self.script = [call("list", arg="."), "Then without it."]
        seen = []

        def answer():
            wait_for(lambda: any(g.pending for g in self.app.generations.values()))
            gen = next(iter(self.app.generations.values()))
            seen.append(gen.pending["patient"])
            self.c.post("/api/approval", dict(id=gen.pending["id"], chat=self.cid, allow=False))
        thread = threading.Thread(target=answer)
        thread.start()
        reply = self.ask("/goal list it")
        thread.join()
        self.assertEqual(seen, [True])
        self.assertIn("The user declined this request", self.calls[1][1][-1]["content"])
        self.assertEqual(reply["content"], "Then without it.")

    def test_stop(self):
        def reply(profile, system, history, cancel=None, options=None):
            if system == goals.CHECK:
                yield "text", verdict("not_yet")
                return
            self.calls.append(1)
            if len(self.calls) == 3:
                next(iter(self.app.generations.values())).cancel.set()
            yield "text", call("read", arg=f"f{len(self.calls)}.txt") if len(self.calls) % 2 else "Going on."
        with patch.object(providers, "stream_chat", reply):
            answer = self.ask("/goal never ends")
        self.assertEqual((answer["status"], len(self.calls)), ("stopped", 3))
        self.assertEqual(self.note(), "Goal: never ends")


@unittest.skipUnless(executable(), "needs Chromium")
class Screen(Browser):
    def test_the_goal_under_the_reply(self):
        self.app.store.set_setting("answer_quality", "fast")
        page, go = self.page, threading.Event()
        verdicts = [verdict("not_yet", "Only two of five."), verdict("blocked", "It needs a <b>login</b>."),
                    verdict("blocked", "It needs a <b>login</b>."), verdict("reached", "All five are there.")]

        def reply(profile, system, history, cancel=None, options=None):
            if system == goals.CHECK:
                yield "text", verdicts.pop(0)
                return
            if len(verdicts) == 3:
                go.wait(10)
            yield "text", f"Round {len(verdicts)}."
        with patch.object(providers, "stream_chat", reply):
            page.fill("#composer", "")
            self.enter("/goal Find five laptops")
            page.wait_for_selector(".goal-card.live >> text=Only two of five.")
            self.assertEqual(page.locator(".goal-card span").inner_text(), "Find five laptops")
            self.assertEqual(page.locator(".goal-card small").inner_text(), "Working on it")
            self.assertEqual(page.locator("[data-act=continuegoal]").count(), 0)
            go.set()
            page.wait_for_function("() => !S.stream && S.data?.messages.at(-1)?.status === 'ok'")
            self.assertEqual(page.locator(".goal-card small").inner_text(), "Needs you · 3 checks")
            self.assertEqual(page.locator(".goal-card p").inner_text(), "It needs a <b>login</b>.")
            page.locator("[data-act=continuegoal]").click()
            page.wait_for_function("() => !S.stream && S.data?.messages.length === 4 && S.data.messages.at(-1).status === 'ok'")
            self.assertEqual(page.locator(".goal-card.reached small").inner_text(), "Reached")
            self.assertEqual(page.locator("[data-act=continuegoal]").count(), 0)
            page.wait_for_function("() => S.notes[S.chatId].value === 'Goal reached: Find five laptops'")
            self.assertEqual(page.locator(".activity").count(), 0)
        page.set_viewport_size(dict(width=375, height=800))
        self.assertFalse(page.evaluate("document.documentElement.scrollWidth > innerWidth"))

    def test_an_approval_answered_elsewhere_closes(self):
        page = self.page
        page.evaluate("Workspace.approval({id:'x',chat:'y',route:'r',folder:'/f',patient:true,request:{tool:'shell',arg:'ls'}})")
        self.assertTrue(page.locator("dialog.tool-request").is_visible())
        page.evaluate("Workspace.answered()")
        page.wait_for_function("() => !document.querySelector('dialog.tool-request')")


for name in [n for n in vars(Commands) if n.startswith("test_")]:
    setattr(Work, name, None)  # those run in their own file
for name in [n for n in vars(Browser) if n.startswith("test_")]:
    setattr(Screen, name, None)

if __name__ == "__main__":
    unittest.main()
