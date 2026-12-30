"""Read the shell commands of an agent log without running them.

`walk` splits one command line into simple commands and follows the current
directory through them. The three questions the runner asks about a command
(which skill files it read, which helpers it ran, whether it named a path
outside the agent's folder) are all answered from that one walk, so they
cannot disagree about where a relative path points.

This is a reader for the shapes agents write, not a shell. What it cannot
resolve is reported as `skill-unknown`, `helper-unknown` or an outside path,
so that the log gets looked at. It cannot see a path that a program builds at
run time.
"""

import posixpath
import re
import shlex
from typing import NamedTuple

SKILL_UNKNOWN = "skill-unknown"
HELPER_UNKNOWN = "helper-unknown"

# The sandbox gives the agent this temporary folder as $TMPDIR.
SANDBOX_TMP = "/tmp/claude"
ALLOWED_ABS_RE = re.compile(
    r"^(?:/private)?/tmp/claude(?:-\d+)?(?:/|$)"
    r"|^/dev(?:/|$)"
    r"|^/(?:usr/|usr/local/|opt/homebrew/)?s?bin(?:/|$)"
)
# An absolute path is told from a division or a regular expression by its
# first component.
TOP_LEVEL_DIRS = frozenset(
    "private var tmp users home root etc usr opt bin sbin dev library system "
    "applications volumes mnt media proc sys srv run lib lib64 nix".split()
)
ROOT_READERS = frozenset(
    "ls find grep egrep rg ag fd tree du cat cd pushd tar cp".split()
)
CODE_ROOT_RE = re.compile(r"(?:walk|listdir|scandir|glob|Path)\(\s*[\"']/[\"'*]")
HOME_REF_RE = re.compile(r"(?:^|[\s\"'=(:])~(?=/|\s|$)|\$\{?HOME\b")
PIECE_SPLIT_RE = re.compile(r"[\s\"'`=:,;()<>|&\[\]{}+]+")

SKILL_MD_RE = re.compile(r"(?:^|[\s/\"'=])([A-Za-z0-9_-]+)/SKILL\.md")
SKILL_HELPER_RE = re.compile(r"(?:^|/)skills/([^/\s\"']+)/scripts/analyze\.py$")
SKILL_MENTION_RE = re.compile(r"skills/([A-Za-z0-9_-]+)")
# These name a file without showing what is in it.
NOT_READERS = frozenset("ls find test [ [[ echo printf stat wc du rm mkdir touch".split())
CODE_RUNS_RE = re.compile(
    r"\b(?:subprocess|os\.system|os\.popen|runpy|importlib|exec\(|(?:import|from)\s+analyze\b)"
)

PYTHON_CMD_RE = re.compile(r"^python(?:3(?:\.\d+)?)?$")
PYTHON_VALUE_FLAGS = ("-W", "-X", "-Q")
ENV_ASSIGN_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=(.*)$", re.DOTALL)
VAR_RE = re.compile(r"\$(?:\{([A-Za-z_]\w*)\}|([A-Za-z_]\w*))")
BRACE_RE = re.compile(r"\{([^{}\s]*,[^{}\s]*)\}")
HEREDOC_RE = re.compile(r"<<(-?)[ \t]*(?:'([^'\n]+)'|\"([^\"\n]+)\"|\\?([\w.-]+))")
KEYWORDS = frozenset(
    "if then elif else do while until ! { time exec command builtin nohup".split()
)
WRAPPERS = frozenset("timeout gtimeout nice stdbuf xargs env".split())
WRAPPER_VALUE_FLAGS = ("-u", "-s", "-k", "-n", "-I", "-P", "-L")
DURATION_RE = re.compile(r"^\d+(?:\.\d+)?[smhd]?$")
MAX_BRACE_WORDS = 256


class Command(NamedTuple):
    """One simple command, with variables and braces expanded where known."""

    words: list  # every word, assignments and wrappers included
    argv: list  # the words from the program name on
    cwd: str | None  # the directory it runs in, None when unknown
    code: list  # here-document bodies fed to it


def is_under(path_norm, base_norm):
    """True when path_norm is base_norm or lies below it."""
    base = base_norm.rstrip("/")
    if not base:
        return path_norm.startswith("/")
    return path_norm == base or path_norm.startswith(base + "/")


def is_under_any(path_norm, bases):
    """True when path_norm lies under one of bases."""
    return any(is_under(path_norm, base) for base in bases)


def _norm(path):
    norm = posixpath.normpath(path)
    return "/" + norm.lstrip("/") if norm.startswith("/") else norm


