# 2026 Day 1: Dusty Shed

## Part 1

**Input:** one integer ID per line (~2,000 lines in `input.txt`).

**Task:** find the 3 IDs that occur most often, and output their product.

**Example** (`test.txt`) → `186276`

| ID | count |
|----|-------|
| 57 | 6 |
| 43 | 5 |
| 76 | 4 |
| 78 | 3 |
| 45 | 2 |
| 55 | 1 |

Top 3 = 57, 43, 76 → 57 × 43 × 76 = 186276.

**Approach:** frequency count (`collections.Counter`), take `most_common(3)`, multiply the keys (`math.prod`). O(n).

**Edge cases to check:** ties for 3rd place (the puzzle assumes a clear top 3; check that your input has one). Parse as `int` so whitespace doesn't create separate keys.

## Part 2

Locked until Part 1 is solved.
