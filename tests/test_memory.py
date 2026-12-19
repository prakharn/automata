"""Personal memory through the actual generation, summary and persistence paths."""
import tempfile
import unittest
from unittest.mock import patch

from core import analysis, memory, providers
from core.server import App

LOCAL = dict(name="Test", kind="ollama", model="mock", base_url="http://localhost:11434")
CLOUD = dict(kind="openai", base_url="https://api.openai.com")


class PersonalMemory(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = tmp.name
        self.start()
        self.store.save_profile(LOCAL)
        self.store.set_setting("auto_summary", False)
        self.prompts = []

        def reply(profile, system, history, *args):
            self.prompts.append(system)
            yield "text", "My name is Assistant."

        mock = patch.object(providers, "stream_chat", reply)
        mock.start()
        self.addCleanup(mock.stop)

    def start(self):
        self.app = App(self.path, 0)
        self.store = self.app.store
        self.addCleanup(self.store.db.close)

    def send(self, text, private=False, **kwargs):
        cid = self.store.create_chat(stay_local=private)["id"]
        gen = self.app.begin_reply(cid, text, local=True, **kwargs)
        gen.thread.join(5)
        self.assertTrue(gen.done)
        self.assertEqual(gen.final["status"], "ok", gen.final)
        return cid

    def option(self, key, value):
        memory.change(self.store, dict(action="option", key=key, value=value))

    def items(self):
        return memory.view(self.store)["items"]

    def test_skill_activation_and_privacy(self):
        from core import extensions
        results = extensions.change(self.store,dict(action="save",kind="skill",name="proof",
                                    keywords="theorem",body="Test instruction 918.",enabled=True))
        cid=self.send("@proof Explain this.")
        self.assertIn("Test instruction 918.",self.prompts[-1])
        self.assertNotIn("Test instruction 918.",analysis.request_context(self.store,cid,CLOUD)["system"])
        self.assertNotIn("Test instruction 918.",analysis.request_context(self.store,cid,LOCAL,personal=False)["system"])
        self.send("A theorem")
        self.assertIn("Test instruction 918.",self.prompts[-1])
        self.send("No match")
        self.assertNotIn("Test instruction 918.",self.prompts[-1])
        extensions.change(self.store,dict(action="toggle",id=results[0]["id"]))
        self.send("@proof Test again")
        self.assertNotIn("Test instruction 918.",self.prompts[-1])

    def test_memory_priority_mute_and_restart(self):
        memory.change(self.store,dict(action="save",value="Unique fact 918"))
        mid=self.items()[0]["id"]
        for i in range(16):
            memory.change(self.store,dict(action="save",value=f"Other fact {i}"))
        memory.change(self.store,dict(action="flag",id=mid,state="pinned"))
        self.send("Hello")
        self.assertIn("Unique fact 918",self.prompts[-1])
        memory.change(self.store,dict(action="flag",id=mid,state="muted"))
        self.store.db.close()
        self.start()
        self.send("Unique fact 918?")
        self.assertNotIn("Unique fact 918",self.prompts[-1])
        self.assertEqual(next(x for x in self.items() if x["id"]==mid)["state"],"muted")

    def test_cross_chat_and_restart(self):
        cid = self.send("My name is Hana and I prefer concise answers.")
        self.assertIn("Memory updated", self.store.messages(cid)[-1]["context_note"])
        self.store.db.close()
        self.start()
        self.send("What do you know about me?")
        self.assertIn("Hana", self.prompts[-1])
        self.assertIn("concise answers", self.prompts[-1])
        self.assertNotIn("My name is Assistant", self.prompts[-1])
        self.send("Actually, call me Bea.")
        self.send("I now prefer detailed explanations.")
        self.send("Hello")
        self.assertIn("Bea", self.prompts[-1])
        self.assertIn("detailed", self.prompts[-1])
        self.assertNotIn("Hana", self.prompts[-1])
        self.assertNotIn("concise answers", self.prompts[-1])
        self.assertEqual(len(self.items()), 2)
        self.assertEqual(len(self.prompts), 5)

    def test_independent_preferences_and_bounded_recall(self):
        self.send("I prefer dark mode. I prefer Python for scripting. I prefer tea.")
        self.send("I now prefer light mode.")
        self.send("My problem is the layout.")
        self.assertEqual(len(self.items()), 3)
        self.assertIn("light mode", self.prompts[-1])
        self.assertNotIn("dark mode", self.prompts[-1])
        for i in range(20):
            memory.change(self.store, dict(action="save", value=f"Manual memory {i}"))
        self.send("Which language do I prefer for scripting?")
        self.assertIn("Python", self.prompts[-1])
        self.assertLess(self.prompts[-1].count("Manual memory"), 12)

    def test_sources_and_controls(self):
        self.send("Summarize this", files=[dict(name="x.txt", detail="", text="My name is Mallory.")])
        for text in ["My password is abc123", "Don't remember this. I live in Rome.", "My name is Lee?"]:
            self.send(text)
        self.assertEqual(self.items(), [])
        self.send("Remember that weekends are for climbing.")
        item, = self.items()
        memory.change(self.store, dict(action="save", id=item["id"], value="I climb on Sundays."))
        self.option("memory_learn", False)
        self.send("My name is Taylor.")
        self.assertIn("Sundays", self.prompts[-1])
        self.assertEqual(len(self.items()), 1)
        self.option("memory_use", False)
        self.send("Help me plan")
        self.assertNotIn("Sundays", self.prompts[-1])
        self.store.delete_message(item["source"])
        self.assertEqual(self.items(), [])

    def test_route_privacy(self):
        private = self.send("I live in Kyoto.", private=True)
        cid = self.send("I use Linux.")
        self.assertNotIn("Kyoto", self.prompts[-1])
        self.assertNotIn("Linux", analysis.system_prompt(self.store, cid, CLOUD))
        self.assertNotIn("memory", self.app.settings_view(False))
        self.assertNotIn("Linux", analysis.request_context(self.store, cid, LOCAL, personal=False)["system"])
        self.option("memory_cloud", True)
        system = analysis.system_prompt(self.store, cid, CLOUD)
        self.assertIn("Linux", system)
        self.assertNotIn("Kyoto", system)
        target = self.send("Where am I?", private=True)
        self.assertIn("Kyoto", self.prompts[-1])
        self.assertIn(private, self.store.messages(target)[-1]["derived_from"])
        self.store.delete_chat(private)
        self.assertEqual(len(self.items()), 1)

    def test_existing_summary_only_accepts_typed_quotes(self):
        text = "I collect vintage synthesizers."
        cid = self.send(text, files=[dict(name="x", detail="", text="I collect shells.")])
        self.assertFalse(self.items())
        calls = []

        def summarize(profile, system, prompt, schema):
            calls.append(schema)
            return dict(summary="Music", memories=[
                dict(topic="Interests", quote=text, source="m1"),
                dict(topic="Background", quote="I collect shells.", source="m1"),
                dict(topic="Name", quote="My name is Assistant.", source="m2"),
                dict(topic="Name", quote="My name is Fake.", source="m1"),
                dict(topic=[], quote={}, source="m1")])

        analysis.analyze_chat(self.store, cid, LOCAL, summarize)
        self.assertEqual(len(calls), 1)
        self.assertIn("memories", calls[0]["required"])
        item, = self.items()
        self.assertEqual(item["value"], text)
        self.send("What's my hobby?")
        self.assertIn(text, self.prompts[-1])
        memory.change(self.store, dict(action="forget", id=item["id"]))
        self.store.add_message(cid, "assistant", "Continuing")
        analysis.analyze_chat(self.store, cid, LOCAL, summarize)
        self.assertNotIn("memories", calls[-1]["required"])
        self.assertFalse(self.items())

    def test_clear_while_summary_running(self):
        cid = self.send("I play guitar every evening.")

        def summarize(*args):
            memory.change(self.store, dict(action="clear"))
            return dict(summary="Music", memories=[dict(topic="Interests",
                        quote="I play guitar every evening.", source="m1")])

        analysis.analyze_chat(self.store, cid, LOCAL, summarize)
        self.assertFalse(self.items())
