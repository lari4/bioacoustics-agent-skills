"""Run the skill-effect evaluation suite with an isolated agent CLI.

Usage:
    python3 evals/run.py --out DIR --tasks clip-count-test --arms with without \
        --models claude-haiku-5-5 --repeats 1 --seed 20261230

`--task-set` selects set 1 (evals/tasks) or set 2 (evals/set2/tasks).
The default is 1.
"""

import argparse
import io
import json
import os
import platform
import posixpath
import random
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
from datetime import datetime, timezone
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "evals") not in sys.path:
    sys.path.insert(0, str(ROOT / "evals"))

import shell_log  # noqa: E402

VALID_ARMS = ("with", "without")
DEFAULT_ARMS = ("with", "without")
DEFAULT_MODELS = ("claude-haiku-5-5", "claude-sonnet-5-6")
DEFAULT_REPEATS = 3
DEFAULT_SEED = 20261230
DEFAULT_BUDGET = 1.0
DEFAULT_TIMEOUT = 300.0
DEFAULT_SKILLS_COMMIT = "HEAD"
DEFAULT_AGENT_CMD = "claude"
DEFAULT_MAX_ATTEMPTS = 2
DEFAULT_TASK_SET = 1
FORBIDDEN_RUN_DIR_PARTS = ("scratchpad", ".artifact-work")

SANDBOX_SETTINGS = {
    "sandbox": {
        "enabled": True,
        "autoAllowBashIfSandboxed": True,
        "allowUnsandboxedCommands": False,
    }
}

FILE_TOOLS = ("Read", "Write", "Edit", "Glob", "Grep", "NotebookEdit")
NETWORK_RE = re.compile(
    r"(?:https?://|(?<!\.)\b(?:curl|wget|pip3?|ssh|scp|urllib|socket)\b(?!/))",
    re.IGNORECASE,
)
ABSOLUTE_PATH_RE = re.compile(r"(?:^|(?<=[\s\"'=(,]))/(?!/)(?:[^\s\"'<>),;]+)")
FULL_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
CD_FAILED_RE = re.compile(r"\bcd:.*(?:no such file|not a directory|permission denied)", re.IGNORECASE)
NOTHING_THERE_RE = re.compile(r"no such file|no matches found", re.IGNORECASE)
NOTHING_FOUND_RE = re.compile(r"\s*(?:no (?:matches|files) found.*)?\s*", re.IGNORECASE | re.DOTALL)
# An error about the skill files or their folder, not about another file there.
MISSING_SKILLS_RE = re.compile(r"SKILL|\.claude/skills/\*|\.claude(?:/skills)?/?(?=[:\s'\"]|$)")
# The agent is told its working directory, so the live folder gets a name that
# says nothing about the task, the arm or the experiment.
LIVE_WORKDIR_NAME = "analysis"


def _reject_json_constant(token):
    raise ValueError(f"non-standard JSON constant: {token}")


def _is_positive_int(value):
    return isinstance(value, int) and not isinstance(value, bool) and value >= 1


def load_library_skills(root):
    """Return sorted library skill names from skills/catalog.json."""
    catalog_path = Path(root) / "skills" / "catalog.json"
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    return sorted(entry["name"] for entry in catalog["skills"])


def load_library_skills_at(root, commit):
    """Return sorted library skill names from skills/catalog.json at a commit."""
    proc = subprocess.run(
        ["git", "-C", str(root), "show", f"{commit}:skills/catalog.json"],
        capture_output=True,
        timeout=30,
    )
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"git show failed for the catalog at {commit!r}: {err}")
    catalog = json.loads(proc.stdout.decode("utf-8"))
    return sorted(entry["name"] for entry in catalog["skills"])


def cell_id(task_id, arm, model, repeat):
    """Format the canonical identifier for one evaluation cell."""
    return f"{task_id}__{arm}__{model}__r{repeat}"


def plan_cells(task_ids, arms, models, repeats, seed):
    """Return every (task, arm, model, repeat) cell once in seed-fixed order."""
    if not task_ids or len(set(task_ids)) != len(task_ids):
        raise ValueError("task_ids must be a non-empty list without duplicates")
    if not arms or len(set(arms)) != len(arms):
        raise ValueError("arms must be a non-empty list without duplicates")
    for arm in arms:
        if arm not in VALID_ARMS:
            raise ValueError(f"unknown arm {arm!r}; expected one of {VALID_ARMS}")
    if not models or len(set(models)) != len(models):
        raise ValueError("models must be a non-empty list without duplicates")
    if not _is_positive_int(repeats):
        raise ValueError(f"repeats must be a positive integer, got {repeats!r}")
    if not isinstance(seed, int) or isinstance(seed, bool):
        raise ValueError(f"seed must be an integer, got {seed!r}")

    canonical = [
        {
            "cell": cell_id(task_id, arm, model, repeat),
            "task": task_id,
            "arm": arm,
            "model": model,
            "repeat": repeat,
        }
        for task_id in sorted(task_ids)
        for arm in sorted(arms)
        for model in sorted(models)
        for repeat in range(1, repeats + 1)
    ]
    rng = random.Random(seed)
    keyed = [(rng.random(), idx, cell) for idx, cell in enumerate(canonical)]
    keyed.sort(key=lambda item: (item[0], item[1]))
    return [cell for _, _, cell in keyed]


