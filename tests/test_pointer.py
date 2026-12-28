"""Void on the desktop with a fake screen, microphone, window and model. Nothing is looked at, heard or shown."""
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from core import pointer, providers
from core.store import Store
from test_automata import Base, wait_for

WHERE = dict(name="eDP-1", x=100, y=0, w=1600, h=1000)
VIEW = dict(items=[dict(text="File", x=20, y=10, w=30, h=12), dict(text="Export PDF", x=1400, y=900, w=90, h=14)],
            image="aGk=", w=1568, h=980, zoom=.98, where=WHERE)


def picture(w, h, pixel):
    return b"P6\n%d %d\n255\n" % (w, h) + pixel * (w * h)


class Pieces(unittest.TestCase):
    def test_patch(self):
        rows = pointer.patch(picture(4, 3, b"..."), picture(2, 5, b"#$%"), 3, 1)[len(b"P6\n4 3\n255\n"):]
        self.assertEqual([rows[i:i + 12] for i in (0, 12, 24)], [b"." * 12, b"." * 9 + b"#$%", b"." * 9 + b"#$%"])  # cut off at the edges
        with self.assertRaises(pointer.Trouble):
            pointer.patch(b"P6\n4 3\n255\nshort", picture(1, 1, b"abc"), 0, 0)

    def beats(self, text, size):
        beats, out = pointer.Beats(), []
        for i in range(0, len(text), size):
            out += beats.feed(text[i:i + size])
        return out + beats.feed("", last=True), pointer.plain(beats.shown)

    def test_sentences_carry_their_points(self):
        text = "Open the File menu [POINT:1]. Then pick Export PDF. [POINT:2:export] It saves v1.5 to disk"
        for size in (1, 3, 7, 200):
            beats, shown = self.beats(text, size)
            self.assertEqual(beats, [("Open the File menu.", ["1"]), ("Then pick Export PDF.", ["2:export"]), ("It saves v1.5 to disk", [])], size)
            self.assertEqual(shown, "Open the File menu. Then pick Export PDF. It saves v1.5 to disk")

    def test_brackets_that_are_not_tags_stay(self):
        self.assertEqual(self.beats("Press [Enter] now. [", 2)[1], "Press [Enter] now. [")
        self.assertEqual(self.beats("[POINT:1]", 2)[0], [("", ["1"])])

    def test_targets(self):
        self.assertEqual(pointer.target("2", VIEW), dict(x=1400, y=900, w=90, h=14, label=""))
        self.assertEqual(pointer.target("#1:menu", VIEW)["label"], "menu")
        spot = pointer.target("784,490:gear", VIEW)
        self.assertEqual((round(spot["x"] + 14), round(spot["y"] + 14), spot["label"]), (800, 500, "gear"))
        for bad in ("0", "3", "none", "5000,20", "", "1,2,3"):
            self.assertIsNone(pointer.target(bad, VIEW), bad)

    def test_items(self):
        def word(line, left, text, sure=90):
            return "\t".join(map(str, (5, 1, 1, 1, line, 1, left, 20 * line, 40, 20, sure, text)))
        tsv = "\n".join(["head", word(1, 0, "Save"), word(1, 48, "as"), word(1, 300, "Help"), word(2, 0, "junk", 5), word(3, 0, "—"), "bad\trow"])
        self.assertEqual([(i["text"], i["x"], i["w"]) for i in pointer.items(tsv, 2)], [("Save as", 0, 44), ("Help", 150, 20)])

    @unittest.skipUnless(shutil.which("tesseract") and shutil.which("magick"), "needs tesseract and magick")
    def test_reads_a_real_picture(self):
        for scale in (1, 2):
            shot = subprocess.run(["magick", "-size", f"{800 * scale}x{500 * scale}", "xc:white", "-fill", "black", "-pointsize", str(16 * scale),
                                  "-annotate", f"+{40 * scale}+{100 * scale}", "Chapter notes", "-fill", "#2b6be4", "-draw",
                                  f"rectangle {500 * scale},{380 * scale} {700 * scale},{430 * scale}", "-fill", "white", "-annotate",
                                  f"+{540 * scale}+{411 * scale}", "Export PDF", "-depth", "8", "ppm:-"], capture_output=True, check=True).stdout
            view = pointer.look(dict(WHERE, w=800, h=500), shot)
            found = {i["text"]: i for i in view["items"]}
            self.assertIn("Chapter notes", found)
            self.assertAlmostEqual(found["Export PDF"]["x"], 541, delta=6)
            self.assertAlmostEqual(found["Export PDF"]["y"], 398, delta=8)
            self.assertEqual((view["w"], view["h"], view["zoom"]), (800, 500, 1.0))

    def test_text_on_a_strip_edge_is_read_once(self):
        with mock.patch.object(os, "cpu_count", return_value=8):
            args = [a for n in range(1, 24) for a in ("-annotate", f"+60+{n * 40}", f"Line number {n * 7}")]
            shot = subprocess.run(["magick", "-size", "1000x1000", "xc:white", "-fill", "black", "-pointsize", "20", *args, "-depth", "8", "ppm:-"],
                                  capture_output=True, check=True).stdout
            view = pointer.look(dict(WHERE, w=1000, h=1000), shot, picture=False)
        self.assertEqual([i["text"] for i in view["items"]], [f"Line number {n * 7}" for n in range(1, 24)])
        self.assertEqual(view["image"], "")

    def test_look_follows_automata(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(set(pointer.appearance(tmp)), {"fonts"})
            Path(tmp, "appearance.json").write_text(json.dumps(dict(theme="dark", bg="#101010", scale=3, other="x")))
            look = pointer.appearance(tmp)
            self.assertEqual((look["theme"], look["bg"], "scale" in look, "other" in look), ("dark", "#101010", False, False))

    def test_escape_binding(self):
        with mock.patch.object(pointer, "hyprland", return_value="ok") as sent:
            self.assertTrue(pointer.catch_escape(True, 8785))
            self.assertIn('hl.bind("Escape"', sent.call_args[0][0])
            self.assertIn("AUTOMATA_PORT=8785", sent.call_args[0][0])
            self.assertIn("set_enabled(false)", sent.call_args[0][0])  # gives the key back by itself
            pointer.catch_escape(False)
            self.assertNotIn("hl.bind", sent.call_args[0][0])
        with mock.patch.object(pointer, "hyprland", return_value=""):
            self.assertFalse(pointer.catch_escape(True, 8785))  # another desktop

    def test_monitors(self):
        rows = [dict(name="A", focused=False, width=1920, height=1080, scale=1, x=0, y=0),
                dict(name="B", focused=True, width=3200, height=2000, scale=2, x=1920, y=0, transform=1)]
        with mock.patch.object(pointer, "hyprland", return_value=json.dumps(rows)):
            self.assertEqual(pointer.screen(), dict(name="B", x=1920, y=0, w=1000, h=1600))
        with mock.patch.object(pointer, "hyprland", return_value=""):
            self.assertEqual((pointer.screen()["name"], pointer.cursor(), pointer.window()), ("", None, ""))


class Window:
    """Stands in for the overlay."""
    def __init__(self):
        self.sent, self.steps_aside = [], True

    def start(self):
        pass

    def alive(self):
        return True

    def close(self):
        pass

    def send(self, **data):
        self.sent.append(data)

    def settle(self, do, **more):
        self.send(do=do, **more)
        return dict(x=10, y=20, w=30, h=5) if do == "hold" or self.steps_aside else None

    def states(self):
        return [d["state"] for d in self.sent if d["do"] == "state"]

    def last(self, do):
        return next((d for d in reversed(self.sent) if d["do"] == do), None)


class Turns(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.store = Store(":memory:")
        self.addCleanup(self.store.db.close)
        self.local = self.store.save_profile(dict(name="Local", kind="openai", model="m", base_url="http://127.0.0.1:9/v1"))
        self.store.set_setting("default_profile", self.local["id"])
        pointer.configure(self.store, dict(on=True, speak=False, listen=False))
        self.helper = pointer.Pointer(SimpleNamespace(store=self.store, data_dir=self.folder.name, port=8785))
        self.addCleanup(self.helper.close)
        self.window = self.helper.overlay = Window()
        self.asked = []
        self.ended = 0
        self.reply = lambda images: ["Click Export PDF ", "[POINT:2]", "."]
        for name, value in dict(missing=[], screen=dict(WHERE), cursor=(400, 300), window="editor", look=VIEW, shoot=picture(1600, 1000, b"abc"), catch_escape=True).items():
            patch = mock.patch.object(pointer, name, return_value=value)
            setattr(self, "fake_" + name, patch.start())
            self.addCleanup(patch.stop)

        def model(profile, system, messages, cancel, options):
            self.asked.append((system, messages))
            for chunk in self.reply(messages[-1].get("images")):
                if isinstance(chunk, Exception):
                    raise chunk
                yield "text", chunk
        for target, name, value in ((providers, "stream_chat", model), (pointer, "LINGER", .05), (pointer, "READING", 1e6), (pointer.study_plan, "notify", mock.Mock())):
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def finish(self):
        """Wait until the current answer has left the screen."""
        self.ended += 1
        wait_for(lambda: self.window.states().count("hidden") >= self.ended, 8)

    def test_question_answer_and_point(self):
        self.helper.press()
        wait_for(lambda: self.window.states() == ["typing"])
        self.assertEqual((self.window.last("state")["x"], self.window.last("state")["screen"]), (300, "eDP-1"))
        self.fake_look.assert_not_called()  # nothing is looked at before there is a question
        self.helper._from_overlay(dict(ask="How do I export?"))
        self.finish()
        self.assertEqual(self.window.states(), ["typing", "thinking", "answer", "hidden"])
        self.assertEqual(self.window.last("text")["text"], "Click Export PDF.")
        self.assertEqual({k: self.window.last("point")[k] for k in "xywh"}, dict(x=1400, y=900, w=90, h=14))
        order = [d["do"] for d in self.window.sent if d["do"] in ("hold", "aside", "resume", "shutter", "text")]
        self.assertEqual(order[:4], ["hold", "aside", "resume", "text"])  # it never hides
        body = self.asked[0][1][-1]["content"]
        for part in ('2: "Export PDF" at 1416,889', "Window in front: editor", "How do I export?"):
            self.assertIn(part, body)
        self.assertEqual(self.store.chats(), [])  # nothing is saved

    def test_the_place_it_covered_is_taken_again(self):
        """Its own pixels (x) are replaced by what was behind them (y)."""
        full = picture(1600, 1000, b"---")
        own, behind = picture(30, 5, b"xxx"), picture(30, 5, b"yyy")
        self.fake_shoot.side_effect = lambda where, spot=None: behind if spot else pointer.patch(full, own, 10, 20)
        self.helper.ask("What is this?")
        self.finish()
        self.assertEqual(self.fake_look.call_args[0][1], pointer.patch(full, behind, 10, 20))
        self.assertEqual(self.fake_shoot.call_args[0][1], dict(x=10, y=20, w=30, h=5, scale=1.0))

    def test_hides_only_where_it_cannot_step_aside(self):
        self.window.steps_aside = False
        self.helper.ask("What is this?")
        self.finish()
        order = [d["do"] for d in self.window.sent if d["do"] in ("hold", "aside", "shutter", "resume")]
        self.assertEqual(order, ["hold", "aside", "shutter", "resume"])
        self.assertEqual(self.fake_look.call_args[0][1], picture(1600, 1000, b"abc"))

    def test_the_window_is_back_before_the_reading_starts(self):
        def reading(*a):
            self.assertEqual(self.window.sent[-1]["do"], "resume")
            return VIEW
        self.fake_look.side_effect = reading
        self.helper.ask("What is this?")
        self.finish()
        self.assertEqual(self.window.last("text")["text"], "Click Export PDF.")

    def test_follow_up_remembers_words_not_pictures(self):
        for question in ("First?", "Second?"):
            self.helper.ask(question)
            self.finish()
        messages = self.asked[1][1]
        self.assertEqual([m["content"] for m in messages[:2]], ["First?", "Click Export PDF."])
        self.assertEqual([("images" in m) for m in messages], [False, False, True])

    def test_model_without_eyes(self):
        self.reply = lambda images: [providers.ProviderError("no images", "bad")] if images else ["It's top left [POINT:1]."]
        for _ in range(2):
            self.helper.ask("Where?")
            self.finish()
        self.assertEqual([bool(m[-1].get("images")) for _, m in self.asked], [True, False, False])
        self.assertIn("can't see the picture", self.asked[1][0])
        self.assertEqual(self.window.last("text")["text"], "It's top left.")

    def test_cloud_needs_permission(self):
        cloud = self.store.save_profile(dict(name="Cloud", kind="openai", model="m", base_url="https://api.openai.com/v1", api_key="k"))
        pointer.configure(self.store, dict(profile=cloud["id"]))
        self.helper.ask("What is this?")
        wait_for(lambda: self.window.last("text"))
        self.assertIn("isn't a trusted local model", self.window.last("text")["text"])
        self.assertEqual((self.asked, self.fake_look.called), ([], False))
        pointer.configure(self.store, dict(cloud=True))
        self.helper.ask("What is this?")
        wait_for(lambda: self.asked)

    def test_key(self):
        pointer.configure(self.store, dict(listen=True))
        opened = threading.Event()

        def listen(ears):
            opened.set()
            while not ears.stop.is_set() and not ears.finish.is_set():
                time.sleep(.01)
            return "" if ears.stop.is_set() else "what is this"
        with mock.patch.object(pointer.Ears, "listen", listen):
            self.helper.press()
            wait_for(lambda: self.window.states() == ["listening"] and opened.is_set())
            self.helper.press()  # nothing said yet: type instead
            wait_for(lambda: self.window.states()[-1:] and self.window.states()[-1] == "typing")
            self.helper.press()
            self.assertEqual(self.window.states()[-1], "hidden")
            self.helper.press()
            wait_for(lambda: self.window.states()[-1:] and self.window.states()[-1] == "listening")
            self.helper.turn.heard = "what is"
            self.helper.press()  # said something: that was the question
            wait_for(lambda: self.asked)
        self.assertIn("what is this", self.asked[0][1][-1]["content"])

    def test_escape_is_caught_only_while_it_shows(self):
        self.helper.press()
        wait_for(lambda: self.window.states() == ["typing"])
        self.assertEqual(self.fake_catch_escape.call_args_list, [mock.call(True, 8785)])
        self.helper.hide()  # what the binding asks for
        self.assertEqual(self.fake_catch_escape.call_args_list[1:], [mock.call(False)])
        self.helper.hide()
        self.assertEqual(self.fake_catch_escape.call_count, 2)  # not ours any more, so left alone
        self.helper.ask("What is this?")
        self.finish()
        self.assertEqual(self.fake_catch_escape.call_args, mock.call(False))
        self.helper.press()
        wait_for(lambda: self.window.states()[-1] == "typing")
        self.helper.close()
        self.assertEqual(self.fake_catch_escape.call_args, mock.call(False))

    def test_the_eyes_follow_while_it_stays_in_place(self):
        self.helper.press()
        wait_for(lambda: self.window.states() == ["typing"])
        self.fake_cursor.return_value = (500, 320)
        wait_for(lambda: self.window.last("look"))
        self.assertEqual(self.window.last("look"), dict(do="look", x=400, y=320))
        self.assertIsNone(self.window.last("cursor"))
        self.helper.hide()

    def test_off_and_closed(self):
        pointer.configure(self.store, dict(on=False))
        with self.assertRaisesRegex(ValueError, "off"):
            self.helper.press()
        self.helper._from_overlay(dict(ask="Hi"))
        self.assertEqual(self.window.sent, [])

    def test_new_question_cuts_off_the_old_answer(self):
        gate = threading.Event()

        def slow(images):
            yield "One."
            gate.wait(5)
            yield " Late words."
        self.reply = slow
        self.helper.ask("First?")
        wait_for(lambda: self.window.last("text"))
        self.reply = lambda images: ["Two."]
        self.helper.ask("Second?")
        wait_for(lambda: self.window.last("text")["text"] == "Two.")
        gate.set()
        time.sleep(.2)
        self.assertNotIn("Late", str(self.window.sent))


class Hearing(unittest.TestCase):
    @unittest.skipUnless(shutil.which("espeak-ng") and shutil.which("ffmpeg"), "needs espeak-ng and ffmpeg")
    def test_a_pause_in_the_question(self):
        """A pause ends a phrase for the recognizer; the question goes on."""
        try:
            import vosk  # noqa: F401
        except ImportError:
            self.skipTest("needs vosk")

        def say(text):
            wav = subprocess.run(["espeak-ng", "--stdout", "-s", "140", text], capture_output=True, check=True).stdout
            return subprocess.run(["ffmpeg", "-loglevel", "error", "-i", "-", "-f", "s16le", "-ar", "16000", "-ac", "1", "-"], input=wav,
                                  capture_output=True, check=True).stdout
        with tempfile.TemporaryDirectory() as tmp:
            first, second = say("where is the file menu"), say("and where is the window")
            Path(tmp, "sound").write_bytes(b"\0" * 6400 + first + b"\0" * 32000 * 2 + second + b"\0" * 32000 * 3)
            fake = Path(tmp, "parecord")
            fake.write_text(f"#!/bin/sh\nexec cat {tmp}/sound\n")
            fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
            finish, heard = threading.Event(), []

            def hear(text, level):
                heard.append(text)
                if len(heard) * 3200 > 6400 + len(first) + 64000 + len(second) + 32000:
                    finish.set()
            with mock.patch.dict(os.environ, PATH=tmp + ":" + os.environ["PATH"]), mock.patch.object(pointer, "SILENCE", 60):
                text = pointer.Ears(hear, threading.Event(), finish).listen()
        self.assertEqual(text.count("where is"), 2, text)

    @unittest.skipUnless(shutil.which("espeak-ng") and shutil.which("ffmpeg"), "needs espeak-ng and ffmpeg")
    def test_real_recognizer_stops_after_silence(self):
        """Speech from a file in place of the microphone."""
        try:
            import vosk  # noqa: F401
        except ImportError:
            self.skipTest("needs vosk")
        with tempfile.TemporaryDirectory() as tmp:
            wav = subprocess.run(["espeak-ng", "--stdout", "-s", "140", "where is the file menu"], capture_output=True, check=True).stdout
            raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", "-", "-f", "s16le", "-ar", "16000", "-ac", "1", "-"], input=wav,
                                 capture_output=True, check=True).stdout
            Path(tmp, "sound").write_bytes(b"\0" * 6400 + raw + b"\0" * 32000 * 60)
            fake = Path(tmp, "parecord")
            fake.write_text(f"#!/bin/sh\nexec cat {tmp}/sound\n")
            fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
            heard = []
            with mock.patch.dict(os.environ, PATH=tmp + ":" + os.environ["PATH"]), mock.patch.object(pointer, "SILENCE", .05):
                text = pointer.Ears(lambda t, level: heard.append(t), threading.Event(), threading.Event()).listen()
        self.assertIn("where is the", text)
        self.assertGreater(len(set(heard)), 2)


class Connection(unittest.TestCase):
    def test_settle(self):
        """A stand-in for Quickshell that answers over the real socket."""
        with tempfile.TemporaryDirectory() as tmp:
            fake = Path(tmp, "qs")
            fake.write_text(f"""#!{sys.executable}
import json, os, socket
s = socket.socket(socket.AF_UNIX); s.connect(os.environ["AUTOMATA_POINTER"]); f = s.makefile("rw")
def say(d): f.write(json.dumps(d) + chr(10)); f.flush()
say(dict(ready=True))
for line in f:
    d = json.loads(line)
    if d["do"] == "hold": say(dict(still=d["id"] - 1, x=9, y=9, w=9, h=9)); say(dict(still=d["id"], x=1, y=2, w=3, h=4))
    if d["do"] == "aside": say(dict(still=d["id"], x=1, y=2, w=0, h=0))
    if d["do"] == "ask": say(dict(ask="Hi"))
""")
            fake.chmod(0o755)
            said = []
            overlay = pointer.Overlay(said.append)
            self.addCleanup(overlay.close)
            with mock.patch.dict(os.environ, PATH=tmp + ":" + os.environ["PATH"]):
                overlay.start()
            self.assertTrue(overlay.alive())
            self.assertEqual(overlay.settle("hold"), dict(x=1, y=2, w=3, h=4))  # not the late answer to something older
            self.assertIsNone(overlay.settle("aside"))  # nowhere to go
            overlay.send(do="ask")
            wait_for(lambda: said == [{"ask": "Hi"}])


QML = shutil.which("qml6")


@unittest.skipUnless(QML, "needs Qt's qml6")
class Drawn(unittest.TestCase):
    """The real window, drawn off-screen."""
    def play(self, steps):
        with tempfile.TemporaryDirectory() as tmp:
            scene = Path(tmp, "scene.qml")
            scene.write_text("""import QtQuick
import "%s"
Window { id: w; width: 900; height: 500; visible: true; property int n: 0
  function find(i) { for (const c of i.children) { if (c.cursorDelegate !== undefined) return c; const f = find(c); if (f) return f } return null }
  function say(d) { console.log("SAY " + JSON.stringify(d)) }
  Stage { id: s; anchors.fill: parent; onSend: d => w.say(d) }
  property var steps: [%s]
  // How visible it is, on every frame while it is asked something.
  Timer { interval: 8; running: true; repeat: true; onTriggered: if (s.mode === "thinking" && s.children[1].opacity < 1) w.say({dim: s.children[1].opacity}) }
  Timer { interval: 420; running: true; repeat: true; triggeredOnStart: true; onTriggered: if (w.n < w.steps.length) w.steps[w.n++](); else Qt.quit() } }
""" % (pointer.OVERLAY.as_uri(), ",\n".join("() => { %s }" % s for s in steps)))
            done = subprocess.run([QML, str(scene)], capture_output=True, text=True, timeout=30,
                                  env={**os.environ, "QT_QPA_PLATFORM": "offscreen", "QT_FORCE_STDERR_LOGGING": "1"})
        lines = done.stderr.splitlines()
        self.assertEqual([x for x in lines if "SAY " not in x], [])  # no warnings either
        return [json.loads(x.split("SAY ", 1)[1]) for x in lines]

    def test_it_stays_in_sight_while_the_picture_is_taken(self):
        for x, y in ((300, 200), (20, 10), (880, 490)):
            said = self.play(['s.take({do: "theme", theme: "dark"}); s.take({do: "state", state: "typing", x: %d, y: %d})' % (x, y),
                              's.take({do: "state", state: "thinking", x: %d, y: %d}); s.take({do: "hold", id: 1})' % (x, y),
                              's.take({do: "cursor", x: 600, y: 300}); s.take({do: "aside", id: 2})', 's.take({do: "resume"})',
                              's.take({do: "state", state: "hidden"})', 'w.say({shown: s.shown})'])
            self.assertEqual([d.get("still") for d in said[:2]], [1, 2], said)
            first, second = said[:2]
            self.assertTrue(first["x"] + first["w"] <= second["x"] or second["x"] + second["w"] <= first["x"], said)
            self.assertTrue(all(0 <= d["x"] and d["x"] + d["w"] <= 900 and 0 <= d["y"] and d["y"] + d["h"] <= 500 for d in said[:2]), said)
            self.assertEqual(said[2:], [{"shown": False}])

    def test_it_needs_no_graphics_card(self):
        """A local model can fill the card's memory; a window that needs it then stays invisible."""
        self.assertEqual(Path(pointer.OVERLAY, "shell.qml").read_text().splitlines()[0], "//@ pragma Env QT_QUICK_BACKEND=software")

    def test_it_reacts(self):
        """The cursor turns its eyes, a click stirs the pieces, and both rest while the picture is taken."""
        said = self.play(['s.take({do: "state", state: "typing", x: 300, y: 200})',
                          's.take({do: "look", x: 100, y: 200}); s.orb.ripple(0, 0, 40); w.say({ripples: s.orb.ripples.length})',
                          'w.say({left: s.orb.eyeX < -.5}); s.take({do: "look", x: 800, y: 200})',
                          'w.say({right: s.orb.eyeX > .5}); s.orb.ripple(0, 0, 40); s.take({do: "state", state: "thinking", x: 300, y: 200}); s.take({do: "hold", id: 5})',
                          'w.say({calm: s.orb.play < .05}); s.take({do: "resume"})', 'w.say({again: s.orb.play > .9})'])
        self.assertEqual([d for d in said if "still" not in d], [{"ripples": 1}, {"left": True}, {"right": True}, {"calm": True}, {"again": True}])
        self.assertEqual([d["still"] for d in said if "still" in d], [5])

    def test_typing(self):
        said = self.play(['s.take({do: "state", state: "typing", x: 300, y: 200, note: "Again"})',
                          'const f = find(s); f.text = "  "; s.submit(); f.text = "What is this?"; w.say({focus: f.activeFocus, wide: s.panel.width}); s.submit()',
                          's.take({do: "state", state: "typing", x: 300, y: 200})', 'w.say({empty: find(s).text === ""})'])
        self.assertEqual(said, [{"focus": True, "wide": 480}, {"ask": "What is this?"}, {"empty": True}])


class Api(Base):
    def test_routes(self):
        s, r = self.c.post("/api/pointer", dict(action="press"))
        self.assertEqual(s, 400)
        s, r = self.c.post("/api/pointer", dict(action="settings", on=True, voice="ryan"))
        self.assertEqual((s, r["on"], r["voice"], r["cloud"]), (200, True, "ryan", False))
        self.assertTrue(os.access(r["command"], os.X_OK))
        self.assertEqual(self.c.get("/api/settings")[1]["pointer"]["voice"], "ryan")
        for bad in (dict(voice="x"), dict(on="yes"), dict(profile="nope")):
            self.assertEqual(self.c.post("/api/pointer", dict(action="settings", **bad))[0], 400)
        with mock.patch.object(self.app.pointer, "_begin") as begin:
            self.assertEqual(self.c.post("/api/pointer", dict(action="press"))[0], 200)
            begin.assert_called_once()


if __name__ == "__main__":
    unittest.main()
