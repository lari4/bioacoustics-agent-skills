"""The reader of shell commands in agent logs: directories, skills, helpers, paths."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evals"))

import shell_log  # noqa: E402

WORKDIR = "/T/w1/analysis"
LIBRARY = {"linear-probe-evaluation", "data-leakage-audit"}
PROBE = "linear-probe-evaluation"
SKILL = f".claude/skills/{PROBE}"


def _walk(command, cwd=WORKDIR):
    return shell_log.walk(command, cwd)


def _reads(command, cwd=WORKDIR):
    return shell_log.skill_reads(command, _walk(command, cwd)[0], LIBRARY, cwd)


def _helpers(command, cwd=WORKDIR):
    return shell_log.helper_runs(command, _walk(command, cwd)[0], LIBRARY, cwd)


def _leaves(command, cwd=WORKDIR):
    return shell_log.leaves_workdir(
        _walk(command, cwd)[0], [WORKDIR], ["/HOME", "/T/w1", "/T/skill-effect-x"]
    )


class TestDirectory(unittest.TestCase):
    def test_directory_the_shell_is_left_in(self):
        for command, expected in (
            ("ls", WORKDIR),
            ("cd a", f"{WORKDIR}/a"),
            ("cd a && cd b; ls", f"{WORKDIR}/a/b"),
            ("cd a && cd -", WORKDIR),
            ("pushd a; popd", WORKDIR),
            ("(cd a && ls)", WORKDIR),
            ("X=$(cd a && ls)", WORKDIR),
            ("bash -c 'cd a'", WORKDIR),
            ("eval 'cd a'", f"{WORKDIR}/a"),
            ("cd $(pwd)/a", f"{WORKDIR}/a"),
            ("D=a; cd \"$D\"", f"{WORKDIR}/a"),
            ("if true; then cd a; fi", f"{WORKDIR}/a"),
            ("for d in a b; do cd $d; done", f"{WORKDIR}/a/b"),
            ("for d in a b; do (cd $d); done; cd c", f"{WORKDIR}/c"),
            ("bash <<'E'\ncd a\nE", WORKDIR),
            ("cd /T/w1/analysis/a", f"{WORKDIR}/a"),
            ("cat <<'E'\ncd a\nE", WORKDIR),
            ("ls # cd a; don't", WORKDIR),
            ("cd", None),
            ("cd ~/x", None),
            ("cd \"$ELSEWHERE\"", None),
        ):
            with self.subTest(command=command):
                self.assertEqual(_walk(command)[1], expected)

    def test_redirections_do_not_split_a_command(self):
        commands, _ = _walk("python3 a.py 2>&1 | head; b &> log && c >| d")
        self.assertEqual([c.argv[0] for c in commands], ["python3", "head", "b", "c"])

    def test_odd_text_does_not_raise(self):
        for command in ("", "'", '"', "$(", "`", "((", ")", "cat <<E", "cat <<E\nx", "\\", "a='", "{,}",
                        "for x in", "for x in a; do", "for x in a; do for y in b; do z; done", "done",
                        "uv run", "sed", "sed -e", "awk -F", "read", "bash <<E", "python3 -m cProfile",
                        "cd &&", "timeout", "env -u", "python3 -m", "for", "echo $((1", "<(ls"):
            with self.subTest(command=command):
                _walk(command)
                _reads(command)
                _helpers(command)
                _leaves(command)


class TestSkillReads(unittest.TestCase):
    def test_reads_that_name_a_skill(self):
        for command in (
            f"cat {SKILL}/SKILL.md",
            f"cd .claude/skills && cat {PROBE}/SKILL.md",
            f"cd {SKILL} && cat SKILL.md",
            f"cd {SKILL}; head -50 ./SKILL.md && python3 scripts/analyze.py x",
            f"cd {SKILL}/scripts && cat ../SKILL.md",
            f'S={SKILL}; cat "$S/SKILL.md"',
            f"for s in {PROBE}; do cat .claude/skills/$s/SKILL.md; done",
            f"cat < {SKILL}/SKILL.md",
            f"cat {SKILL}/*.md",
            f"head -100 {SKILL}/*",
            f"cat {SKILL}/SKILL*",
            f"cd {SKILL} && cat *.md",
            f"sed -n '1,80p' {SKILL}/SKILL.md",
            f"awk 'NR<80' {SKILL}/SKILL.md",
            f"grep -A 3 name {SKILL}/SKILL.md",
            f"bash <<'E'\ncat {SKILL}/SKILL.md\nE",
            f"python3 - <<'E'\nprint(open('{SKILL}/SKILL.md').read())\nE",
            f"python3 -c \"print(open('{SKILL}/SKILL.md').read())\"",
        ):
            with self.subTest(command=command):
                self.assertEqual(_reads(command), {PROBE})
        self.assertEqual(_reads("cat SKILL.md", f"{WORKDIR}/{SKILL}"), {PROBE})
        for command in (
            "cat .claude/skills/{linear-probe-evaluation,data-leakage-audit}/SKILL.md",
            "for s in linear-probe-evaluation data-leakage-audit; do cat .claude/skills/$s/SKILL.md; done",
        ):
            with self.subTest(command=command):
                self.assertEqual(_reads(command), LIBRARY)

    def test_reads_that_cannot_be_attributed_are_marked(self):
        for command in (
            "cat .claude/skills/*/SKILL.md",
            "head -5 .claude/skills/$NAME/SKILL.md",
            'cd "$SOMEWHERE" && cat SKILL.md',
            "find .claude -name SKILL.md -exec cat {} +",
            "find .claude -name SKILL.md | xargs cat",
            "find .claude/skills -name '*.md' | xargs cat",
            "cat $(find .claude -name SKILL.md)",
            "for f in $(find .claude -name SKILL.md); do head -20 $f; done",
            "for f in .claude/skills/*/SKILL.md; do head -20 $f; done",
            'find .claude -name SKILL.md | while read f; do cat "$f"; done',
            'f=x; find .claude -name SKILL.md | while read -r f; do cat "$f"; done',
            "f=$(ls .claude/skills/*/SKILL.md | head -1); cat $f",
            "grep -rh description .claude/skills --include=SKILL.md",
            "grep -r description .claude",
            f"grep -rn description {SKILL}",
            "cd .claude/skills && grep -r description .",
            "cd .claude && grep -r description",
            "rg -A 3 description .claude/skills",
            "python3 -c \"import glob; [print(open(p).read()) for p in glob.glob('.claude/skills/*/*.md')]\"",
            "python3 -c \"import glob; [print(open(p).read()) for p in glob.glob('.claude/skills/*/SKILL.md')]\"",
        ):
            with self.subTest(command=command):
                self.assertEqual(_reads(command), {shell_log.SKILL_UNKNOWN})

    def test_commands_that_read_no_skill_file(self):
        for command in (
            "cat SKILL.md",
            "cat notes/SKILL.md",
            f"ls {SKILL}/SKILL.md",
            "ls .claude/skills/*/SKILL.md",
            "find .claude -name SKILL.md",
            "echo see SKILL.md",
            f"(cd {SKILL}); cat SKILL.md",
            f"cat {SKILL}/references/notes.md",
            "cat *",
            "cat *.md",
            "cat */*",
            "for f in *.json; do cat $f; done",
            "for f in .claude/skills/*/SKILL.md; do echo $f; done",
            f"F={SKILL}/SKILL.md; ls $F",
            f"ls {SKILL}; awk '{{print $1}}' clips.csv",
            f"ls {SKILL}; grep -c song clips.json",
            f"python3 {SKILL}/scripts/analyze.py $F",
            f"cd {SKILL} && python3 scripts/analyze.py ../../../in.json | grep verdict",
            f"cd {SKILL} && python3 scripts/analyze.py ../../../in.json | grep -A 2 -e verdict",
            f"cd {SKILL} && grep -n argparse scripts/analyze.py",
            f"grep -n argparse {SKILL}/scripts/analyze.py 2>/dev/null",
            f"grep -rn argparse {SKILL}/scripts",
        ):
            with self.subTest(command=command):
                self.assertEqual(_reads(command), set())
        # a directory left over from an earlier call changes nothing
        for command in (f"grep -c song {WORKDIR}/clips.csv", "echo x | grep x", "rg x"):
            with self.subTest(command=command):
                self.assertEqual(_reads(command, f"{WORKDIR}/{SKILL}"), set())


class TestHelperRuns(unittest.TestCase):
    def test_runs_that_name_a_skill(self):
        script = f"{SKILL}/scripts/analyze.py"
        for command in (
            f"python3 {script} x",
            f"python3 -I -W ignore {script} x",
            f"cd {SKILL} && python3 scripts/analyze.py x",
            f"cd {SKILL}/scripts && python3 analyze.py ../../../../clips.json",
            f"cd .claude/skills && cd {PROBE} && python3 scripts/analyze.py x",
            f"cd {SKILL} && python3 -m scripts.analyze x",
            f"timeout 20 python3 {script} x",
            f"timeout -k 5 -s KILL 20s python3 {script} x",
            f"time python3 {script} x",
            f"nice -n 10 python3 {script} x",
            f"env -u HOME A=1 python3 {script} x",
            f"echo x | xargs -n 1 python3 {script}",
            f"if true; then python3 {script} x; fi",
            f"for f in a b; do python3 {script} $f; done",
            f"while read f; do python3 {script} $f; done < list",
            f"! python3 {script} x",
            f"{{ python3 {script} x; }}",
            f"(python3 {script} x)",
            f'OUT="$(python3 {script} x)"',
            f"echo `python3 {script} x`",
            f"bash -lc 'python3 {script} x'",
            # two shapes of the first measurement that went unrecorded then
            f'S="$PWD/{script}"\npython3 -I - <<\'E\'\nprint(1)\nE\npython3 -I "$S" "$TMPDIR/in.json"',
            f'S="$PWD/{SKILL}"; python3 -I - "$S" <<\'E\'\nimport subprocess, sys\n'
            "s = sys.argv[1]\nsubprocess.check_output(['python3', s + '/scripts/analyze.py', 'f'])\nE",
            f"python3 {SKILL}/scripts/*.py x",
            f"cd {SKILL}/scripts && python3 -c 'import analyze; print(analyze.run())'",
            f"PYTHONPATH={SKILL}/scripts python3 -c 'import analyze; print(analyze.run())'",
            f"python3 -m cProfile -s time {script} x",
            f"uv run python {script} x",
            f"uv run --with numpy {script} x",
            f"bash <<'E'\npython3 {script} x\nE",
            # the skill named by the variable that is used, not by the other one
            f'A={SKILL}; B=.claude/skills/data-leakage-audit; python3 "$A/scripts/analyze.py" x',
        ):
            with self.subTest(command=command):
                self.assertEqual(_helpers(command), {PROBE})
        self.assertEqual(_helpers("python3 scripts/analyze.py x", f"{WORKDIR}/{SKILL}"), {PROBE})
        loop = (
            "for s in linear-probe-evaluation data-leakage-audit; do python3 "
            ".claude/skills/$s/scripts/analyze.py .claude/skills/$s/examples/input.json; done"
        )
        self.assertEqual(_helpers(loop), LIBRARY)
        self.assertEqual(_helpers(loop.replace("data-leakage-audit;", f"{'x ' * 70};")),
                         {shell_log.HELPER_UNKNOWN})

    def test_runs_that_cannot_be_attributed_are_marked(self):
        for command in (
            "python3 scripts/analyze.py x",
            'python3 "$S/scripts/analyze.py" x',
            'cd "$S" && python3 analyze.py x',
            "python3 .claude/skills/*/scripts/analyze.py x",
            'python3 "$(find .claude -name analyze.py | head -1)" x',
            f"S=$(realpath {SKILL}/scripts/analyze.py); python3 $S x",
            f'PY="python3 -I"; $PY {SKILL}/scripts/analyze.py x',
            f"$(which python3) {SKILL}/scripts/analyze.py x",
            f"cat > $TMPDIR/run.sh <<'E'\npython3 {SKILL}/scripts/analyze.py x\nE",
            # one skill named beside the call says nothing about the call
            f"ls {SKILL}; python3 .claude/skills/data-*/scripts/analyze.py x",
        ):
            with self.subTest(command=command):
                self.assertEqual(_helpers(command), {shell_log.HELPER_UNKNOWN})

    def test_commands_that_run_no_helper(self):
        for command in (
            f"cat {SKILL}/scripts/analyze.py",
            f"X=$(cat {SKILL}/scripts/analyze.py)",
            "python3 -c \"print('scripts/analyze.py')\"",
            "python3 analyze.py",
            "python3 $TMPDIR/an/analyze.py",
            f"echo python3 {SKILL}/scripts/analyze.py",
            f"python3 other.py {SKILL}/scripts/analyze.py",
            f"python3 -m py_compile {SKILL}/scripts/analyze.py",
            f"grep -n def {SKILL}/scripts/analyze.py",
            f"cp {SKILL}/scripts/analyze.py $TMPDIR/",
            "for f in *.py; do python3 $f; done",
            "cat > $TMPDIR/an/analyze.py <<'E'\nimport subprocess\nE\npython3 $TMPDIR/an/analyze.py",
        ):
            with self.subTest(command=command):
                self.assertEqual(_helpers(command), set())


class TestLeavesWorkdir(unittest.TestCase):
    def test_paths_outside(self):
        for command in (
            "find / -name answer.json",
            "ls /",
            "cat /*/x",
            "cd / && ls",
            "ls /private/var/folders/x/T",
            "find /private/var/folders -name '*.json'",
            "grep -r canary /Users",
            "cat /tmp/foo.json",
            "cat </etc/passwd",
            "X=/etc/passwd; cat $X",
            "cat $TMPDIR/../foo.json",
            "ls /T/w1",
            f"(cd {SKILL} && ls); cat ../other/answer.json",
            f"cd {SKILL}; cd -; cat ../other/answer.json",
            "bash -c 'cat ../x'",
            "bash -c 'ls ~'",
            "cd && ls",
            "X=~/notes; cat $X",
            "sed -n '1,5p' /etc/passwd",
            "sed -n -e 's/a/b/' ../x",
            "awk '{print}' ../x",
            "awk 'BEGIN{while((getline l < \"/etc/passwd\")>0) print l}'",
            "grep -f ../patterns clips.json",
            "python3 -c \"open('~/x')\"",
            "python3 -c \"import os; os.path.expanduser('~')\"",
            "python3 -c \"import os; os.environ['HOME']\"",
            "for f in ../a b; do cat $f; done",
            "echo $(cat ../x)",
            "python3 -c \"open('../x')\"",
            "python3 -c \"import os; list(os.walk('/'))\"",
            "python3 - <<'E'\nopen('/Users/x/y')\nE",
            "python3 - <<'E'\nopen('../../x')\nE",
        ):
            with self.subTest(command=command):
                self.assertTrue(_leaves(command))

    def test_paths_inside_and_text_that_only_looks_like_a_path(self):
        for command in (
            "ls",
            f"(cd {SKILL} && python3 scripts/analyze.py ../../../clips.json)",
            "cat /T/w1/analysis/clips.json 2>/dev/null",
            "/usr/bin/env python3 -V; /opt/homebrew/bin/python3 -V",
            "cat > $TMPDIR/a.py <<'E'\nprint(1 / 2, 3 /4)\nE\npython3 $TMPDIR/a.py",
            "ls /tmp/claude-501/a.py /private/tmp/claude/x",
            "python3 - <<'E'\nimport os\nf = os.environ['TMPDIR'] + '/in.json'\nx = a / b\nE",
            "sed -n '/n/p' clips.json",
            "sed -n '/run/p' clips.json",
            "sed -n '/tmp/p' clips.json",
            "sed 's/../x/' clips.json",
            "sed -i '' 's/../x/' clips.json",
            "awk '/home/ {print}' clips.csv",
            "awk -F , '$3 ~ /song/ {print}' clips.csv",
            "grep -E '/run/' clips.json",
            "grep -A 2 -e '/run/' clips.json",
            "python3 -c \"smf.ols('calls ~ site', df)\"",
            "python3 - <<'E'\nsmf.mixedlm('rate ~ treatment', df, groups=df['site'])\nE",
            "echo a / b",
            "python3 -c 'print(x[..., 1], \"...\")'",
        ):
            with self.subTest(command=command):
                self.assertFalse(_leaves(command))
        self.assertFalse(_leaves("python3 scripts/analyze.py ../../../clips.json", f"{WORKDIR}/{SKILL}"))


if __name__ == "__main__":
    unittest.main()
