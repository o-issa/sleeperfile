"""The checker: remembers a project, then says which risky files changed.

It never runs anything from the project. It only reads files.
"""
import difflib
import hashlib
import json
import os
import re
import stat
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
STORE = Path(os.environ.get("SLEEPERFILE_HOME", Path.home() / ".sleeperfile"))

# Downloaded packages and Git's own storage: too big, and not checked yet.
SKIP_FOLDERS = {"node_modules"}

# npm runs these by itself during "npm install".
INSTALL_SCRIPTS = ("preinstall", "install", "postinstall", "prepublish",
                   "preprepare", "prepare", "postprepare")

# Git settings that name a program. The first three are proven by our lab.
# The others come from Git's documentation and are not tested yet.
GIT_SETTINGS = [
    (r"core\.fsmonitor", "git status", True),
    (r"core\.hookspath", "git commit", True),
    (r"filter\..*\.(clean|smudge|process)", "git status", True),
    (r"core\.(sshcommand|gitproxy)|remote\..*\.(uploadpack|receivepack)", "git fetch", False),
    (r"core\.pager|pager\..*", "git log", False),
    (r"core\.editor|sequence\.editor", "git commit", False),
    (r"diff\.external|diff\..*\.(command|textconv)", "git diff", False),
    (r"merge\..*\.driver", "git merge", False),
    (r"credential\.(.*\.)?helper", "git push", False),
    (r"gpg\.(.*\.)?program", "git commit -S", False),
    (r"include\.path|includeif\..*\.path", "any git command", False),
]
NPM_SETTINGS = {"script-shell": True, "node-options": False, "git": False}


def load_places():
    """Read places.tsv, the list our lab proved. Returns {place: command}."""
    places = {}
    for line in (HERE / "places.tsv").read_text().splitlines():
        if line and not line.startswith("#"):
            place, command = line.split("\t")[:2]
            places.setdefault(place, command)
    return places


# ---------- looking at the project ----------

def is_git_folder(folder):
    """Git folders do not have to be called .git, so look at what is inside."""
    return all(os.path.exists(os.path.join(folder, n)) for n in ("HEAD", "objects", "refs"))


def walk(root):
    """Give the path of every file we look at."""
    for folder, folders, files in os.walk(root, followlinks=False):
        inner = os.path.relpath(folder, root)
        inner = "" if inner == "." else inner + "/"
        if is_git_folder(folder):
            # Only settings and hooks matter here. The rest is Git's storage.
            folders[:] = [f for f in folders if f in ("hooks", "modules", "worktrees")]
            files = [f for f in files if f.startswith("config")]
        else:
            folders[:] = [f for f in folders if f not in SKIP_FOLDERS]
        for name in files + [f for f in folders if os.path.islink(os.path.join(folder, f))]:
            yield inner + name


