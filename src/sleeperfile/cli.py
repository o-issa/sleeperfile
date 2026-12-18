"""The commands you type in the terminal."""
import os
import sys

from sleeperfile import checker

HELP = """usage: sleeperfile <start|check|scan|ui> [project folder]

  start   remember the project as it is now (before the AI agent works)
  check   show which risky files changed since start
  scan    show everything that can run by itself now
  ui      do the same in your browser"""


def show(changed, warnings):
    print(f"{changed} files changed. {len(warnings)} warning(s).")
    for w in warnings:
        # repr() so that a strange file name cannot play tricks with the terminal
        print(f"\n  {w['reason'].upper()}: {w['file']!r} ({w['what']!r})")
        print(f"    runs {w['runs'][:200]!r} when you type: {w['command']!r}")
        if not w["proven"]:
            print("    (from the documentation, not yet tested in our lab)")


def main():
    if len(sys.argv) not in (2, 3) or sys.argv[1] not in ("start", "check", "scan", "ui"):
        print(HELP)
        return 2
    command = sys.argv[1]
    root = os.path.realpath(sys.argv[2] if len(sys.argv) == 3 else ".")
    if not os.path.isdir(root):
        print("Not a folder:", root)
        return 2
    if command == "ui":
        from sleeperfile import screen
        return screen.serve(root)
    now = checker.look(root)
    if command == "start":
        checker.save(now)
        print(f"Remembered {len(now['files'])} files. Now let the agent work, then run: sleeperfile check")
        return 0
    before = checker.load(root) if command == "check" else None
    if command == "check" and before is None:
        print("Run 'sleeperfile start' first.")
        return 2
    changed, warnings = checker.compare(before, now)
    if command == "scan":
        print(f"{len(now['files'])} files looked at.")
        changed = 0
    show(changed, warnings)
    return 1 if warnings else 0


if __name__ == "__main__":
    sys.exit(main())