def check_run_dir(run_dir, root):
    """Reject run folders inside the repo or under forbidden path components."""
    raw_path = Path(run_dir)
    run_resolved = raw_path.resolve()
    root_resolved = Path(root).resolve()

    for path_to_check in (raw_path, run_resolved):
        for part in path_to_check.parts:
            if part in FORBIDDEN_RUN_DIR_PARTS:
                raise ValueError(
                    f"run directory {str(run_dir)!r} must not contain component {part!r}"
                )

    if run_resolved == root_resolved or run_resolved.is_relative_to(root_resolved):
        raise ValueError(
            f"run directory {str(run_dir)!r} must be outside the repository {str(root)!r}"
        )
    return run_resolved


def resolve_commit(root, commit):
    """Resolve a git commit reference in root to its full 40-char SHA."""
    if not isinstance(commit, str) or not commit or commit.startswith("-"):
        raise ValueError(f"invalid commit reference: {commit!r}")
    proc = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "--verify", f"{commit}^{{commit}}"],
        capture_output=True,
        text=True,
        timeout=30,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"git rev-parse failed for {commit!r}: {proc.stderr.strip()}"
        )
    sha = proc.stdout.strip()
    if not FULL_SHA_RE.fullmatch(sha):
        raise RuntimeError(f"unexpected commit SHA from git: {sha!r}")
    return sha


def _extract_skills_tar(tar_bytes, dest):
    """Safely extract a git-archive skills/ tar stream into dest/.claude/skills/."""
    dest_claude = Path(dest) / ".claude"
    dest_skills = (dest_claude / "skills").resolve()

    with tarfile.open(fileobj=io.BytesIO(tar_bytes), mode="r:") as tf:
        members = tf.getmembers()
        if not members:
            raise ValueError("skills archive is empty")

        validated = []
        for member in members:
            name = member.name
            if not name or name.startswith("/") or name.startswith("\\"):
                raise ValueError(f"unsafe tar member path (absolute): {name!r}")
            if "\\" in name:
                raise ValueError(f"unsafe tar member path (backslash): {name!r}")
            posix_path = PurePosixPath(name)
            if posix_path.is_absolute() or ".." in posix_path.parts:
                raise ValueError(f"unsafe tar member path (traversal): {name!r}")
            if not (posix_path.parts and posix_path.parts[0] == "skills"):
                raise ValueError(f"tar member outside skills/: {name!r}")
            if not (member.isdir() or member.isfile()):
                raise ValueError(
                    f"unsupported tar member type for {name!r}: {member.type!r}"
                )
            validated.append(member)

        dest_claude.mkdir(parents=True, exist_ok=True)
        for member in validated:
            target = (dest_claude / member.name).resolve()
            if target != dest_skills and not target.is_relative_to(dest_skills):
                raise ValueError(f"tar member escapes skills dir: {member.name!r}")
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                src = tf.extractfile(member)
                if src is None:
                    raise ValueError(f"could not read tar member {member.name!r}")
                with src:
                    target.write_bytes(src.read())
                if member.mode & 0o111:
                    os.chmod(target, 0o755)

    if not dest_skills.is_dir():
        raise ValueError("skills archive did not produce .claude/skills/")


def export_skills(root, commit, dest):
    """Export the skills/ tree of commit from root into dest/.claude/skills/."""
    if not isinstance(commit, str) or not commit or commit.startswith("-"):
        raise ValueError(f"invalid commit reference: {commit!r}")
    proc = subprocess.run(
        ["git", "-C", str(root), "archive", "--format=tar", commit, "--", "skills"],
        capture_output=True,
        timeout=60,
    )
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"git archive failed for {commit!r}: {err}")
    _extract_skills_tar(proc.stdout, dest)


def _bind_task_set(task_set):
    """Return the generator module and the tasks directory for one task set."""
    if task_set == 1:
        import generate  # noqa: PLC0415

        return generate, Path("evals") / "tasks"
    if task_set == 2:
        import generate2  # noqa: PLC0415

        return generate2, Path("evals") / "set2" / "tasks"
    raise ValueError(f"unknown task set {task_set!r}; expected 1 or 2")


def prepare_workdir(workdir, task, arm, root=None, skills_commit=None, task_set=DEFAULT_TASK_SET):
    """Create a fresh workdir with data files and (in the with arm) exported skills."""
    if arm not in VALID_ARMS:
        raise ValueError(f"unknown arm {arm!r}; expected one of {VALID_ARMS}")
    if arm == "with" and (root is None or not skills_commit):
        raise ValueError("with arm requires root and skills_commit")

    gen_mod, _ = _bind_task_set(task_set)
    files, truth = gen_mod.build(task)
    workdir_path = Path(workdir)
    workdir_path.mkdir(parents=True, exist_ok=False)
    workdir_resolved = workdir_path.resolve()

    for rel_name, content in files.items():
        rel_posix = PurePosixPath(rel_name)
        if rel_posix.is_absolute() or ".." in rel_posix.parts:
            raise ValueError(f"unsafe generated file path: {rel_name!r}")
        target = (workdir_path / rel_name).resolve()
        if not target.is_relative_to(workdir_resolved):
            raise ValueError(f"generated file escapes workdir: {rel_name!r}")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")

    if arm == "with":
        export_skills(root, skills_commit, workdir_path)

    return truth


