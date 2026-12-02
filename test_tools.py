"""
test_tools.py -- tests how well tools.py understands text. It OPENS NOTHING, it only checks
whether the right app/site is recognized from the text.
(Roman Urdu phrases like "chrome kholo" are kept on purpose: tools.py still understands them.)
How to run:  python test_tools.py
"""

import tools

# (text, expected) -- expected None means: nothing should open
CASES = [
    ("Chrome kholo", "chrome"),
    ("chrome khol do", "chrome"),
    ("open chrome", "chrome"),
    ("google chrome kholo", "chrome"),  # the Chrome app, not the Google website
    ("notepad chalao", "notepad"),
    ("calculator kholo", "calculator"),
    ("calc open karo", "calculator"),
    ("youtube kholo", "youtube"),
    ("github open", "github"),
    ("gmail kholo", "gmail"),
    ("brave kholo", "brave"),
    # Typos should still be understood:
    ("chorme kholo", "chrome"),
    ("chrme kholo", "chrome"),
    ("opne youtube", "youtube"),
    ("yotube kholo", "youtube"),
    ("gogle open", "google"),
    ("notpad chalao", "notepad"),
    ("khol do gmial", "gmail"),
    ("kholdo chrome", "chrome"),
    ("bravv kholo", "brave"),
    ("gogle chorme kholo", "chrome"),  # typo in "google chrome" -> the Chrome app
    # Nothing should open for these:
    ("open gitlab", None),  # too far from github
    ("start the day", None),
    ("i want to read a book", None),
    ("opne photoshop", None),
    ("chorme mat kholo", None),  # a typo plus "don't"
    ("started chrome yesterday", None),
    ("chrome kya hai", None),
    ("mujhe chrome kholna nahi aata", None),
    ("chrome mat kholo", None),
    ("salam sammi kya haal hai", None),
    ("roast kar mujhe", None),
    ("photoshop kholo", None),  # not in the list
    ("cmd kholo", None),  # not in the list, and it must never open
    ("delete all files", None),
]


def main():
    failed = 0
    for text, expected in CASES:
        action = tools.match_action(text)
        got = action["key"] if action else None
        ok = got == expected
        if not ok:
            failed += 1
        print(f"{'PASS' if ok else 'FAIL'}  {text!r:45} -> {got}  (expected: {expected})")
    print()
    print("All good!" if failed == 0 else f"{failed} tests failed.")
    return 1 if failed else 0  # final review 2026-11-14: a failure must give a non-zero exit code


if __name__ == "__main__":
    raise SystemExit(main())