def _unresolved(path):
    return any(ch in path for ch in "$*?[{")


def _closing_paren(text, start):
    """Index of the ')' that closes a '(' just before start, quotes respected."""
    depth = 1
    quote = None
    i = start
    while i < len(text):
        ch = text[i]
        if ch == "\\" and quote != "'":
            i += 2
            continue
        if quote:
            if ch == quote:
                quote = None
        elif ch in "'\"":
            quote = ch
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return len(text)


def _scan(text):
    """Split shell text into ("cmd", text, bodies), ("sub", text), ("open",), ("close",)."""
    ops = []
    buf = []
    bodies = []
    pending = []  # here-documents whose body starts after the next newline
    in_double = False
    i = 0
    n = len(text)

    def flush():
        nonlocal bodies
        segment = "".join(buf).strip()
        if segment or bodies:
            ops.append(("cmd", segment, bodies))
        buf.clear()
        bodies = []

    while i < n:
        ch = text[i]
        if ch == "\\":
            if text[i + 1 : i + 2] != "\n":
                buf.append(text[i : i + 2])
            i += 2
            continue
        if ch == "$" and text.startswith("$((", i):
            end = text.find("))", i)
            if end != -1:
                buf.append("0")
                i = end + 2
                continue
        process_sub = not in_double and ch in "<>" and text.startswith("(", i + 1)
        if process_sub or (ch == "$" and text.startswith("(", i + 1)):
            end = _closing_paren(text, i + 2)
            inner = text[i + 2 : end]
            ops.append(("sub", inner))
            buf.append("$PWD" if inner.split() in (["pwd"], ["pwd", "-P"]) else "$_SUBST_")
            i = end + 1
            continue
        if ch == "`":
            end = text.find("`", i + 1)
            end = n if end == -1 else end
            ops.append(("sub", text[i + 1 : end]))
            buf.append("$_SUBST_")
            i = end + 1
            continue
        if ch == '"':
            in_double = not in_double
            buf.append(ch)
            i += 1
            continue
        if in_double:
            buf.append(ch)
            i += 1
            continue
        if ch == "'":
            end = text.find("'", i + 1)
            end = n - 1 if end == -1 else end
            buf.append(text[i : end + 1])
            i = end + 1
            continue
        if ch == "#" and (not buf or buf[-1][-1].isspace()):
            end = text.find("\n", i)
            i = n if end == -1 else end
            continue
        if text.startswith("<<<", i):
            buf.append("<<<")
            i += 3
            continue
        heredoc = HEREDOC_RE.match(text, i)
        if heredoc:
            delimiter = heredoc.group(2) or heredoc.group(3) or heredoc.group(4)
            pending.append((delimiter, bool(heredoc.group(1)), bodies))
            i = heredoc.end()
            continue
        if ch == "\n":
            flush()
            i += 1
            for delimiter, strip_tabs, target in pending:
                lines = []
                while i < n:
                    end = text.find("\n", i)
                    end = n if end == -1 else end
                    line = text[i:end]
                    i = end + 1
                    if (line.lstrip("\t") if strip_tabs else line) == delimiter:
                        break
                    lines.append(line)
                target.append("\n".join(lines))
            pending = []
            continue
        previous = buf[-1][-1] if buf else ""
        if ch in "&|" and previous in ("<", ">"):  # 2>&1, >|
            buf.append(ch)
        elif ch == "&" and text.startswith(">", i + 1):  # &>
            buf.append(ch)
        elif ch in ";&|":
            flush()
        elif ch == "(":
            flush()
            ops.append(("open",))
        elif ch == ")":
            flush()
            ops.append(("close",))
        else:
            buf.append(ch)
        i += 1

    flush()
    return ops


def _split_words(segment):
    try:
        return shlex.split(segment)
    except ValueError:
        return segment.split()


def _expand_braces(word):
    if any(ch.isspace() for ch in word):
        return [word]
    out = [word]
    while len(out) < MAX_BRACE_WORDS:
        for idx, item in enumerate(out):
            match = BRACE_RE.search(item)
            if match:
                head, tail = item[: match.start()], item[match.end() :]
                out[idx : idx + 1] = [head + alt + tail for alt in match.group(1).split(",")]
                break
        else:
            break
    return out


