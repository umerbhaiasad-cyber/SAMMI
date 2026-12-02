"""
local_tts_worker.py -- 2026-11-26 local voice (Umer chose Piper "Jenny"). Runs ONLY inside the separate voice venv
(Downloads\\SAMMI_TTS\\venv, sherpa-onnx 1.13.8 -- the last version that still turns English text into speech sounds;
SAMMI's own sherpa-onnx 2.0.1 for the wake word and Canary is not touched). Started and fed by local_tts.py.

Protocol (one JSON object per line on stdin / stdout, UTF-8):
  -> {"text": "...", "out": "<file name>"}      make speech for `text` and write a 16-bit mono WAV into OUT_DIR/<file name>
  <- {"ok": true, "seconds": 1.23}  or  {"ok": false, "error": "<short fixed reason>"}
The first line it prints is {"ready": true, "sample_rate": 22050} once the model is loaded (or {"ready": false, ...}).

Safety: no network, no other files. The output name must be a plain "sammi_tts_<digits>.wav" inside the folder given on
the command line; anything else is refused. Text is limited to MAX_TEXT characters. Nothing is logged.
"""

import json
import os
import re
import sys
import wave
from array import array

MAX_TEXT = 2000
NAME_RE = re.compile(r"sammi_tts_[0-9]{1,12}\.wav")


def check_request(line, out_dir):
    """(text, full_path) for a valid request line, else (None, reason). Pure function (tested with SAMMI's Python)."""
    try:
        request = json.loads(line)
    except ValueError:
        return None, "bad request"
    if not isinstance(request, dict):
        return None, "bad request"
    text, name = request.get("text"), request.get("out")
    if not isinstance(text, str) or not text.strip() or len(text) > MAX_TEXT:
        return None, "bad text"
    if not isinstance(name, str) or not NAME_RE.fullmatch(name):
        return None, "bad output name"
    return text, os.path.join(out_dir, name)


def to_pcm16(samples):
    return array("h", (int(max(-1.0, min(1.0, s)) * 32767) for s in samples))


def write_wav(path, samples, sample_rate):
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(to_pcm16(samples).tobytes())


def _reply(obj):
    sys.stdout.write(json.dumps(obj) + "\n")
    sys.stdout.flush()


def main(argv):
    model_dir, out_dir = argv[1], argv[2]
    try:
        import sherpa_onnx

        cfg = sherpa_onnx.OfflineTtsConfig(model=sherpa_onnx.OfflineTtsModelConfig(
            vits=sherpa_onnx.OfflineTtsVitsModelConfig(
                model=os.path.join(model_dir, "en_GB-jenny_dioco-medium.onnx"),
                tokens=os.path.join(model_dir, "tokens.txt"),
                data_dir=os.path.join(model_dir, "espeak-ng-data")),
            num_threads=2, provider="cpu"))
        tts = sherpa_onnx.OfflineTts(cfg)
        warm = tts.generate("Ready.", sid=0, speed=1.0)  # the first call is slow (~2 s); do it before saying ready
        if not warm.samples:
            raise RuntimeError("no audio")
    except Exception as e:  # noqa: BLE001
        _reply({"ready": False, "error": type(e).__name__})
        return 1
    _reply({"ready": True, "sample_rate": tts.sample_rate})
    for line in sys.stdin:
        text, path = check_request(line, out_dir)
        if text is None:
            _reply({"ok": False, "error": path})
            continue
        try:
            audio = tts.generate(text, sid=0, speed=1.0)
            if not audio.samples:
                _reply({"ok": False, "error": "no audio"})
                continue
            write_wav(path, audio.samples, audio.sample_rate)
            _reply({"ok": True, "seconds": round(len(audio.samples) / audio.sample_rate, 2)})
        except Exception as e:  # noqa: BLE001
            _reply({"ok": False, "error": type(e).__name__})
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
