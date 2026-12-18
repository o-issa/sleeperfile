# Sleeperfile

Find the files in your project that are waiting to run.

Some files run by themselves when you type a normal command. For example, one
setting in `.git/config` makes `git status` start a program. If an AI coding
agent is tricked into changing such a file, nothing happens at first. It runs
later, when *you* type the command.

Sleeperfile remembers your project before the agent works, then shows which of
these files changed.

## Install

You need Git, Python 3.9 or newer, and [pipx](https://pipx.pypa.io).

```bash
pipx install git+https://github.com/o-issa/sleeperfile
```

Or use it without installing: download this repository and type `./sleeperfile`
inside it instead of `sleeperfile`.

## Use it

Go into your project, then:

```bash
sleeperfile start    # before the agent works
sleeperfile check    # after: which risky files changed?
sleeperfile scan     # everything that can run by itself now
sleeperfile ui       # the same, in your browser
```

It is not a background program. Each command runs once and stops (`ui` runs
until you press Ctrl+C).

It only reads your project: it runs nothing from it and sends nothing anywhere.
What it remembers is kept in `~/.sleeperfile`. That includes copies of files
like `.git/config` and `.npmrc`, which may contain passwords, so only your user
can read that folder.

## Is this not what Git does?

Partly. Git also shows what changed, and you should keep using it. Sleeperfile
does not save versions or undo anything. It adds two things:

| | Git | Sleeperfile |
|---|---|---|
| Saves versions and can undo | Yes | No |
| Shows changes in your code | Yes | Only counts them |
| Shows changes to `.git/config` and `.git/hooks` | No | Yes |
| Says which changed files can run by themselves, and when | No | Yes |

For example, a new hook in `.git/hooks` does not appear in `git status` or
`git diff`, but it runs the next time you commit.

## How it knows which files are risky

`lab/learn` studies four commands (`git status`, `git commit`, `npm install`,
`make`) in a Linux container without network:

1. `strace` writes down every file a command touches.
2. `finder` (in C) turns that into three lists: files that were **RUN**, files
   that were **READ**, and files the command looked for that are **MISSING**.
3. Hand-written cases in `lab/cases` plant a harmless file and check that it
   really runs.
4. For every missing file, the lab creates it and looks if it runs. This is how
   it found, by itself, that `git status` can run `.git/hooks/post-index-change`.

The proven places go into `src/sleeperfile/places.tsv`, which the checker uses. Files that were
looked at but never ran anything go into `lab/out/not-proven.tsv`.

```bash
lab/learn                             # needs Docker; first time downloads Alpine Linux
python3 -m unittest discover tests    # tests of the checker
```

## What it cannot do

- It warns, it does not block. A warning does not mean a file is bad, and no
  warning does not mean a project is safe.
- The meaning of settings inside `.git/config`, `package.json` and `.npmrc` is
  written by hand in `src/sleeperfile/checker.py`. Only some are proven in the lab; the others
  say "not yet tested".
- `node_modules` is not checked yet. Neither are Python, editors (`.vscode`),
  `.envrc`, `binding.gyp`, or files included by a Makefile.
- If a script starts a second script, only the first one is noticed.
- It cannot tell who changed a file: the agent, you, or another program.
- An agent that runs without a sandbox could change `~/.sleeperfile` too.
- If a command lists a folder instead of asking for a file by name, the
  automatic search does not see it. `make` does this with `GNUmakefile`, so that
  one is a hand-written case.

## Reading the code

1. `lab/cases/git-hook.sh`: one test case
2. `finder/sample.txt`, then `finder/finder.c`: what strace writes, and how we read it
3. `lab/one-probe.sh`: create a missing file and see if it runs
4. `src/sleeperfile/checker.py`: `look`, `triggers`, then `compare`
5. `src/sleeperfile/screen.py` and `page.html`

Similar tools: [execlock](https://github.com/gkganesh12/execlock),
[repo-trust-audit](https://github.com/eltociear/repo-trust-audit),
[hookprobe](https://github.com/KaanKaya17/hookprobe). We have not compared them yet.