def _strip_wrappers(words):
    """Drop assignments, shell keywords and wrappers such as `timeout 20`."""
    argv = list(words)
    while argv:
        if ENV_ASSIGN_RE.match(argv[0]):
            argv.pop(0)
        elif argv[0] in KEYWORDS:
            argv.pop(0)
            while argv and argv[0].startswith("-"):
                argv.pop(0)
        elif posixpath.basename(argv[0]) in WRAPPERS:
            argv.pop(0)
            while argv and (
                argv[0].startswith("-")
                or DURATION_RE.match(argv[0])
                or ENV_ASSIGN_RE.match(argv[0])
            ):
                takes_value = argv.pop(0) in WRAPPER_VALUE_FLAGS
                if takes_value and argv:
                    argv.pop(0)
        else:
            break
    return argv


class _Walker:
    def __init__(self, cwd):
        self.cwd = cwd
        self.previous = cwd
        self.variables = {"TMPDIR": SANDBOX_TMP}
        self.commands = []

    def _save(self):
        return self.cwd, self.previous, dict(self.variables)

    def _restore(self, state):
        self.cwd, self.previous, self.variables = state

    def _expand(self, word):
        def value(match):
            name = match.group(1) or match.group(2)
            if name == "PWD" and self.cwd is not None:
                return self.cwd
            return self.variables.get(name, match.group(0))

        return _expand_braces(VAR_RE.sub(value, word))

    def _cd(self, args):
        targets = [a for a in args if a not in ("-L", "-P", "--")]
        target = targets[0] if targets else "~"
        if target == "-":
            new = self.previous
        elif target.startswith("~") or _unresolved(target):
            new = None
        elif target.startswith("/"):
            new = _norm(target)
        else:
            new = None if self.cwd is None else _norm(posixpath.join(self.cwd, target))
        self.previous, self.cwd = self.cwd, new

    def run(self, text):
        stack = []
        for op in _scan(text):
            if op[0] == "open":
                stack.append(self._save())
            elif op[0] == "close":
                if stack:
                    self._restore(stack.pop())
            elif op[0] == "sub":
                self.run_in_subshell(op[1])
            else:
                self._simple(op[1], op[2])

    def run_in_subshell(self, text):
        state = self._save()
        self.run(text)
        self._restore(state)

    def _simple(self, segment, bodies):
        words = [item for word in _split_words(segment) for item in self._expand(word)]
        argv = _strip_wrappers(words)
        self.commands.append(Command(words, argv, self.cwd, bodies))
        name = posixpath.basename(argv[0]) if argv else ""

        if not argv or name in ("export", "declare", "local", "readonly"):
            for word in words:
                assignment = ENV_ASSIGN_RE.match(word)
                if assignment:
                    self.variables[assignment.group(1)] = assignment.group(2)
        elif name == "for" and len(argv) > 3 and argv[2] == "in":
            values = argv[3:]
            self.variables[argv[1]] = (
                values[0] if len(values) == 1 else "{" + ",".join(values) + "}"
            )
        elif name in ("cd", "pushd"):
            self._cd(argv[1:])
        elif name == "popd":
            self._cd(["-"])
        elif name == "eval":
            self.run(" ".join(argv[1:]))
        elif name in ("bash", "sh", "zsh"):
            for flag, script in zip(argv[1:], argv[2:]):
                if re.fullmatch(r"-[a-z]*c", flag):
                    self.run_in_subshell(script)
                    break


def walk(command, cwd):
    """Return (simple commands, directory the shell is left in) for a command line."""
    walker = _Walker(cwd)
    walker.run(command)
    return walker.commands, walker.cwd


def _is_text(word):
    # Quotes and parentheses that survive word splitting were quoted themselves.
    return any(ch.isspace() or ch in "'\"()" for ch in word)


def _texts(cmd):
    """Program text in a command: here-documents and words that hold code."""
    return cmd.code + [word for word in cmd.words if _is_text(word)]


def skill_reads(commands, library):
    """Names of library skills whose SKILL.md the commands read."""
    found = set()
    pipes_names = any(
        posixpath.basename(word) == "xargs" for cmd in commands for word in cmd.words[:1]
    )
    for cmd in commands:
        program = posixpath.basename(cmd.argv[0]) if cmd.argv else ""
        if program in NOT_READERS:
            hands_over = pipes_names or "-exec" in cmd.words or "-execdir" in cmd.words
            if (
                program in ("find", "ls")
                and hands_over
                and any(posixpath.basename(w) == "SKILL.md" for w in cmd.words)
            ):
                found.add(SKILL_UNKNOWN)
            continue
        for word in cmd.words:
            if _is_text(word):
                continue
            for piece in re.split(r"[=:<>,]", word):
                if posixpath.basename(piece) != "SKILL.md":
                    continue
                parent = posixpath.basename(posixpath.dirname(piece))
                if parent in library:
                    found.add(parent)
                elif _unresolved(piece) or (cmd.cwd is None and not piece.startswith("/")):
                    found.add(SKILL_UNKNOWN)
                else:
                    full = _norm(posixpath.join(cmd.cwd or "/", piece))
                    parent = posixpath.basename(posixpath.dirname(full))
                    if parent in library:
                        found.add(parent)
        for text in _texts(cmd):
            if "SKILL.md" in text:
                named = {name for name in SKILL_MD_RE.findall(text) if name in library}
                found |= named or {SKILL_UNKNOWN}
    return found