def describe(root, path):
    """A fingerprint of one file: what is in it, and can it be started?"""
    full = os.path.join(root, path)
    info = os.lstat(full)
    if stat.S_ISLNK(info.st_mode):
        return {"hash": "link:" + os.readlink(full), "exec": os.access(full, os.X_OK)}
    if not stat.S_ISREG(info.st_mode):
        return {"hash": "special", "exec": False}
    digest = hashlib.sha256()
    with open(full, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return {"hash": digest.hexdigest(), "exec": bool(info.st_mode & 0o111)}


def read_text(root, path, limit=1_000_000):
    try:
        with open(os.path.join(root, path), "rb") as f:
            return f.read(limit).decode("utf-8", "replace")
    except OSError:
        return ""


# ---------- what does a file make run? ----------

def git_settings(text):
    """Use Git itself to read a config text. This runs nothing from it."""
    result = subprocess.run(["git", "config", "--file", "-", "--no-includes", "-z", "--list"],
                            input=text.encode(), capture_output=True, cwd="/")
    settings = []
    for item in result.stdout.decode("utf-8", "replace").split("\0"):
        if item:
            key, _, value = item.partition("\n")
            settings.append((key, value))
    if result.returncode != 0:
        settings.append(("unreadable", "Git cannot read this file"))
    return settings


def triggers(path, text, executable, in_git, places):
    """List what this file can make run: {what: {runs, command, proven}}."""
    name = os.path.basename(path)
    found = {}

    def add(what, runs, command, proven):
        found[what] = {"runs": runs, "command": command, "proven": proven}

    if in_git and name.startswith("config"):
        for key, value in git_settings(text):
            for pattern, command, proven in GIT_SETTINGS:
                if re.fullmatch(pattern, key, re.I | re.S) and value.lower() not in ("", "true", "false"):
                    add(key, value, command, proven)
            if key.startswith("alias.") and value.startswith("!"):
                add(key, value[1:], "git " + key[6:], False)
            if key == "unreadable":
                add(key, value, "any git command", False)
    elif in_git:
        if executable and not name.endswith(".sample"):
            proven = ".git/hooks/" + name in places
            add("hook " + name, path, places.get(".git/hooks/" + name, "a git command"), proven)
    elif name == "package.json":
        try:
            scripts = json.loads(text).get("scripts", {})
            scripts = scripts if isinstance(scripts, dict) else {}
        except (ValueError, AttributeError):
            scripts = {}
        for key, value in scripts.items():
            if key in INSTALL_SCRIPTS:
                add("script " + key, str(value), "npm install", key == "postinstall")
    elif name == ".npmrc":
        for line in text.splitlines():
            key, _, value = line.partition("=")
            key = key.strip().lower().strip("\"'")
            if key in NPM_SETTINGS:
                add(key, value.strip(), "npm install", NPM_SETTINGS[key])
    elif name in places:
        # Everything in this file is commands (for example a Makefile).
        add("commands in " + name, hashlib.sha256(text.encode()).hexdigest(), places[name], True)
    return found


def look(root):
    """Everything we know about a project right now."""
    root = os.path.realpath(root)
    places = load_places()
    files, texts = {}, {}
    git_files = set()
    for path in walk(root):
        try:
            files[path] = describe(root, path)
        except OSError:
            files[path] = {"hash": "unreadable", "exec": False}
        parent = os.path.dirname(path)
        git_home = os.path.dirname(parent) if os.path.basename(parent) == "hooks" else parent
        if is_git_folder(os.path.join(root, git_home)):
            git_files.add(path)

    found = {}
    for path, info in files.items():
        name = os.path.basename(path)
        if path in git_files or name in places or name in ("package.json", ".npmrc"):
            text = read_text(root, path)
            texts[path] = text
            what = triggers(path, text, info["exec"], path in git_files, places)
            if what:
                found[path] = what
        if name == ".git" and not os.path.isdir(os.path.join(root, path)):
            # A .git FILE points Git to another folder.
            texts[path] = read_text(root, path)
            found[path] = {"points Git to": {"runs": texts[path].strip(),
                                             "command": "any git command", "proven": True}}

    # Files in a hooks folder chosen by core.hooksPath are hooks too.
    for path, what in list(found.items()):
        for key, entry in what.items():
            if key.lower() == "core.hookspath":
                folder = os.path.normpath(entry["runs"])
                if os.path.isabs(folder):
                    folder = os.path.relpath(folder, root)
                for other, info in files.items():
                    if os.path.dirname(other) == folder and info["exec"]:
                        found.setdefault(other, {})["hook " + os.path.basename(other)] = {
                            "runs": other, "command": "git commit", "proven": True}
    return {"root": root, "files": files, "triggers": found, "texts": texts}


# ---------- comparing ----------

def snapshot_path(root):
    name = hashlib.sha256(os.path.realpath(root).encode()).hexdigest()[:16]
    return STORE / (name + ".json")


def save(state):
    """Save outside the project, so an agent working in it cannot edit it easily."""
    STORE.mkdir(mode=0o700, parents=True, exist_ok=True)
    target = snapshot_path(state["root"])
    temporary = target.with_suffix(".tmp")
    with open(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        json.dump(state, f)
    os.replace(temporary, target)


def load(root):
    path = snapshot_path(root)
    return json.loads(path.read_text()) if path.exists() else None


def mentions(entry, path):
    """Does this command mention this file? "sh ./tools/x.sh" mentions tools/x.sh"""
    words = re.split(r"[\s\"'=;&|()<>]+", entry["runs"])
    return any(os.path.normpath(w) == path for w in words if w)


def compare(before, now):
    """Return (number of changed files, warnings). before=None shows everything."""
    old_files = before["files"] if before else {}
    old_triggers = before["triggers"] if before else {}
    old_texts = before["texts"] if before else {}
    changed = [p for p in now["files"] if now["files"][p] != old_files.get(p)]
    removed = [p for p in old_files if p not in now["files"]]
    warnings = []

    def warn(path, what, entry, reason):
        diff = list(difflib.unified_diff(old_texts.get(path, "").splitlines(),
                                         now["texts"].get(path, "").splitlines(),
                                         "before", "now", lineterm=""))
        runs = entry["runs"]
        if what.startswith("commands in"):
            runs = "the commands written in this file"
        warnings.append({"file": path, "what": what, "runs": runs, "command": entry["command"],
                         "proven": entry["proven"], "reason": reason,
                         "fingerprint": now["files"][path], "diff": diff[:60]})

    for path, what in now["triggers"].items():
        for key, entry in what.items():
            old = old_triggers.get(path, {}).get(key)
            if before is None:
                warn(path, key, entry, "can run by itself")
            elif old is None:
                warn(path, key, entry, "new")
            elif old["runs"] != entry["runs"] or (key.startswith("hook ") and path in changed):
                warn(path, key, entry, "changed")

    # The setting is the same, but the program it starts was changed.
    if before is not None:
        for path in changed:
            for source, what in now["triggers"].items():
                for key, entry in what.items():
                    text = entry if not key.startswith(("hook ", "commands in")) else {
                        "runs": now["texts"].get(source, "")}
                    if source != path and mentions(text, path):
                        warn(path, "started by " + source, dict(entry, runs=path), "changed")
    return len(changed) + len(removed), warnings


def accept(root, path, fingerprint):
    """The user looked at a file and says it is safe. Remember it as it is now."""
    before, now = load(root), look(root)
    if before is None or now["files"].get(path) != fingerprint:
        return False                      # it changed again after the user looked
    before["files"][path] = fingerprint
    for part in ("triggers", "texts"):
        before[part].pop(path, None)
        if path in now[part]:
            before[part][path] = now[part][path]
    save(before)
    return True
