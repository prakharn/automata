"""The profile a model writes from chat summaries, and where it may go."""
import tempfile
import time
import unittest
from unittest.mock import patch

from core import analysis, learn, providers, user_profile
from core.server import App

LOCAL = dict(name="Local", kind="ollama", model="mock", base_url="http://localhost:11434")
CLOUD = dict(name="Cloud", kind="openai", model="gpt", base_url="https://api.openai.com", api_key="k")
PROFILE = "- About: second-year EEE student.\n- How they like answers: worked examples first."


class UserProfileTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app = App(tmp.name, 0)
        self.store = self.app.store
        self.addCleanup(self.store.db.close)
        self.store.set_setting("auto_summary", False)
        self.local = self.store.save_profile(LOCAL)
        self.store.set_setting("default_profile", self.local["id"])

    def chat(self, title, summary, **fields):
        cid = self.store.create_chat(title=title, stay_local=fields.pop("stay_local", False))["id"]
        self.store.update_chat(cid, summary=summary, analyzed_at=time.time(), **fields)
        return cid

    def build(self, reply=PROFILE):
        with patch.object(providers, "complete_json", return_value={"profile": reply}) as call:
            state = user_profile.build(self.store)
        return state, call.call_args.args[2]

    def test_reads_only_chats_that_may_leave_the_pc(self):
        self.chat("Signals homework", "Works through Fourier series problems for a signals course.")
        secret = self.chat("Private", "Health appointment details.", stay_local=True)
        self.chat("Carried", "Draws on the private chat.", derived_from=secret)
        self.chat("Empty", "")
        state, prompt = self.build()
        self.assertEqual(state["text"], PROFILE)
        self.assertEqual(state["chats"], 1)
        self.assertIn("Fourier series", prompt)
        for hidden in ("Health appointment", "Draws on the private chat"):
            self.assertNotIn(hidden, prompt)
        self.assertEqual(user_profile.view(self.store)["available"], 1)

    def test_build_respects_cloud_setting_and_needs_chats(self):
        with self.assertRaisesRegex(ValueError, "no summarized chats"):
            self.build()
        self.chat("Code", "Builds a Python app.")
        cloud = self.store.save_profile(CLOUD)
        self.store.set_setting("default_profile", cloud["id"])
        with self.assertRaisesRegex(ValueError, "off cloud routes"):
            self.build()
        self.assertFalse(user_profile.view(self.store)["route_allowed"])
        self.store.set_setting("memory_cloud", True)
        self.assertEqual(self.build()[0]["text"], PROFILE)

    def test_context_follows_memory_settings(self):
        user_profile.change(self.store, dict(action="profile_save", text=PROFILE))
        self.assertTrue(user_profile.saved(self.store)["edited"])
        self.assertIn(PROFILE, user_profile.context(self.store, LOCAL))
        self.assertEqual(user_profile.context(self.store, CLOUD), "")
        self.store.set_setting("memory_cloud", True)
        self.assertIn(PROFILE, user_profile.context(self.store, CLOUD))
        self.store.set_setting("memory_use", False)
        self.assertEqual(user_profile.context(self.store, LOCAL), "")
        self.store.set_setting("memory_use", True)
        user_profile.change(self.store, dict(action="profile_clear"))
        self.assertEqual(user_profile.context(self.store, LOCAL), "")
        with self.assertRaises(ValueError):
            user_profile.change(self.store, dict(action="profile_save", text="x" * 3001))

    def test_chats_and_code_get_it_on_this_pc_only(self):
        user_profile.change(self.store, dict(action="profile_save", text=PROFILE))
        cid = self.store.create_chat()["id"]
        self.assertIn(PROFILE, analysis.request_context(self.store, cid, LOCAL)["system"])
        self.assertNotIn(PROFILE, analysis.request_context(self.store, cid, LOCAL, personal=False)["system"])
        self.assertNotIn(PROFILE, analysis.request_context(self.store, cid, CLOUD)["system"])
        prompts = []

        def reply(profile, system, history, *args):
            prompts.append(system)
            yield "text", "Hi."

        with patch.object(providers, "stream_chat", reply):
            gen = self.app.begin_reply(cid, "Explain convolution.", local=True)
            gen.thread.join(5)
        self.assertEqual(gen.final["status"], "ok", gen.final)
        self.assertTrue(any(PROFILE in p for p in prompts), prompts)

    def test_learn_gets_it_for_requests_from_this_pc(self):
        user_profile.change(self.store, dict(action="profile_save", text=PROFILE))
        courses = learn.Courses(self.store)
        route = self.store.profile(self.local["id"])
        self.assertIn(PROFILE, courses.personalize(route, True)["_about"])
        self.assertNotIn("_about", courses.personalize(route, False))
        self.assertNotIn("_about", route)
        with patch.object(providers, "complete_json", return_value={"ok": True}) as call:
            learn.generate(courses.personalize(route, True), "Goal", learn.obj(ok=learn.STR), "data")
        self.assertIn(PROFILE, call.call_args.args[1])

    def test_refresh_is_daily_and_only_after_chats_change(self):
        first = self.chat("Signals", "Studies convolution.")
        with patch.object(user_profile, "build", wraps=lambda store: user_profile.saved(store)) as build:
            self.assertTrue(user_profile.refresh(self.store))
            self.assertEqual(build.call_count, 1)
        self.build()
        with patch.object(user_profile, "build") as build:
            self.assertFalse(user_profile.refresh(self.store))  # built moments ago
            state = user_profile.saved(self.store)
            self.store.set_setting(user_profile.KEY, {**state, "built_at": time.time() - 2 * 86400})
            self.store.update_chat(first, analyzed_at=time.time() - 3 * 86400)
            self.assertFalse(user_profile.refresh(self.store))  # no chat summarized since
            self.chat("Code", "Builds a Python app.")
            self.assertTrue(user_profile.refresh(self.store))
            self.store.set_setting("memory_learn", False)
            self.assertFalse(user_profile.refresh(self.store))
        self.store.set_setting("memory_learn", True)
        with patch.object(user_profile, "build", side_effect=ValueError("Route offline")):
            self.assertFalse(user_profile.refresh(self.store))
        self.assertEqual(user_profile.saved(self.store)["error"], "Route offline")
        with patch.object(user_profile, "build") as build:
            self.assertFalse(user_profile.refresh(self.store))  # waits a day after a failed try
            build.assert_not_called()

    def test_settings_api(self):
        self.chat("Signals", "Studies convolution.")
        with patch.object(providers, "complete_json", return_value={"profile": PROFILE}):
            view = self.app.settings_view(True)["memory"]["profile"]
            self.assertEqual(view["available"], 1)
            self.assertTrue(view["route_allowed"])


if __name__ == "__main__":
    unittest.main()
