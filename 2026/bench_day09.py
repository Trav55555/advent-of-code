#!/usr/bin/env python3
"""Pinned CPU 2 benchmark for AoC 2026 Day 9 (Parts 1 & 2):
Pure Glyph 0 (gcc -O2 & clang -O2) vs Safe Rust (rustc -O wrapping & checked) vs Python 3.12.

Measures:
  1. Compile time (median of 3 builds) and binary size (bytes / KiB)
  2. End-to-end CLI wall time (pinned CPU 2, median of 15 interleaved runs)
  3. Pure compute-only time:
       - Glyph & Rust: (T(K) - T(1)) / (K - 1) with K=101 (median of 9 interleaved rounds)
       - Python 3.12: in-process parse()+solve() (zero startup, zero file I/O)
"""

import importlib.util
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path("/home/travers/projects/advent-of-code")
DAY_DIR = ROOT / "2026" / "09"
INPUT_PATH = DAY_DIR / "input.txt"
GLYPHC = Path("/home/travers/.local/bin/glyphc")
CLANG = "/home/travers/.local/opt/brew/bin/clang"
N_CLI_RUNS = 15
N_COMP_ROUNDS = 9
K_REPS = 101

RUST_PART1 = r'''
use std::{env, fs, hint::black_box};

#[inline]
fn char_to_mask(ch: u8) -> u8 {
    match ch {
        b'|' => 5,
        b'-' => 10,
        b'F' => 6,
        b'7' => 12,
        b'L' => 3,
        b'J' => 9,
        b'#' => 255,
        _ => 0,
    }
}

#[inline]
fn popcount4(m: u8) -> u8 {
    (m & 1) + ((m >> 1) & 1) + ((m >> 2) & 1) + ((m >> 3) & 1)
}

#[inline]
fn mask_cost(m: u8) -> u64 {
    match m {
        5 => 2,
        10 => 3,
        6 => 5,
        12 => 7,
        3 => 11,
        9 => 13,
        _ => 0,
    }
}

#[inline]
fn apply_edge(
    nb: usize,
    bit: u8,
    connect: bool,
    mask: &mut [u8],
    must: &mut [u8],
    forb: &mut [u8],
    queue: &mut Vec<usize>,
) {
    if mask[nb] != 0 {
        return;
    }
    if connect {
        must[nb] |= bit;
        if popcount4(must[nb]) == 2 {
            mask[nb] = must[nb];
            queue.push(nb);
        }
    } else {
        forb[nb] |= bit;
        if popcount4(forb[nb]) == 2 {
            mask[nb] = 15 ^ forb[nb];
            queue.push(nb);
        }
    }
}

fn solve_part1(input: &[u8]) -> u64 {
    let mut mask: Vec<u8> = Vec::with_capacity(input.len());
    let mut rows: usize = 0;
    let mut cols: usize = 0;
    for raw_line in input.split(|&b| b == b'\n') {
        let mut s = 0;
        let mut e = raw_line.len();
        while s < e && raw_line[s].is_ascii_whitespace() {
            s += 1;
        }
        while e > s && raw_line[e - 1].is_ascii_whitespace() {
            e -= 1;
        }
        if s == e {
            continue;
        }
        let line = &raw_line[s..e];
        if rows == 0 {
            cols = line.len();
        }
        for &ch in line {
            mask.push(char_to_mask(ch));
        }
        rows += 1;
    }
    if rows == 0 || cols == 0 {
        return 0;
    }

    let n = rows * cols;
    let mut must = vec![0u8; n];
    let mut forb = vec![0u8; n];
    let mut queue: Vec<usize> = Vec::with_capacity(n);

    for r in 0..rows {
        let row_off = r * cols;
        for c in 0..cols {
            let idx = row_off + c;
            if mask[idx] != 0 {
                continue;
            }
            let mut m: u8 = 0;
            let mut f: u8 = 0;

            if r == 0 {
                f |= 1;
            } else {
                let nm = mask[idx - cols];
                if nm == 255 {
                    f |= 1;
                } else if nm != 0 {
                    if (nm & 4) != 0 { m |= 1; } else { f |= 1; }
                }
            }

            if c + 1 == cols {
                f |= 2;
            } else {
                let nm = mask[idx + 1];
                if nm == 255 {
                    f |= 2;
                } else if nm != 0 {
                    if (nm & 8) != 0 { m |= 2; } else { f |= 2; }
                }
            }

            if r + 1 == rows {
                f |= 4;
            } else {
                let nm = mask[idx + cols];
                if nm == 255 {
                    f |= 4;
                } else if nm != 0 {
                    if (nm & 1) != 0 { m |= 4; } else { f |= 4; }
                }
            }

            if c == 0 {
                f |= 8;
            } else {
                let nm = mask[idx - 1];
                if nm == 255 {
                    f |= 8;
                } else if nm != 0 {
                    if (nm & 2) != 0 { m |= 8; } else { f |= 8; }
                }
            }

            must[idx] = m;
            forb[idx] = f;
            if popcount4(m) == 2 {
                mask[idx] = m;
                queue.push(idx);
            } else if popcount4(f) == 2 {
                mask[idx] = 15 ^ f;
                queue.push(idx);
            }
        }
    }

    let mut head: usize = 0;
    while head < queue.len() {
        let idx = queue[head];
        head += 1;
        let m = mask[idx];
        let r = idx / cols;
        let c = idx % cols;

        if r > 0 {
            apply_edge(idx - cols, 4, (m & 1) != 0, &mut mask, &mut must, &mut forb, &mut queue);
        }
        if c + 1 < cols {
            apply_edge(idx + 1, 8, (m & 2) != 0, &mut mask, &mut must, &mut forb, &mut queue);
        }
        if r + 1 < rows {
            apply_edge(idx + cols, 1, (m & 4) != 0, &mut mask, &mut must, &mut forb, &mut queue);
        }
        if c > 0 {
            apply_edge(idx - 1, 2, (m & 8) != 0, &mut mask, &mut must, &mut forb, &mut queue);
        }
    }

    let mut total: u64 = 0;
    for r in 0..rows {
        let row_off = r * cols;
        let base_r = (1 + r) as u64;
        for c in 0..cols {
            let cost = mask_cost(mask[row_off + c]);
            if cost != 0 {
                total += cost * (base_r + 1000 * (c as u64));
            }
        }
    }
    total
}

fn main() {
    let path = env::args().nth(1).unwrap_or_else(|| "input.txt".into());
    let reps: usize = env::args().nth(2).and_then(|s| s.parse().ok()).unwrap_or(1);
    let data = fs::read(path).unwrap();
    let mut ans = 0u64;
    for _ in 0..reps {
        ans = black_box(solve_part1(black_box(&data)));
    }
    println!("{}", ans);
}
'''

