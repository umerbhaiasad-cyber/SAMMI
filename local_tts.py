"""
local_tts.py -- 2026-11-26 local voice for SAMMI (Umer listened to both and chose Piper "Jenny" over Edge "Sonia").

Why: Edge TTS needs 1.1-3.2 s per reply (measured); Jenny makes a short reply in ~0.1 s ON THIS LAPTOP, so replies
start about a second sooner and the reply text no longer goes to an online voice service.

How: SAMMI's own sherpa-onnx 2.0.1 (wake word, Canary) can no longer turn English text into speech sounds (espeak-ng
was removed upstream for licence reasons). So the voice runs in a SEPARATE small venv with sherpa-onnx 1.13.8:
  Downloads\\SAMMI_TTS\\venv\\Scripts\\python.exe -I local_tts_worker.py <model folder> <private temp folder>
started once in the background (only in the real app), fed one sentence piece at a time over a pipe, writing WAV
files into a private temp folder that SAMMI plays and deletes. The model files are checked by SHA-256 first.

Fallback: until Jenny is ready (a few seconds after start), when the files are missing or changed, when
SAMMI_VOICE_ENGINE=edge is set in .env, in Urdu mode, or if the worker fails, sammi_core speaks with Edge TTS exactly as
before. A failure after some pieces were already played never repeats them.
"""

import contextlib
import hashlib
import itertools
import json
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

import voice
import voice_fast

TTS_ROOT = Path(os.environ.get("USERPROFILE", "")) / "Downloads" / "SAMMI_TTS"
VENV_PYTHON = TTS_ROOT / "venv" / "Scripts" / "python.exe"
MODEL_DIR = TTS_ROOT / "dl_vits-piper-en_GB-jenny_dioco-medium" / "vits-piper-en_GB-jenny_dioco-medium"
MODEL_FILES = {  # downloaded 2026-11-26 from github.com/k2-fsa/sherpa-onnx/releases (tts-models)
    "en_GB-jenny_dioco-medium.onnx": "BD5207A2752D8766A8B771437776FD7575031A9F9876EAF13B8DB778B150993A",
    "tokens.txt": "87C8EF66EAE5473ED0CC0366B3964C736CA6C5F676C979522EA31234E47430B9",
}
WORKER = Path(__file__).resolve().parent / "local_tts_worker.py"
START_TIMEOUT = 40      # loading + the first (slow) sentence
REQUEST_TIMEOUT = 20    # one piece; normally ~0.1-0.7 s
MSG_FAILED = "The laptop voice stopped working, so I use the online voice from now on."

OFF, STARTING, READY, FAILED = "off", "starting", "ready", "failed"


class LocalTtsError(Exception):
    pass


def wanted():
    """Local voice unless SAMMI_VOICE_ENGINE=edge (or off/online) is set in .env."""
    return os.getenv("SAMMI_VOICE_ENGINE", "local").strip().lower() not in {"edge", "online", "off", "0"}


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest().upper()


def files_ok(model_dir=None, venv_python=None, worker=None, expected=None):
    """True when the venv Python, the worker script and the pinned model files are all present and unchanged."""
    model_dir = Path(model_dir or MODEL_DIR)
    try:
        if not Path(venv_python or VENV_PYTHON).is_file() or not Path(worker or WORKER).is_file():
            return False
        if not (model_dir / "espeak-ng-data").is_dir():
            return False
        return all((model_dir / name).is_file() and _sha256(model_dir / name) == digest
                   for name, digest in (expected or MODEL_FILES).items())
    except OSError:
        return False


class Worker:
    """The running voice process. generate(text) -> path of a WAV file (the caller plays and deletes it)."""

    def __init__(self, popen=subprocess.Popen, model_dir=None, venv_python=None, worker=None):
        self.out_dir = tempfile.mkdtemp(prefix="sammi_tts_")
        self._ids = itertools.count(1)
        self._lock = threading.Lock()
        self._lines = queue.Queue()
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        self.proc = popen([str(venv_python or VENV_PYTHON), "-I", str(worker or WORKER), str(model_dir or MODEL_DIR),
                           self.out_dir], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          text=True, encoding="utf-8", bufsize=1, creationflags=flags)
        threading.Thread(target=self._read, daemon=True, name="sammi-tts-reader").start()
        first = self._next(START_TIMEOUT)
        if not first.get("ready"):
            self.stop()
            raise LocalTtsError("the laptop voice did not start")

    def _read(self):
        try:
            for line in self.proc.stdout:
                self._lines.put(line)
        except Exception:  # noqa: BLE001
            pass
        self._lines.put(None)  # the process ended

    def _next(self, timeout):
        try:
            line = self._lines.get(timeout=timeout)
        except queue.Empty:
            raise LocalTtsError("the laptop voice did not answer in time") from None
        if line is None:
            raise LocalTtsError("the laptop voice stopped")
        try:
            reply = json.loads(line)
        except ValueError:
            raise LocalTtsError("the laptop voice gave a broken answer") from None
        if not isinstance(reply, dict):
            raise LocalTtsError("the laptop voice gave a broken answer")
        return reply

    def generate(self, text):
        with self._lock:
            name = f"sammi_tts_{next(self._ids)}.wav"
            try:
                self.proc.stdin.write(json.dumps({"text": text, "out": name}) + "\n")
                self.proc.stdin.flush()
            except (OSError, ValueError):
                raise LocalTtsError("the laptop voice stopped") from None
            reply = self._next(REQUEST_TIMEOUT)
            path = os.path.join(self.out_dir, name)
            if not reply.get("ok") or not os.path.isfile(path):
                raise LocalTtsError("the laptop voice could not make this sentence")
            return path

    def stop(self):
        try:
            self.proc.kill()
        except Exception:  # noqa: BLE001
            pass
        shutil.rmtree(self.out_dir, ignore_errors=True)


