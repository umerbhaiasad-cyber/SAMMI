"""
check_start_menu.py -- READ ONLY check of your Start Menu shortcuts (Milestone 4, Step 3).

It shows, for every shortcut in the Start Menu, what SAMMI would think: OK (could be opened after
your permission) or refused (and why). It opens NOTHING, starts NOTHING, changes NOTHING.

Run:   python check_start_menu.py              shows all shortcuts
       python check_start_menu.py spotify      shows what SAMMI would find for "spotify"

Why this exists: the shortcut reader was tested with made-up shortcut files on Linux. This script is
how to see it work on YOUR real shortcuts on Windows. (The paths it prints are from your own laptop.)
"""

import sys

import tools


def main(argv=None, dirs=None, out=print):
    args = list(sys.argv[1:] if argv is None else argv)
    folders = tools.start_menu_dirs() if dirs is None else dirs
    out("Start Menu folders SAMMI looks in:")
    for folder in folders or ["(none found: this only works on Windows)"]:
        out(f"  {folder}")
    if args:
        result = tools.find_installed_app(" ".join(args), dirs=folders)
        out("")
        out(f"Looking for: {' '.join(args)}")
        if result.ok:
            out(f"  FOUND   {result.label}")
            out(f"  action  {result.action_id}")
            out(f"  program {result.target}")
            out("  (Nothing was opened. SAMMI would ask you before opening it the first time.)")
        else:
            out(f"  NOT OK  {result.reason}")
        return 0
    rows = tools.list_installed_apps(folders)
    out("")
    good = [r for r in rows if r["ok"]]
    for r in good:
        out(f"OK       {r['name']}  ->  {r['target']}")
    for r in rows:
        if not r["ok"]:
            out(f"refused  {r['name']}  --  {r['reason']}")
    out("")
    out(f"{len(rows)} shortcuts: {len(good)} OK, {len(rows) - len(good)} refused. Nothing was opened.")
    return 0


def _safe_console():
    """A shortcut name with unusual letters must never crash the printing (a Windows pipe uses a narrow code page)."""
    try:
        sys.stdout.reconfigure(errors="backslashreplace")
    except Exception:  # noqa: BLE001
        pass


if __name__ == "__main__":
    _safe_console()
    raise SystemExit(main())