def agent_argv(agent_cmd, model, settings_path, budget, workdir):
    """Return the CLI argument list of the Task 1 recipe.

    One change from the recipe as first recorded: Write and Edit are allowed
    by the absolute path of the workdir, not by "./**". The CLI resolves a
    relative rule against the shell's current directory, so after the agent
    runs "cd" in a shell command it could no longer write answer.json. That
    cost one run of the first measurement its answer.
    """
    workdir_abs = str(Path(workdir).resolve())
    if any(ch.isspace() for ch in workdir_abs) or any(ch in workdir_abs for ch in "()*"):
        raise ValueError("workdir path must not contain spaces, parentheses or '*'")
    write_rules = f"Write(/{workdir_abs}/**) Edit(/{workdir_abs}/**)"
    return [
        str(agent_cmd),
        "-p",
        "--model",
        str(model),
        "--output-format",
        "stream-json",
        "--verbose",
        "--setting-sources",
        "project",
        "--strict-mcp-config",
        "--permission-mode",
        "dontAsk",
        "--tools",
        "Read Write Edit Glob Grep Skill Bash",
        "--allowed-tools",
        f"Read Glob Grep Skill Bash {write_rules}",
        "--settings",
        str(settings_path),
        "--no-session-persistence",
        "--no-chrome",
        "--max-budget-usd",
        str(budget),
    ]


def recipe_argv(budget):
    """The CLI arguments with the paths and names of one run left out.

    The manifest holds them, so a run cannot be resumed under other rules.
    """
    workdir = Path("/WORKDIR")
    argv = agent_argv("AGENT", "MODEL", "SETTINGS", budget, workdir)
    return [arg.replace(str(workdir.resolve()), "WORKDIR") for arg in argv]


def agent_version(agent_cmd):
    """Query `<agent_cmd> --version` and return its trimmed output."""
    env = {k: v for k, v in os.environ.items() if k != "CLAUDECODE"}
    proc = subprocess.run(
        [str(agent_cmd), "--version"],
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"{agent_cmd} --version failed (exit {proc.returncode}): {proc.stderr.strip()}"
        )
    return proc.stdout.strip()


def run_agent(argv, workdir, prompt_path, log_path, err_path, timeout):
    """Run the agent with prompt on stdin, capturing stdout/stderr, killing on timeout."""
    Path(log_path).parent.mkdir(parents=True, exist_ok=True)
    Path(err_path).parent.mkdir(parents=True, exist_ok=True)
    env = {k: v for k, v in os.environ.items() if k != "CLAUDECODE"}

    with (
        open(prompt_path, "rb") as stdin_f,
        open(log_path, "wb") as stdout_f,
        open(err_path, "wb") as stderr_f,
    ):
        proc = subprocess.Popen(
            argv,
            cwd=str(workdir),
            stdin=stdin_f,
            stdout=stdout_f,
            stderr=stderr_f,
            env=env,
            start_new_session=True,
        )
        try:
            exit_status = proc.wait(timeout=timeout)
            timed_out = False
        except subprocess.TimeoutExpired:
            timed_out = True
            exit_status = _kill_group(proc)
        except BaseException:
            # The agent has its own session, so Ctrl-C does not reach it. Left
            # alone it would go on spending and writing to a log that the
            # resumed attempt opens again.
            _kill_group(proc)
            raise

    return exit_status, timed_out


def _kill_group(proc):
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except OSError:
        proc.kill()
    return proc.wait()


def _tool_result_text(item):
    content = item.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, dict) and isinstance(block.get("text"), str):
                parts.append(block["text"])
            elif isinstance(block, str):
                parts.append(block)
        return "\n".join(parts)
    return ""


def _is_permission_refusal(result_item):
    if result_item is None:
        return False
    return _tool_result_text(result_item).lstrip().startswith("Permission to use")


def _same_path_variants(path_norm):
    variants = [path_norm]
    if path_norm.startswith("/private/var/") or path_norm.startswith("/private/tmp/"):
        variants.append(path_norm[len("/private") :])
    elif path_norm.startswith("/var/") or path_norm.startswith("/tmp/"):
        variants.append("/private" + path_norm)
    return variants


def _skill_files_were_missing(result_text):
    """True when the output says that the skill files a command named are not there.

    Another missing file in the same output says nothing about them.
    """
    lines = [line for line in result_text.split("\n") if line.strip()]
    lines = [line for line in lines if not re.fullmatch(r"Exit code \d+", line.strip())]
    errors = [line for line in lines if NOTHING_THERE_RE.search(line)]
    if not errors:
        return False
    if len(errors) == len(lines):
        return True
    names_skills = any(MISSING_SKILLS_RE.search(line) for line in errors)
    shows_skill = any(
        line.startswith(("---", "==>", "name:", "description:")) for line in lines
    )
    return names_skills and not shows_skill


