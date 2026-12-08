"""CLI for Advent of Code project management.

Commands:
    new <year> <day>                 Scaffold a day: solution.py, input, example + expected answers
    test <year> <day> [part]         Run on test.txt and check against expected.txt
    run <year> <day> [part]          Run on input.txt, with timing
    submit <year> <day> [part]       Check the example, run on input.txt, submit the answer
    download <year>                  Bulk-download all available inputs for a year

[part] defaults to both parts (for submit: the first part you haven't solved).
"""

import argparse
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from helpers import runner
from helpers.template import SOLUTION_TEMPLATE


def get_project_root() -> Path:
    """Return the project root (parent of helpers/)."""
    return Path(__file__).resolve().parent.parent


def day_dir(year: int, day: int) -> Path:
    """Return the path to a day's directory."""
    return get_project_root() / str(year) / f"{day:02d}"


def rel(path: Path) -> Path:
    return path.relative_to(get_project_root())


def days_in_year(year: int) -> int:
    """AoC ran 25 days through 2024; from 2025 on it runs 12."""
    return 25 if year < 2025 else 12


# --------------------------------------------------------------------------- new


def cmd_new(args: argparse.Namespace) -> None:
    """Scaffold a day. Safe to re-run: never overwrites, only fills in gaps."""
    year, day = args.year, args.day
    if not 1 <= day <= days_in_year(year):
        sys.exit(f"{year} only has days 1-{days_in_year(year)}.")
    dd = day_dir(year, day)
    dd.mkdir(parents=True, exist_ok=True)

    solution = dd / "solution.py"
    legacy = [dd / "part1.py", dd / "part2.py"]
    if solution.exists() or any(p.exists() for p in legacy):
        print(f"  skip   {rel(solution)} (a solution already exists)")
    else:
        solution.write_text(SOLUTION_TEMPLATE.format(year=year, day=day))
        print(f"  create {rel(solution)}")

    input_path = dd / "input.txt"
    if input_path.exists() and input_path.stat().st_size > 0:
        print(f"  skip   {rel(input_path)} (already exists)")
    else:
        _download_input(year, day, input_path)

    _fetch_example(year, day, dd)

    print(f"\nhttps://adventofcode.com/{year}/day/{day}")
    print(f"Ready! Open {rel(solution)} and start solving.")


def _fetch_example(year: int, day: int, dd: Path) -> None:
    """Fill test.txt and expected.txt from the puzzle page's example, if empty."""
    test_path = dd / "test.txt"
    try:
        from aocd.models import Puzzle

        examples = Puzzle(year=year, day=day).examples
    except Exception as e:
        examples = []
        print(f"  warn   couldn't parse example from puzzle page: {e}")

    if not examples:
        if not test_path.exists():
            test_path.write_text("")
        runner.write_expected(dd, {})
        print(f"  todo   paste the example into {rel(test_path)} and answers into expected.txt")
        return

    example = examples[0]
    if not test_path.exists() or not test_path.read_text().strip():
        test_path.write_text(example.input_data.rstrip("\n") + "\n")
        print(f"  create {rel(test_path)} (from puzzle example)")
    else:
        print(f"  skip   {rel(test_path)} (already has content)")

    if runner.write_expected(dd, {1: example.answer_a, 2: example.answer_b}):
        print(f"  update {rel(dd / runner.EXPECTED_FILE)} {runner.read_expected(dd)}")
    print("         (example parsing is automatic: double-check it matches the puzzle)")


# --------------------------------------------------------------------------- run/test


def _parts(part: int | None) -> list[int]:
    return [part] if part else [1, 2]


def _has_glyph(dd: Path, parts: list[int]) -> bool:
    return any((dd / f"part{p}.glyph").exists() for p in parts)


def _build_glyph(script: Path) -> Path:
    """Compile a Glyph 0 solution with mtime caching, linking libglyph_rt.a when available."""
    glyph_dir = Path(os.environ.get("GLYPH_DIR", "/home/travers/projects/glyph"))
    glyphc = glyph_dir / "compiler" / "build" / "glyphc"
    std_dir = glyph_dir / "compiler" / "std"
    rt_dir = glyph_dir / "compiler" / "runtime"
    rt_lib = glyph_dir / "compiler" / "build" / "libglyph_rt.a"

    if not glyphc.exists():
        sys.exit(f"glyphc not found at {glyphc} (set GLYPH_DIR to your glyph repo)")

    build_dir = get_project_root() / ".build"
    build_dir.mkdir(exist_ok=True)
    rel_key = "_".join(script.relative_to(get_project_root()).with_suffix("").parts)
    c_path = build_dir / f"{rel_key}.c"
    bin_path = build_dir / rel_key

    need_build = (
        not bin_path.exists()
        or bin_path.stat().st_mtime < script.stat().st_mtime
        or bin_path.stat().st_mtime < glyphc.stat().st_mtime
    )
    if need_build:
        r = subprocess.run(
            [str(glyphc), "--main", "main", "--std", str(std_dir), "-o", str(c_path), str(script)],
            cwd=script.parent,
        )
        if r.returncode:
            sys.exit(r.returncode)
        rt_in = str(rt_lib) if rt_lib.exists() else str(rt_dir / "glyph_rt.c")
        r = subprocess.run(
            [
                "gcc", "-std=c99", "-O2", "-ffp-contract=off",
                f"-I{rt_dir}", str(c_path), rt_in,
                "-o", str(bin_path),
            ],
            cwd=script.parent,
        )
        if r.returncode:
            sys.exit(r.returncode)
    return bin_path


