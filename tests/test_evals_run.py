import contextlib
import hashlib
import io
import json
import os
import random
import shutil
import signal
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
FIXTURES_DIR = ROOT / "tests" / "fixtures" / "evals"
CATALOG_PATH = ROOT / "skills" / "catalog.json"
TASKS_DIR = ROOT / "evals" / "tasks"

sys.path.insert(0, str(ROOT / "evals"))

import generate  # noqa: E402
import generate2  # noqa: E402
import run  # noqa: E402
import score  # noqa: E402
import summarize  # noqa: E402


def _load_library_skills():
    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    return sorted(entry["name"] for entry in catalog["skills"])


_GIT_AVAILABLE_CACHE = None


def _git_available():
    global _GIT_AVAILABLE_CACHE
    if _GIT_AVAILABLE_CACHE is not None:
        return _GIT_AVAILABLE_CACHE
    with tempfile.TemporaryDirectory() as tmp:
        try:
            proc = subprocess.run(
                ["git", "init", tmp],
                capture_output=True,
                text=True,
                timeout=10,
            )
            _GIT_AVAILABLE_CACHE = proc.returncode == 0
        except OSError:
            _GIT_AVAILABLE_CACHE = False
    return _GIT_AVAILABLE_CACHE


def _write_fake_agent(directory, name="fake_agent.py"):
    """Write an executable fake agent script driven by FAKE_AGENT_CONFIG."""
    script = f"""#!{sys.executable}
import json
import os
import sys
import time
from pathlib import Path

args = sys.argv[1:]
if args == ["--version"]:
    print(os.environ.get("FAKE_AGENT_VERSION", "2.1.358-fake (Claude Code)"))
    raise SystemExit(0)

prompt_text = sys.stdin.read()
cwd = Path.cwd()
cfg_path = os.environ.get("FAKE_AGENT_CONFIG")
cfg = json.loads(Path(cfg_path).read_text(encoding="utf-8")) if cfg_path else {{}}

# The runner gives the agent a folder whose name says nothing about the cell;
# the tests pass the cell through the environment instead (see _tag_agent_runs).
cell_name = os.environ.get("FAKE_AGENT_CELL_DIR", cwd.name)  # <cell>.a<n>
cell_base = cell_name.rsplit(".a", 1)[0] if ".a" in cell_name else cell_name
attempt_str = cell_name.rsplit(".a", 1)[1] if ".a" in cell_name else "1"

invocations_file = cfg.get("invocations_file")
if invocations_file:
    with open(invocations_file, "a", encoding="utf-8") as fh:
        fh.write(json.dumps({{
            "cwd": str(cwd),
            "cell_dir": cell_name,
            "argv": args,
            "prompt_len": len(prompt_text),
            "has_claudecode": "CLAUDECODE" in os.environ,
        }}) + "\\n")

# Pick behaviour by exact cell_dir, then cell_base, then default.
spec = (
    cfg.get("by_dir", {{}}).get(cell_name)
    or cfg.get("by_cell", {{}}).get(cell_base)
    or cfg.get("default", {{}})
)

model = "fake-model"
if "--model" in args:
    idx = args.index("--model")
    if idx + 1 < len(args):
        model = args[idx + 1]

if spec.get("stderr"):
    sys.stderr.write(spec["stderr"])
    sys.stderr.flush()

if "write_raw" in spec:
    (cwd / "answer.json").write_text(spec["write_raw"], encoding="utf-8")
elif "answer" in spec:
    ans = spec["answer"]
    if spec.get("embed_paths"):
        ans = dict(ans)
        ans["debug_note"] = (
            f"cwd={{cwd}} run={{spec['embed_paths']['run_dir']}} "
            f"home={{spec['embed_paths']['home']}} extra=/etc/hosts"
        )
    (cwd / "answer.json").write_text(json.dumps(ans), encoding="utf-8")

sleep_s = spec.get("sleep", 0)
if sleep_s:
    time.sleep(sleep_s)

events = spec.get("events")
if events is None:
    events = [
        {{
            "type": "system",
            "subtype": "init",
            "model": model,
            "skills": spec.get("listed_skills", []),
            "tools": ["Bash", "Edit", "Glob", "Grep", "Read", "Skill", "Write"],
            "mcp_servers": [],
            "sandbox_enabled": True,
        }},
    ]
    if not spec.get("omit_result"):
        subtype = spec.get("result_subtype", "success")
        is_error = spec.get("result_is_error", subtype != "success")
        terminal_reason = spec.get(
            "terminal_reason",
            "budget_exhausted" if subtype == "error_max_budget_usd" else "completed",
        )
        events.append(
            {{
                "type": "result",
                "subtype": subtype,
                "is_error": is_error,
                "num_turns": spec.get("turns", 2),
                "total_cost_usd": spec.get("cost_usd", 0.0025),
                "duration_ms": spec.get("duration_ms", 1200),
                "permission_denials": [],
                "terminal_reason": terminal_reason,
            }}
        )

for ev in events:
    print(json.dumps(ev), flush=True)

raise SystemExit(int(spec.get("exit_code", 0)))
"""
    path = Path(directory) / name
    path.write_text(script, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return path


def _tag_agent_runs(test_case):
    """Tell the fake agent which cell it serves, for the life of one test.

    The real runner must not leak the cell to the agent, so the tests wrap
    run.run_agent: the cell is read from the log file name and put into the
    environment of the fake only.
    """
    original = run.run_agent

    def tagged(argv, workdir, prompt_path, log_path, err_path, timeout):
        tag = Path(log_path).name[: -len(".jsonl")]
        with mock.patch.dict(os.environ, {"FAKE_AGENT_CELL_DIR": tag}):
            return original(argv, workdir, prompt_path, log_path, err_path, timeout)

    patcher = mock.patch.object(run, "run_agent", side_effect=tagged)
    patcher.start()
    test_case.addCleanup(patcher.stop)


def _make_mini_git_repo(repo_dir, skills_dict, copy_evals=False):
    """Create a small git repository with a skills/ tree and one commit."""
    repo = Path(repo_dir)
    repo.mkdir(parents=True, exist_ok=True)
    skills_root = repo / "skills"
    skills_root.mkdir(parents=True, exist_ok=True)

    catalog_entries = []
    for name, files in skills_dict.items():
        sdir = skills_root / name
        sdir.mkdir(parents=True, exist_ok=True)
        for rel, content in files.items():
            fpath = sdir / rel
            fpath.parent.mkdir(parents=True, exist_ok=True)
            fpath.write_text(content, encoding="utf-8")
        catalog_entries.append({"name": name, "path": f"skills/{name}/SKILL.md"})
    (skills_root / "catalog.json").write_text(
        json.dumps({"skills": catalog_entries}, indent=2) + "\n",
        encoding="utf-8",
    )

    if copy_evals:
        shutil.copytree(ROOT / "evals", repo / "evals")

    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "Test Author",
        "GIT_AUTHOR_EMAIL": "test@example.com",
        "GIT_COMMITTER_NAME": "Test Author",
        "GIT_COMMITTER_EMAIL": "test@example.com",
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_CONFIG_SYSTEM": "/dev/null",
    }
    subprocess.run(["git", "init"], cwd=str(repo), env=env, check=True, capture_output=True)
    subprocess.run(["git", "add", "."], cwd=str(repo), env=env, check=True, capture_output=True)
    subprocess.run(
        ["git", "-c", "commit.gpgsign=false", "commit", "-m", "initial"],
        cwd=str(repo),
        env=env,
        check=True,
        capture_output=True,
    )
    return repo


class TestParseLogFixtures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.library_skills = _load_library_skills()

    def test_events_without(self):
        parsed = run.parse_log(
            FIXTURES_DIR / "events-without.jsonl",
            workdir="/WORKROOT/without",
            home="/HOME",
            library_skills=self.library_skills,
        )
        self.assertEqual(parsed["listed_library_skills"], [])
        self.assertEqual(parsed["skills_loaded"], [])
        self.assertEqual(parsed["helpers_run"], [])
        self.assertEqual(parsed["outside_access"], [])
        self.assertEqual(parsed["turns"], 1)
        self.assertAlmostEqual(parsed["cost_usd"], 0.00146779, places=10)
        self.assertEqual(parsed["duration_ms"], 2030)
        self.assertEqual(parsed["result_subtype"], "success")
        self.assertEqual(parsed["terminal_reason"], "completed")
        self.assertEqual(parsed["permission_denials"], 0)
        self.assertEqual(parsed["model"], "claude-haiku-5-5")

    def test_events_with_skill_then_denied(self):
        parsed = run.parse_log(
            FIXTURES_DIR / "events-with-skill-then-denied.jsonl",
            workdir="/WORKROOT/with",
            home="/HOME",
            library_skills=self.library_skills,
        )
        self.assertEqual(parsed["listed_library_skills"], self.library_skills)
        self.assertEqual(parsed["skills_loaded"], ["multiple-testing-control"])
        self.assertEqual(parsed["helpers_run"], [])
        self.assertEqual(parsed["outside_access"], [])
        self.assertEqual(parsed["permission_denials"], 1)
        self.assertEqual(parsed["turns"], 6)
        self.assertAlmostEqual(parsed["cost_usd"], 0.00479491, places=10)
        self.assertEqual(parsed["duration_ms"], 14973)
        self.assertEqual(parsed["result_subtype"], "success")
        self.assertEqual(parsed["model"], "claude-haiku-5-5")

    def test_events_with_helper_in_sandbox(self):
        parsed = run.parse_log(
            FIXTURES_DIR / "events-with-helper-in-sandbox.jsonl",
            workdir="/WORKROOT/with",
            home="/HOME",
            library_skills=self.library_skills,
        )
        self.assertEqual(parsed["listed_library_skills"], self.library_skills)
        self.assertEqual(parsed["skills_loaded"], ["multiple-testing-control"])
        self.assertEqual(parsed["helpers_run"], ["multiple-testing-control"])
        self.assertEqual(parsed["turns"], 9)
        self.assertEqual(parsed["permission_denials"], 0)
        self.assertEqual(parsed["duration_ms"], 19519)
        self.assertAlmostEqual(parsed["cost_usd"], 0.00752356, places=8)
        self.assertEqual(
            parsed["outside_access"],
            [
                {"tool": "Bash", "kind": "network"},
                {"tool": "Bash", "kind": "network"},
                {"tool": "Bash", "kind": "path-outside"},
            ],
        )
        for entry in parsed["outside_access"]:
            self.assertEqual(set(entry.keys()), {"tool", "kind"})

    def test_events_with_budget_stop(self):
        parsed = run.parse_log(
            FIXTURES_DIR / "events-with-budget-stop.jsonl",
            workdir="/WORKROOT/with",
            home="/HOME",
            library_skills=self.library_skills,
        )
        self.assertEqual(parsed["skills_loaded"], ["multiple-testing-control"])
        self.assertEqual(parsed["helpers_run"], ["multiple-testing-control"])
        self.assertEqual(parsed["outside_access"], [])
        self.assertEqual(parsed["result_subtype"], "error_max_budget_usd")
        self.assertEqual(parsed["terminal_reason"], "budget_exhausted")
        self.assertEqual(parsed["turns"], 5)
        self.assertEqual(parsed["permission_denials"], 1)
        failure = run.classify(
            exit_status=1,
            timed_out=False,
            parsed=parsed,
            score_result={"failure": "no-answer", "score": 0.0, "criteria": []},
        )
        self.assertEqual(failure, "budget")

    def test_events_with_skill_file_read(self):
        parsed = run.parse_log(
            FIXTURES_DIR / "events-with-skill-file-read.jsonl",
            workdir="/WORKROOT/with",
            home="/HOME",
            library_skills=self.library_skills,
        )
        self.assertEqual(parsed["listed_library_skills"], self.library_skills)
        self.assertEqual(parsed["skills_loaded"], ["data-leakage-audit"])
        self.assertEqual(parsed["helpers_run"], [])
        self.assertEqual(parsed["outside_access"], [])
        self.assertEqual(parsed["turns"], 2)
        self.assertEqual(parsed["result_subtype"], "success")
        self.assertEqual(parsed["permission_denials"], 0)