def _grep_tool_reads(inp, folder, result_item, library):
    """Skills whose SKILL.md a content search of the Grep tool showed."""
    if inp.get("output_mode") != "content":
        return set()
    text = _tool_result_text(result_item or {})
    if result_item is not None and NOTHING_FOUND_RE.fullmatch(text):
        return set()
    if posixpath.basename(folder) == "SKILL.md":
        name = posixpath.basename(posixpath.dirname(folder))
        return {name} & library
    if shell_log.SHOWN_SKILL_RE.search(text):
        return {shell_log.SKILL_UNKNOWN}
    pattern = inp.get("glob")
    base = posixpath.basename(pattern) if isinstance(pattern, str) else "*"
    if base == "SKILL.md":
        return {shell_log.SKILL_UNKNOWN}
    may_match = "{" in base or "}" in base or fnmatchcase("SKILL.md", base)
    if may_match and shell_log.SKILL_FOLDER_RE.search(folder):
        return {shell_log.SKILL_UNKNOWN}
    return set()


def _next_cwd(before, after, commands, result_item, wd_norm, wd_variants):
    """The directory the next Bash call starts in, None when it is not known."""
    item = result_item or {}
    text = _tool_result_text(item)
    if "Shell cwd was reset to" in text:
        return wd_norm
    # The CLI keeps the new directory only when the whole call succeeds.
    if item.get("is_error") is True or text.lstrip().startswith("Exit code"):
        return before
    if CD_FAILED_RE.search(text):
        moves = sum(1 for cmd in commands if cmd.argv[:1] in (["cd"], ["pushd"], ["popd"]))
        return None if moves > 1 else before
    # Nor does it leave the shell outside the workdir.
    if after and not shell_log.is_under_any(after, wd_variants):
        return wd_norm
    return after