def _solve_glyph(dd: Path, part: int, input_file: str) -> tuple[str | None, float]:
    script = dd / f"part{part}.glyph"
    if not script.exists():
        return None, 0.0
    bin_path = _build_glyph(script)
    start = time.perf_counter()
    result = subprocess.run(
        [str(bin_path), input_file],
        cwd=dd,
        capture_output=True,
        text=True,
    )
    elapsed = time.perf_counter() - start
    if result.returncode:
        if result.stderr:
            sys.stderr.write(result.stderr)
        sys.exit(result.returncode)
    return result.stdout.strip(), elapsed


def cmd_run(args: argparse.Namespace) -> None:
    dd = day_dir(args.year, args.day)
    parts = _parts(args.part)
    _read_input(dd, "input.txt")
    if _has_glyph(dd, parts):
        for part in parts:
            answer, secs = _solve_glyph(dd, part, "input.txt")
            if answer is None:
                print(f"part{part}: (not implemented)")
            else:
                print(f"part{part}: {answer}   ({runner.format_time(secs)})")
        return

    text = _read_input(dd, "input.txt")
    script = dd / "solution.py"
    if not runner.is_modern(script):
        _run_legacy(dd, parts, "input.txt")
        return

    module = runner.load(script)
    for part in parts:
        answer, secs = runner.solve(module, text, part)
        if answer is None:
            print(f"part{part}: (not implemented)")
        else:
            print(f"part{part}: {answer}   ({runner.format_time(secs)})")


def cmd_test(args: argparse.Namespace) -> None:
    dd = day_dir(args.year, args.day)
    if not _check_example(dd, _parts(args.part)):
        sys.exit(1)


def _check_example(dd: Path, parts: list[int]) -> bool:
    """Run parts on test.txt and compare with expected.txt. True if nothing failed."""
    text = _read_input(dd, "test.txt")
    expected = runner.read_expected(dd)
    if _has_glyph(dd, parts):
        ok = True
        for part in parts:
            answer, secs = _solve_glyph(dd, part, "test.txt")
            want = expected.get(part)
            timing = f"({runner.format_time(secs)})"
            if answer is None:
                print(f"part{part}: (not implemented)")
            elif want is None:
                print(f"part{part}: {answer}   {timing}   (no expected answer in expected.txt)")
            elif str(answer) == want:
                print(f"part{part}: {answer}   {timing}   PASS")
            else:
                print(f"part{part}: {answer}   {timing}   FAIL (expected {want})")
                ok = False
        return ok

    script = dd / "solution.py"
    if not runner.is_modern(script):
        _run_legacy(dd, parts, "test.txt")
        return True

    module = runner.load(script)
    ok = True
    for part in parts:
        answer, secs = runner.solve(module, text, part)
        want = expected.get(part)
        timing = f"({runner.format_time(secs)})"
        if answer is None:
            print(f"part{part}: (not implemented)")
        elif want is None:
            print(f"part{part}: {answer}   {timing}   (no expected answer in expected.txt)")
        elif str(answer) == want:
            print(f"part{part}: {answer}   {timing}   PASS")
        else:
            print(f"part{part}: {answer}   {timing}   FAIL (expected {want})")
            ok = False
    return ok


# --------------------------------------------------------------------------- submit


def cmd_submit(args: argparse.Namespace) -> None:
    year, day = args.year, args.day
    dd = day_dir(year, day)
    script = dd / "solution.py"
    use_glyph = _has_glyph(dd, [1, 2])
    if not use_glyph and not runner.is_modern(script):
        sys.exit(f"submit needs {rel(script)} with parse/part1/part2 functions (or part1.glyph/part2.glyph).")

    from aocd import submit
    from aocd.models import Puzzle

    part = args.part
    if part is None:
        part = 2 if Puzzle(year=year, day=day).answered_a else 1

    test_path = dd / "test.txt"
    if test_path.exists() and test_path.read_text().strip():
        print("Checking example...")
        if not _check_example(dd, [part]) and not args.force:
            sys.exit("Example failed; not submitting. Use --force to submit anyway.")

    if use_glyph:
        _read_input(dd, "input.txt")
        answer, secs = _solve_glyph(dd, part, "input.txt")
    else:
        module = runner.load(script)
        answer, secs = runner.solve(module, _read_input(dd, "input.txt"), part)
    if answer is None:
        sys.exit(f"part{part} returned None; nothing to submit.")
    print(f"\nSubmitting part{part}: {answer}   ({runner.format_time(secs)})")
    submit(answer, part="a" if part == 1 else "b", day=day, year=year, reopen=False)

    if part == 1 and Puzzle(year=year, day=day).answered_a:
        print(f"\nPart 2 unlocked. Run `./aoc new {year} {day}` to pull its example answer.")


