"""Read the shell commands of an agent log without running them.

`walk` splits one command line into simple commands and follows the current
directory through them. The three questions the runner asks about a command
(which skill files it read, which helpers it ran, whether it named a path
outside the agent's folder) are all answered from that one walk, so they
cannot disagree about where a relative path points.

This is a reader for the shapes agents write, not a shell. No list of shapes
is ever complete, so the default is to say so: a command that touches the
skills and is not understood is reported as `skill-unknown` or
`helper-unknown`, and the log gets looked at. It does not weigh `&&` and `||`,
and it cannot see a path that a program builds at run time.
"""

import posixpath
import re
import shlex
from fnmatch import fnmatchcase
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
# "~" is also an operator in awk and in model formulas, so it counts only as a
# word of the shell or at the start of a quoted path in a program.
HOME_WORD_RE = re.compile(r"(?:^|[=:<>])~(?:/|$)|\$\{?HOME\b")
HOME_CODE_RE = re.compile(
    r"[\"']~/|\$\{?HOME\b|expanduser|Path\.home|environ[^\n]{0,6}[\"']HOME[\"']"
)
PIECE_SPLIT_RE = re.compile(r"[\s\"'`=:,;()<>|&\[\]{}+]+")

SKILL_MD_RE = re.compile(r"(?:^|[\s/\"'=])([A-Za-z0-9_-]+)/SKILL\.md")
SKILL_HELPER_RE = re.compile(r"(?:^|/)skills/([^/\s\"']+)/scripts/analyze\.py$")
SKILL_MENTION_RE = re.compile(r"skills/([A-Za-z0-9_-]+)")
SKILLS_HINT_RE = re.compile(r"\.claude\b|\bskills\b|SKILL")
HELPER_HINT_RE = re.compile(r"\.claude\b|\bskills\b|\banalyze\.py\b")
# Folders whose recursive search reaches a SKILL.md.
SKILL_FOLDER_RE = re.compile(r"/\.claude(?:/skills(?:/[^/]+)?)?$")
# A line of a search result: "<path>/SKILL.md:12:text".
SHOWN_SKILL_RE = re.compile(r"(?:^|/)SKILL\.md[:-](?!.*no such file)", re.IGNORECASE | re.MULTILINE)
UNKNOWN_WORD_RE = re.compile(r"\$(?:\{|[A-Za-z_])")
# These name a file without showing what is in it.
NOT_READERS = frozenset(
    "ls find test [ [[ echo printf stat wc du rm mkdir touch chmod cd pushd popd "
    "for while until read case export declare local readonly set unset true false "
    "done fi esac which type seq sleep exit return basename dirname realpath".split()
)
SEARCHERS = frozenset("grep egrep fgrep rg ag".split())
# The first operand of these is a program or a pattern, not a path.
PATTERN_PROGRAMS = SEARCHERS | frozenset("sed gsed awk gawk mawk perl".split())
SEARCH_VALUE_FLAGS = ("-A", "-B", "-C", "-m", "-g", "-t")
# Programs that take a script's path without running the script.
NOT_RUNNERS = NOT_READERS | PATTERN_PROGRAMS | frozenset(
    "cat head tail less more bat nl tac sort uniq cut tr tee cp mv ln diff cmp file "
    "md5 md5sum shasum sha256sum tar git open strings xxd od".split()
)
SHELLS = ("bash", "sh", "zsh")
CODE_FILES_RE = re.compile(r"\b(?:r?glob|walk)\b")
CODE_OPENS_RE = re.compile(r"\bopen\(|\bread_text\b")
CODE_RUNS_RE = re.compile(
    r"\b(?:subprocess|os\.system|os\.popen|runpy|importlib|exec\(|(?:import|from)\s+analyze\b)"
)

