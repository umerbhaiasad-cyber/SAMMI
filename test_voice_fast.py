"""
test_voice_fast.py -- tests for the LOGIC of voice_fast.py and compare_voice.py.
No internet, no sound, no Gemini (fake synth/play functions). Run:  python test_voice_fast.py
Real speed and how it SOUNDS must be checked on the laptop with compare_voice.py.
"""

import os
import sys
import threading
import time

import compare_voice
import voice
import voice_fast as vf

passed = 0
failed = 0


def check(name, ok):
    global passed, failed
    if ok:
        passed += 1
        print(f"PASS  {name}")
    else:
        failed += 1
        print(f"FAIL  {name}")


def norm(t):
    return " ".join(t.split())


# --- split_into_chunks ---
check("split: empty", vf.split_into_chunks("") == [] and vf.split_into_chunks("   ") == [])
check("split: one sentence", vf.split_into_chunks("Hello there, how are you today?") == ["Hello there, how are you today?"])
c = vf.split_into_chunks("Hi. How are you doing today? Fine.")
check("split: too-short first sentence joins the next", c[0] == "Hi. How are you doing today?" and c[1:] == ["Fine."])
s60 = "This is a sentence with about sixty characters in it, give or take."
text4 = " ".join([s60] * 6)
c = vf.split_into_chunks(text4)
check("split: first piece is just the first sentence", c[0] == s60)
check("split: later pieces are not over the limit", all(len(x) <= vf.REST_MAX for x in c[1:]))
check("split: nothing lost or reordered", norm(" ".join(c)) == norm(text4))
check("split: later sentences are grouped (fewer pieces than sentences)", len(c) < 6)
check("split: 3.5 is not cut", vf.split_into_chunks("It is 3.5 times faster than before today.") == ["It is 3.5 times faster than before today."])
long_one = ("word " * 200).strip()
c = vf.split_into_chunks(long_one)
check("split: very long sentence is cut", len(c) > 1 and all(len(x) <= vf.LONG_SENTENCE for x in c))
check("split: very long sentence, no words lost", norm(" ".join(c)) == norm(long_one))
long_commas = "This part is long, " * 30
c = vf.split_into_chunks(long_commas.strip() + ".")
check("split: cuts at commas when it can", all(len(x) <= vf.LONG_SENTENCE for x in c) and c[0].endswith(","))
check("split: question and exclamation marks split", len(vf.split_into_chunks("Are you sure about this? Yes! I am quite sure, really.")) >= 2)

# --- speak_chunked with fake synth/play ---
made = []   # paths given to synth
played = []  # text of each piece, in the order it was "played"
lock = threading.Lock()


def fake_synth(text, voice_name, path):
    time.sleep(0.3)
    with open(path, "w") as f:
        f.write(text)
    with lock:
        made.append(path)


def fake_play(path):
    with open(path) as f:
        played.append(f.read())


s = " ".join(f"Sentence number {i} has some words in it, enough to be long." for i in range(1, 11))
expected = vf.split_into_chunks(voice.clean_for_speech(s))
t0 = time.perf_counter()
st = vf.speak_chunked(s, synth=fake_synth, play=fake_play)
elapsed = time.perf_counter() - t0
check("speak: pieces are played in the right order", played == expected)
check("speak: stats count matches", st["chunks"] == len(expected) and len(st["waits"]) == len(expected) - 1)
check("speak: pieces are made in parallel (faster than one by one)", elapsed < 0.3 * len(expected) * 0.8)
check("speak: first sound after about one piece, not all", st["first_sound"] is not None and st["first_sound"] < 0.3 * 2)
check("speak: temp files are deleted", all(not os.path.exists(p) for p in made))
check("speak: total time is filled", st["total"] is not None and st["total"] >= st["first_sound"])

# empty text: nothing happens
played.clear()
st = vf.speak_chunked("  ", synth=fake_synth, play=fake_play)
check("speak: empty text plays nothing", st["chunks"] == 0 and played == [])
st = vf.speak_chunked("https://example.com", synth=fake_synth, play=fake_play)
check("speak: text with only a link plays nothing", st["chunks"] == 0 and played == [])

# a slow second piece shows up as a wait
def slow_second(text, voice_name, path):
    time.sleep(1.0 if "SLOWPIECE" in text else 0.05)
    with open(path, "w") as f:
        f.write(text)


played.clear()
text_slow = "This is the first sentence of the answer. " + ("SLOWPIECE " + "filler words " * 12).strip() + ". Last one here."
st = vf.speak_chunked(text_slow, synth=slow_second, play=fake_play)
check("speak: a slow piece is reported as a wait", st["chunks"] >= 2 and max(st["waits"]) > 0.6)
check("speak: slow piece is still played in order", played[0].startswith("This is the first"))

# errors
played.clear()
made.clear()


def fail_second(text, voice_name, path):
    if "number 5" in text or "number 6" in text or "number 7" in text:
        time.sleep(0.2)
        raise voice.VoiceError("fake internet problem")
    fake_synth(text, voice_name, path)


try:
    vf.speak_chunked(s, synth=fail_second, play=fake_play)
    check("error: a failing piece raises VoiceError", False)