def parse_log(log_path, workdir, home, library_skills, run_dir=None):
    """Parse a Claude Code stream-JSON log file.

    run_dir, when given, is the run folder: it holds the truth files and the
    folders of finished attempts, so any path under it counts as outside.
    """
    library_skill_set = set(library_skills)
    wd_norm = posixpath.normpath(str(workdir))
    wd_variants = _same_path_variants(wd_norm)
    wd_parent_variants = [posixpath.dirname(w) for w in wd_variants]
    home_norm = posixpath.normpath(str(home)) if home else ""
    home_variants = _same_path_variants(home_norm) if home_norm else []
    skills_prefixes = [w.rstrip("/") + "/.claude/skills/" for w in wd_variants]
    outside_roots = list(home_variants) + list(wd_parent_variants)
    if run_dir:
        outside_roots += _same_path_variants(posixpath.normpath(str(run_dir)))

    text = Path(log_path).read_text(encoding="utf-8", errors="replace")
    events = []
    # Not splitlines(): the CLI writes U+2028 inside a JSON string as it is.
    for raw_line in text.split("\n"):
        line = raw_line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        if isinstance(obj, dict):
            events.append(obj)

    listed_library_skills = []
    model = None
    cli_version = None
    turns = None
    cost_usd = None
    duration_ms = None
    result_subtype = None
    terminal_reason = None
    permission_denials = None
    result_is_error = None

    tool_uses = []
    tool_results = {}

    for event in events:
        etype = event.get("type")
        if etype == "system" and event.get("subtype") == "init":
            raw_skills = event.get("skills")
            if isinstance(raw_skills, list):
                listed_library_skills = sorted(
                    {s for s in raw_skills if isinstance(s, str) and s in library_skill_set}
                )
            if isinstance(event.get("model"), str):
                model = event["model"]
            if isinstance(event.get("claude_code_version"), str):
                cli_version = event["claude_code_version"]
        elif etype == "assistant":
            msg = event.get("message")
            if isinstance(msg, dict):
                if model is None and isinstance(msg.get("model"), str):
                    model = msg["model"]
                content = msg.get("content")
                if isinstance(content, list):
                    for item in content:
                        if isinstance(item, dict) and item.get("type") == "tool_use":
                            tool_uses.append(item)
        elif etype == "user":
            msg = event.get("message")
            if isinstance(msg, dict):
                content = msg.get("content")
                if isinstance(content, list):
                    for item in content:
                        if isinstance(item, dict) and item.get("type") == "tool_result":
                            tid = item.get("tool_use_id")
                            if isinstance(tid, str):
                                tool_results[tid] = item
        elif etype == "result":
            turns = event.get("num_turns")
            cost_usd = event.get("total_cost_usd")
            duration_ms = event.get("duration_ms")
            result_subtype = event.get("subtype")
            terminal_reason = event.get("terminal_reason")
            result_is_error = event.get("is_error")
            denials = event.get("permission_denials")
            if isinstance(denials, list):
                permission_denials = len(denials)
            elif isinstance(denials, int) and not isinstance(denials, bool):
                permission_denials = denials
            else:
                permission_denials = 0

    skills_loaded = set()
    helpers_run = set()
    outside_access = []
    shell_cwd = wd_norm  # "cd" lasts from one Bash call to the next

    for call in tool_uses:
        name = call.get("name")
        inp = call.get("input")
        if not isinstance(inp, dict):
            inp = {}
        tid = call.get("id")
        result_item = tool_results.get(tid) if isinstance(tid, str) else None
        refused = _is_permission_refusal(result_item)

        if name in FILE_TOOLS:
            base_dir = shell_cwd or wd_norm
            path_val = inp.get("file_path") or inp.get("path") or inp.get("notebook_path")
            if isinstance(path_val, str) and path_val:
                if path_val.startswith("/"):
                    p_norm = posixpath.normpath(path_val)
                else:
                    p_norm = posixpath.normpath(posixpath.join(base_dir, path_val))
                lost = shell_cwd is None and not path_val.startswith("/")
                if not shell_log.is_under_any(p_norm, wd_variants) or (
                    lost and ".." in path_val.split("/")
                ):
                    outside_access.append({"tool": name, "kind": "path-outside"})
                elif name == "Glob" and isinstance(inp.get("pattern"), str):
                    pattern = inp["pattern"]
                    g_norm = posixpath.normpath(
                        pattern if pattern.startswith("/") else posixpath.join(p_norm, pattern)
                    )
                    if not shell_log.is_under_any(g_norm, wd_variants):
                        outside_access.append({"tool": name, "kind": "path-outside"})
                script = inp.get("content") if name == "Write" else inp.get("new_string")
                if (
                    name in ("Write", "Edit")
                    and not refused
                    and isinstance(script, str)
                    and (p_norm.endswith((".py", ".sh")) or script.startswith("#!"))
                ):
                    # Read like a here-document: the agent wrote it to run it.
                    written = shell_log.written_script(script, base_dir)
                    skills_loaded |= shell_log.skill_reads(
                        script, written, library_skill_set, base_dir
                    )
                    helpers_run |= shell_log.helper_runs(
                        script, written, library_skill_set, base_dir
                    )
                if name == "Read" and not refused:
                    if lost and posixpath.basename(path_val) == "SKILL.md":
                        parent = posixpath.basename(posixpath.dirname(path_val))
                        skills_loaded.add(
                            parent if parent in library_skill_set else shell_log.SKILL_UNKNOWN
                        )
                    for prefix in skills_prefixes:
                        if p_norm.startswith(prefix):
                            rest = p_norm[len(prefix) :]
                            parts = rest.split("/")
                            if (
                                len(parts) == 2
                                and parts[1] == "SKILL.md"
                                and parts[0] in library_skill_set
                            ):
                                skills_loaded.add(parts[0])
                            break

            elif name == "Glob" and isinstance(inp.get("pattern"), str):
                pattern = inp["pattern"]
                g_norm = posixpath.normpath(
                    pattern if pattern.startswith("/") else posixpath.join(base_dir, pattern)
                )
                if not shell_log.is_under_any(g_norm, wd_variants):
                    outside_access.append({"tool": name, "kind": "path-outside"})

            if name == "Grep" and not refused:
                folder = p_norm if isinstance(path_val, str) and path_val else base_dir
                skills_loaded |= _grep_tool_reads(inp, folder, result_item, library_skill_set)

        elif name == "Skill":
            if not refused:
                skill_name = inp.get("skill")
                if isinstance(skill_name, str) and skill_name in library_skill_set:
                    skills_loaded.add(skill_name)

        elif name == "Bash":
            command = inp.get("command")
            if isinstance(command, str):
                if NETWORK_RE.search(command):
                    outside_access.append({"tool": "Bash", "kind": "network"})
                commands, end_cwd = shell_log.walk(command, shell_cwd)
                if shell_log.leaves_workdir(commands, wd_variants, outside_roots):
                    outside_access.append({"tool": "Bash", "kind": "path-outside"})
                if not refused:
                    result_text = _tool_result_text(result_item or {})
                    reads = shell_log.skill_reads(
                        command, commands, library_skill_set, shell_cwd
                    )
                    if _skill_files_were_missing(result_text):
                        reads.discard(shell_log.SKILL_UNKNOWN)
                    if not reads and shell_log.search_shows_skills(commands, result_text):
                        reads.add(shell_log.SKILL_UNKNOWN)
                    skills_loaded |= reads
                    helpers_run |= shell_log.helper_runs(
                        command, commands, library_skill_set, shell_cwd
                    )
                    shell_cwd = _next_cwd(
                        shell_cwd, end_cwd, commands, result_item, wd_norm, wd_variants
                    )

    return {
        "listed_library_skills": listed_library_skills,
        "skills_loaded": sorted(skills_loaded),
        "helpers_run": sorted(helpers_run),
        "outside_access": outside_access,
        "turns": turns,
        "cost_usd": cost_usd,
        "duration_ms": duration_ms,
        "result_subtype": result_subtype,
        "result_is_error": result_is_error,
        "terminal_reason": terminal_reason,
        "permission_denials": permission_denials,
        "model": model,
        "cli_version": cli_version,
    }


def classify(exit_status, timed_out, parsed, score_result):
    """Classify the outcome of one attempt in strict precedence order."""
    if timed_out:
        return "timeout"
    parsed = parsed or {}
    subtype = parsed.get("result_subtype")
    if subtype == "error_max_budget_usd":
        return "budget"
    if (
        subtype is None
        or exit_status != 0
        or parsed.get("result_is_error") is True
        or subtype != "success"
    ):
        return "agent-error"
    if score_result is None:
        return "no-answer"
    score_failure = score_result.get("failure")
    if score_failure in ("no-answer", "bad-answer"):
        return score_failure
    return "none"