# --------------------------------------------------------------------------- token


def cmd_token(args: argparse.Namespace) -> None:
    """Build (if needed) and run the Glyph aoc-token browser cookie extractor."""
    tool_dir = get_project_root() / "tools" / "aoc-token"
    bin_path = tool_dir / "build" / "aoc-token"
    if not bin_path.exists():
        r = subprocess.run(["make", "-C", str(tool_dir), "release"])
        if r.returncode:
            sys.exit(r.returncode)
    cmd = [str(bin_path), "--browser", args.browser]
    if args.check:
        cmd.append("--check")
    result = subprocess.run(cmd)
    sys.exit(result.returncode)


# --------------------------------------------------------------------------- download


def cmd_download(args: argparse.Namespace) -> None:
    """Bulk-download all available inputs for a year."""
    year = args.year
    now = datetime.now()
    total_days = days_in_year(year)

    if now.year > year:
        max_day = total_days
    elif now.year == year and now.month == 12:
        max_day = min(now.day, total_days)
    else:
        max_day = 0

    if max_day == 0:
        print(f"No puzzles available yet for {year}.")
        return

    print(f"Downloading inputs for {year} (days 1-{max_day})...")
    for day in range(1, max_day + 1):
        dd = day_dir(year, day)
        dd.mkdir(parents=True, exist_ok=True)
        input_path = dd / "input.txt"
        if input_path.exists() and input_path.stat().st_size > 0:
            print(f"  skip   day {day:02d} (already exists)")
        else:
            _download_input(year, day, input_path)
            time.sleep(0.5)  # Be polite to the server


# --------------------------------------------------------------------------- helpers


def _download_input(year: int, day: int, dest: Path) -> None:
    try:
        from aocd import get_data

        dest.write_text(get_data(day=day, year=year))
        print(f"  download day {day:02d} input")
    except Exception as e:
        print(f"  FAIL   day {day:02d}: {e}")


def _read_input(dd: Path, name: str) -> str:
    path = dd / name
    if not path.exists() or not path.read_text().strip():
        sys.exit(f"Input file missing or empty: {rel(path)}")
    return path.read_text().rstrip("\n")


def _run_legacy(dd: Path, parts: list[int], input_file: str) -> None:
    """Run pre-2026 standalone scripts in a subprocess, from the day's directory."""
    year, day = int(dd.parent.name), int(dd.name)
    scripts: list[Path] = []
    for part in parts:
        candidates = [
            dd / f"part{part}.py",
            dd / "solution.py",
            dd / f"part-{part}.py",
            dd / f"part_{part}.py",
            dd / f"aoc-{year}-{day:02d}.py",
            dd / f"day_{day}.py",
        ]
        found = next((c for c in candidates if c.exists()), None)
        if found is None:
            sys.exit(f"No solution found for part {part} in {rel(dd)}")
        if found not in scripts:
            scripts.append(found)

    for script in scripts:
        result = subprocess.run(
            [sys.executable, script.name, input_file],
            cwd=dd,
            env={**os.environ, "PYTHONPATH": str(get_project_root())},
        )
        if result.returncode:
            sys.exit(result.returncode)


def main() -> None:
    parser = argparse.ArgumentParser(prog="aoc", description="Advent of Code project CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    def day_cmd(name: str, func, help: str, part: bool = True):
        p = sub.add_parser(name, help=help)
        p.add_argument("year", type=int)
        p.add_argument("day", type=int)
        if part:
            p.add_argument("part", type=int, nargs="?", choices=[1, 2])
        p.set_defaults(func=func)
        return p

    day_cmd("new", cmd_new, "Scaffold a day (safe to re-run)", part=False)
    day_cmd("test", cmd_test, "Run on test.txt and check expected.txt")
    day_cmd("run", cmd_run, "Run on input.txt with timing")
    p_submit = day_cmd("submit", cmd_submit, "Check example, then submit answer")
    p_submit.add_argument("--force", action="store_true", help="Submit even if the example fails")

    p_dl = sub.add_parser("download", help="Bulk-download inputs for a year")
    p_dl.add_argument("year", type=int)
    p_dl.set_defaults(func=cmd_download)

    p_tok = sub.add_parser("token", help="Extract AoC session cookie via Glyph aoc-token")
    p_tok.add_argument("--browser", choices=["auto", "firefox", "chrome"], default="auto")
    p_tok.add_argument("--check", action="store_true", help="Verify cookie without writing token file")
    p_tok.set_defaults(func=cmd_token)

    args = parser.parse_args()
    args.func(args)