RUST_PART2 = r'''
use std::{env, fs, hint::black_box};

#[inline]
fn char_to_mask(ch: u8) -> u8 {
    match ch {
        b'|' => 5,
        b'-' => 10,
        b'F' => 6,
        b'7' => 12,
        b'L' => 3,
        b'J' => 9,
        b'#' => 255,
        _ => 0,
    }
}

#[inline]
fn mask_cost(m: u8) -> u64 {
    match m {
        5 => 2,
        10 => 3,
        6 => 5,
        12 => 7,
        3 => 11,
        9 => 13,
        _ => 0,
    }
}

#[derive(Clone, Copy)]
struct QEdge {
    u: u32,
    w: u32,
    val: u8,
}

const NO_CELL: u32 = u32::MAX;

#[inline]
fn push_h(h_idx: usize, u: u32, w: u32, val: u8, h: &mut [u8], queue: &mut Vec<QEdge>) {
    if h[h_idx] == 0 {
        h[h_idx] = val;
        queue.push(QEdge { u, w, val });
    }
}

#[inline]
fn push_v(v_idx: usize, u: u32, w: u32, val: u8, v: &mut [u8], queue: &mut Vec<QEdge>) {
    if v[v_idx] == 0 {
        v[v_idx] = val;
        queue.push(QEdge { u, w, val });
    }
}

#[inline]
fn check_cell(
    u: usize,
    rows: usize,
    cols: usize,
    is_obs: &[u8],
    ones: &[u8],
    zeros: &[u8],
    h: &mut [u8],
    v: &mut [u8],
    queue: &mut Vec<QEdge>,
) {
    if is_obs[u] != 0 {
        return;
    }
    let fill_val = if ones[u] == 2 && zeros[u] < 2 {
        1u8
    } else if zeros[u] == 2 && ones[u] < 2 {
        2u8
    } else {
        return;
    };

    let r = u / cols;
    let c = u - r * cols;
    let u32_id = u as u32;

    if v[u] == 0 {
        let up = if r > 0 { (u - cols) as u32 } else { NO_CELL };
        push_v(u, up, u32_id, fill_val, v, queue);
    }
    let h_east = u + r + 1;
    if h[h_east] == 0 {
        let rt = if c + 1 < cols { (u + 1) as u32 } else { NO_CELL };
        push_h(h_east, u32_id, rt, fill_val, h, queue);
    }
    let v_south = u + cols;
    if v[v_south] == 0 {
        let dn = if r + 1 < rows { (u + cols) as u32 } else { NO_CELL };
        push_v(v_south, u32_id, dn, fill_val, v, queue);
    }
    let h_west = u + r;
    if h[h_west] == 0 {
        let lt = if c > 0 { (u - 1) as u32 } else { NO_CELL };
        push_h(h_west, lt, u32_id, fill_val, h, queue);
    }
}

fn solve_part2(input: &[u8]) -> u64 {
    let mut init_mask: Vec<u8> = Vec::with_capacity(input.len());
    let mut rows: usize = 0;
    let mut cols: usize = 0;
    for raw_line in input.split(|&b| b == b'\n') {
        let mut s = 0;
        let mut e = raw_line.len();
        while s < e && raw_line[s].is_ascii_whitespace() {
            s += 1;
        }
        while e > s && raw_line[e - 1].is_ascii_whitespace() {
            e -= 1;
        }
        if s == e {
            continue;
        }
        let line = &raw_line[s..e];
        if rows == 0 {
            cols = line.len();
        }
        for &ch in line {
            init_mask.push(char_to_mask(ch));
        }
        rows += 1;
    }
    if rows == 0 || cols == 0 {
        return 0;
    }

    let n = rows * cols;
    let mut is_obs = vec![0u8; n];
    let mut total_traces: u32 = 0;
    for i in 0..n {
        if init_mask[i] == 255 {
            is_obs[i] = 1;
        } else {
            total_traces += 1;
        }
    }

    let mut h = vec![0u8; rows * (cols + 1)];
    let mut v = vec![0u8; (rows + 1) * cols];
    let mut ones = vec![0u8; n];
    let mut zeros = vec![0u8; n];
    let mut other_end: Vec<u32> = (0..n as u32).collect();
    let mut comp_len = vec![1u32; n];
    let mut queue: Vec<QEdge> = Vec::with_capacity(2 * n + rows + cols);

    for r in 0..rows {
        let row_h = r * (cols + 1);
        let row_u = r * cols;
        push_h(row_h, NO_CELL, row_u as u32, 1, &mut h, &mut queue);
        push_h(row_h + cols, (row_u + cols - 1) as u32, NO_CELL, 1, &mut h, &mut queue);
    }
    for c in 0..cols {
        push_v(c, NO_CELL, c as u32, 1, &mut v, &mut queue);
        push_v(rows * cols + c, ((rows - 1) * cols + c) as u32, NO_CELL, 1, &mut v, &mut queue);
    }

    for r in 0..rows {
        let row_u = r * cols;
        for c in 0..cols {
            let u = row_u + c;
            let m = init_mask[u];
            if m == 0 {
                continue;
            }
            let u32_id = u as u32;
            let up = if r > 0 { (u - cols) as u32 } else { NO_CELL };
            let rt = if c + 1 < cols { (u + 1) as u32 } else { NO_CELL };
            let dn = if r + 1 < rows { (u + cols) as u32 } else { NO_CELL };
            let lt = if c > 0 { (u - 1) as u32 } else { NO_CELL };
            if m == 255 {
                push_v(u, up, u32_id, 1, &mut v, &mut queue);
                push_h(u + r + 1, u32_id, rt, 1, &mut h, &mut queue);
                push_v(u + cols, u32_id, dn, 1, &mut v, &mut queue);
                push_h(u + r, lt, u32_id, 1, &mut h, &mut queue);
            } else {
                push_v(u, up, u32_id, if (m & 1) != 0 { 2 } else { 1 }, &mut v, &mut queue);
                push_h(u + r + 1, u32_id, rt, if (m & 2) != 0 { 2 } else { 1 }, &mut h, &mut queue);
                push_v(u + cols, u32_id, dn, if (m & 4) != 0 { 2 } else { 1 }, &mut v, &mut queue);
                push_h(u + r, lt, u32_id, if (m & 8) != 0 { 2 } else { 1 }, &mut h, &mut queue);
            }
        }
    }

    let mut head: usize = 0;
    while head < queue.len() {
        let item = queue[head];
        head += 1;
        let u32_a = item.u;
        let u32_b = item.w;
        let val = item.val;

        if u32_a != NO_CELL {
            let ua = u32_a as usize;
            if is_obs[ua] == 0 {
                if val == 2 { ones[ua] += 1; } else { zeros[ua] += 1; }
                check_cell(ua, rows, cols, &is_obs, &ones, &zeros, &mut h, &mut v, &mut queue);
            }
        }
        if u32_b != NO_CELL {
            let ub = u32_b as usize;
            if is_obs[ub] == 0 {
                if val == 2 { ones[ub] += 1; } else { zeros[ub] += 1; }
                check_cell(ub, rows, cols, &is_obs, &ones, &zeros, &mut h, &mut v, &mut queue);
            }
        }

        if val == 2 && u32_a != NO_CELL && u32_b != NO_CELL {
            let ua = u32_a as usize;
            let ub = u32_b as usize;
            if other_end[ua] != u32_b {
                let end_a = other_end[ua] as usize;
                let end_b = other_end[ub] as usize;
                let nlen = comp_len[ua] + comp_len[ub];
                other_end[end_a] = end_b as u32;
                other_end[end_b] = end_a as u32;
                comp_len[end_a] = nlen;
                comp_len[end_b] = nlen;

                if nlen < total_traces {
                    let (lo, hi) = if end_a < end_b { (end_a, end_b) } else { (end_b, end_a) };
                    let diff = hi - lo;
                    if diff == cols {
                        if v[hi] == 0 {
                            push_v(hi, lo as u32, hi as u32, 1, &mut v, &mut queue);
                        }
                    } else if diff == 1 {
                        let r_hi = hi / cols;
                        if hi - r_hi * cols != 0 {
                            let h_idx = hi + r_hi;
                            if h[h_idx] == 0 {
                                push_h(h_idx, lo as u32, hi as u32, 1, &mut h, &mut queue);
                            }
                        }
                    }
                }
            }
        }
    }

    let mut total: u64 = 0;
    for r in 0..rows {
        let row_u = r * cols;
        let base_r = (1 + r) as u64;
        for c in 0..cols {
            let u = row_u + c;
            if is_obs[u] != 0 {
                continue;
            }
            let mut m: u8 = 0;
            if v[u] == 2 { m |= 1; }
            if h[u + r + 1] == 2 { m |= 2; }
            if v[u + cols] == 2 { m |= 4; }
            if h[u + r] == 2 { m |= 8; }
            let cost = mask_cost(m);
            if cost != 0 {
                total += cost * (base_r + 1000 * (c as u64));
            }
        }
    }
    total
}

fn main() {
    let path = env::args().nth(1).unwrap_or_else(|| "input.txt".into());
    let reps: usize = env::args().nth(2).and_then(|s| s.parse().ok()).unwrap_or(1);
    let data = fs::read(path).unwrap();
    let mut ans = 0u64;
    for _ in 0..reps {
        ans = black_box(solve_part2(black_box(&data)));
    }
    println!("{}", ans);
}
'''