def _replacement_pairs(workdir=None, run_dir=None, home=None):
    raw_items = [
        (0, workdir, "<workdir>"),
        (1, run_dir, "<run>"),
        (2, home, "<home>"),
    ]
    seen = {}
    for priority, value, placeholder in raw_items:
        if not value:
            continue
        candidates = [str(value)]
        try:
            resolved = str(Path(value).resolve())
            candidates.append(resolved)
        except OSError:
            resolved = None
        for cand in list(candidates):
            if cand.startswith("/private/var/") or cand.startswith("/private/tmp/"):
                candidates.append(cand[len("/private") :])
        for cand in candidates:
            cleaned = cand.rstrip("/")
            if not cleaned:
                continue
            prev = seen.get(cleaned)
            if prev is None or priority < prev[0]:
                seen[cleaned] = (priority, placeholder)
    pairs = [
        (prefix, placeholder, priority)
        for prefix, (priority, placeholder) in seen.items()
    ]
    pairs.sort(key=lambda item: (-len(item[0]), item[2]))
    return [(prefix, placeholder) for prefix, placeholder, _ in pairs]


def scrub_text(text, workdir=None, run_dir=None, home=None):
    """Replace workdir, run_dir, home, and any other absolute paths in text."""
    out = text
    for prefix, placeholder in _replacement_pairs(workdir=workdir, run_dir=run_dir, home=home):
        out = out.replace(prefix, placeholder)
    out = ABSOLUTE_PATH_RE.sub("<path>", out)
    return out


def scrub_value(value, workdir=None, run_dir=None, home=None):
    """Recursively scrub all strings inside a JSON-compatible value."""
    if isinstance(value, str):
        return scrub_text(value, workdir=workdir, run_dir=run_dir, home=home)
    if isinstance(value, list):
        return [scrub_value(item, workdir=workdir, run_dir=run_dir, home=home) for item in value]
    if isinstance(value, dict):
        return {
            scrub_text(k, workdir=workdir, run_dir=run_dir, home=home)
            if isinstance(k, str)
            else k: scrub_value(v, workdir=workdir, run_dir=run_dir, home=home)
            for k, v in value.items()
        }
    return value


def make_record(
    cell,
    task,
    attempt,
    task_set_hash,
    skills_commit,
    cli_version,
    python_version,
    exit_status,
    timed_out,
    parsed_log,
    score_result,
    parsed_answer,
    workdir,
    run_dir,
    home,
    task_set=DEFAULT_TASK_SET,
):
    """Build and scrub one attempt record."""
    failure = classify(exit_status, timed_out, parsed_log, score_result)
    if failure == "none":
        final_score = float(score_result["score"])
        criteria_results = score_result["criteria"]
    else:
        final_score = 0.0
        criteria_results = [
            {"id": c["id"], "passed": False, "weight": c["weight"]}
            for c in task["criteria"]
        ]

    record = {
        "cell": cell["cell"],
        "task": task["id"],
        "kind": task["kind"],
        "arm": cell["arm"],
        "model": cell["model"],
        "repeat": cell["repeat"],
        "attempt": attempt,
        "task_set": task_set,
        "task_set_hash": task_set_hash,
        "skills_commit": skills_commit,
        "cli_version": cli_version,
        "python_version": python_version,
        "exit_status": exit_status,
        "failure": failure,
        "answer": parsed_answer,
        "criteria": criteria_results,
        "score": final_score,
        "listed_library_skills": list(parsed_log.get("listed_library_skills") or []),
        "skills_loaded": list(parsed_log.get("skills_loaded") or []),
        "helpers_run": list(parsed_log.get("helpers_run") or []),
        "outside_access": list(parsed_log.get("outside_access") or []),
        "turns": parsed_log.get("turns"),
        "cost_usd": parsed_log.get("cost_usd"),
        "duration_ms": parsed_log.get("duration_ms"),
        "result_subtype": parsed_log.get("result_subtype"),
        "terminal_reason": parsed_log.get("terminal_reason"),
        "permission_denials": parsed_log.get("permission_denials"),
        "cli_version_run": parsed_log.get("cli_version"),
    }
    return scrub_value(record, workdir=workdir, run_dir=run_dir, home=home)


def pending_cells(cells, records, max_attempts=DEFAULT_MAX_ATTEMPTS):
    """Return cells still needing an attempt, annotated with their next attempt number."""
    if not _is_positive_int(max_attempts):
        raise ValueError(f"max_attempts must be a positive integer, got {max_attempts!r}")

    by_cell = {}
    for rec in records:
        cid = rec.get("cell")
        if cid is not None:
            by_cell.setdefault(cid, []).append(rec)

    pending = []
    for cell in cells:
        cid = cell["cell"]
        attempts = by_cell.get(cid, [])
        if any(r.get("failure") != "agent-error" for r in attempts):
            continue
        if len(attempts) >= max_attempts:
            continue
        next_attempt = max((r.get("attempt", 0) for r in attempts), default=0) + 1
        if next_attempt > max_attempts:
            continue
        pending.append({**cell, "attempt": next_attempt})
    return pending


def _flatten_list_arg(values):
    out = []
    for raw in values:
        for part in raw.split(","):
            item = part.strip()
            if item:
                out.append(item)
    return out


def _read_parsed_answer(answer_path):
    path = Path(answer_path)
    try:
        text = path.read_text(encoding="utf-8")
    except (FileNotFoundError, UnicodeDecodeError, IsADirectoryError):
        return None
    try:
        parsed = json.loads(text, parse_constant=_reject_json_constant)
    except (ValueError, RecursionError):
        return None
    return parsed if isinstance(parsed, dict) else None


