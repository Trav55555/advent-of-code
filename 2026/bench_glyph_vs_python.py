#!/usr/bin/env python3
"""Fair pinned benchmark: Glyph 0 (gcc -O2) vs Python 3 on AoC 2026 Days 1-8 (Parts 1 & 2).

Measures on a pinned core (median of N interleaved runs):
  1. Glyph CLI wall time (full process spawn + file read + solve + stdout)
  2. Python CLI wall time (full process spawn + file read + solve + stdout)
  3. Python in-process solve() time (zero interpreter startup, input already in RAM)
"""

import math
import os
import re
import statistics
import subprocess
import sys
import tempfile
import time
from collections import Counter, defaultdict, deque
from pathlib import Path

ROOT = Path("/home/travers/projects/advent-of-code")
BUILD = ROOT / ".build"
N_RUNS = 15

# ---------- Idiomatic, algorithm-matched Python 3 solvers ----------

PY_SOLVERS = {
    (1, 1): r'''
import sys
from collections import Counter
def solve(text: str) -> str:
    top3 = [k for k, _ in Counter(int(x) for x in text.split()).most_common(3)]
    return str(top3[0] * top3[1] * top3[2])
if __name__ == "__main__":
    print(solve(open(sys.argv[1]).read()))
''',
    (1, 2): r'''
import sys
from collections import Counter
def solve(text: str) -> str:
    bot3 = [k for k, _ in Counter(int(x) for x in text.split()).most_common()[-3:]]
    return str(bot3[0] * bot3[1] * bot3[2])
if __name__ == "__main__":
    print(solve(open(sys.argv[1]).read()))
''',
    (2, 1): r'''
import sys
COLS = {"r": 0, "o": 1, "y": 2, "g": 3, "b": 4, "v": 5}
def solve(text: str) -> str:
    cur = 0
    dist = 0
    for ch in text.strip():
        t = COLS[ch]
        dist += (t - cur) if t > cur else (6 - cur + t)
        cur = t
    return str(dist)
if __name__ == "__main__":
    print(solve(open(sys.argv[1]).read()))
''',
    (2, 2): r'''
import sys
def solve(text: str) -> str:
    s = text.strip()
    cnt = [s.count(c) for c in "roygbv"]
    cur = 0
    dist = 0
    while True:
        if cnt[cur]:
            dist += cnt[cur] * 6
            cnt[cur] = 0
        for step in (5, 4, 3, 2, 1):
            t = (cur + step) % 6
            if cnt[t]:
                dist += step
                cnt[t] -= 1
                cur = t
                break
        else:
            break
    return str(dist)
if __name__ == "__main__":
    print(solve(open(sys.argv[1]).read()))
''',
    (3, 1): r'''
import sys
def solve(text: str) -> str:
    rows = [line.strip() for line in text.splitlines() if line.strip()]
    H = len(rows)
    rb = [int("".join("1" if ch == "#" else "0" for ch in row[::-1]), 2) for row in rows]
    total = 0
    for r1 in range(H):
        b1 = rb[r1]
        for r2 in range(r1 + 1, H):
            c = b1 & rb[r2]
            if c:
                total += (c & (c >> (r2 - r1))).bit_count()
    return str(total)
if __name__ == "__main__":
    print(solve(open(sys.argv[1]).read()))
''',
    (3, 2): r'''
import sys
def solve(text: str) -> str:
    rows = [line.strip() for line in text.splitlines() if line.strip()]
    pts = [(r, c) for r, row in enumerate(rows) for c, ch in enumerate(row) if ch == "#"]
    pset = set(pts)
    total = 0
    for r0, c0 in pts:
        for r1, c1 in pts:
            dr = r1 - r0
            dc = c1 - c0
            if dr >= 0 and dc > 0:
                if (r1 + dc, c1 - dr) in pset and (r0 + dc, c0 - dr) in pset:
                    total += 1
    return str(total)
if __name__ == "__main__":
    print(solve(open(sys.argv[1]).read()))
''',
    (4, 1): r'''
import sys
def min_period(s: str) -> int:
    n = len(s)
    for p in range(1, n):
        ok = True
        for r in range(p):
            col = None
            for i in range(r, n, p):
                c = s[i]
                if c != "?":
                    if col is None:
                        col = c
                    elif col != c:
                        ok = False
                        break
            if not ok:
                break
        if ok:
            return p
    return n
def solve(text: str) -> str:
    return str(sum(min_period(line.strip()) for line in text.splitlines() if line.strip()))
if __name__ == "__main__":
    print(solve(open(sys.argv[1]).read()))
''',
    (4, 2): r'''
import sys
def solve(text: str) -> str:
    s = "".join(text.split())
    n = len(s)
    seen_ver = [0] * n
    seen_ch = [""] * n
    for p in range(1, n):
        ok = True
        r = 0
        for c in s:
            if c != "?":
                if seen_ver[r] != p:
                    seen_ver[r] = p
                    seen_ch[r] = c
                elif seen_ch[r] != c:
                    ok = False
                    break
            r += 1
            if r == p:
                r = 0
        if ok:
            return str(p)
    return str(n)
if __name__ == "__main__":
    print(solve(open(sys.argv[1]).read()))
''',
    (5, 1): r'''
import re, sys
def apply_btn(x: int, b: str) -> int:
    if b == "oct": return int(oct(x)[2:])
    if b == "bksp": return x // 10
    if b[0] == "*": return x * int(b[1:])
    if b[0] == "/": return x // int(b[1:])
    if "->" in b:
        a, c = b.split("->")
        r = str(x).replace(a, c)
        return int(r) if r else 0
    return int(b) if x == 0 else int(str(x) + b)
def solve(text: str) -> str:
    toks = re.findall(r"\[([^\]]+)\]", text)
    vis = {0}
    fr = [0]
    for _ in range(3):
        nf = []
        for x in fr:
            for b in toks:
                y = apply_btn(x, b)
                if y not in vis:
                    vis.add(y)
                    nf.append(y)
        fr = nf
    return str(sum(vis))
if __name__ == "__main__":
    print(solve(open(sys.argv[1]).read()))
''',
    (5, 2): r'''
import re, sys
from collections import deque
def apply_btn(x: int, b: str) -> int:
    if b == "oct": v = int(oct(x)[2:])
    elif b == "bksp": v = x // 10
    elif b[0] == "*": v = x * int(b[1:])
    elif b[0] == "/": v = x // int(b[1:])
    elif "->" in b:
        a, c = b.split("->")
        r = str(x).replace(a, c)
        v = int(r) if r else 0
    else:
        v = int(b) if x == 0 else int(str(x) + b)
    return x if v > 9999 else v
def solve(text: str) -> str:
    toks = re.findall(r"\[([^\]]+)\]", text)
    vis = bytearray(10000)
    vis[0] = 1
    q = deque([0])
    while q:
        x = q.popleft()
        for b in toks:
            y = apply_btn(x, b)
            if not vis[y]:
                vis[y] = 1
                q.append(y)
    return str(sum(i for i in range(10000) if vis[i]))
if __name__ == "__main__":
    print(solve(open(sys.argv[1]).read()))
''',
    (6, 1): r'''
import sys
from collections import defaultdict, deque
def solve(text: str) -> str:
    adj = defaultdict(set)
    for line in text.splitlines():
        line = line.strip()
        if not line: continue
        u_s, vs = line.split("-")
        u = int(u_s)
        for v_s in vs.split(","):
            v = int(v_s)
            adj[u].add(v); adj[v].add(u)
    dist = {u: 0 for u, nbs in adj.items() if len(nbs) <= 3}
    q = deque(dist.keys())
    while q:
        u = q.popleft()
        d = dist[u] + 1
        for v in adj[u]:
            if v not in dist:
                dist[v] = d
                q.append(v)
    return str(max(dist, key=dist.get))
if __name__ == "__main__":
    print(solve(open(sys.argv[1]).read()))
''',
    (6, 2): r'''
import sys
from collections import defaultdict
def solve(text: str) -> str:
    adj = defaultdict(set)
    for line in text.splitlines():
        line = line.strip()
        if not line: continue
        u_s, vs = line.split("-")
        u = int(u_s)
        for v_s in vs.split(","):
            v = int(v_s)
            adj[u].add(v); adj[v].add(u)
    corner = next(u for u, nbs in adj.items() if len(nbs) == 2)
    coords = {corner: (0, 0)}
    row0 = [corner]
    cur = corner
    while True:
        nb = next(v for v in adj[cur] if v not in coords and len(adj[v]) <= 3)
        coords[nb] = (0, len(row0))
        row0.append(nb)
        cur = nb
        if len(adj[cur]) == 2:
            break
    prev = row0
    for r in range(1, len(row0)):
        cur_r = []
        for c, u in enumerate(prev):
            nb = next(v for v in adj[u] if v not in coords)
            coords[nb] = (r, c)
            cur_r.append(nb)
        prev = cur_r
    def tf(r, c):
        return ((r,c),(r,-c),(-r,c),(-r,-c),(c,r),(c,-r),(-c,r),(-c,-r))
    t1s, t2s, t3s, tqs = tf(*coords[1]), tf(*coords[2]), tf(*coords[3]), tf(*coords[2026])
    for k in range(8):
        dx, dy = 47 - t1s[k][0], 30 - t1s[k][1]
        if (t2s[k][0] + dx, t2s[k][1] + dy) == (29, 59) and (t3s[k][0] + dx, t3s[k][1] + dy) == (56, 35):
            return f"{tqs[k][0] + dx},{tqs[k][1] + dy}"
    return "0,0"
if __name__ == "__main__":
    print(solve(open(sys.argv[1]).read()))
''',
    (7, 1): r'''
import sys
def solve(text: str) -> str:
    rules = {}
    for line in text.splitlines():
        line = line.strip()
        if not line: continue
        if " is at " in line:
            n, xy = line.split(" is at ")
            x, y = xy.split(",")
            rules[n] = (1, int(x), int(y))
        elif " is between " in line:
            n, ab = line.split(" is between ")
            a, b = ab.split(" and ")
            rules[n] = (3, a, b)
        elif " from " in line:
            n, rest = line.split(" is ")
            dxy, s = rest.split(" from ")
            dx, dy = dxy.split(",")
            rules[n] = (2, int(dx), int(dy), s)
    memo = {}
    stack = ["SHOVEL"]
    while stack:
        u = stack[-1]
        if u in memo:
            stack.pop()
            continue
        r = rules[u]
        if r[0] == 1:
            memo[u] = (r[1], r[2])
            stack.pop()
        elif r[0] == 2:
            if r[3] not in memo:
                stack.append(r[3])
            else:
                sx, sy = memo[r[3]]
                memo[u] = (sx + r[1], sy + r[2])
                stack.pop()
        else:
            if r[1] not in memo:
                stack.append(r[1])
            elif r[2] not in memo:
                stack.append(r[2])
            else:
                ax, ay = memo[r[1]]
                bx, by = memo[r[2]]
                memo[u] = ((ax + bx) // 2, (ay + by) // 2)
                stack.pop()
    sx, sy = memo["SHOVEL"]
    return f"{sx},{sy}"
if __name__ == "__main__":
    print(solve(open(sys.argv[1]).read()))
''',
    (7, 2): r'''
import sys
MOD = 1000000007
def solve(text: str) -> str:
    eqs = []
    for line in text.splitlines():
        line = line.strip()
        if not line: continue
        if " is at " in line:
            n, xy = line.split(" is at ")
            x, y = xy.split(",")
            eqs.append((1, n, "", "", int(x), int(y)))
        elif " is between " in line:
            n, ab = line.split(" is between ")
            a, b = ab.split(" and ")
            eqs.append((3, n, a, b, 0, 0))
        elif " from " in line:
            n, rest = line.split(" is ")
            dxy, s = rest.split(" from ")
            dx, dy = dxy.split(",")
            eqs.append((2, n, s, "", int(dx), int(dy)))
    # Connected component of X
    comp_vars = {"X"}
    comp_eqs = set()
    changed = True
    while changed:
        changed = False
        for i, e in enumerate(eqs):
            if i in comp_eqs: continue
            vs = (e[1],) if e[0] == 1 else ((e[1], e[2]) if e[0] == 2 else (e[1], e[2], e[3]))
            if any(v in comp_vars for v in vs):
                comp_eqs.add(i)
                for v in vs:
                    if v not in comp_vars:
                        comp_vars.add(v)
                        changed = True
    other_vars = [v for v in comp_vars if v != "X"]
    col_of = {v: i for i, v in enumerate(other_vars)}
    x_col = len(other_vars)
    col_of["X"] = x_col
    nvars = x_col + 1
    stride = nvars + 2
    mat = []
    for i in comp_eqs:
        e = eqs[i]
        row = [0] * stride
        if e[0] == 1:
            row[col_of[e[1]]] = (row[col_of[e[1]]] + 1) % MOD
            row[nvars] = e[4] % MOD
            row[nvars + 1] = e[5] % MOD
        elif e[0] == 2:
            row[col_of[e[1]]] = (row[col_of[e[1]]] + 1) % MOD
            row[col_of[e[2]]] = (row[col_of[e[2]]] - 1) % MOD
            row[nvars] = e[4] % MOD
            row[nvars + 1] = e[5] % MOD
        else:
            row[col_of[e[1]]] = (row[col_of[e[1]]] + 2) % MOD
            row[col_of[e[2]]] = (row[col_of[e[2]]] - 1) % MOD
            row[col_of[e[3]]] = (row[col_of[e[3]]] - 1) % MOD
        mat.append(row)
    nrows = len(mat)
    piv_row = 0
    x_row = -1
    for col in range(nvars):
        found = -1
        for r in range(piv_row, nrows):
            if mat[r][col]:
                found = r
                break
        if found == -1:
            continue
        if found != piv_row:
            mat[piv_row], mat[found] = mat[found], mat[piv_row]
        prow = mat[piv_row]
        inv = pow(prow[col], MOD - 2, MOD)
        if inv != 1:
            for c in range(col, stride):
                if prow[c]:
                    prow[c] = (prow[c] * inv) % MOD
        nz = [c for c in range(col + 1, stride) if prow[c]]
        for rr in range(nrows):
            if rr == piv_row:
                continue
            rrow = mat[rr]
            f = rrow[col]
            if not f:
                continue
            rrow[col] = 0
            for c in nz:
                rrow[c] = (rrow[c] - f * prow[c]) % MOD
        if col == x_col:
            x_row = piv_row
        piv_row += 1
        if piv_row == nrows:
            break
    ax = mat[x_row][nvars]
    ay = mat[x_row][nvars + 1]
    if ax > MOD // 2: ax -= MOD
    if ay > MOD // 2: ay -= MOD
    return f"{ax},{ay}"
if __name__ == "__main__":
    print(solve(open(sys.argv[1]).read()))
''',
    (8, 1): r'''
import math, re, sys
def solve(text: str) -> str:
    seed = re.search(r"Seed:\s*(\S+)", text).group(1)
    start = int(re.search(r"Password start:\s*(\d+)", text).group(1))
    length = int(re.search(r"Password length:\s*(\d+)", text).group(1))
    L = len(seed)
    out = []
    for i in range(length):
        p = start + i
        while p > L:
            t = p - L
            n = (math.isqrt(1 + 8 * t) - 1) // 2
            while n * (n + 1) // 2 < t:
                n += 1
            p = 2 * n - (t - (n - 1) * n // 2)
        out.append(seed[p - 1])
    return "".join(out)
if __name__ == "__main__":
    print(solve(open(sys.argv[1]).read()))
''',
    (8, 2): r'''
import math, re, sys
def solve(text: str) -> str:
    seed = re.search(r"Seed:\s*(\S+)", text).group(1)
    start = int(re.search(r"Password start:\s*(\d+)", text).group(1)) + 100000000000000
    length = int(re.search(r"Password length:\s*(\d+)", text).group(1))
    L = len(seed)
    out = []
    for i in range(length):
        p = start + i
        while p > L:
            t = p - L
            n = (math.isqrt(1 + 8 * t) - 1) // 2
            while n * (n + 1) // 2 < t:
                n += 1
            p = 2 * n - (t - (n - 1) * n // 2)
        out.append(seed[p - 1])
    return "".join(out)
if __name__ == "__main__":
    print(solve(open(sys.argv[1]).read()))
''',
}