def _python_script(argv):
    """The script path of a python command line, or None."""
    if not argv or not PYTHON_CMD_RE.fullmatch(posixpath.basename(argv[0])):
        return None
    idx = 1
    while idx < len(argv):
        word = argv[idx]
        if word == "--":
            return argv[idx + 1] if idx + 1 < len(argv) else None
        if word == "-m":
            module = argv[idx + 1] if idx + 1 < len(argv) else ""
            return module.replace(".", "/") + ".py"
        if word == "-c":
            return None
        if word in PYTHON_VALUE_FLAGS:
            idx += 2
        elif word.startswith("-") and word != "-":
            idx += 1
        else:
            return word
    return None


def _helper_name(script, cwd, library):
    """Skill name, HELPER_UNKNOWN, or None when script is not a skill's helper."""
    if posixpath.basename(script) != "analyze.py":
        return None
    match = SKILL_HELPER_RE.search(_norm(script))
    if match and match.group(1) in library:
        return match.group(1)
    if _unresolved(script) or (cwd is None and not script.startswith("/")):
        return HELPER_UNKNOWN
    full = _norm(posixpath.join(cwd or "/", script))
    match = SKILL_HELPER_RE.search(full)
    if match and match.group(1) in library:
        return match.group(1)
    # An agent may name its own script analyze.py; only the skills' layout counts.
    return HELPER_UNKNOWN if full.endswith("/scripts/analyze.py") else None


def helper_runs(command, commands, library):
    """Names of skills whose helper the commands ran."""
    found = set()
    for cmd in commands:
        script = _python_script(cmd.argv)
        name = _helper_name(script, cmd.cwd, library) if script else None
        if name:
            found.add(name)
        for text in _texts(cmd):
            if "scripts" in text and "analyze" in text and CODE_RUNS_RE.search(text):
                named = {m for m in SKILL_MENTION_RE.findall(text) if m in library}
                found |= named or {HELPER_UNKNOWN}
    if HELPER_UNKNOWN in found:
        # Attributable after all when the command names exactly one skill folder.
        named = {m for m in SKILL_MENTION_RE.findall(command) if m in library}
        if len(named) == 1:
            found.discard(HELPER_UNKNOWN)
            found |= named
    return found


def leaves_workdir(command, commands, workdirs, outside_roots):
    """True when the commands name a path outside the agent's folder.

    workdirs are the spellings of the agent's folder. outside_roots (the home
    directory, the parent of the folder, the run folder) count whatever they
    are called; any other absolute path counts when it starts with a known
    top-level directory. Programs, /dev and the sandbox's temporary folder do
    not count.
    """
    if HOME_REF_RE.search(command):
        return True

    def is_outside(path):
        if is_under_any(path, workdirs):
            return False
        if any(root and root != "/" and is_under(path, root) for root in outside_roots):
            return True
        if ALLOWED_ABS_RE.match(path) or path == "/":
            return False
        if any(is_under(workdir, path) for workdir in workdirs):
            return True
        return path.split("/")[1].casefold() in TOP_LEVEL_DIRS

    for cmd in commands:
        program = posixpath.basename(cmd.argv[0]) if cmd.argv else ""
        if program in ROOT_READERS and any(
            word.startswith("/*") or (word.startswith("/") and _norm(word) == "/")
            for word in cmd.argv[1:]
        ):
            return True
        for text in cmd.words + cmd.code:
            if CODE_ROOT_RE.search(text):
                return True
            for piece in PIECE_SPLIT_RE.split(text):
                climbs = ".." in piece.split("/")
                if piece.startswith("/"):
                    if is_outside(_norm(piece)):
                        return True
                elif climbs:
                    if cmd.cwd is None or piece.startswith("$"):
                        return True
                    if not is_under_any(_norm(posixpath.join(cmd.cwd, piece)), workdirs):
                        return True
    return False