PYTHON_CMD_RE = re.compile(r"^python(?:3(?:\.\d+)?)?$")
PYTHON_VALUE_FLAGS = ("-W", "-X", "-Q")
PYTHON_RUNNER_MODULES = ("cProfile", "profile", "pdb", "trace", "coverage", "runpy")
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
UV_VALUE_FLAGS = ("--with", "--python", "-p")
LOOP_RE = re.compile(r"^(?:(?:do|then|else|\{|!|time)\s+)*(?:(for|while|until|select)|(done))\b")
MAX_BRACE_WORDS = 256
MAX_LOOP_VALUES = 64
MAX_COMMANDS = 5000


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
        elif argv[:2] == ["uv", "run"]:
            del argv[:2]
            while argv and argv[0].startswith("-"):
                if argv.pop(0) in UV_VALUE_FLAGS and argv:
                    argv.pop(0)
            if argv and argv[0].endswith(".py"):
                argv.insert(0, "python3")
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
        self._run_ops(_scan(text))

    def _run_ops(self, ops):
        stack = []
        i = 0
        while i < len(ops):
            op = ops[i]
            i += 1
            if op[0] == "open":
                stack.append(self._save())
            elif op[0] == "close":
                if stack:
                    self._restore(stack.pop())
            elif op[0] == "sub":
                self.run_in_subshell(op[1])
            else:
                argv = self._simple(op[1], op[2])
                if argv[:1] == ["for"] and len(argv) > 1:
                    end = self._loop_end(ops, i)
                    self._for(argv, ops[i:end])
                    i = end

    @staticmethod
    def _loop_end(ops, start):
        depth = 1
        for i in range(start, len(ops)):
            match = LOOP_RE.match(ops[i][1]) if ops[i][0] == "cmd" else None
            if match:
                depth += 1 if match.group(1) else -1
                if depth == 0:
                    return i
        return len(ops)

    def _for(self, argv, body):
        """Run a loop body once for each value, as the shell does."""
        name = argv[1]
        values = argv[3:] if argv[2:3] == ["in"] else []
        too_many = len(values) > MAX_LOOP_VALUES or len(self.commands) > MAX_COMMANDS
        if not values or too_many:
            self.variables.pop(name, None)  # stays "$name", which is not resolved
            self._run_ops(body)
            return
        for value in values:
            self.variables[name] = value
            self._run_ops(body)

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
        elif name == "read":
            for word in argv[1:]:
                self.variables.pop(word, None)
        elif name in ("cd", "pushd"):
            self._cd(argv[1:])
        elif name == "popd":
            self._cd(["-"])
        elif name == "eval":
            self.run(" ".join(argv[1:]))
        elif name in SHELLS:
            for flag, script in zip(argv[1:], argv[2:]):
                if re.fullmatch(r"-[a-z]*c", flag):
                    self.run_in_subshell(script)
                    break
            else:
                if all(word.startswith("-") for word in argv[1:]):
                    for body in bodies:
                        self.run_in_subshell(body)
        return argv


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


def _program(cmd):
    return posixpath.basename(cmd.argv[0]) if cmd.argv else ""


def _pattern_index(argv):
    """Index in argv of the pattern or program that sed, awk or grep is given."""
    program = posixpath.basename(argv[0]) if argv else ""
    if program not in PATTERN_PROGRAMS:
        return None
    takes_value = SEARCH_VALUE_FLAGS if program in SEARCHERS else ()
    if program.endswith("awk"):
        takes_value = ("-F", "-v")
    idx = 1
    while idx < len(argv):
        word = argv[idx]
        if word in ("-e", "--regexp", "--expression"):
            return idx + 1 if idx + 1 < len(argv) else None
        if word in ("-f", "--file"):
            return None
        if word in takes_value:
            idx += 2
        elif word.startswith("-") or not word:  # also the '' of BSD "sed -i ''"
            idx += 1
        else:
            return idx
    return None


def _operands(cmd):
    """(words that may be paths, pattern of sed, awk or grep or None)."""
    idx = _pattern_index(cmd.argv)
    if idx is None:
        return cmd.words, None
    idx += len(cmd.words) - len(cmd.argv)
    return cmd.words[:idx] + cmd.words[idx + 1 :], cmd.words[idx]