def main():
    # Pin this benchmark harness and all children to CPU 2
    os.sched_setaffinity(0, {2})

    tmpdir = Path(tempfile.mkdtemp(prefix="aoc2026_py_bench_"))
    py_files = {}
    py_fns = {}
    for (d, p), src in PY_SOLVERS.items():
        fp = tmpdir / f"d{d:02d}_p{p}.py"
        fp.write_text(src)
        py_files[(d, p)] = fp
        ns = {}
        exec(compile(src, str(fp), "exec"), ns)
        py_fns[(d, p)] = ns["solve"]

    print(f"Pinned to CPU 2 | median of {N_RUNS} interleaved runs | Python {sys.version.split()[0]} vs Glyph 0 (gcc -O2)\n")
    print("| Day | Part | Glyph CLI (ms) | Python CLI (ms) | CLI Speedup | Python solve() only (ms) | Compute-vs-Glyph-CLI |")
    print("|---:|---:|---:|---:|---:|---:|---:|")

    glyph_cli_tot = 0.0
    py_cli_tot = 0.0
    py_solve_tot = 0.0
    cli_ratios = []
    comp_ratios = []

    for d in range(1, 9):
        inp_path = ROOT / "2026" / f"{d:02d}" / "input.txt"
        inp_text = inp_path.read_text()
        for p in (1, 2):
            g_bin = BUILD / f"2026_{d:02d}_part{p}"
            p_script = py_files[(d, p)]
            p_fn = py_fns[(d, p)]

            # Warmup & exact parity verification
            g_ans = subprocess.check_output([str(g_bin), str(inp_path)], text=True).strip()
            p_ans = subprocess.check_output([sys.executable, str(p_script), str(inp_path)], text=True).strip()
            p_in_ans = p_fn(inp_text)
            assert g_ans == p_ans == p_in_ans, f"Day {d} P{p} mismatch: {g_ans} vs {p_ans} vs {p_in_ans}"

            g_times = []
            p_cli_times = []
            p_in_times = []
            for _ in range(N_RUNS):
                t0 = time.perf_counter()
                subprocess.run([str(g_bin), str(inp_path)], stdout=subprocess.DEVNULL, check=True)
                g_times.append((time.perf_counter() - t0) * 1000.0)

                t0 = time.perf_counter()
                subprocess.run([sys.executable, str(p_script), str(inp_path)], stdout=subprocess.DEVNULL, check=True)
                p_cli_times.append((time.perf_counter() - t0) * 1000.0)

                # For fast in-process solves, run 5 reps per sample for sub-ms precision
                reps = 1 if (d, p) in ((3, 2), (4, 2), (7, 2)) else 10
                t0 = time.perf_counter()
                for _ in range(reps):
                    p_fn(inp_text)
                p_in_times.append(((time.perf_counter() - t0) * 1000.0) / reps)

            gm = statistics.median(g_times)
            pm = statistics.median(p_cli_times)
            sm = statistics.median(p_in_times)

            glyph_cli_tot += gm
            py_cli_tot += pm
            py_solve_tot += sm
            cli_ratios.append(pm / gm)
            comp_ratios.append(sm / gm)

            print(f"| {d} | {p} | {gm:.3f} | {pm:.3f} | **{pm/gm:.1f}x** | {sm:.3f} | {sm/gm:.2f}x |")

    geomean_cli = math.exp(sum(math.log(r) for r in cli_ratios) / len(cli_ratios))
    geomean_comp = math.exp(sum(math.log(r) for r in comp_ratios) / len(comp_ratios))
    print(f"| **Total** | **16** | **{glyph_cli_tot:.2f}** | **{py_cli_tot:.2f}** | **{py_cli_tot/glyph_cli_tot:.1f}x** | **{py_solve_tot:.2f}** | **{py_solve_tot/glyph_cli_tot:.1f}x** |")
    print(f"\nGeomean CLI speedup: {geomean_cli:.1f}x | Total CLI: {py_cli_tot:.1f} ms -> {glyph_cli_tot:.2f} ms ({py_cli_tot/glyph_cli_tot:.1f}x)")
    print(f"Total Python solve()-only (0 startup, 0 I/O) vs Glyph full CLI (incl. spawn+I/O): {py_solve_tot:.2f} ms vs {glyph_cli_tot:.2f} ms ({py_solve_tot/glyph_cli_tot:.1f}x)")


if __name__ == "__main__":
    main()