def make_glyph_rep_wrapper(src: Path, dst: Path, part: int) -> None:
    text = src.read_text()
    idx = text.index("pub fn main(")
    head = text[:idx]
    if "parse_u64" not in head:
        head = "import std.fmt.{parse_u64}\n" + head
    fn_name = f"solve_part{part}"
    new_main = f'''pub fn main(env: &Env) -> i32 ! IoError {{
    var input: Owned<u8> = Owned.new()
    read_input(&env, &input)?
    var reps: u64 = 1
    if env.count() >= 2 {{
        var rarg: Owned<u8> = Owned.new()
        _ = env.arg(1, &rarg)
        match parse_u64(rarg.view()) {{
            ok v => {{ reps = v }}
            err _ => {{}}
        }}
    }}
    var ans: u64 = 0
    for _ in 0..reps {{
        ans = {fn_name}(input.view())
    }}
    print_u64(ans)?
    write("\\n")?
    return 0
}}
'''
    dst.write_text(head + new_main)


def timed_build(cmd: list[str], n: int = 3) -> float:
    times = []
    for _ in range(n):
        t0 = time.perf_counter()
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        times.append((time.perf_counter() - t0) * 1000.0)
    return statistics.median(times)


def main():
    os.sched_setaffinity(0, {2})
    tmp = Path(tempfile.mkdtemp(prefix="aoc2026_day09_bench_"))
    try:
        _run_bench(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _run_bench(tmp: Path):

    # Load Python solution module
    spec = importlib.util.spec_from_file_location("day09_sol", DAY_DIR / "solution.py")
    py_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(py_mod)
    inp_text = INPUT_PATH.read_text()

    print(f"=== AoC 2026 Day 9 Benchmark (CPU 2 pinned) ===")
    print(f"Input: {INPUT_PATH} ({INPUT_PATH.stat().st_size} bytes)")
    print(f"Glyph: {GLYPHC}")
    print(f"Python: {sys.version.split()[0]}\n")

    build_rows = []
    cli_rows = []
    comp_rows = []

    for part in (1, 2):
        g_src = DAY_DIR / f"part{part}.glyph"
        g_rep_src = tmp / f"part{part}_rep.glyph"
        make_glyph_rep_wrapper(g_src, g_rep_src, part)

        r_src = tmp / f"part{part}.rs"
        r_src.write_text(RUST_PART1 if part == 1 else RUST_PART2)

        # CLI binaries (built directly from real part{1,2}.glyph)
        bg_gcc = tmp / f"g_gcc_p{part}"
        bg_clang = tmp / f"g_clang_p{part}"
        br_wrap = tmp / f"r_wrap_p{part}"
        br_chk = tmp / f"r_chk_p{part}"

        ct_g_gcc = timed_build([str(GLYPHC), "--bin", "--cc", "gcc", "--opt", "2", "-o", str(bg_gcc), str(g_src)])
        ct_g_clang = timed_build([str(GLYPHC), "--bin", "--cc", CLANG, "--opt", "2", "-o", str(bg_clang), str(g_src)])
        ct_r_wrap = timed_build(["rustc", "-C", "opt-level=3", "-o", str(br_wrap), str(r_src)])
        ct_r_chk = timed_build(["rustc", "-C", "opt-level=3", "-C", "overflow-checks=yes", "-o", str(br_chk), str(r_src)])

        sz_g_gcc = bg_gcc.stat().st_size
        sz_g_clang = bg_clang.stat().st_size
        sz_r_wrap = br_wrap.stat().st_size
        sz_r_chk = br_chk.stat().st_size

        build_rows.append((part, ct_g_gcc, sz_g_gcc, ct_g_clang, sz_g_clang, ct_r_wrap, sz_r_wrap, ct_r_chk, sz_r_chk))

        # Rep binaries for Glyph compute-only measurement
        bg_rep_gcc = tmp / f"g_rep_gcc_p{part}"
        bg_rep_clang = tmp / f"g_rep_clang_p{part}"
        subprocess.run([str(GLYPHC), "--bin", "--cc", "gcc", "--opt", "2", "-o", str(bg_rep_gcc), str(g_rep_src)], check=True)
        subprocess.run([str(GLYPHC), "--bin", "--cc", CLANG, "--opt", "2", "-o", str(bg_rep_clang), str(g_rep_src)], check=True)

        # Exact parity check across all arms
        py_fn = py_mod.part1 if part == 1 else py_mod.part2
        ans_py_in = str(py_fn(py_mod.parse(inp_text)))
        ans_py_cli = subprocess.check_output([sys.executable, str(DAY_DIR / "solution.py"), str(part), str(INPUT_PATH)], text=True).strip()
        ans_g_gcc = subprocess.check_output([str(bg_gcc), str(INPUT_PATH)], text=True).strip()
        ans_g_clang = subprocess.check_output([str(bg_clang), str(INPUT_PATH)], text=True).strip()
        ans_r_wrap = subprocess.check_output([str(br_wrap), str(INPUT_PATH)], text=True).strip()
        ans_r_chk = subprocess.check_output([str(br_chk), str(INPUT_PATH)], text=True).strip()
        ans_g_rep_gcc = subprocess.check_output([str(bg_rep_gcc), str(INPUT_PATH), "3"], text=True).strip()
        ans_g_rep_clang = subprocess.check_output([str(bg_rep_clang), str(INPUT_PATH), "3"], text=True).strip()
        ans_r_rep_wrap = subprocess.check_output([str(br_wrap), str(INPUT_PATH), "3"], text=True).strip()
        ans_r_rep_chk = subprocess.check_output([str(br_chk), str(INPUT_PATH), "3"], text=True).strip()

        all_ans = {ans_py_in, ans_py_cli, ans_g_gcc, ans_g_clang, ans_r_wrap, ans_r_chk,
                   ans_g_rep_gcc, ans_g_rep_clang, ans_r_rep_wrap, ans_r_rep_chk}
        assert len(all_ans) == 1, f"Part {part} answer mismatch: {all_ans}"
        print(f"Part {part} parity VERIFIED across all 10 arms: {ans_g_gcc}")

        # CLI wall time (interleaved)
        cli_arms = [
            ("g_gcc", [str(bg_gcc), str(INPUT_PATH)]),
            ("g_clang", [str(bg_clang), str(INPUT_PATH)]),
            ("r_wrap", [str(br_wrap), str(INPUT_PATH)]),
            ("r_chk", [str(br_chk), str(INPUT_PATH)]),
            ("py_cli", [sys.executable, str(DAY_DIR / "solution.py"), str(part), str(INPUT_PATH)]),
        ]
        cli_samples = {k: [] for k, _ in cli_arms}
        py_in_samples = []
        for _ in range(N_CLI_RUNS):
            for k, cmd in cli_arms:
                t0 = time.perf_counter()
                subprocess.run(cmd, stdout=subprocess.DEVNULL, check=True)
                cli_samples[k].append((time.perf_counter() - t0) * 1000.0)
            t0 = time.perf_counter()
            py_fn(py_mod.parse(inp_text))
            py_in_samples.append((time.perf_counter() - t0) * 1000.0)

        cli_rows.append((
            part,
            statistics.median(cli_samples["g_gcc"]),
            statistics.median(cli_samples["g_clang"]),
            statistics.median(cli_samples["r_wrap"]),
            statistics.median(cli_samples["r_chk"]),
            statistics.median(cli_samples["py_cli"]),
            statistics.median(py_in_samples),
        ))

        # Pure compute-only time via (T(K) - T(1)) / (K - 1)
        comp_arms = [
            ("g_gcc", bg_rep_gcc),
            ("g_clang", bg_rep_clang),
            ("r_wrap", br_wrap),
            ("r_chk", br_chk),
        ]
        comp_samples = {k: [] for k, _ in comp_arms}
        for _ in range(N_COMP_ROUNDS):
            for k, b in comp_arms:
                t0 = time.perf_counter()
                subprocess.run([str(b), str(INPUT_PATH), "1"], stdout=subprocess.DEVNULL, check=True)
                t1 = time.perf_counter() - t0
                t0 = time.perf_counter()
                subprocess.run([str(b), str(INPUT_PATH), str(K_REPS)], stdout=subprocess.DEVNULL, check=True)
                tk = time.perf_counter() - t0
                comp_samples[k].append(((tk - t1) / (K_REPS - 1)) * 1000.0)

        comp_rows.append((
            part,
            statistics.median(comp_samples["g_gcc"]),
            statistics.median(comp_samples["g_clang"]),
            statistics.median(comp_samples["r_wrap"]),
            statistics.median(comp_samples["r_chk"]),
            statistics.median(py_in_samples),
        ))

    print("\n=== 1. Compile Time (median of 3) & Binary Size ===")
    print("| Part | Glyph gcc -O2 | Glyph clang -O2 | Rust -O wrap | Rust -O checked |")
    print("|---:|---:|---:|---:|---:|")
    for p, cgg, sgg, cgc, sgc, crw, srw, crc, src_sz in build_rows:
        print(
            f"| P{p} | {cgg:.1f} ms / {sgg:,} B ({sgg/1024:.1f} KiB) "
            f"| {cgc:.1f} ms / {sgc:,} B ({sgc/1024:.1f} KiB) "
            f"| {crw:.1f} ms / {srw:,} B ({srw/1024:.1f} KiB) "
            f"| {crc:.1f} ms / {src_sz:,} B ({src_sz/1024:.1f} KiB) |"
        )

    print(f"\n=== 2. End-to-End CLI Wall Time (CPU 2, median of {N_CLI_RUNS} interleaved runs) ===")
    print("| Part | Glyph gcc (ms) | Glyph clang (ms) | Rust wrap (ms) | Rust chk (ms) | Python CLI (ms) | Py/Glyph(best) | Glyph(best)/Rust(chk) |")
    print("|---:|---:|---:|---:|---:|---:|---:|---:|")
    for p, gg, gc, rw, rc, pyc, pyi in cli_rows:
        bg = min(gg, gc)
        print(f"| P{p} | {gg:.3f} | {gc:.3f} | {rw:.3f} | {rc:.3f} | {pyc:.3f} | {pyc/bg:.1f}x | {bg/rc:.2f}x |")

    print(f"\n=== 3. Pure Compute-Only Time (CPU 2, K={K_REPS}, median of {N_COMP_ROUNDS} rounds; Python parse+solve) ===")
    print("| Part | Glyph gcc (ms) | Glyph clang (ms) | Rust wrap (ms) | Rust chk (ms) | Python solve (ms) | Py/Glyph(best) | Glyph(best)/Rust(wrap) | Glyph(best)/Rust(chk) |")
    print("|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for p, gg, gc, rw, rc, pyi in comp_rows:
        bg = min(gg, gc)
        print(f"| P{p} | {gg:.4f} | {gc:.4f} | {rw:.4f} | {rc:.4f} | {pyi:.3f} | {pyi/bg:.1f}x | {bg/rw:.2f}x | {bg/rc:.2f}x |")


if __name__ == "__main__":
    main()