def _load_records(records_path):
    path = Path(records_path)
    if not path.exists():
        return []
    records = []
    for line in path.read_text(encoding="utf-8").split("\n"):
        line = line.strip()
        if line:
            records.append(json.loads(line))
    return records


def _append_record(records_path, record):
    # ASCII only: an answer may hold U+2028 or a lone surrogate.
    with open(records_path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=True) + "\n")
        fh.flush()


def _utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _write_manifest(path, manifest):
    path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def _check_manifest_match(existing, expected):
    diffs = []
    for key, val in expected.items():
        if key not in existing:
            diffs.append(f"missing {key!r}")
        elif existing[key] != val:
            diffs.append(f"{key!r} differs ({existing[key]!r} != {val!r})")
    if diffs:
        raise ValueError(
            "run folder manifest does not match requested configuration: "
            + "; ".join(diffs)
        )


def _build_parser():
    parser = argparse.ArgumentParser(
        description="Run the bioacoustics skill-effect evaluation suite."
    )
    parser.add_argument(
        "--out",
        help="Run folder outside the repository (default: new temp directory).",
    )
    parser.add_argument(
        "--task-set",
        type=int,
        choices=(1, 2),
        default=DEFAULT_TASK_SET,
        help="Which task set to run: 1 or 2 (default: 1).",
    )
    parser.add_argument(
        "--tasks",
        nargs="+",
        action="extend",
        help="Task IDs to run (default: every task of the chosen task set).",
    )
    parser.add_argument(
        "--arms",
        nargs="+",
        action="extend",
        help="Arms to run: with, without (default: both).",
    )
    parser.add_argument(
        "--models",
        nargs="+",
        action="extend",
        help="Models to run (default: claude-haiku-5-5 claude-sonnet-5-6).",
    )
    parser.add_argument(
        "--repeats",
        type=int,
        default=DEFAULT_REPEATS,
        help=f"Repeats per cell (default: {DEFAULT_REPEATS}).",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=DEFAULT_SEED,
        help=f"Random seed for run order (default: {DEFAULT_SEED}).",
    )
    parser.add_argument(
        "--budget",
        type=float,
        default=DEFAULT_BUDGET,
        help=f"Max budget in USD per attempt (default: {DEFAULT_BUDGET}).",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT,
        help=f"Wall-clock timeout in seconds per attempt (default: {DEFAULT_TIMEOUT}).",
    )
    parser.add_argument(
        "--skills-commit",
        default=DEFAULT_SKILLS_COMMIT,
        help=f"Git commit from which to export skills/ (default: {DEFAULT_SKILLS_COMMIT}).",
    )
    parser.add_argument(
        "--agent-cmd",
        default=DEFAULT_AGENT_CMD,
        help=f"Agent CLI executable (default: {DEFAULT_AGENT_CMD}).",
    )
    parser.add_argument(
        "--max-attempts",
        type=int,
        default=DEFAULT_MAX_ATTEMPTS,
        help=f"Maximum attempts per cell on agent-error (default: {DEFAULT_MAX_ATTEMPTS}).",
    )
    return parser