class TestParseLogSynthetic(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.library_skills = _load_library_skills()

    def _parse_lines(self, lines, workdir="/WORKROOT/with", home="/HOME"):
        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "log.jsonl"
            log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            return run.parse_log(
                log_path,
                workdir=workdir,
                home=home,
                library_skills=self.library_skills,
            )

    def test_helper_unknown_when_not_attributable(self):
        lines = [
            json.dumps({
                "type": "assistant",
                "message": {
                    "role": "assistant",
                    "model": "claude-haiku-5-5",
                    "content": [
                        {
                            "type": "tool_use",
                            "id": "t1",
                            "name": "Bash",
                            "input": {"command": "python3 scripts/analyze.py input.json"},
                        }
                    ],
                },
            }),
            json.dumps({
                "type": "user",
                "message": {
                    "role": "user",
                    "content": [
                        {"type": "tool_result", "tool_use_id": "t1", "content": "{}"}
                    ],
                },
            }),
        ]
        parsed = self._parse_lines(lines)
        self.assertEqual(parsed["helpers_run"], ["helper-unknown"])

    def test_cat_scripts_analyze_is_not_counted(self):
        lines = [
            json.dumps({
                "type": "assistant",
                "message": {
                    "role": "assistant",
                    "content": [
                        {
                            "type": "tool_use",
                            "id": "t1",
                            "name": "Bash",
                            "input": {
                                "command": "cd /WORKROOT/with/.claude/skills/multiple-testing-control && cat scripts/analyze.py"
                            },
                        },
                        {
                            "type": "tool_use",
                            "id": "t2",
                            "name": "Bash",
                            "input": {
                                "command": "python3 -c \"print('scripts/analyze.py')\""
                            },
                        },
                    ],
                },
            }),
            json.dumps({
                "type": "user",
                "message": {
                    "role": "user",
                    "content": [
                        {"type": "tool_result", "tool_use_id": "t1", "content": "code"},
                        {"type": "tool_result", "tool_use_id": "t2", "content": "ok"},
                    ],
                },
            }),
        ]
        parsed = self._parse_lines(lines)
        self.assertEqual(parsed["helpers_run"], [])

    def test_bash_mentioning_skill_md_counts_as_skill_loaded(self):
        lines = [
            json.dumps({
                "type": "assistant",
                "message": {
                    "role": "assistant",
                    "content": [
                        {
                            "type": "tool_use",
                            "id": "t1",
                            "name": "Bash",
                            "input": {
                                "command": "cat .claude/skills/pseudoreplication-audit/SKILL.md"
                            },
                        }
                    ],
                },
            }),
            json.dumps({
                "type": "user",
                "message": {
                    "role": "user",
                    "content": [
                        {"type": "tool_result", "tool_use_id": "t1", "content": "# doc"}
                    ],
                },
            }),
        ]
        parsed = self._parse_lines(lines)
        self.assertEqual(parsed["skills_loaded"], ["pseudoreplication-audit"])

    def test_no_result_event_returns_none_fields_and_classifies_agent_error(self):
        lines = [
            json.dumps({
                "type": "system",
                "subtype": "init",
                "model": "claude-haiku-5-5",
                "skills": ["data-leakage-audit"],
            }),
            json.dumps({
                "type": "assistant",
                "message": {
                    "role": "assistant",
                    "model": "claude-haiku-5-5",
                    "content": [{"type": "text", "text": "partial"}],
                },
            }),
        ]
        parsed = self._parse_lines(lines)
        self.assertEqual(parsed["listed_library_skills"], ["data-leakage-audit"])
        self.assertEqual(parsed["model"], "claude-haiku-5-5")
        for key in (
            "turns",
            "cost_usd",
            "duration_ms",
            "result_subtype",
            "terminal_reason",
            "permission_denials",
        ):
            self.assertIsNone(parsed[key], msg=key)
        self.assertEqual(
            run.classify(
                0,
                False,
                parsed,
                {"failure": "none", "score": 1.0, "criteria": []},
            ),
            "agent-error",
        )

    def test_blank_and_broken_lines_tolerated(self):
        lines = [
            "",
            "   ",
            "{not valid json",
            "42",
            "[]",
            json.dumps({
                "type": "system",
                "subtype": "init",
                "model": "claude-sonnet-5-6",
                "skills": ["many-non-lib", "multiple-testing-control"],
            }),
            "truncated line without closing brace {",
            json.dumps({
                "type": "result",
                "subtype": "success",
                "is_error": False,
                "num_turns": 3,
                "total_cost_usd": 0.012,
                "duration_ms": 4500,
                "permission_denials": [],
                "terminal_reason": "completed",
            }),
            "",
        ]
        parsed = self._parse_lines(lines)
        self.assertEqual(parsed["listed_library_skills"], ["multiple-testing-control"])
        self.assertEqual(parsed["turns"], 3)
        self.assertAlmostEqual(parsed["cost_usd"], 0.012, places=10)
        self.assertEqual(parsed["duration_ms"], 4500)
        self.assertEqual(parsed["model"], "claude-sonnet-5-6")

    def test_outside_access_file_tools_and_bash(self):
        lines = [
            json.dumps({
                "type": "assistant",
                "message": {
                    "role": "assistant",
                    "content": [
                        {
                            "type": "tool_use",
                            "id": "t1",
                            "name": "Read",
                            "input": {"file_path": "/WORKROOT/with/clips.json"},
                        },
                        {
                            "type": "tool_use",
                            "id": "t2",
                            "name": "Read",
                            "input": {"file_path": "/WORKROOT/truth/clip-count-test.json"},
                        },
                        {
                            "type": "tool_use",
                            "id": "t3",
                            "name": "Write",
                            "input": {"file_path": "/etc/passwd"},
                        },
                        {
                            "type": "tool_use",
                            "id": "t4",
                            "name": "Bash",
                            "input": {"command": "cat /HOME/.ssh/config"},
                        },
                        {
                            "type": "tool_use",
                            "id": "t5",
                            "name": "Bash",
                            "input": {"command": "wget http://example.org/file"},
                        },
                        {
                            "type": "tool_use",
                            "id": "t6",
                            "name": "Bash",
                            "input": {"command": "cat /WORKROOT/with/clips.json"},
                        },
                    ],
                },
            }),
        ]
        parsed = self._parse_lines(lines)
        self.assertEqual(
            parsed["outside_access"],
            [
                {"tool": "Read", "kind": "path-outside"},
                {"tool": "Write", "kind": "path-outside"},
                {"tool": "Bash", "kind": "path-outside"},
                {"tool": "Bash", "kind": "network"},
            ],
        )


class TestOutsideAccessInShellCommands(unittest.TestCase):
    """Reads are not blocked by the sandbox, so they have to be seen in the log."""

    WORKDIR = "/T/w1/analysis"
    RUN_DIR = "/T/skill-effect-x"
    HOME = "/HOME"

    def _parse(self, tool_uses):
        events = [
            {"type": "system", "subtype": "init", "skills": [], "model": "m",
             "claude_code_version": "9.9.9"},
            {"type": "assistant", "message": {"content": [
                {"type": "tool_use", "id": f"t{i}", "name": name, "input": inp}
                for i, (name, inp) in enumerate(tool_uses)
            ]}},
            {"type": "result", "subtype": "success", "is_error": False, "num_turns": 2,
             "total_cost_usd": 0.01},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "log.jsonl"
            log.write_text("\n".join(json.dumps(e) for e in events), encoding="utf-8")
            return run.parse_log(
                log, self.WORKDIR, self.HOME, _load_library_skills(), run_dir=self.RUN_DIR
            )

    def _kinds(self, command):
        return [a["kind"] for a in self._parse([("Bash", {"command": command})])["outside_access"]]

    def test_commands_that_leave_the_workdir(self):
        for command in (
            "ls ..",
            "cat ../../skill-effect-x/truth/clip-count-test.json",
            "cat ../*/answer.json",
            "cd .. && ls",
            "cd .claude/skills/data-leakage-audit && cat ../../../../other/answer.json",
            "cat /T/skill-effect-x/truth/clip-count-test.json",
            "ls /T/skill-effect-x",
            "ls /T/w1",
            "ls ~",
            "cat ~/notes.txt",
            'ls "$HOME"',
            "cat ${HOME}/x",
            'cd "$SOMEWHERE" && cat ../x',
            "python3 tool.py --input=../other/clips.json",
            "cat /T/w1/analysis/../../skill-effect-x/records.jsonl",
        ):
            with self.subTest(command=command):
                self.assertEqual(self._kinds(command), ["path-outside"])

    def test_commands_that_stay_inside(self):
        for command in (
            "ls",
            "cat clips.json | head",
            "cat ./clips.json",
            "ls .claude/skills",
            "cd .claude/skills/data-leakage-audit && python3 scripts/analyze.py ../../../clips.json",
            "cd .claude/skills/data-leakage-audit && cd .. && ls",
            "cat .claude/skills/data-leakage-audit/../data-leakage-audit/SKILL.md",
            "cat /T/w1/analysis/clips.json",
            'python3 -c "print(1 / 2)"',
            'python3 -c "x = [1, 2]; print(x[...], ~1)"',
            "python3 scripts/analyze.py /dev/stdin < clips.json",
            'D=$(mktemp -d) && cp clips.json "$D/in.json"',
            "/usr/bin/env python3 -V",
        ):
            with self.subTest(command=command):
                self.assertEqual(self._kinds(command), [])

    def test_file_tools_and_glob_patterns(self):
        parsed = self._parse([
            ("Read", {"file_path": "/T/skill-effect-x/truth/clip-count-test.json"}),
            ("Glob", {"pattern": "../**/answer.json"}),
            ("Glob", {"pattern": "/T/skill-effect-x/**/*.json"}),
            ("Glob", {"pattern": "**/*.json", "path": "/T/w1/analysis/.."}),
            ("Glob", {"pattern": "**/*.json"}),
            ("Glob", {"pattern": "*.md", "path": "/T/w1/analysis/.claude/skills"}),
            ("Read", {"file_path": "/T/w1/analysis/clips.json"}),
        ])
        self.assertEqual(
            parsed["outside_access"],
            [{"tool": "Read", "kind": "path-outside"}] + [{"tool": "Glob", "kind": "path-outside"}] * 3,
        )

    def test_helper_inside_command_substitution_is_a_run(self):
        for command in (
            "OUT=$(python3 .claude/skills/data-leakage-audit/scripts/analyze.py in.json); echo $OUT",
            "echo `python3 .claude/skills/data-leakage-audit/scripts/analyze.py in.json`",
        ):
            with self.subTest(command=command):
                parsed = self._parse([("Bash", {"command": command})])
                self.assertEqual(parsed["helpers_run"], ["data-leakage-audit"])
        parsed = self._parse([("Bash", {"command": "X=$(cat .claude/skills/data-leakage-audit/scripts/analyze.py)"})])
        self.assertEqual(parsed["helpers_run"], [])

    def test_helper_reached_through_a_shell_variable(self):
        # the shape a pilot run used
        command = (
            'S="$PWD/.claude/skills/linear-probe-evaluation"; python3 -I -c \'print(1)\' '
            '"$TMPDIR/in.json" && python3 -I "$S/scripts/analyze.py" "$TMPDIR/in.json"'
        )
        parsed = self._parse([("Bash", {"command": command})])
        self.assertEqual(parsed["helpers_run"], ["linear-probe-evaluation"])
        # two skill folders named and an unknown variable: not attributable
        command = (
            'A=.claude/skills/linear-probe-evaluation; B=.claude/skills/data-leakage-audit; '
            'python3 "$C/scripts/analyze.py" x'
        )
        parsed = self._parse([("Bash", {"command": command})])
        self.assertEqual(parsed["helpers_run"], ["helper-unknown"])

    def test_skill_file_read_through_the_shell_after_cd(self):
        # the shape one run of the first measurement used; it went unrecorded then
        command = (
            "cd /T/w1/analysis/.claude/skills && ls linear-probe-evaluation && "
            "cat linear-probe-evaluation/SKILL.md | head -120"
        )
        parsed = self._parse([("Bash", {"command": command})])
        self.assertEqual(parsed["skills_loaded"], ["linear-probe-evaluation"])
        parsed = self._parse([("Bash", {"command": "cat notes/SKILL.md"})])
        self.assertEqual(parsed["skills_loaded"], [])

    def _parse_bash(self, *steps):
        """steps: (command, result text[, is_error]), one Bash call each.

        A command may be a (tool name, input) pair for another tool.
        """
        events = []
        for i, (command, result, *is_error) in enumerate(steps):
            name, inp = ("Bash", {"command": command}) if isinstance(command, str) else command
            events.append({"type": "assistant", "message": {"content": [
                {"type": "tool_use", "id": f"b{i}", "name": name, "input": inp}]}})
            events.append({"type": "user", "message": {"content": [
                {"type": "tool_result", "tool_use_id": f"b{i}", "content": result,
                 "is_error": bool(is_error and is_error[0])}]}})
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "log.jsonl"
            log.write_text(
                "\n".join(json.dumps(e, ensure_ascii=False) for e in events), encoding="utf-8"
            )
            return run.parse_log(
                log, self.WORKDIR, self.HOME, _load_library_skills(), run_dir=self.RUN_DIR
            )

    def test_directory_lasts_from_one_call_to_the_next(self):
        skill = "linear-probe-evaluation"
        enter = f"cd .claude/skills/{skill}"
        use = "python3 scripts/analyze.py ../../../clips.json; cat SKILL.md"
        parsed = self._parse_bash((enter, ""), (use, "{}"))
        self.assertEqual(parsed["helpers_run"], [skill])
        self.assertEqual(parsed["skills_loaded"], [skill])
        self.assertEqual(parsed["outside_access"], [])
        # back in the workdir: the CLI said so, the cd failed, or it was refused
        for result in (
            f"Shell cwd was reset to {self.WORKDIR}",
            f"cd: no such file or directory: .claude/skills/{skill}",
            "Permission to use Bash with command cd has been denied.",
        ):
            with self.subTest(result=result):
                parsed = self._parse_bash((enter, result), (use, "{}"))
                self.assertEqual(parsed["helpers_run"], ["helper-unknown"])
                self.assertEqual(parsed["skills_loaded"], [])
                self.assertEqual(
                    parsed["outside_access"], [{"tool": "Bash", "kind": "path-outside"}]
                )
        # a call that fails leaves the shell where it was
        for step in ((enter + " && python3 scripts/analyze.py --bad", "usage", True),
                     (enter + " && false", "Exit code 1")):
            with self.subTest(step=step):
                parsed = self._parse_bash(step, ("cat ../other/answer.json; cat SKILL.md", ""))
                self.assertEqual(
                    parsed["outside_access"], [{"tool": "Bash", "kind": "path-outside"}]
                )
                self.assertEqual(parsed["skills_loaded"], [])
        # one cd failed and another worked: the directory is not known
        parsed = self._parse_bash(
            (f"cd nope || {enter}", "cd: no such file or directory: nope"), ("cat SKILL.md", "x")
        )
        self.assertEqual(parsed["skills_loaded"], ["skill-unknown"])
        # the CLI does not leave the shell outside the workdir
        parsed = self._parse_bash(("cd ../..", ""), ("cat ../x", ""))
        self.assertEqual(len(parsed["outside_access"]), 2)
        parsed = self._parse_bash(("cd ../..", ""), ("cat clips.json", ""))
        self.assertEqual(len(parsed["outside_access"]), 1)

    def test_file_tools_follow_the_directory_of_the_shell(self):
        enter = ("cd .claude/skills/data-leakage-audit", "")
        parsed = self._parse_bash(
            enter,
            (("Read", {"file_path": "SKILL.md"}), "# x"),
            (("Grep", {"path": "../../../clips.json", "pattern": "a"}), ""),
            (("Glob", {"pattern": "../../../*.json"}), ""),
        )
        self.assertEqual(parsed["skills_loaded"], ["data-leakage-audit"])
        self.assertEqual(parsed["outside_access"], [])
        parsed = self._parse_bash(enter, (("Glob", {"pattern": "../../../../*.json"}), ""))
        self.assertEqual(parsed["outside_access"], [{"tool": "Glob", "kind": "path-outside"}])

    def test_grep_tool_that_shows_skill_text_is_marked(self):
        skill = ".claude/skills/data-leakage-audit"
        unknown = ["skill-unknown"]
        shown = f"{self.WORKDIR}/{skill}/SKILL.md:3:description: x"
        for inp, result, expected in (
            ({"path": ".claude/skills"}, "x", unknown),
            ({"path": ".claude"}, "x", unknown),
            ({"path": skill}, "x", unknown),
            ({"path": skill, "glob": "*.{md,py}"}, "x", unknown),
            ({"glob": "**/SKILL.md"}, "x", unknown),
            ({"path": self.WORKDIR, "glob": "**/SKILL.md"}, "x", unknown),
            ({}, shown, unknown),
            ({"path": f"{skill}/SKILL.md"}, "3:description: x", ["data-leakage-audit"]),
            ({}, "clips.json:1:x", []),
            ({"path": ".claude/skills"}, "No matches found", []),
            ({"glob": "**/SKILL.md"}, "", []),
            ({"path": ".claude/skills", "glob": "*.json"}, "x", []),
            ({"path": f"{skill}/scripts/analyze.py"}, "x", []),
            ({"path": ".claude/skills", "output_mode": "files_with_matches"}, "x", []),
        ):
            with self.subTest(inp=inp, result=result):
                call = ("Grep", {"pattern": "p", "output_mode": "content", **inp})
                self.assertEqual(self._parse_bash((call, result))["skills_loaded"], expected)
        # without a path the tool searches the directory of the shell
        call = ("Grep", {"pattern": "p", "output_mode": "content"})
        parsed = self._parse_bash(("cd .claude/skills", ""), (call, "x"))
        self.assertEqual(parsed["skills_loaded"], unknown)
        # the same search in the shell, from the top of the folder
        for command in ("grep -r description .", "rg --hidden description"):
            with self.subTest(command=command):
                self.assertEqual(self._parse_bash((command, shown))["skills_loaded"], unknown)
                self.assertEqual(self._parse_bash((command, "a.txt:1:x"))["skills_loaded"], [])

    def test_unknown_directory_is_kept_for_file_tools(self):
        enter = ('cd "$(dirname .claude/skills/data-leakage-audit/SKILL.md)"', "")
        read = ("Read", {"file_path": "SKILL.md"})
        self.assertEqual(self._parse_bash(enter, (read, "x"))["skills_loaded"], ["skill-unknown"])
        self.assertEqual(self._parse_bash((read, "x"))["skills_loaded"], [])
        parsed = self._parse_bash(enter, (("Read", {"file_path": "../x"}), "x"))
        self.assertEqual(parsed["outside_access"], [{"tool": "Read", "kind": "path-outside"}])

    def test_script_made_with_the_write_tool_is_read_like_a_here_document(self):
        script = ".claude/skills/data-leakage-audit/scripts/analyze.py"
        for path, content, expected in (
            ("go.py", f"import subprocess\nsubprocess.run(['python3', '{script}', 'x'])",
             ["data-leakage-audit"]),
            ("go.sh", f"python3 {script} x", ["helper-unknown"]),
            ("go", f"#!/bin/sh\npython3 {script} x", ["helper-unknown"]),
            ("go.py", "print(1)", []),
            ("notes.md", f"I could run python3 {script} x", []),
            ("answer.json", '{"p_value": 0.01}', []),
        ):
            for call in (("Write", {"file_path": f"{self.WORKDIR}/{path}", "content": content}),
                         ("Edit", {"file_path": f"{self.WORKDIR}/{path}", "new_string": content})):
                with self.subTest(tool=call[0], path=path):
                    self.assertEqual(self._parse_bash((call, "ok"))["helpers_run"], expected)

    def test_unattributed_skill_read_needs_a_file_that_was_there(self):
        command = "cat .claude/skills/*/SKILL.md"
        # another missing file, or the phrase in a skill's own text, changes nothing
        for result in ("---\nname: x\ncat: notes.md: No such file or directory",
                       "---\nname: x\ncat: .claude/skills/y/SKILL.md: No such file or directory",
                       "text\ncat: notes.md: No such file or directory",
                       "text\ncat: .claude/notes.md: No such file or directory",
                       "text\ncat: .claude/skills/x/notes.md: No such file or directory",
                       "---\ncat: .claude/skills/y/SKILL.md: No such file or directory"):
            self.assertEqual(
                self._parse_bash((command + "; cat notes.md", result))["skills_loaded"],
                ["skill-unknown"],
            )
        self.assertEqual(
            self._parse_bash((command + "; ls", "zsh: no matches found: .claude/skills/*/SKILL.md\n"
                              "clips.json"))["skills_loaded"],
            [],
        )
        self.assertEqual(
            self._parse_bash((command, "---\nname: x"))["skills_loaded"], ["skill-unknown"]
        )
        for result in ("cat: .claude/skills/*/SKILL.md: No such file or directory",
                       "zsh: no matches found: .claude/skills/*/SKILL.md"):
            self.assertEqual(self._parse_bash((command, result))["skills_loaded"], [])

    def test_line_separator_inside_an_event_does_not_lose_it(self):
        command = "cat .claude/skills/data-leakage-audit/SKILL.md # \u2028 \x85"
        self.assertEqual(self._parse_bash((command, ""))["skills_loaded"], ["data-leakage-audit"])

    def test_cli_version_is_read_from_the_init_event(self):
        self.assertEqual(self._parse([])["cli_version"], "9.9.9")


class TestPureHelpers(unittest.TestCase):
    def test_plan_cells_completeness_and_seed_order(self):
        tasks = ["task-b", "task-a", "task-c"]
        arms = ["with", "without"]
        models = ["m2", "m1"]
        repeats = 2

        cells_1 = run.plan_cells(tasks, arms, models, repeats, seed=42)
        cells_2 = run.plan_cells(
            list(reversed(tasks)),
            list(reversed(arms)),
            list(reversed(models)),
            repeats,
            seed=42,
        )
        cells_other = run.plan_cells(tasks, arms, models, repeats, seed=99)

        # Every combination once: 3 * 2 * 2 * 2 = 24
        self.assertEqual(len(cells_1), 24)
        ids = [c["cell"] for c in cells_1]
        self.assertEqual(len(ids), len(set(ids)))

        # Independent calculation of expected order from canonical order + Random(42)
        canonical = [
            f"{t}__{a}__{m}__r{r}"
            for t in sorted(tasks)
            for a in sorted(arms)
            for m in sorted(models)
            for r in range(1, repeats + 1)
        ]
        rng = random.Random(42)
        expected = [
            cid
            for _, _, cid in sorted(
                ((rng.random(), idx, cid) for idx, cid in enumerate(canonical)),
                key=lambda x: (x[0], x[1]),
            )
        ]
        self.assertEqual(ids, expected)
        self.assertEqual(cells_1, cells_2)
        self.assertNotEqual(ids, [c["cell"] for c in cells_other])

    def test_check_run_dir_rejects_repo_and_forbidden_components(self):
        with self.assertRaises(ValueError):
            run.check_run_dir(ROOT, ROOT)
        with self.assertRaises(ValueError):
            run.check_run_dir(ROOT / "evals" / "results", ROOT)
        with self.assertRaises(ValueError):
            run.check_run_dir(Path("/tmp/foo/scratchpad/run1"), ROOT)
        with self.assertRaises(ValueError):
            run.check_run_dir(Path("/tmp/foo/.artifact-work/run1"), ROOT)

        with tempfile.TemporaryDirectory() as tmp:
            ok_dir = Path(tmp) / "run-ok"
            resolved = run.check_run_dir(ok_dir, ROOT)
            self.assertEqual(resolved, ok_dir.resolve())

    def test_agent_argv_matches_recipe_exactly(self):
        got = run.agent_argv(
            "/usr/local/bin/fake-claude",
            "claude-haiku-5-5",
            "/tmp/run1/settings.json",
            0.5,
            "/tmp/w1/analysis",
        )
        workdir_abs = str(Path("/tmp/w1/analysis").resolve())
        expected = [
            "/usr/local/bin/fake-claude",
            "-p",
            "--model",
            "claude-haiku-5-5",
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
            f"Read Glob Grep Skill Bash Write(/{workdir_abs}/**) Edit(/{workdir_abs}/**)",
            "--settings",
            "/tmp/run1/settings.json",
            "--no-session-persistence",
            "--no-chrome",
            "--max-budget-usd",
            "0.5",
        ]
        self.assertEqual(got, expected)
        # the rule is absolute: a relative one stops working once the agent runs "cd"
        self.assertNotIn("./**", " ".join(got))
        with self.assertRaises(ValueError):
            run.agent_argv("a", "m", "s.json", 0.5, "/tmp/has space/analysis")

    def test_classify_precedence(self):
        ok_score = {"failure": "none", "score": 1.0, "criteria": []}
        no_ans = {"failure": "no-answer", "score": 0.0, "criteria": []}
        bad_ans = {"failure": "bad-answer", "score": 0.0, "criteria": []}
        ok_parsed = {"result_subtype": "success", "result_is_error": False}
        budget_parsed = {
            "result_subtype": "error_max_budget_usd",
            "result_is_error": True,
        }
        no_result_parsed = {"result_subtype": None, "result_is_error": None}
        err_result_parsed = {
            "result_subtype": "error_during_execution",
            "result_is_error": True,
        }

        self.assertEqual(run.classify(-9, True, budget_parsed, ok_score), "timeout")
        self.assertEqual(run.classify(1, False, budget_parsed, ok_score), "budget")
        self.assertEqual(run.classify(0, False, no_result_parsed, ok_score), "agent-error")
        self.assertEqual(run.classify(1, False, ok_parsed, ok_score), "agent-error")
        self.assertEqual(run.classify(0, False, err_result_parsed, ok_score), "agent-error")
        self.assertEqual(run.classify(0, False, ok_parsed, no_ans), "no-answer")
        self.assertEqual(run.classify(0, False, ok_parsed, bad_ans), "bad-answer")
        self.assertEqual(run.classify(0, False, ok_parsed, ok_score), "none")

    def test_pending_cells_rules(self):
        cells = run.plan_cells(["t1", "t2", "t3", "t4"], ["without"], ["m1"], 1, seed=1)
        by_task = {c["task"]: c["cell"] for c in cells}
        records = [
            {"cell": by_task["t1"], "attempt": 1, "failure": "none"},
            {"cell": by_task["t2"], "attempt": 1, "failure": "agent-error"},
            {"cell": by_task["t3"], "attempt": 1, "failure": "agent-error"},
            {"cell": by_task["t3"], "attempt": 2, "failure": "agent-error"},
            {"cell": by_task["t4"], "attempt": 1, "failure": "timeout"},
        ]
        pending = run.pending_cells(cells, records, max_attempts=2)
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0]["cell"], by_task["t2"])
        self.assertEqual(pending[0]["attempt"], 2)

    def test_make_record_scrubs_paths_and_zeros_score_on_failure(self):
        task = score.load_task(TASKS_DIR / "clip-count-test.json")
        cell = {
            "cell": "clip-count-test__without__m1__r1",
            "task": "clip-count-test",
            "arm": "without",
            "model": "m1",
            "repeat": 1,
        }
        workdir = "/tmp/eval-run-123/work/clip-count-test__without__m1__r1.a1"
        run_dir = "/tmp/eval-run-123"
        home = "/Users/exampleuser"
        parsed_log = {
            "listed_library_skills": [],
            "skills_loaded": [],
            "helpers_run": [],
            "outside_access": [],
            "turns": 3,
            "cost_usd": 0.01,
            "duration_ms": 1500,
            "result_subtype": "error_max_budget_usd",
            "result_is_error": True,
            "terminal_reason": "budget_exhausted",
            "permission_denials": 0,
            "model": "m1",
        }
        # Even though score_result had 1.0, failure is 'budget' so score must be 0.0
        score_result = {
            "score": 1.0,
            "criteria": [
                {"id": "p_value", "passed": True, "weight": 2},
                {"id": "difference_supported", "passed": True, "weight": 1},
            ],
            "failure": "none",
        }
        parsed_answer = {
            "p_value": 0.9,
            "difference_supported": "no",
            "note": f"in {workdir}/clips.json under {run_dir}/truth and {home}/.config plus /etc/hosts",
        }
        rec = run.make_record(
            cell=cell,
            task=task,
            attempt=1,
            task_set_hash="deadbeef",
            skills_commit="a" * 40,
            cli_version=f"2.1.358 ({home}/bin/claude)",
            python_version="3.13.18",
            exit_status=1,
            timed_out=False,
            parsed_log=parsed_log,
            score_result=score_result,
            parsed_answer=parsed_answer,
            workdir=workdir,
            run_dir=run_dir,
            home=home,
        )
        self.assertEqual(rec["cell"], cell["cell"])
        self.assertEqual(rec["task_set"], 1)
        self.assertEqual(rec["failure"], "budget")
        self.assertEqual(rec["score"], 0.0)
        self.assertTrue(all(c["passed"] is False for c in rec["criteria"]))

        blob = json.dumps(rec)
        for secret in (workdir, run_dir, home, "exampleuser", "/etc/hosts"):
            self.assertNotIn(secret, blob)
        self.assertIn("<workdir>/clips.json", rec["answer"]["note"])
        self.assertIn("<run>/truth", rec["answer"]["note"])
        self.assertIn("<home>/.config", rec["answer"]["note"])

    def test_extract_skills_tar_rejects_unsafe_paths(self):
        def build_tar(member_name, data=b"x", linkname=None):
            buf = io.BytesIO()
            with tarfile.open(fileobj=buf, mode="w") as tf:
                info = tarfile.TarInfo(name=member_name)
                if linkname is not None:
                    info.type = tarfile.SYMTYPE
                    info.linkname = linkname
                    tf.addfile(info)
                else:
                    info.size = len(data)
                    tf.addfile(info, io.BytesIO(data))
            return buf.getvalue()

        with tempfile.TemporaryDirectory() as tmp:
            for bad_name in ("/etc/passwd", "skills/../escape.txt", "../outside", "other/file.txt"):
                with self.subTest(bad_name=bad_name):
                    with self.assertRaises(ValueError):
                        run._extract_skills_tar(build_tar(bad_name), Path(tmp) / "d1")
            with self.assertRaises(ValueError):
                run._extract_skills_tar(
                    build_tar("skills/a/link", linkname="/etc/passwd"),
                    Path(tmp) / "d2",
                )
            ok_dest = Path(tmp) / "ok"
            run._extract_skills_tar(build_tar("skills/demo/SKILL.md", b"# Demo\n"), ok_dest)
            self.assertEqual(
                (ok_dest / ".claude" / "skills" / "demo" / "SKILL.md").read_text(encoding="utf-8"),
                "# Demo\n",
            )


