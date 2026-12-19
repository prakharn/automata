"""On-demand CPU synthesis. Keep only one neural voice in memory."""
import io
import json
import threading
import wave
from pathlib import Path

_lock = threading.Lock()
_loaded = None
_voice = None


def synthesize(folder, name, text, speed):
    global _loaded, _voice
    if name not in ("lessac","ryan") or not isinstance(speed,(int,float)) or not .65 <= speed <= 1.6:
        raise ValueError("Choose a voice and a speed between 0.65 and 1.6.")
    path = Path(folder)/"voices"/"en"/"en_US"/name/"medium"/f"en_US-{name}-medium.onnx"
    if not path.is_file():
        raise ValueError("Neural voice not installed. Choose System in Voice settings.")
    with _lock:
        import onnxruntime as ort
        from piper_tts import PiperVoice, SynthesisConfig
        from piper_tts.config import PiperConfig
        if _loaded != path:
            options=ort.SessionOptions()
            options.intra_op_num_threads=3
            options.add_session_config_entry("session.intra_op.allow_spinning","0")
            config=PiperConfig.from_dict(json.loads(Path(str(path)+".json").read_text()))
            session=ort.InferenceSession(str(path),options,providers=["CPUExecutionProvider"])
            _voice=PiperVoice(session=session,config=config)
            _loaded=path
        buf=io.BytesIO()
        with wave.open(buf,"wb") as wav:
            _voice.synthesize_wav(text,wav,SynthesisConfig(length_scale=_voice.config.length_scale/speed,
                                                           sentence_silence=.15))
        return buf.getvalue()