def _search_folders(cmd):
    """The paths a grep-like command is told to search."""
    argv = cmd.argv
    skip = {0, _pattern_index(argv)}
    skip |= {i + 1 for i, word in enumerate(argv) if word in SEARCH_VALUE_FLAGS}
    folders = [
        word
        for i, word in enumerate(argv)
        if i not in skip and word and not word.startswith("-") and not set(word) & set("<>")
    ]
    recursive = any(re.fullmatch(r"-[A-Za-z]*[rR][A-Za-z]*|--recursive", w) for w in argv[1:])
    # rg without a path may be reading a pipe; its output is looked at instead.
    if not folders and recursive and _program(cmd) not in ("rg", "ag"):
        folders = ["."]
    return folders


def search_shows_skills(commands, result_text):
    """True when a search among the commands printed lines of a SKILL.md."""
    return any(_program(cmd) in SEARCHERS for cmd in commands) and bool(
        SHOWN_SKILL_RE.search(result_text)
    )


def written_script(content, cwd):
    """A command that stands for writing a script file, for the two questions below."""
    return [Command([], ["cat"], cwd, [content])]


def _in_skills(path):
    return "/.claude/skills/" in f"{path}/"


def _skill_of(path, library):
    """The library skill whose folder holds path, or None."""
    names = [name for name in SKILL_MENTION_RE.findall(path) if name in library]
    return names[-1] if names else None


def skill_reads(command, commands, library, cwd):
    """Names of library skills whose SKILL.md the commands read.

    cwd is the directory the command line started in.
    """
    found = set()
    touches_skills = bool(SKILLS_HINT_RE.search(command)) or (
        cwd is not None and "/.claude/" in f"{cwd}/"
    )
    # "find ... | xargs cat": the reader gets its files from another command.
    fed_by_xargs = any(
        posixpath.basename(word) == "xargs" for cmd in commands for word in cmd.words[:1]
    )
    for cmd in commands:
        program = _program(cmd)
        if program in NOT_READERS or not program:
            hands_over = fed_by_xargs or "-exec" in cmd.words or "-execdir" in cmd.words
            if program in ("find", "ls") and hands_over and touches_skills:
                found.add(SKILL_UNKNOWN)
            continue

        is_python = bool(PYTHON_CMD_RE.fullmatch(program))
        for word in _operands(cmd)[0]:
            if _is_text(word):
                continue
            for piece in re.split(r"[=:<>,]", word):
                name = _skill_file(piece, cmd.cwd, library)
                if name:
                    found.add(name)
                elif is_python or not touches_skills:
                    continue  # an argument of a script is not a file shown
                elif UNKNOWN_WORD_RE.search(piece):
                    found.add(SKILL_UNKNOWN)
        if program in SEARCHERS and touches_skills:
            for folder in _search_folders(cmd):
                full = _norm(posixpath.join(cmd.cwd or "/", folder))
                if SKILL_FOLDER_RE.search(full):
                    found.add(SKILL_UNKNOWN)

        for text in _texts(cmd):
            named = {name for name in SKILL_MD_RE.findall(text) if name in library}
            if named:
                found |= named
            elif "SKILL.md" in text or (
                SKILLS_HINT_RE.search(text)
                and CODE_FILES_RE.search(text)
                and CODE_OPENS_RE.search(text)
            ):
                found.add(SKILL_UNKNOWN)
    return found


def _skill_file(piece, cwd, library):
    """Skill whose SKILL.md piece names, SKILL_UNKNOWN, or None for another file."""
    base = posixpath.basename(piece)
    if not base or not fnmatchcase("SKILL.md", base):
        return None
    parent = posixpath.basename(posixpath.dirname(piece))
    if parent in library:
        return parent
    folder = posixpath.dirname(piece)
    if _unresolved(folder) or (cwd is None and not piece.startswith("/")):
        # "cat */*" outside the skills is not a sign of anything.
        exact = base == "SKILL.md" or "skills" in folder
        return SKILL_UNKNOWN if exact or (cwd and _in_skills(cwd)) else None
    parent = posixpath.basename(_norm(posixpath.join(cwd or "/", folder)))
    return parent if parent in library else None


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
            if module in PYTHON_RUNNER_MODULES:
                return next((w for w in argv[idx + 2 :] if w.endswith(".py")), None)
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