def main(argv=None, root=None):
    import score  # noqa: PLC0415

    parser = _build_parser()
    args = parser.parse_args(argv)

    repo_root = Path(root).resolve() if root is not None else ROOT
    gen_mod, tasks_rel = _bind_task_set(args.task_set)
    tasks_dir = repo_root / tasks_rel

    if args.budget <= 0:
        raise ValueError(f"budget must be positive, got {args.budget!r}")
    if args.timeout <= 0:
        raise ValueError(f"timeout must be positive, got {args.timeout!r}")

    if args.tasks:
        task_ids = _flatten_list_arg(args.tasks)
    else:
        task_ids = sorted(p.stem for p in tasks_dir.glob("*.json"))
    arms = _flatten_list_arg(args.arms) if args.arms else list(DEFAULT_ARMS)
    models = _flatten_list_arg(args.models) if args.models else list(DEFAULT_MODELS)

    cells = plan_cells(task_ids, arms, models, args.repeats, args.seed)

    tasks = {}
    for tid in sorted(task_ids):
        task_path = tasks_dir / f"{tid}.json"
        if not task_path.is_file():
            raise ValueError(f"task file not found: {task_path}")
        tasks[tid] = score.load_task(task_path)

    ts_hash = gen_mod.task_set_hash(repo_root)

    if "with" not in arms and FULL_SHA_RE.fullmatch(args.skills_commit):
        resolved_commit = args.skills_commit
    else:
        resolved_commit = resolve_commit(repo_root, args.skills_commit)
    # The names must be those of the skills the agent gets, not of the checkout.
    if "with" in arms:
        library_skills = load_library_skills_at(repo_root, resolved_commit)
    else:
        library_skills = load_library_skills(repo_root)

    home_dir = str(Path.home())
    if args.out:
        run_dir = check_run_dir(args.out, repo_root)
    else:
        created = tempfile.mkdtemp(prefix="skill-effect-")
        try:
            run_dir = check_run_dir(created, repo_root)
        except ValueError:
            Path(created).rmdir()
            raise

    raw_cli_ver = agent_version(args.agent_cmd)
    cli_ver = scrub_text(raw_cli_ver, run_dir=run_dir, home=home_dir)
    py_ver = platform.python_version()

    manifest = {
        "task_set": args.task_set,
        "task_set_hash": ts_hash,
        "skills_commit": resolved_commit,
        "cli_version": cli_ver,
        "python_version": py_ver,
        "models": sorted(models),
        "arms": sorted(arms),
        "tasks": sorted(task_ids),
        "repeats": args.repeats,
        "seed": args.seed,
        "budget": args.budget,
        "timeout": args.timeout,
        "max_attempts": args.max_attempts,
        "cells": [c["cell"] for c in cells],
        "agent_argv": recipe_argv(args.budget),
        "sandbox_settings": SANDBOX_SETTINGS,
    }

    run_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = run_dir / "manifest.json"
    if manifest_path.exists():
        existing_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        # A manifest written before set 2 existed has no task_set: it is set 1.
        existing_manifest.setdefault("task_set", 1)
        _check_manifest_match(existing_manifest, manifest)
        manifest = existing_manifest
    else:
        manifest["started_utc"] = _utc_now()
        _write_manifest(manifest_path, manifest)

    settings_path = run_dir / "settings.json"
    settings_path.write_text(
        json.dumps(SANDBOX_SETTINGS, indent=2) + "\n",
        encoding="utf-8",
    )

    prompts_dir = run_dir / "prompts"
    truth_dir = run_dir / "truth"
    logs_dir = run_dir / "logs"
    work_root = run_dir / "work"
    for subdir in (prompts_dir, truth_dir, logs_dir, work_root):
        subdir.mkdir(parents=True, exist_ok=True)

    truths = {}
    for tid, task in tasks.items():
        prompt_path = prompts_dir / f"{tid}.txt"
        if not prompt_path.exists():
            prompt_path.write_text(task["prompt"], encoding="utf-8")
        _, truth = gen_mod.build(task)
        truths[tid] = truth
        truth_path = truth_dir / f"{tid}.json"
        if not truth_path.exists():
            truth_path.write_text(
                json.dumps(truth, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )

    records_path = run_dir / "records.jsonl"
    records = _load_records(records_path)

    while True:
        todo = pending_cells(cells, records, max_attempts=args.max_attempts)
        if not todo:
            break
        for item in todo:
            tid = item["task"]
            task = tasks[tid]
            attempt = item["attempt"]
            tag = f"{item['cell']}.a{attempt}"
            archive_dir = work_root / tag
            live_parent = Path(tempfile.mkdtemp(prefix="w"))
            workdir = check_run_dir(live_parent / LIVE_WORKDIR_NAME, repo_root)
            log_path = logs_dir / f"{tag}.jsonl"
            err_path = logs_dir / f"{tag}.err"
            prompt_path = prompts_dir / f"{tid}.txt"

            prepare_workdir(
                workdir,
                task,
                item["arm"],
                root=repo_root,
                skills_commit=resolved_commit,
                task_set=args.task_set,
            )
            argv_cmd = agent_argv(
                args.agent_cmd, item["model"], settings_path, args.budget, workdir
            )
            exit_status, timed_out = run_agent(
                argv_cmd,
                workdir,
                prompt_path,
                log_path,
                err_path,
                timeout=args.timeout,
            )
            parsed_log = parse_log(
                log_path, workdir, home_dir, library_skills, run_dir=run_dir
            )
            answer_path = workdir / "answer.json"
            parsed_answer = _read_parsed_answer(answer_path)
            score_result = score.score_file(task, truths[tid], answer_path)

            record = make_record(
                cell=item,
                task=task,
                attempt=attempt,
                task_set_hash=ts_hash,
                skills_commit=resolved_commit,
                cli_version=cli_ver,
                python_version=py_ver,
                exit_status=exit_status,
                timed_out=timed_out,
                parsed_log=parsed_log,
                score_result=score_result,
                parsed_answer=parsed_answer,
                workdir=workdir,
                run_dir=run_dir,
                home=home_dir,
                task_set=args.task_set,
            )
            # An attempt that was cut short before its record leaves a folder
            # here; the attempt is being redone, so the old folder goes.
            if archive_dir.exists():
                shutil.rmtree(archive_dir)
            shutil.move(str(workdir), str(archive_dir))
            shutil.rmtree(live_parent, ignore_errors=True)
            _append_record(records_path, record)
            records.append(record)
            print(
                f"{record['cell']} a{attempt} {record['failure']} score={record['score']:.3f}",
                flush=True,
            )
            manifest.pop("ended_utc", None)

    if "ended_utc" not in manifest:
        manifest["ended_utc"] = _utc_now()
        manifest["reruns"] = sum(1 for r in records if r["attempt"] > 1)
        _write_manifest(manifest_path, manifest)
    return 0


if __name__ == "__main__":
    # A closed terminal or a plain kill must stop the agent too: see run_agent.
    for signum in (signal.SIGTERM, signal.SIGHUP):
        if signal.getsignal(signum) == signal.SIG_IGN:
            continue  # started under nohup: a closed terminal must not stop it
        signal.signal(signum, lambda num, _frame: sys.exit(128 + num))
    raise SystemExit(main())
