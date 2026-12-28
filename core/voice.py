"""On-demand CPU synthesis. Keep only one neural voice model in memory.

Piper voices (Lessac, Ryan) are small and quick. Kokoro is one larger model with many, more natural voices.
Both live under <data>/voices; docs/GUIDE.md says how to add Kokoro.
"""
import io
import json
import re
import threading
import unicodedata
import wave
from pathlib import Path

PIPER = {"lessac": "Lessac · basic", "ryan": "Ryan · basic"}
# Kokoro's English voices, the ones its makers rate best first. a/b: American or British; f/m: woman or man.
KOKORO = ("af_heart af_bella af_nicole bf_emma af_aoede af_kore af_sarah am_fenrir am_michael am_puck af_alloy af_nova "
          "bm_fable bm_george bf_isabella af_sky am_echo am_eric am_liam am_onyx bf_alice bf_lily bm_daniel bm_lewis "
          "af_jessica af_river am_adam am_santa").split()
KOKORO_RATE, TOKENS = 24000, 500
# espeak-ng's phonemes as Kokoro learned them (its own misaki library makes the same changes).
SHARED = (("ʔˌn̩", "tn"), ("ʔn̩", "tn"), ("ʔn", "tn"), ("ʔ", "t"), ("aɪ", "I"), ("aʊ", "W"), ("eɪ", "A"), ("ɔɪ", "Y"), ("dʒ", "ʤ"), ("tʃ", "ʧ"),
          ("əl̩", "ᵊl"), ("ʲ", ""), ("ɚ", "əɹ"), ("r", "ɹ"), ("x", "k"), ("ç", "k"), ("ɐ", "ə"), ("ɬ", "l"), ("̃", ""))
AMERICAN = (("oʊ", "O"), ("ɜːɹ", "ɜɹ"), ("ɜː", "ɜɹ"), ("ɪə", "iə"), ("ɾ", "T"), ("ː", ""))
BRITISH = (("əʊ", "Q"), ("eə", "ɛː"), ("iə", "ɪə"))
MONEY = {"$": "dollar", "£": "pound", "€": "euro", "₹": "rupee"}

_lock = threading.Lock()
_loaded = None
_voice = None


def _kokoro(folder):
    return Path(folder)/"voices"/"kokoro"


def choices(folder):
    """The neural voices installed here, best first, as [[id, name]]."""
    out = []
    if (_kokoro(folder)/"model.onnx").is_file():
        for name in KOKORO:
            if (_kokoro(folder)/"voices"/f"{name}.bin").is_file():
                out.append([name, f"{name[3:].capitalize()} · {'British' if name[0] == 'b' else 'American'} {'woman' if name[1] == 'f' else 'man'}"])
    return out + [[name, label] for name, label in PIPER.items() if _piper(folder, name).is_file()]


def best(folder):
    """The voice to use when the user hasn't chosen one."""
    return next((name for name, _ in choices(folder)), "lessac")


def _piper(folder, name):
    return Path(folder)/"voices"/"en"/"en_US"/name/"medium"/f"en_US-{name}-medium.onnx"


def _session(path, threads):
    import onnxruntime as ort
    options=ort.SessionOptions()
    options.intra_op_num_threads=threads
    options.add_session_config_entry("session.intra_op.allow_spinning","0")
    return ort.InferenceSession(str(path),options,providers=["CPUExecutionProvider"])


def phonemes(text, british):
    """The sentences of a text in Kokoro's alphabet."""
    from piper_tts.phonemize_espeak import ESPEAK_LOCK, EspeakPhonemizer
    text = re.sub(r"([$£€₹])\s?(\d[\d,]*(?:\.\d+)?)", lambda m: f"{m[2]} {MONEY[m[1]]}{'' if m[2] == '1' else 's'}", text)
    with ESPEAK_LOCK:
        sentences = EspeakPhonemizer().phonemize("en-gb-x-rp" if british else "en-us", text)
    out = []
    for sentence in sentences:
        line = unicodedata.normalize("NFC", "".join(sentence)).replace("g", "ɡ")
        for old, new in (*SHARED, *(BRITISH if british else AMERICAN)):
            line = line.replace(old, new)
        out.append(re.sub(r"(\S)̩", r"ᵊ\1", line).strip())
    return [line for line in out if line]


def _speak_kokoro(folder, name, text, speed):
    global _loaded, _voice
    import numpy as np
    base = _kokoro(folder)
    if _loaded != base:
        vocab = json.loads((base/"tokenizer.json").read_text(encoding="utf8"))["model"]["vocab"]
        _voice = (_session(base/"model.onnx", 8), vocab)
        _loaded = base
    session, vocab = _voice
    style = np.fromfile(base/"voices"/f"{name}.bin", dtype=np.float32).reshape(-1, 1, 256)
    batches = [[]]
    for line in phonemes(text, name[0] == "b"):
        tokens = [vocab[c] for c in line + " " if c in vocab]
        # Sentences are spoken together where they fit: Kokoro sounds rushed on very short pieces.
        if batches[-1] and len(batches[-1]) + len(tokens) > TOKENS:
            batches.append([])
        for start in range(0, len(tokens), TOKENS):
            if start:
                batches.append([])
            batches[-1] += tokens[start:start + TOKENS]
    sound = []
    for tokens in filter(None, batches):
        wave_out = session.run(None, dict(input_ids=np.array([[0, *tokens, 0]], dtype=np.int64), style=style[min(len(tokens), len(style) - 1)],
                                          speed=np.array([speed], dtype=np.float32)))[0]
        sound.append(wave_out.reshape(-1))
    if not sound:
        raise ValueError("Nothing to read.")
    return (np.clip(np.concatenate(sound), -1, 1) * 32767).astype("<i2").tobytes()


def synthesize(folder, name, text, speed):
    global _loaded, _voice
    if name not in PIPER and name not in KOKORO or not isinstance(speed,(int,float)) or not .65 <= speed <= 1.6:
        raise ValueError("Choose a voice and a speed between 0.65 and 1.6.")
    if name not in dict(choices(folder)):
        raise ValueError("Neural voice not installed. Choose System in Voice settings.")
    buf=io.BytesIO()
    with _lock:
        if name in KOKORO:
            sound = _speak_kokoro(folder, name, text, speed)
            with wave.open(buf,"wb") as wav:
                wav.setnchannels(1);wav.setsampwidth(2);wav.setframerate(KOKORO_RATE)
                wav.writeframes(sound)
            return buf.getvalue()
        from piper_tts import PiperVoice, SynthesisConfig
        from piper_tts.config import PiperConfig
        path = _piper(folder, name)
        if _loaded != path:
            config=PiperConfig.from_dict(json.loads(Path(str(path)+".json").read_text()))
            _voice=PiperVoice(session=_session(path,3),config=config)
            _loaded=path
        with wave.open(buf,"wb") as wav:
            _voice.synthesize_wav(text,wav,SynthesisConfig(length_scale=_voice.config.length_scale/speed,
                                                           sentence_silence=.15))
    return buf.getvalue()
