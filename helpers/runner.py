"""Load a solution module and run its parts with timing and answer checking."""

import time
from pathlib import Path
from types import ModuleType

EXPECTED_FILE = "expected.txt"


def is_modern(script: Path) -> bool:
    """True if the file follows the parse/part1/part2 convention."""
    return script.exists() and "def part1(" in script.read_text()


def load(script: Path) -> ModuleType:
    """Execute the solution from source every time (no .pyc), so edits made
    within the same second are never served from a stale bytecode cache."""
    module = ModuleType(f"aoc_{script.parent.parent.name}_{script.parent.name}")
    module.__file__ = str(script)
    exec(compile(script.read_text(), str(script), "exec"), module.__dict__)
    return module


def solve(module: ModuleType, text: str, part: int) -> tuple[object, float]:
    """Return (answer, seconds). Parses fresh per part so parts can mutate data."""
    start = time.perf_counter()
    data = module.parse(text) if hasattr(module, "parse") else text
    answer = getattr(module, f"part{part}")(data)
    return answer, time.perf_counter() - start


def format_time(seconds: float) -> str:
    if seconds < 1e-3:
        return f"{seconds * 1e6:.0f} µs"
    if seconds < 1:
        return f"{seconds * 1e3:.1f} ms"
    return f"{seconds:.2f} s"


def read_expected(day_dir: Path) -> dict[int, str]:
    """Parse expected.txt lines like 'part1 = 186276'. Blank values are omitted."""
    path = day_dir / EXPECTED_FILE
    expected: dict[int, str] = {}
    if not path.exists():
        return expected
    for line in path.read_text().splitlines():
        key, sep, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if sep and value and key in ("part1", "part2"):
            expected[int(key[-1])] = value
    return expected


def write_expected(day_dir: Path, answers: dict[int, str | None]) -> bool:
    """Fill in blank expected answers without overwriting existing ones.

    Returns True if the file changed.
    """
    current = read_expected(day_dir)
    merged = {p: current.get(p) or answers.get(p) or "" for p in (1, 2)}
    if all(current.get(p, "") == merged[p] for p in (1, 2)) and (
        day_dir / EXPECTED_FILE
    ).exists():
        return False
    body = "".join(f"part{p} = {merged[p]}\n" for p in (1, 2))
    (day_dir / EXPECTED_FILE).write_text(body)
    return True
