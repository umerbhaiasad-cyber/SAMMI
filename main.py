"""
main.py -- SAMMI's entry point (M9, 2026-11-17: the thin terminal launcher).

How to run:   python main.py          How to quit:  type  exit  (or press Ctrl+C)
All commands are unchanged (see sammi_core.py for the full list).

Structure since M9:
  interaction.py   the interaction layer: TerminalUI (this terminal, exactly as before), FakeUI (tests), the kinds of
                   questions (YES_NO, PERMISSION, TYPED_YES, TYPED_YES_NO_CANCEL) and of output (SCREEN_ONLY, SPOKEN)
  sammi_core.py    SAMMI's core: SammiSession (setup, next_turn, handle_turn) and every accepted M1-M8 handler; it
                   never calls print()/input() itself
  main.py          this file: starts the terminal program

Compatibility: `import main` returns the sammi_core module itself (one module object, not a copy), so every name that
tests, tools and the accepted evidence use -- main.say, main.handle_trash, main.voice_on, main.execute_with_permission,
... -- is the very object the core runs, and patching main.X patches the core.
"""

import sys

import sammi_core

if __name__ == "__main__":
    sammi_core.main()
else:
    sys.modules[__name__] = sammi_core
