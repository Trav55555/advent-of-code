# advent-of-code

## Setup

Install [uv](https://docs.astral.sh/uv/). `./aoc` creates the environment on first run.
Put your AoC session cookie in `~/.config/aocd/token`. To grab it from your browser:
`uvx --from advent-of-code-data --with browser-cookie3 aocd-token`

## Daily loop

```
./aoc new 2026 1        # solution.py, input.txt, test.txt + expected.txt from the example
./aoc test 2026 1       # run on test.txt, PASS/FAIL against expected.txt
./aoc run 2026 1        # run on input.txt, with timing
./aoc submit 2026 1     # re-checks the example, then submits the next unsolved part
./aoc new 2026 1        # after part 1: fills in part 2's expected answer
```

A solution defines `parse(text)`, `part1(data)` and `part2(data)`; return `None` for a part you haven't written.
Puzzle inputs are git-ignored ([AoC asks](https://adventofcode.com/about#faq_copying) that they not be shared).

## 2023
## 2024
## 2025
## 2026