def _helper_name(script, cwd, library, hinted):
    """Skill name, HELPER_UNKNOWN, or None when script is not a skill's helper.

    hinted says that the command line mentions the skills or a helper, so a
    script that cannot be resolved may well be one.
    """
    folder, base = posixpath.split(script)
    if UNKNOWN_WORD_RE.search(base):
        return HELPER_UNKNOWN if hinted else None
    if not fnmatchcase("analyze.py", base):
        return None
    script = posixpath.join(folder, "analyze.py")
    match = SKILL_HELPER_RE.search(_norm(script))
    if match and match.group(1) in library:
        return match.group(1)
    if _unresolved(folder) or (cwd is None and not script.startswith("/")):
        return HELPER_UNKNOWN
    full = _norm(posixpath.join(cwd or "/", script))
    match = SKILL_HELPER_RE.search(full)
    if match and match.group(1) in library:
        return match.group(1)
    # An agent may name its own script analyze.py; only the skills' layout counts.
    return HELPER_UNKNOWN if full.endswith("/scripts/analyze.py") else None


def helper_runs(command, commands, library, cwd):
    """Names of skills whose helper the commands ran.

    cwd is the directory the command line started in.
    """
    found = set()
    in_skills = cwd is not None and _in_skills(cwd)
    hinted = in_skills or bool(HELPER_HINT_RE.search(command))
    for cmd in commands:
        program = _program(cmd)
        script = _python_script(cmd.argv)
        if script:
            found.add(_helper_name(script, cmd.cwd, library, hinted))
        elif (
            program
            and not PYTHON_CMD_RE.fullmatch(program)
            and program not in NOT_RUNNERS
            and program not in SHELLS
            and any(word.endswith("scripts/analyze.py") for word in cmd.argv)
        ):
            found.add(HELPER_UNKNOWN)  # some other way to start it

        for text in _texts(cmd):
            if "analyze" in command and CODE_RUNS_RE.search(text):
                named = {m for m in SKILL_MENTION_RE.findall(text) if m in library}
                if not named:
                    named = {_skill_of(word, library) for word in cmd.words} - {None}
                if not named and cmd.cwd is not None and _skill_of(cmd.cwd, library):
                    named = {_skill_of(cmd.cwd, library)}
                if named:
                    found |= named
                elif in_skills or SKILLS_HINT_RE.search(command) or "scripts" in text:
                    found.add(HELPER_UNKNOWN)
        if program not in SHELLS:
            # A shell script written to a file may be run later.
            for body in cmd.code:
                if "analyze.py" in body and helper_runs(
                    body, walk(body, cmd.cwd)[0], library, cmd.cwd
                ) - {None}:
                    found.add(HELPER_UNKNOWN)
    return found - {None}


def leaves_workdir(commands, workdirs, outside_roots):
    """True when the commands name a path outside the agent's folder.

    workdirs are the spellings of the agent's folder. outside_roots (the home
    directory, the parent of the folder, the run folder) count whatever they
    are called; any other absolute path counts when it starts with a known
    top-level directory. Programs, /dev and the sandbox's temporary folder do
    not count.
    """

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

    def names_outside(text, cwd):
        for piece in PIECE_SPLIT_RE.split(text):
            if piece.startswith("/"):
                if is_outside(_norm(piece)):
                    return True
            elif ".." in piece.split("/"):
                if cwd is None or piece.startswith("$"):
                    return True
                if not is_under_any(_norm(posixpath.join(cwd, piece)), workdirs):
                    return True
        return False

    for cmd in commands:
        program = _program(cmd)
        if program == "cd" and len(cmd.argv) == 1:  # goes to the home directory
            return True
        words, pattern = _operands(cmd)
        if program in ROOT_READERS and any(
            word.startswith("/*") or (word.startswith("/") and _norm(word) == "/")
            for word in words
        ):
            return True
        texts = words + cmd.code
        if pattern is not None:
            # An awk program can still open a file, by a quoted name.
            texts = texts + [f'"{name}"' for name in re.findall(r'"([^"]*)"', pattern)]
        for text in texts:
            is_code = _is_text(text) or text in cmd.code
            if (HOME_CODE_RE if is_code else HOME_WORD_RE).search(text):
                return True
            if CODE_ROOT_RE.search(text) or names_outside(text, cmd.cwd):
                return True
    return False
