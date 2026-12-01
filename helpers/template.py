"""Solution file template used by the CLI scaffolder.

The CLI imports the file and calls parse(text), then part1(data) / part2(data).
Return None from a part you haven't written yet and the CLI will skip it.
"""

SOLUTION_TEMPLATE = """\
\"\"\"{year} Day {day}: ./aoc test {year} {day}  |  ./aoc run {year} {day}  |  ./aoc submit {year} {day}\"\"\"

from helpers.reader import ints


def parse(text: str):
    return text.splitlines()


def part1(data):
    return None


def part2(data):
    return None
"""
