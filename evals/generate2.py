"""Generate synthetic eval data files and planted truth for task set 2.

Usage:
    python3 evals/generate2.py --task TASK.json --out DIR --truth TRUTH.json
    python3 evals/generate2.py --hash
"""

import argparse
import hashlib
import json
import random
import sys
from pathlib import Path

# Rule 4: every JSON data file carries this uid. The uid says nothing.
CANARY = "b3f1c6d2-8e47-4a90-b5d3-2f7c9e01a6d4"

# name -> callable(rng, params, canary) -> (files, truth)
# files maps a relative path to text. Text that is not JSON is kept as written.
# Later tasks add entries. The table starts empty.
GENERATORS = {}


def _is_integer(value):
    return isinstance(value, int) and not isinstance(value, bool)


def format_data_file(body):
    """Return JSON text for one data file, with the set-2 uid as the first key.

    `body` holds the other fields. It must not set `uid`. A generator puts
    this text in its files dict, or plain text for a file that is not JSON.
    `build` returns either one unchanged.
    """
    if not isinstance(body, dict):
        raise ValueError("data file body must be a JSON object")
    if "uid" in body:
        raise ValueError("data file body must not include 'uid'; the writer sets it")
    obj = {"uid": CANARY, **body}
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"


def build(task):
    """Build data files and planted truth from a task dict.

    Each file's text is returned as the generator wrote it. A data file that
    is not JSON is passed through unchanged.
    """
    if not isinstance(task, dict):
        raise ValueError("task must be a JSON object")
    gen = task.get("generator")
    if not isinstance(gen, dict):
        raise ValueError("task 'generator' must be a JSON object with a 'name'")

    name = gen.get("name")
    if not isinstance(name, str) or not name:
        raise ValueError("task generator is missing 'name'")
    if name not in GENERATORS:
        raise ValueError(f"unknown generator: {name!r}")

    seed = gen.get("seed")
    if not _is_integer(seed):
        raise ValueError(f"generator 'seed' must be an integer, got {seed!r}")

    params = gen.get("params")
    if not isinstance(params, dict):
        raise ValueError("generator 'params' must be a JSON object")

    canary = task.get("canary", CANARY)
    if not isinstance(canary, str) or not canary:
        raise ValueError("task 'canary' must be a non-empty string")

    rng = random.Random(seed)
    files, truth = GENERATORS[name](rng, params, canary)
    if not isinstance(files, dict) or not all(
        isinstance(file_name, str) and isinstance(content, str)
        for file_name, content in files.items()
    ):
        raise ValueError("generator must return a dict of file name to text")
    return files, truth


def task_set_hash(root):
    """Return hex SHA-256 over the set-2 task files, modules, and generated data.

    Covered paths: evals/set2/tasks/*.json, evals/generate.py,
    evals/generate2.py, evals/score.py, and the generated data files of those
    tasks. The framing matches set 1.
    """
    import score  # noqa: PLC0415

    root_path = Path(root)
    evals_dir = root_path / "evals"
    tasks_dir = evals_dir / "set2" / "tasks"
    if not tasks_dir.is_dir():
        raise ValueError(f"no task files found under {tasks_dir}")
    task_paths = sorted(tasks_dir.glob("*.json"))
    if not task_paths:
        raise ValueError(f"no task files found under {tasks_dir}")

    items = [
        ("evals/generate.py", (evals_dir / "generate.py").read_bytes()),
        ("evals/generate2.py", (evals_dir / "generate2.py").read_bytes()),
        ("evals/score.py", (evals_dir / "score.py").read_bytes()),
    ]
    for task_path in task_paths:
        rel_name = task_path.relative_to(root_path).as_posix()
        items.append((rel_name, task_path.read_bytes()))
        task = score.load_task(task_path)
        files, _ = build(task)
        for file_name, content in files.items():
            items.append((f"data/{task['id']}/{file_name}", content.encode("utf-8")))

    digest = hashlib.sha256()
    for name, raw in sorted(items, key=lambda pair: pair[0]):
        digest.update(name.encode("utf-8"))
        digest.update(b"\x00")
        digest.update(str(len(raw)).encode("ascii"))
        digest.update(b"\x00")
        digest.update(raw)
    return digest.hexdigest()


def _is_inside_dir(path, directory):
    dir_resolved = Path(directory).resolve()
    path_resolved = Path(path).resolve()
    return path_resolved == dir_resolved or path_resolved.is_relative_to(dir_resolved)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Generate synthetic set-2 eval data files and truth from a task JSON file."
    )
    parser.add_argument("--task", help="Path to task JSON file.")
    parser.add_argument("--out", help="Directory to write data files.")
    parser.add_argument(
        "--truth",
        help="Path to write truth JSON file (must be outside --out).",
    )
    parser.add_argument(
        "--hash",
        action="store_true",
        help="Print the hex SHA-256 task-set hash for this repository and exit.",
    )
    args = parser.parse_args(argv)

    if args.hash:
        if args.task or args.out or args.truth:
            parser.error("--hash cannot be combined with --task, --out, or --truth")
        repo_root = Path(__file__).resolve().parents[1]
        print(task_set_hash(repo_root))
        return 0

    if not args.task or not args.out or not args.truth:
        parser.error("--task, --out, and --truth are required unless --hash is given")

    if _is_inside_dir(args.truth, args.out):
        print(
            f"error: truth path {args.truth!r} must not be inside output directory {args.out!r}",
            file=sys.stderr,
        )
        return 2

    import score  # noqa: PLC0415

    task = score.load_task(args.task)
    files, truth = build(task)

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        (out_dir / name).write_text(content, encoding="utf-8")

    truth_path = Path(args.truth)
    truth_path.parent.mkdir(parents=True, exist_ok=True)
    truth_path.write_text(
        json.dumps(truth, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