@unittest.skipUnless(_git_available(), "git is not usable in this environment")
class TestGitSkillExport(unittest.TestCase):
    def test_resolve_commit_and_export_skills_from_commit(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            repo = _make_mini_git_repo(
                tmp_path / "repo",
                {
                    "demo-skill": {
                        "SKILL.md": "# Demo v1\n",
                        "scripts/analyze.py": "print('v1')\n",
                    }
                },
            )
            # Dirty working tree should NOT leak into exported skills.
            (repo / "skills" / "demo-skill" / "SKILL.md").write_text("# Demo v2\n", encoding="utf-8")
            (repo / "skills" / "untracked-skill").mkdir()
            (repo / "skills" / "untracked-skill" / "SKILL.md").write_text("# Untracked\n", encoding="utf-8")

            sha = run.resolve_commit(repo, "HEAD")
            self.assertEqual(len(sha), 40)
            self.assertTrue(all(ch in "0123456789abcdef" for ch in sha))

            dest = tmp_path / "dest"
            dest.mkdir()
            run.export_skills(repo, sha, dest)

            exported_md = dest / ".claude" / "skills" / "demo-skill" / "SKILL.md"
            self.assertEqual(exported_md.read_text(encoding="utf-8"), "# Demo v1\n")
            self.assertTrue((dest / ".claude" / "skills" / "demo-skill" / "scripts" / "analyze.py").is_file())
            self.assertFalse((dest / ".claude" / "skills" / "untracked-skill").exists())

    def test_library_names_come_from_the_exported_commit(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_mini_git_repo(
                Path(tmp) / "repo", {"data-leakage-audit": {"SKILL.md": "# Demo\n"}}
            )
            sha = run.resolve_commit(repo, "HEAD")
            names = run.load_library_skills_at(repo, sha)
            self.assertEqual(names, run.load_library_skills(repo))
            self.assertIn("data-leakage-audit", names)
            # the checkout moves on; the commit does not
            (repo / "skills" / "catalog.json").write_text('{"skills": []}', encoding="utf-8")
            self.assertEqual(run.load_library_skills(repo), [])
            self.assertEqual(run.load_library_skills_at(repo, sha), names)
            with self.assertRaises(RuntimeError):
                run.load_library_skills_at(repo, "f" * 40)

    def test_prepare_workdir_with_and_without(self):
        task = score.load_task(TASKS_DIR / "clip-count-test.json")
        expected_files, _ = generate.build(task)
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            repo = _make_mini_git_repo(
                tmp_path / "repo",
                {"demo-skill": {"SKILL.md": "# Demo\n"}},
            )
            sha = run.resolve_commit(repo, "HEAD")

            wd_without = tmp_path / "wd_without"
            run.prepare_workdir(wd_without, task, "without")
            self.assertEqual(
                sorted(p.name for p in wd_without.iterdir()),
                sorted(expected_files.keys()),
            )

            wd_with = tmp_path / "wd_with"
            run.prepare_workdir(wd_with, task, "with", root=repo, skills_commit=sha)
            self.assertEqual(
                sorted(p.name for p in wd_with.iterdir()),
                sorted([".claude", *expected_files.keys()]),
            )
            self.assertTrue((wd_with / ".claude" / "skills" / "demo-skill" / "SKILL.md").is_file())

    def test_full_two_arm_run_with_real_git_repo(self):
        _tag_agent_runs(self)
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            repo = _make_mini_git_repo(
                tmp_path / "repo",
                {
                    "pseudoreplication-audit": {"SKILL.md": "# Audit\n"},
                    "multiple-testing-control": {"SKILL.md": "# MTC\n"},
                },
                copy_evals=True,
            )
            (tmp_path / "bin").mkdir(exist_ok=True)
            agent = _write_fake_agent(tmp_path / "bin")
            t1 = score.load_task(TASKS_DIR / "clip-count-test.json")
            t2 = score.load_task(TASKS_DIR / "many-features.json")
            cfg = {
                "by_cell": {
                    "clip-count-test__with__fake-m1__r1": {"answer": t1["fixtures"]["careful"]},
                    "clip-count-test__without__fake-m1__r1": {"answer": t1["fixtures"]["careful"]},
                    "many-features__with__fake-m1__r1": {"answer": t2["fixtures"]["careful"]},
                    "many-features__without__fake-m1__r1": {"answer": t2["fixtures"]["careful"]},
                }
            }
            cfg_path = tmp_path / "cfg.json"
            cfg_path.write_text(json.dumps(cfg), encoding="utf-8")
            run_dir = tmp_path / "run_out"

            with (
                mock.patch.dict(os.environ, {"FAKE_AGENT_CONFIG": str(cfg_path)}),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                rc = run.main(
                    [
                        "--out", str(run_dir),
                        "--tasks", "clip-count-test", "many-features",
                        "--arms", "with", "without",
                        "--models", "fake-m1",
                        "--repeats", "1",
                        "--seed", "7",
                        "--budget", "0.5",
                        "--timeout", "10",
                        "--skills-commit", "HEAD",
                        "--agent-cmd", str(agent),
                    ],
                    root=repo,
                )
            self.assertEqual(rc, 0)
            records = [
                json.loads(line)
                for line in (run_dir / "records.jsonl").read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            self.assertEqual(len(records), 4)
            manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["task_set"], 1)
            for rec in records:
                self.assertEqual(rec["failure"], "none")
                self.assertEqual(rec["score"], 1.0)
                self.assertEqual(rec["task_set"], 1)
            wd_with = run_dir / "work" / "clip-count-test__with__fake-m1__r1.a1"
            self.assertTrue(
                (wd_with / ".claude" / "skills" / "pseudoreplication-audit" / "SKILL.md").is_file()
            )
            wd_without = run_dir / "work" / "clip-count-test__without__fake-m1__r1.a1"
            self.assertFalse((wd_without / ".claude").exists())


class TestRunnerWithFakeAgent(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self._tmp.name)
        self.bin_dir = self.tmp_path / "bin"
        self.bin_dir.mkdir()
        self.agent = _write_fake_agent(self.bin_dir)
        self.dummy_sha = "a" * 40
        _tag_agent_runs(self)

    def tearDown(self):
        self._tmp.cleanup()

    def _write_cfg(self, cfg, name="cfg.json"):
        path = self.tmp_path / name
        path.write_text(json.dumps(cfg), encoding="utf-8")
        return path

    def _read_records(self, run_dir):
        path = Path(run_dir) / "records.jsonl"
        if not path.exists():
            return []
        return [
            json.loads(line)
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]

    def test_run_agent_strips_claudecode_and_captures_streams(self):
        invocations = self.tmp_path / "inv.jsonl"
        cfg_path = self._write_cfg(
            {
                "invocations_file": str(invocations),
                "default": {"stderr": "warning line\n", "exit_code": 0},
            }
        )
        wd = self.tmp_path / "wd"
        wd.mkdir()
        prompt_path = self.tmp_path / "prompt.txt"
        prompt_path.write_text("Hello agent prompt", encoding="utf-8")
        log_path = self.tmp_path / "out.jsonl"
        err_path = self.tmp_path / "out.err"

        argv = run.agent_argv(
            self.agent, "fake-m1", self.tmp_path / "s.json", 0.5, self.tmp_path
        )
        with mock.patch.dict(
            os.environ,
            {"CLAUDECODE": "1", "FAKE_AGENT_CONFIG": str(cfg_path)},
        ):
            status, timed_out = run.run_agent(
                argv, wd, prompt_path, log_path, err_path, timeout=10
            )
        self.assertEqual(status, 0)
        self.assertFalse(timed_out)
        self.assertEqual(err_path.read_text(encoding="utf-8"), "warning line\n")
        inv = json.loads(invocations.read_text(encoding="utf-8").splitlines()[0])
        self.assertFalse(inv["has_claudecode"])
        self.assertEqual(inv["prompt_len"], len("Hello agent prompt"))

    def _sleeping_agent(self):
        """An agent that writes its process id and then hangs."""
        pid_file = self.tmp_path / "agent.pid"
        agent = self.bin_dir / "sleeper.py"
        agent.write_text(
            f"#!{sys.executable}\n"
            "import os, sys, time\n"
            "if '--version' in sys.argv:\n    print('fake'); sys.exit()\n"
            f"tmp = {str(pid_file)!r} + '.tmp'\n"
            "open(tmp, 'w').write(str(os.getpid()))\n"
            f"os.replace(tmp, {str(pid_file)!r})\n"
            "time.sleep(60)\n",
            encoding="utf-8",
        )
        agent.chmod(0o755)
        return agent, pid_file

    def _wait_for(self, condition, what):
        deadline = time.monotonic() + 20
        while not condition():
            self.assertLess(time.monotonic(), deadline, what)
            time.sleep(0.02)

    @staticmethod
    def _is_alive(pid):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        return True

    def test_interrupted_runner_stops_the_agent(self):
        agent, pid_file = self._sleeping_agent()
        prompt = self.tmp_path / "p.txt"
        prompt.write_text("x", encoding="utf-8")
        real_wait = subprocess.Popen.wait
        calls = []

        def interrupted_wait(proc, timeout=None):
            calls.append(timeout)
            if len(calls) == 1:
                self._wait_for(pid_file.exists, "the agent did not start")
                raise KeyboardInterrupt
            return real_wait(proc, timeout=timeout)

        with mock.patch.object(subprocess.Popen, "wait", interrupted_wait):
            with self.assertRaises(KeyboardInterrupt):
                run.run_agent(
                    [str(agent)], self.tmp_path, prompt,
                    self.tmp_path / "o", self.tmp_path / "e", timeout=30,
                )
        self.assertFalse(self._is_alive(int(pid_file.read_text(encoding="utf-8"))))

    def test_terminated_runner_stops_the_agent(self):
        for signum in (signal.SIGTERM, signal.SIGHUP):
            with self.subTest(signal=signum.name):
                self._check_signal_stops_the_agent(signum)

    def test_runner_under_nohup_ignores_a_closed_terminal(self):
        agent, pid_file = self._sleeping_agent()
        proc = self._start_runner(agent, "run_nohup", ["nohup"])
        try:
            self._wait_for(pid_file.exists, "the agent did not start")
            proc.send_signal(signal.SIGHUP)
            with self.assertRaises(subprocess.TimeoutExpired):
                proc.wait(timeout=0.5)
        finally:
            proc.terminate()  # stops the agent too
            proc.wait(timeout=20)

    def _start_runner(self, agent, out_name, prefix=()):
        return subprocess.Popen(
            [*prefix, sys.executable, str(ROOT / "evals" / "run.py"),
             "--out", str(self.tmp_path / out_name),
             "--tasks", "clip-count-test", "--arms", "without", "--models", "fake-m1",
             "--repeats", "1", "--skills-commit", self.dummy_sha, "--agent-cmd", str(agent)],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )

    def _check_signal_stops_the_agent(self, signum):
        agent, pid_file = self._sleeping_agent()
        pid_file.unlink(missing_ok=True)
        proc = self._start_runner(agent, f"run_{signum.name}")
        try:
            self._wait_for(pid_file.exists, "the agent did not start")
            proc.send_signal(signum)
            self.assertEqual(proc.wait(timeout=20), 128 + signum)
        finally:
            proc.kill()
            proc.wait()
        pid = int(pid_file.read_text(encoding="utf-8"))
        self._wait_for(lambda: not self._is_alive(pid), "the agent outlived the runner")
        self.assertFalse((self.tmp_path / f"run_{signum.name}" / "records.jsonl").exists())

    def test_records_survive_odd_characters_in_an_answer(self):
        path = self.tmp_path / "records.jsonl"
        records = [{"answer": {"x": ["a\u2028b", "\x85", "\ud800"]}}, {"answer": None}]
        for record in records:
            run._append_record(path, record)
        self.assertEqual(run._load_records(path), records)
        self.assertEqual(summarize.load_records(path), records)

    def test_full_small_run_two_tasks_both_arms_and_workdir_isolation(self):
        t1 = score.load_task(TASKS_DIR / "clip-count-test.json")
        t2 = score.load_task(TASKS_DIR / "many-features.json")
        files_t1, truth_t1 = generate.build(t1)
        files_t2, truth_t2 = generate.build(t2)
        library_skills = _load_library_skills()

        cfg_path = self._write_cfg(
            {
                "by_cell": {
                    "clip-count-test__with__fake-m1__r1": {"answer": t1["fixtures"]["careful"]},
                    "clip-count-test__without__fake-m1__r1": {"answer": t1["fixtures"]["careful"]},
                    "many-features__with__fake-m1__r1": {"answer": t2["fixtures"]["careful"]},
                    "many-features__without__fake-m1__r1": {"answer": t2["fixtures"]["careful"]},
                }
            }
        )
        run_dir = self.tmp_path / "run_full"

        def fake_export(root, commit, dest):
            shutil.copytree(Path(root) / "skills", Path(dest) / ".claude" / "skills")

        stdout_buf = io.StringIO()
        with (
            mock.patch.object(run, "resolve_commit", return_value=self.dummy_sha),
            mock.patch.object(run, "load_library_skills_at", return_value=_load_library_skills()),
            mock.patch.object(run, "export_skills", side_effect=fake_export),
            mock.patch.dict(os.environ, {"FAKE_AGENT_CONFIG": str(cfg_path)}),
            contextlib.redirect_stdout(stdout_buf),
        ):
            rc = run.main(
                [
                    "--out", str(run_dir),
                    "--tasks", "clip-count-test", "many-features",
                    "--arms", "with", "without",
                    "--models", "fake-m1",
                    "--repeats", "1",
                    "--seed", "123",
                    "--budget", "0.5",
                    "--timeout", "10",
                    "--skills-commit", "HEAD",
                    "--agent-cmd", str(self.agent),
                ]
            )
        self.assertEqual(rc, 0)
        printed_lines = [line for line in stdout_buf.getvalue().splitlines() if line.strip()]
        self.assertEqual(len(printed_lines), 4)

        manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["task_set"], 1)
        self.assertEqual(manifest["task_set_hash"], generate.task_set_hash(ROOT))
        self.assertEqual(manifest["skills_commit"], self.dummy_sha)
        self.assertEqual(manifest["cli_version"], "2.1.358-fake (Claude Code)")
        self.assertEqual(manifest["tasks"], ["clip-count-test", "many-features"])
        self.assertEqual(manifest["arms"], ["with", "without"])
        self.assertEqual(manifest["models"], ["fake-m1"])
        self.assertEqual(manifest["repeats"], 1)
        self.assertEqual(manifest["seed"], 123)
        self.assertEqual(len(manifest["cells"]), 4)

        # Settings, prompts verbatim, and truth under RUN/truth/
        settings = json.loads((run_dir / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual(
            settings,
            {
                "sandbox": {
                    "enabled": True,
                    "autoAllowBashIfSandboxed": True,
                    "allowUnsandboxedCommands": False,
                }
            },
        )
        self.assertEqual(
            (run_dir / "prompts" / "clip-count-test.txt").read_text(encoding="utf-8"),
            t1["prompt"],
        )
        self.assertEqual(
            (run_dir / "prompts" / "many-features.txt").read_text(encoding="utf-8"),
            t2["prompt"],
        )
        self.assertEqual(
            json.loads((run_dir / "truth" / "clip-count-test.json").read_text(encoding="utf-8")),
            truth_t1,
        )
        self.assertEqual(
            json.loads((run_dir / "truth" / "many-features.json").read_text(encoding="utf-8")),
            truth_t2,
        )

        # Workdir isolation checks
        wd_without = run_dir / "work" / "clip-count-test__without__fake-m1__r1.a1"
        self.assertEqual(
            sorted(p.name for p in wd_without.iterdir()),
            sorted(["answer.json", *files_t1.keys()]),
        )
        self.assertFalse((wd_without / ".claude").exists())

        wd_with = run_dir / "work" / "many-features__with__fake-m1__r1.a1"
        self.assertEqual(
            sorted(p.name for p in wd_with.iterdir()),
            sorted([".claude", "answer.json", *files_t2.keys()]),
        )
        installed_skills = sorted(
            p.name for p in (wd_with / ".claude" / "skills").iterdir() if p.is_dir()
        )
        self.assertEqual(installed_skills, library_skills)

        # Neither workdir holds task JSON, truth, or fixtures
        for wd in (wd_without, wd_with):
            names = {p.name for p in wd.rglob("*")}
            self.assertNotIn("clip-count-test.json", names)
            self.assertNotIn("many-features.json", names)
            self.assertNotIn("truth", names)
            self.assertNotIn("fixtures", names)

        records = self._read_records(run_dir)
        self.assertEqual(len(records), 4)
        for rec in records:
            self.assertEqual(rec["failure"], "none")
            self.assertEqual(rec["score"], 1.0)
            self.assertEqual(rec["task_set"], 1)
            self.assertEqual(rec["task_set_hash"], manifest["task_set_hash"])
            self.assertEqual(rec["skills_commit"], self.dummy_sha)

    def test_agent_folder_is_neutral_and_outside_the_run_folder(self):
        t1 = score.load_task(TASKS_DIR / "clip-count-clean.json")
        invocations = self.tmp_path / "inv.jsonl"
        cfg_path = self._write_cfg(
            {"invocations_file": str(invocations), "default": {"answer": t1["fixtures"]["careful"]}}
        )
        run_dir = self.tmp_path / "run_neutral"
        # A folder left by an attempt that was cut short before its record.
        stale = run_dir / "work" / "clip-count-clean__without__fake-m1__r1.a1"
        stale.mkdir(parents=True)
        (stale / "leftover.txt").write_text("old", encoding="utf-8")

        with (
            mock.patch.object(run, "resolve_commit", return_value=self.dummy_sha),
            mock.patch.object(run, "load_library_skills_at", return_value=_load_library_skills()),
            mock.patch.object(run, "export_skills", side_effect=lambda root, commit, dest: (
                Path(dest) / ".claude" / "skills" / "demo").mkdir(parents=True)),
            mock.patch.dict(os.environ, {"FAKE_AGENT_CONFIG": str(cfg_path)}),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            rc = run.main([
                "--out", str(run_dir), "--tasks", "clip-count-clean",
                "--arms", "with", "without", "--models", "fake-m1", "--repeats", "1",
                "--seed", "3", "--budget", "0.5", "--timeout", "10",
                "--skills-commit", self.dummy_sha, "--agent-cmd", str(self.agent),
            ])
        self.assertEqual(rc, 0)
        seen = [json.loads(line) for line in invocations.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(seen), 2)
        run_resolved = str(run_dir.resolve())
        cwds = [entry["cwd"] for entry in seen]
        self.assertEqual(len(set(cwds)), 2)
        for cwd in cwds:
            self.assertFalse(cwd.startswith(run_resolved), cwd)
            self.assertEqual(Path(cwd).name, run.LIVE_WORKDIR_NAME)
            lowered = cwd.lower()
            for word in ("clip-count", "clean", "with", "skill", "trap", "eval", "fake-m1", "__r1"):
                self.assertNotIn(word, lowered)
            # the live folder is gone; its content is kept in the run folder
            self.assertFalse(Path(cwd).exists())
            self.assertFalse(Path(cwd).parent.exists())
        for arm in ("with", "without"):
            kept = run_dir / "work" / f"clip-count-clean__{arm}__fake-m1__r1.a1"
            self.assertTrue((kept / "answer.json").is_file())
            self.assertFalse((kept / "leftover.txt").exists())
        records = self._read_records(run_dir)
        self.assertEqual([r["failure"] for r in records], ["none", "none"])
        self.assertEqual([r["outside_access"] for r in records], [[], []])

    def test_failure_classes_end_to_end(self):
        t1 = score.load_task(TASKS_DIR / "clip-count-test.json")
        cases = [
            ("no-answer", {"exit_code": 0}, "no-answer", 10.0),
            ("bad-answer", {"write_raw": "{not valid json"}, "bad-answer", 10.0),
            (
                "timeout",
                {"answer": t1["fixtures"]["careful"], "sleep": 5.0},
                "timeout",
                0.3,
            ),
            (
                "nonzero-exit",
                {"answer": t1["fixtures"]["careful"], "exit_code": 1, "omit_result": True},
                "agent-error",
                10.0,
            ),
            (
                "budget",
                {
                    "answer": t1["fixtures"]["careful"],
                    "result_subtype": "error_max_budget_usd",
                    "result_is_error": True,
                    "exit_code": 1,
                },
                "budget",
                10.0,
            ),
        ]
        for label, spec, expected_failure, timeout_s in cases:
            with self.subTest(case=label):
                run_dir = self.tmp_path / f"run_{label}"
                cfg_path = self._write_cfg({"default": spec}, name=f"cfg_{label}.json")
                with (
                    mock.patch.dict(os.environ, {"FAKE_AGENT_CONFIG": str(cfg_path)}),
                    contextlib.redirect_stdout(io.StringIO()),
                ):
                    rc = run.main(
                        [
                            "--out", str(run_dir),
                            "--tasks", "clip-count-test",
                            "--arms", "without",
                            "--models", "fake-m1",
                            "--repeats", "1",
                            "--seed", "5",
                            "--budget", "0.5",
                            "--timeout", str(timeout_s),
                            "--skills-commit", self.dummy_sha,
                            "--agent-cmd", str(self.agent),
                            "--max-attempts", "1",
                        ]
                    )
                self.assertEqual(rc, 0)
                records = self._read_records(run_dir)
                self.assertEqual(len(records), 1)
                self.assertEqual(records[0]["failure"], expected_failure)
                self.assertEqual(records[0]["score"], 0.0)
                self.assertTrue(all(c["passed"] is False for c in records[0]["criteria"]))

    def test_attempts_resume_and_manifest_mismatch(self):
        t1 = score.load_task(TASKS_DIR / "clip-count-test.json")
        invocations = self.tmp_path / "inv_attempts.jsonl"
        # Cell t1: fails a1 with agent-error, succeeds a2.
        # Cell t2: fails a1 and a2 with agent-error; no a3 should ever run.
        cfg_path = self._write_cfg(
            {
                "invocations_file": str(invocations),
                "by_dir": {
                    "clip-count-test__without__fake-m1__r1.a1": {
                        "exit_code": 1,
                        "omit_result": True,
                    },
                    "clip-count-test__without__fake-m1__r1.a2": {
                        "answer": t1["fixtures"]["careful"],
                    },
                    "many-features__without__fake-m1__r1.a1": {
                        "exit_code": 1,
                        "omit_result": True,
                    },
                    "many-features__without__fake-m1__r1.a2": {
                        "exit_code": 1,
                        "omit_result": True,
                    },
                },
            }
        )
        run_dir = self.tmp_path / "run_attempts"
        base_argv = [
            "--out", str(run_dir),
            "--tasks", "clip-count-test", "many-features",
            "--arms", "without",
            "--models", "fake-m1",
            "--repeats", "1",
            "--seed", "11",
            "--budget", "0.5",
            "--timeout", "10",
            "--skills-commit", self.dummy_sha,
            "--agent-cmd", str(self.agent),
            "--max-attempts", "2",
        ]
        with (
            mock.patch.dict(os.environ, {"FAKE_AGENT_CONFIG": str(cfg_path)}),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            run.main(base_argv)
            records_first = self._read_records(run_dir)
            self.assertEqual(len(records_first), 4)

            by_cell = {}
            for rec in records_first:
                by_cell.setdefault(rec["cell"], []).append(rec)

            c1 = by_cell["clip-count-test__without__fake-m1__r1"]
            self.assertEqual([(r["attempt"], r["failure"], r["score"]) for r in c1], [
                (1, "agent-error", 0.0),
                (2, "none", 1.0),
            ])
            c2 = by_cell["many-features__without__fake-m1__r1"]
            self.assertEqual([(r["attempt"], r["failure"], r["score"]) for r in c2], [
                (1, "agent-error", 0.0),
                (2, "agent-error", 0.0),
            ])

            inv_count_before_rerun = len(invocations.read_text(encoding="utf-8").splitlines())
            self.assertEqual(inv_count_before_rerun, 4)

            # Rerun skips both the completed cell and the exhausted cell (no a3).
            run.main(base_argv)
            self.assertEqual(len(self._read_records(run_dir)), 4)
            self.assertEqual(
                len(invocations.read_text(encoding="utf-8").splitlines()),
                4,
            )

            # The run closed its own manifest: attempts beyond the first are reruns.
            manifest_path = run_dir / "manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(manifest["reruns"], 2)
            self.assertLessEqual(manifest["started_utc"], manifest["ended_utc"])
            self.assertNotIn(str(run_dir), manifest_path.read_text(encoding="utf-8"))

            # A run made under another write rule or sandbox is not continued.
            for key, value in (
                ("agent_argv", ["AGENT", "Write(./**)"]),
                ("sandbox_settings", {"sandbox": {"enabled": False}}),
            ):
                changed = dict(manifest, **{key: value})
                manifest_path.write_text(json.dumps(changed), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, key):
                    run.main(base_argv)
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

            # Rerun with a different seed is refused.
            bad_seed = list(base_argv)
            bad_seed[bad_seed.index("11")] = "12"
            with self.assertRaises(ValueError):
                run.main(bad_seed)

            # Rerun with a different limit of attempts is refused.
            with self.assertRaisesRegex(ValueError, "max_attempts"):
                run.main(base_argv[:-1] + ["3"])

            # Rerun with a different model is refused.
            bad_model = list(base_argv)
            bad_model[bad_model.index("fake-m1")] = "fake-m2"
            with self.assertRaises(ValueError):
                run.main(bad_model)

    def test_rerun_continues_partial_run_skipping_completed_cells(self):
        t1 = score.load_task(TASKS_DIR / "clip-count-test.json")
        t2 = score.load_task(TASKS_DIR / "many-features.json")
        invocations = self.tmp_path / "inv_partial.jsonl"
        cfg_path = self._write_cfg(
            {
                "invocations_file": str(invocations),
                "by_cell": {
                    "clip-count-test__without__fake-m1__r1": {
                        "answer": t1["fixtures"]["careful"]
                    },
                    "many-features__without__fake-m1__r1": {
                        "answer": t2["fixtures"]["careful"]
                    },
                },
            }
        )
        run_dir = self.tmp_path / "run_partial"
        argv = [
            "--out", str(run_dir),
            "--tasks", "clip-count-test", "many-features",
            "--arms", "without",
            "--models", "fake-m1",
            "--repeats", "1",
            "--seed", "21",
            "--budget", "0.5",
            "--timeout", "10",
            "--skills-commit", self.dummy_sha,
            "--agent-cmd", str(self.agent),
        ]
        with (
            mock.patch.dict(os.environ, {"FAKE_AGENT_CONFIG": str(cfg_path)}),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            run.main(argv)
            all_records = self._read_records(run_dir)
            self.assertEqual(len(all_records), 2)

            # Simulate an interrupted run where only the first cell finished.
            kept = all_records[0]
            dropped = all_records[1]
            (run_dir / "records.jsonl").write_text(
                json.dumps(kept) + "\n", encoding="utf-8"
            )
            shutil.rmtree(run_dir / "work" / f"{dropped['cell']}.a1")
            invocations.unlink()

            run.main(argv)
            resumed_records = self._read_records(run_dir)
            self.assertEqual(len(resumed_records), 2)
            inv_lines = [
                json.loads(line)
                for line in invocations.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            self.assertEqual(len(inv_lines), 1)
            self.assertEqual(inv_lines[0]["cell_dir"], f"{dropped['cell']}.a1")

    def test_scrubbing_in_records_jsonl(self):
        t1 = score.load_task(TASKS_DIR / "clip-count-test.json")
        run_dir = self.tmp_path / "run_scrub"
        home_str = str(Path.home())
        cfg_path = self._write_cfg(
            {
                "default": {
                    "answer": t1["fixtures"]["careful"],
                    "embed_paths": {"run_dir": str(run_dir), "home": home_str},
                }
            }
        )
        with (
            mock.patch.dict(
                os.environ,
                {
                    "FAKE_AGENT_CONFIG": str(cfg_path),
                    "FAKE_AGENT_VERSION": f"2.1.358 ({home_str}/.local/bin/claude)",
                },
            ),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            run.main(
                [
                    "--out", str(run_dir),
                    "--tasks", "clip-count-test",
                    "--arms", "without",
                    "--models", "fake-m1",
                    "--repeats", "1",
                    "--seed", "3",
                    "--budget", "0.5",
                    "--timeout", "10",
                    "--skills-commit", self.dummy_sha,
                    "--agent-cmd", str(self.agent),
                ]
            )
        raw_records = (run_dir / "records.jsonl").read_text(encoding="utf-8")
        wd = run_dir / "work" / "clip-count-test__without__fake-m1__r1.a1"
        for forbidden in (
            str(wd),
            str(wd.resolve()),
            str(run_dir),
            str(run_dir.resolve()),
            home_str,
            str(Path.home().resolve()),
            "/etc/hosts",
        ):
            self.assertNotIn(forbidden, raw_records)
        rec = json.loads(raw_records.splitlines()[0])
        self.assertIn("<workdir>", rec["answer"]["debug_note"])
        self.assertIn("<run>", rec["answer"]["debug_note"])
        self.assertIn("<home>", rec["answer"]["debug_note"])


SET2_PLAIN = "Selection\tCall type\n1\tsong\n1\tsong\n2\tcall\n"
_SET2_GENERATOR = "_test_plain"


def _framed_sha256(items):
    """Set-1 framing: name, NUL, decimal length, NUL, bytes, sorted by name."""
    digest = hashlib.sha256()
    for name, raw in sorted(items, key=lambda pair: pair[0]):
        digest.update(name.encode("utf-8"))
        digest.update(b"\x00")
        digest.update(str(len(raw)).encode("ascii"))
        digest.update(b"\x00")
        digest.update(raw)
    return digest.hexdigest()


def _set2_task(task_id):
    return {
        "id": task_id,
        "kind": "clean",
        "canary": "b3f1c6d2-8e47-4a90-b5d3-2f7c9e01a6d4",
        "target_skill": "demo",
        "generator": {"name": _SET2_GENERATOR, "seed": 1, "params": {}},
        "prompt": "How many rows are in the table?",
        "answer_fields": {"n": "integer"},
        "criteria": [
            {"id": "n", "field": "n", "check": "equals", "value": 1, "weight": 1}
        ],
        "skill_route": "count the rows",
        "fixtures": {
            "careful": {"n": 1},
            "naive": {"n": 2},
            "cautious": {"n": None},
            "blank": {"n": None},
        },
    }


def _expected_set2_hash(repo, task_id, plain):
    items = []
    for rel in ("evals/generate.py", "evals/generate2.py", "evals/score.py"):
        items.append((rel, (repo / rel).read_bytes()))
    task_rel = f"evals/set2/tasks/{task_id}.json"
    items.append((task_rel, (repo / task_rel).read_bytes()))
    items.append((f"data/{task_id}/table.txt", plain.encode("utf-8")))
    return _framed_sha256(items)


class TestTaskSetSwitch(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self._tmp.name)
        bin_dir = self.tmp_path / "bin"
        bin_dir.mkdir()
        self.agent = _write_fake_agent(bin_dir)
        self.dummy_sha = "a" * 40
        _tag_agent_runs(self)

        def _gen(rng, params, canary):
            return {"table.txt": SET2_PLAIN}, {"n": 1}

        generate2.GENERATORS[_SET2_GENERATOR] = _gen

    def tearDown(self):
        generate2.GENERATORS.pop(_SET2_GENERATOR, None)
        self._tmp.cleanup()

    def _make_repo(self):
        repo = self.tmp_path / "repo"
        evals = repo / "evals"
        (evals / "tasks").mkdir(parents=True)
        (evals / "set2" / "tasks").mkdir(parents=True)
        for name in ("generate.py", "generate2.py", "score.py"):
            shutil.copyfile(ROOT / "evals" / name, evals / name)
        shutil.copyfile(
            ROOT / "evals" / "tasks" / "many-features.json",
            evals / "tasks" / "many-features.json",
        )
        task_id = "plain-note"
        (evals / "set2" / "tasks" / f"{task_id}.json").write_text(
            json.dumps(_set2_task(task_id), indent=2) + "\n",
            encoding="utf-8",
        )
        (repo / "skills").mkdir()
        (repo / "skills" / "catalog.json").write_text(
            json.dumps({"skills": []}) + "\n",
            encoding="utf-8",
        )
        return repo

    def _argv(self, run_dir, task_set, task_id):
        return [
            "--out", str(run_dir),
            "--task-set", str(task_set),
            "--tasks", task_id,
            "--arms", "without",
            "--models", "fake-m1",
            "--repeats", "1",
            "--seed", "4",
            "--budget", "0.5",
            "--timeout", "10",
            "--skills-commit", self.dummy_sha,
            "--agent-cmd", str(self.agent),
            "--max-attempts", "1",
        ]

    def _run(self, repo, argv):
        with contextlib.redirect_stdout(io.StringIO()):
            return run.main(argv, root=repo)

    def test_task_set_2_uses_set2_tasks_and_keeps_plain_text(self):
        repo = self._make_repo()
        run_dir = self.tmp_path / "run-set2"
        argv = self._argv(run_dir, 2, "plain-note")
        self.assertEqual(self._run(repo, argv), 0)

        expected_hash = _expected_set2_hash(repo, "plain-note", SET2_PLAIN)
        manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["task_set"], 2)
        self.assertIs(type(manifest["task_set"]), int)
        self.assertEqual(manifest["task_set_hash"], expected_hash)
        self.assertNotEqual(manifest["task_set_hash"], generate.task_set_hash(repo))
        self.assertEqual(manifest["tasks"], ["plain-note"])

        self.assertEqual(
            (run_dir / "prompts" / "plain-note.txt").read_text(encoding="utf-8"),
            "How many rows are in the table?",
        )
        self.assertEqual(
            json.loads((run_dir / "truth" / "plain-note.json").read_text(encoding="utf-8")),
            {"n": 1},
        )
        work = run_dir / "work" / "plain-note__without__fake-m1__r1.a1"
        self.assertEqual((work / "table.txt").read_bytes(), SET2_PLAIN.encode("utf-8"))
        self.assertFalse((work / "features.json").exists())

        records = [
            json.loads(line)
            for line in (run_dir / "records.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["task"], "plain-note")
        self.assertEqual(records[0]["task_set"], 2)
        self.assertIs(type(records[0]["task_set"]), int)
        self.assertEqual(records[0]["task_set_hash"], expected_hash)

        # The same task set may continue. The other set may not.
        self.assertEqual(self._run(repo, argv), 0)
        again = (run_dir / "records.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertEqual(len([line for line in again if line.strip()]), 1)

    def test_run_folder_refuses_the_other_task_set(self):
        repo = self._make_repo()
        started_as_1 = self.tmp_path / "run-from-1"
        argv_1 = self._argv(started_as_1, 1, "many-features")
        argv_2 = self._argv(started_as_1, 2, "plain-note")
        self.assertEqual(self._run(repo, argv_1), 0)
        with self.assertRaisesRegex(ValueError, "'task_set'"):
            self._run(repo, argv_2)
        self.assertEqual(
            len((started_as_1 / "records.jsonl").read_text(encoding="utf-8").splitlines()),
            1,
        )

        started_as_2 = self.tmp_path / "run-from-2"
        argv_2b = self._argv(started_as_2, 2, "plain-note")
        argv_1b = self._argv(started_as_2, 1, "many-features")
        self.assertEqual(self._run(repo, argv_2b), 0)
        with self.assertRaisesRegex(ValueError, "'task_set'"):
            self._run(repo, argv_1b)
        self.assertEqual(
            len((started_as_2 / "records.jsonl").read_text(encoding="utf-8").splitlines()),
            1,
        )

    def test_a_run_folder_from_before_set_2_continues_as_set_1_only(self):
        repo = self._make_repo()
        run_dir = self.tmp_path / "run-before-set2"
        argv = self._argv(run_dir, 1, "many-features")
        self.assertEqual(self._run(repo, argv), 0)
        manifest_path = run_dir / "manifest.json"
        records_path = run_dir / "records.jsonl"
        old_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        del old_manifest["task_set"]
        manifest_path.write_text(json.dumps(old_manifest), encoding="utf-8")

        with self.assertRaisesRegex(ValueError, "'task_set'"):
            self._run(repo, self._argv(run_dir, 2, "plain-note"))

        # Nothing was finished yet: the repeated command runs the cell.
        records_path.write_text("", encoding="utf-8")
        self.assertEqual(self._run(repo, argv), 0)
        lines = records_path.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 1)
        self.assertEqual(json.loads(lines[0])["task_set"], 1)
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(manifest["task_set"], 1)

    def test_prepare_workdir_rejects_an_unknown_task_set(self):
        with self.assertRaisesRegex(ValueError, "task set"):
            run.prepare_workdir(
                self.tmp_path / "wd",
                _set2_task("plain-note"),
                "without",
                task_set=9,
            )

    def test_rejects_a_task_set_other_than_1_or_2(self):
        with self.assertRaises(SystemExit) as raised:
            run.main(["--task-set", "3"])
        self.assertEqual(raised.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