except voice.VoiceError as e:
    check("error: a failing piece raises VoiceError", "fake internet problem" in str(e))
check("error: the pieces before it were played", len(played) >= 1)
check("error: temp files are deleted after an error", all(not os.path.exists(p) for p in made))

played.clear()


def always_fail(text, voice_name, path):
    raise voice.VoiceError("no internet")


try:
    vf.speak_chunked("Hello there my friend. Second sentence is here today.", synth=always_fail, play=fake_play)
    check("error: first piece fails -> nothing played", False)
except voice.VoiceError:
    check("error: first piece fails -> nothing played", played == [])

if sys.platform != "win32":
    try:
        vf.speak_chunked("Hello there my friend.")
        check("non-Windows: raises VoiceError", False)
    except voice.VoiceError:
        check("non-Windows: raises VoiceError", True)

# long text is limited like voice.speak() (MAX_CHARS)
played.clear()
vf.speak_chunked("This is a sentence that repeats itself. " * 40, synth=fake_synth, play=fake_play)
check("speak: very long text is cut at voice.MAX_CHARS", len(" ".join(played)) <= voice.MAX_CHARS + 10)

# --- compare_voice summary text ---
lines = compare_voice.format_summary([("medium", 10.0, 4.0, [0.0, 0.1]), ("long", 20.0, 5.0, [1.0, 0.5])])
check("compare: summary shows both rows", any("medium" in x for x in lines) and any("long" in x for x in lines))
check("compare: saving is computed", any("saved 6.00 s" in x and "60%" in x for x in lines))
check("compare: small waits -> no pause expected", any("no audible pause" in x for x in lines))
check("compare: big waits -> pauses warned", any("may hear pauses" in x for x in lines))
check("compare: texts are under the speak limit", all(len(t) <= voice.MAX_CHARS for t in compare_voice.TEXTS.values()))

# --- 2026-11-26 phrase cache (fixed SAMMI replies only) ---
import tempfile  # noqa: E402
from pathlib import Path  # noqa: E402

_tmp_cache = Path(tempfile.mkdtemp(prefix="sammi_tts_cache_test_"))
_old_dir, _old_keys = vf.CACHE_DIR, set(vf._cache_keys)
vf.CACHE_DIR = _tmp_cache
vf._cache_keys.clear()
try:
    made = []

    def cache_synth(text, voice_name, path):
        made.append((text, voice_name))
        with open(path, "wb") as f:
            f.write(b"ID3 fake mp3")

    ready = vf.prewarm(["Opening YouTube.", "Screenshot saved.", "x" * 200, ""], voice_name="v1", synth=cache_synth)
    check("cache: prewarm makes the short fixed phrases once (too long / empty skipped)",
          ready == 2 and [t for t, _ in made] == ["Opening YouTube.", "Screenshot saved."])
    made.clear()
    check("cache: a second prewarm finds the files and makes nothing new",
          vf.prewarm(["Opening YouTube."], voice_name="v1", synth=cache_synth) == 1 and made == [])
    played, synth_calls = [], []
    stats = vf.speak_chunked("Opening YouTube.", synth=lambda *a: synth_calls.append(a),
                             play=lambda p: played.append(p))
    old_get_voice = voice.get_voice
    voice.get_voice = lambda: "v1"
    try:
        played.clear()
        synth_calls.clear()
        stats = vf.speak_chunked("Opening YouTube.", synth=lambda *a: synth_calls.append(a), play=lambda p: played.append(p))
        check("cache: a cached phrase plays at once, with NO internet synthesis", synth_calls == [] and len(played) == 1
              and stats.get("cached") is True and Path(played[0]).parent == _tmp_cache)
        check("cache: the cached file is kept after playing", Path(played[0]).is_file())
        played.clear()
        vf.speak_chunked("Opening YouTube now please.", synth=cache_synth, play=lambda p: played.append(p))
        check("cache: any other text is synthesized normally (never served from the cache)",
              made and made[-1][0] == "Opening YouTube now please." and Path(played[0]).parent != _tmp_cache)
        # a file planted in the cache folder for a text prewarm never listed is NOT used
        planted = vf._cache_file("v1", "Your bank PIN is 1234.")
        planted.write_bytes(b"ID3 planted")
        check("cache: only phrases listed by prewarm can hit (a planted file is ignored)",
              vf.cached_audio("v1", "Your bank PIN is 1234.") is None)
    finally:
        voice.get_voice = old_get_voice
    check("cache: another voice never gets the first voice's audio", vf.cached_audio("v2", "Opening YouTube.") is None)

    def failing_synth(text, voice_name, path):
        raise voice.VoiceError("offline")

    vf._cache_keys.clear()
    check("cache: offline at start -> prewarm skips quietly (no crash), nothing cached",
          vf.prewarm(["Opening Chrome."], voice_name="v3", synth=failing_synth) == 0
          and vf.cached_audio("v3", "Opening Chrome.") is None and not list(_tmp_cache.glob("sammi_cache_*")))
finally:
    vf.CACHE_DIR = _old_dir
    vf._cache_keys.clear()
    vf._cache_keys.update(_old_keys)

print(f"\n{passed} passed, {failed} failed")
if failed:
    raise SystemExit(1)
print("All voice_fast logic tests passed.")