_state = {"status": OFF, "worker": None}
_state_lock = threading.Lock()


def status():
    return _state["status"]


def ready():
    return _state["status"] == READY


def start(popen=subprocess.Popen, check=files_ok):
    """Start the voice process (blocking; call it from a background thread). Returns True when Jenny is ready."""
    with _state_lock:
        if _state["status"] in (STARTING, READY):
            return _state["status"] == READY
        _state["status"] = STARTING
    try:
        if not wanted() or not check():
            raise LocalTtsError("the laptop voice files are missing or changed")
        worker = Worker(popen=popen)
    except Exception:  # noqa: BLE001  any problem: SAMMI simply keeps the online voice
        with _state_lock:
            _state["status"] = FAILED
        return False
    with _state_lock:
        _state["worker"], _state["status"] = worker, READY
    return True


def start_in_background():
    threading.Thread(target=start, daemon=True, name="sammi-tts-start").start()


def stop():
    with _state_lock:
        worker, _state["worker"] = _state["worker"], None
        _state["status"] = OFF
    if worker is not None:
        worker.stop()


def _fail():
    with _state_lock:
        worker, _state["worker"] = _state["worker"], None
        _state["status"] = FAILED
    if worker is not None:
        worker.stop()


def _play_wav(path):
    """Play one WAV. 2026-11-26 "SAMMI stop": played in the background and stopped at once when barge_in says so."""
    import wave
    import winsound

    barge = sys.modules.get("barge_in")
    if barge is None:
        winsound.PlaySound(path, winsound.SND_FILENAME)
        return
    with wave.open(path, "rb") as w:
        seconds = w.getnframes() / float(w.getframerate() or 1)
    winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC)
    try:
        if barge.wait_or_stop(seconds + 0.05):
            winsound.PlaySound(None, winsound.SND_PURGE)
    except BaseException:
        winsound.PlaySound(None, winsound.SND_PURGE)
        raise


def speak(spoken, play=None):
    """Speak with Jenny, piece by piece (the next piece is made while the current one plays). Raises LocalTtsError
    only when NOTHING was played yet (the caller then uses the online voice); a later failure just stops."""
    worker = _state["worker"] if ready() else None
    if worker is None:
        raise LocalTtsError("the laptop voice is not ready")
    play = play or _play_wav
    chunks = voice_fast.split_into_chunks(voice.clean_for_speech(spoken) or "")
    if not chunks:
        return
    results = queue.Queue()

    def produce():
        for chunk in chunks:
            try:
                results.put(("ok", worker.generate(chunk)))
            except Exception as e:  # noqa: BLE001
                results.put(("err", e))
                return

    threading.Thread(target=produce, daemon=True, name="sammi-tts-produce").start()
    played = 0
    for _ in chunks:
        try:
            kind, value = results.get(timeout=REQUEST_TIMEOUT + 5)
        except queue.Empty:
            kind, value = "err", None
        if kind == "err":
            _fail()
            if played == 0:
                raise LocalTtsError(MSG_FAILED)
            return
        barge = sys.modules.get("barge_in")  # 2026-11-26: after "SAMMI stop" the remaining pieces are not played
        stopped = barge is not None and barge.requested()
        try:
            if not stopped:
                play(value)
        finally:
            try:
                os.remove(value)
            except OSError:
                pass
        played += 1
        if barge is not None and barge.requested():
            _discard_rest(results, len(chunks) - played)
            return


def _discard_rest(results, count):
    """After "SAMMI stop": the pieces still being made are deleted in the background (never played, never kept)."""
    def drain():
        for _ in range(count):
            try:
                kind, value = results.get(timeout=REQUEST_TIMEOUT + 5)
            except queue.Empty:
                return
            if kind != "ok":
                return
            with contextlib.suppress(OSError):
                os.remove(value)
    if count > 0:
        threading.Thread(target=drain, daemon=True, name="sammi-tts-discard").start()
