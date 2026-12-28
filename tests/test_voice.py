"""Neural voices, with a stand-in for Kokoro's model."""
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock
import wave

from core import voice

try:
    import numpy as np
    import piper_tts  # noqa: F401
except ImportError:
    np = None


class Voices(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.addCleanup(mock.patch.multiple(voice, _loaded=None, _voice=None).stop)
        mock.patch.multiple(voice, _loaded=None, _voice=None).start()

    def install(self, *names):
        base = self.folder/"voices"/"kokoro"
        (base/"voices").mkdir(parents=True)
        (base/"model.onnx").write_bytes(b"x")
        letters = " ;:,.!?—…\"()“”AIOQTWYᵊabcdefhijklmnopqrstuvwxyzɑɐɒæɔðʤəɛɜɡɪŋɹɾʃʧʊʌʒˈˌːθᵻ"
        (base/"tokenizer.json").write_text(json.dumps(dict(model=dict(vocab={c: n for n, c in enumerate(letters, 1)}))))
        for name in names:
            np.zeros((510, 1, 256), dtype=np.float32).tofile(base/"voices"/f"{name}.bin")

    def test_nothing_installed(self):
        self.assertEqual((voice.choices(self.folder), voice.best(self.folder)), ([], "lessac"))
        for name in ("lessac", "af_heart", "../x", None):
            with self.assertRaises(ValueError):
                voice.synthesize(self.folder, name, "Hi", 1)

    @unittest.skipUnless(np, "needs piper-tts")
    def test_best_first(self):
        self.install("am_puck", "af_heart", "bf_emma", "zf_xiaoyi")
        self.assertEqual(voice.choices(self.folder), [["af_heart", "Heart · American woman"], ["bf_emma", "Emma · British woman"], ["am_puck", "Puck · American man"]])
        self.assertEqual(voice.best(self.folder), "af_heart")

    @unittest.skipUnless(np, "needs piper-tts")
    def test_phonemes(self):
        self.assertEqual(voice.phonemes("Hello! Go now.", False), ["həlˈO!", "ɡˌO nˈW."])
        self.assertEqual(voice.phonemes("Go there.", True), ["ɡˌQ ðˈɛː."])
        self.assertIn("dˈɑləɹz", voice.phonemes("It costs $5", False)[0])

    @unittest.skipUnless(np, "needs piper-tts")
    def test_speech_is_split_and_joined(self):
        self.install("af_heart")
        calls = []

        class Model:
            def run(self, _, given):
                calls.append(given)
                return [np.full((1, 2400), 2.0, dtype=np.float32)]
        with mock.patch.object(voice, "_session", return_value=Model()) as opened:
            wav = voice.synthesize(self.folder, "af_heart", "This is a sentence about nothing much at all. " * 20, 1.2)
            voice.synthesize(self.folder, "af_heart", "Short.", 1)
        opened.assert_called_once()  # the model stays loaded
        self.assertGreater(len(calls), 2)
        for given in calls:
            ids = given["input_ids"][0]
            self.assertEqual((ids[0], ids[-1]), (0, 0))
            self.assertLessEqual(len(ids), 512)
        self.assertAlmostEqual(float(calls[0]["speed"][0]), 1.2, places=5)
        with wave.open(io.BytesIO(wav)) as sound:
            self.assertEqual((sound.getframerate(), sound.getnchannels(), sound.getnframes()), (24000, 1, 2400 * (len(calls) - 1)))


if __name__ == "__main__":
    unittest.main()
