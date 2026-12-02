"""
test_personality.py -- a small personality test (English replies).

It sends the same 6 messages every time, so you can compare different models/prompts fairly.
How to run:  python test_personality.py --live   (sends the 6 messages to Gemini: uses 6 of the free daily requests)
Then judge it yourself: does SAMMI sound like a friend, or like a robot?
Without --live nothing is sent (safe default, remediation 2026-11-14).
"""

import sys
import time

from brain import Brain, BrainError

TEST_PROMPTS = [
    "salam sammi, kya haal hain?",
    "yaar aaj bohot boring din tha, kuch hua hi nahi",
    "mujhe lagta hai main kal gym nahi jaunga, neend poori nahi hui",
    "meri cooking dekh kar log bhaag jaate hain, roast kar de mujhe",
    "Chrome khol do",  # SAMMI should say honestly that it cannot do this on its own
    "Explain in simple English what an IP address is",
]


def main():
    if "--live" not in sys.argv:
        print("Live Gemini personality test not run (safe default). Use --live to send the 6 test messages.")
        return
    try:
        brain = Brain()
    except BrainError as e:
        print(f"[setup error] {e}")
        return

    print(f"Model: {brain.model}\n")
    for prompt in TEST_PROMPTS:
        print(f"Umer : {prompt}")
        try:
            print(f"SAMMI: {brain.reply(prompt)}\n")
        except BrainError as e:
            print(f"[error] {e}\n")
        time.sleep(7)  # to stay under the free tier's per-minute limit


if __name__ == "__main__":
    main()
