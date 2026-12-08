#!/usr/bin/env python3
"""Fair pinned benchmark: Glyph 0 (gcc -O2 & clang -O2) vs Safe Rust (rustc 1.96 -O & checked).

Compares across all 16 AoC 2026 parts (Days 1-8, Parts 1 & 2) on CPU 2:
  1. Compile time & binary size (Glyph vs Rust)
  2. End-to-end CLI wall time (16/16 parts, median of 15 interleaved runs)
  3. Pure compute-only time on the 4 compute-heavy parts (3.2, 4.2, 5.2, 7.2)
     via (T(K) - T(1)) / (K - 1) eliminating execve & file I/O, comparing:
       - Glyph (gcc -O2)        [checked integers + bounds checks]
       - Glyph (clang -O2)      [checked integers + bounds checks]
       - Safe Rust (-O)         [default release: wrapping integers + bounds checks]
       - Safe Rust (-O checked) [-C overflow-checks=yes: matches Glyph semantics]
"""

import math
import os
import statistics
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path("/home/travers/projects/advent-of-code")
GLYPHC = Path("/home/travers/projects/glyph/compiler/build/glyphc")
STD_DIR = Path("/home/travers/projects/glyph/compiler/std")
RT_DIR = Path("/home/travers/projects/glyph/compiler/runtime")
CLANG = "/home/travers/.local/opt/brew/bin/clang"
N_RUNS = 15

RUST_SOLVERS = {
    (1, 1): r'''
use std::{env, fs};
fn solve(input: &str) -> i64 {
    let mut ids: Vec<i64> = input.split_whitespace().filter_map(|s| s.parse().ok()).collect();
    ids.sort_unstable();
    let (mut c0, mut c1, mut c2) = (0usize, 0usize, 0usize);
    let (mut id0, mut id1, mut id2) = (0i64, 0i64, 0i64);
    let mut i = 0;
    while i < ids.len() {
        let cur = ids[i];
        let mut j = i + 1;
        while j < ids.len() && ids[j] == cur { j += 1; }
        let cnt = j - i;
        if cnt > c0 { c2 = c1; id2 = id1; c1 = c0; id1 = id0; c0 = cnt; id0 = cur; }
        else if cnt > c1 { c2 = c1; id2 = id1; c1 = cnt; id1 = cur; }
        else if cnt > c2 { c2 = cnt; id2 = cur; }
        i = j;
    }
    id0 * id1 * id2
}
fn main() {
    let path = env::args().nth(1).unwrap_or_else(|| "input.txt".into());
    let data = fs::read_to_string(path).unwrap();
    println!("{}", solve(&data));
}
''',
    (1, 2): r'''
use std::{env, fs};
fn solve(input: &str) -> i64 {
    let mut ids: Vec<i64> = input.split_whitespace().filter_map(|s| s.parse().ok()).collect();
    ids.sort_unstable();
    let (mut c0, mut c1, mut c2) = (usize::MAX, usize::MAX, usize::MAX);
    let (mut id0, mut id1, mut id2) = (0i64, 0i64, 0i64);
    let mut i = 0;
    while i < ids.len() {
        let cur = ids[i];
        let mut j = i + 1;
        while j < ids.len() && ids[j] == cur { j += 1; }
        let cnt = j - i;
        if cnt < c0 { c2 = c1; id2 = id1; c1 = c0; id1 = id0; c0 = cnt; id0 = cur; }
        else if cnt < c1 { c2 = c1; id2 = id1; c1 = cnt; id1 = cur; }
        else if cnt < c2 { c2 = cnt; id2 = cur; }
        i = j;
    }
    id0 * id1 * id2
}
fn main() {
    let path = env::args().nth(1).unwrap_or_else(|| "input.txt".into());
    let data = fs::read_to_string(path).unwrap();
    println!("{}", solve(&data));
}
''',
    (2, 1): r'''
use std::{env, fs};
fn solve(input: &[u8]) -> u64 {
    let mut cur = 0u64;
    let mut dist = 0u64;
    for &b in input {
        let t = match b { b'r'=>0, b'o'=>1, b'y'=>2, b'g'=>3, b'b'=>4, b'v'=>5, _=>continue };
        dist += if t > cur { t - cur } else { 6 - cur + t };
        cur = t;
    }
    dist
}
fn main() {
    let path = env::args().nth(1).unwrap_or_else(|| "input.txt".into());
    let data = fs::read(path).unwrap();
    println!("{}", solve(&data));
}
''',
    (2, 2): r'''
use std::{env, fs};
fn solve(input: &[u8]) -> u64 {
    let mut cnt = [0u64; 6];
    for &b in input {
        let t = match b { b'r'=>0, b'o'=>1, b'y'=>2, b'g'=>3, b'b'=>4, b'v'=>5, _=>continue };
        cnt[t] += 1;
    }
    let mut cur = 0usize;
    let mut dist = 0u64;
    loop {
        if cnt[cur] > 0 { dist += cnt[cur] * 6; cnt[cur] = 0; }
        let mut found = false;
        for step in (1..=5).rev() {
            let t = (cur + step) % 6;
            if cnt[t] > 0 {
                dist += step as u64;
                cnt[t] -= 1;
                cur = t;
                found = true;
                break;
            }
        }
        if !found { break; }
    }
    dist
}
fn main() {
    let path = env::args().nth(1).unwrap_or_else(|| "input.txt".into());
    let data = fs::read(path).unwrap();
    println!("{}", solve(&data));
}
''',
    (3, 1): r'''
use std::{env, fs};
fn solve(input: &[u8]) -> u64 {
    let rows: Vec<&[u8]> = input.split(|&b| b == b'\n')
        .map(|l| l.strip_suffix(b"\r").unwrap_or(l))
        .filter(|l| !l.is_empty()).collect();
    let h = rows.len();
    let w = rows[0].len();
    let wpr = (w + 63) / 64;
    let mut bits = vec![0u64; h * wpr];
    for r in 0..h {
        for c in 0..w {
            if rows[r][c] == b'#' { bits[r * wpr + c / 64] |= 1u64 << (c % 64); }
        }
    }
    let mut common = vec![0u64; wpr];
    let mut total = 0u64;
    for r1 in 0..h {
        let b1 = r1 * wpr;
        for r2 in (r1 + 1)..h {
            let d = r2 - r1;
            if d >= w { break; }
            let b2 = r2 * wpr;
            for k in 0..wpr { common[k] = bits[b1 + k] & bits[b2 + k]; }
            let ws = d / 64;
            let bs = d % 64;
            for k in 0..(wpr - ws) {
                let lo = common[k + ws];
                let shifted = if bs == 0 { lo } else {
                    let mut s = lo >> bs;
                    if k + ws + 1 < wpr { s |= common[k + ws + 1] << (64 - bs); }
                    s
                };
                total += (common[k] & shifted).count_ones() as u64;
            }
        }
    }
    total
}
fn main() {
    let path = env::args().nth(1).unwrap_or_else(|| "input.txt".into());
    let data = fs::read(path).unwrap();
    println!("{}", solve(&data));
}
''',
    (3, 2): r'''
use std::{env, fs};
fn solve(input: &[u8]) -> u64 {
    let rows: Vec<&[u8]> = input.split(|&b| b == b'\n')
        .map(|l| l.strip_suffix(b"\r").unwrap_or(l))
        .filter(|l| !l.is_empty()).collect();
    let h = rows.len();
    let w = rows[0].len();
    let mut grid = vec![0u8; h * w];
    let mut pts: Vec<(i64, i64)> = Vec::new();
    for r in 0..h {
        for c in 0..w {
            if rows[r][c] == b'#' {
                grid[r * w + c] = 1;
                pts.push((r as i64, c as i64));
            }
        }
    }
    let hi = h as i64;
    let wi = w as i64;
    let mut total = 0u64;
    for &(r0, c0) in &pts {
        for &(r1, c1) in &pts {
            let dr = r1 - r0;
            let dc = c1 - c0;
            if dr >= 0 && dc > 0 {
                let r2 = r1 + dc;
                let c2 = c1 - dr;
                let r3 = r0 + dc;
                let c3 = c0 - dr;
                if r2 >= 0 && r2 < hi && c2 >= 0 && c2 < wi && r3 >= 0 && r3 < hi && c3 >= 0 && c3 < wi {
                    if grid[(r2 as usize) * w + (c2 as usize)] != 0 && grid[(r3 as usize) * w + (c3 as usize)] != 0 {
                        total += 1;
                    }
                }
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
    for _ in 0..reps { ans = solve(&data); }
    println!("{}", ans);
}
''',
    (4, 1): r'''
use std::{env, fs};
fn has_period(s: &[u8], p: usize) -> bool {
    for r in 0..p {
        let mut color = b'?';
        let mut i = r;
        while i < s.len() {
            let c = s[i];
            if c != b'?' {
                if color == b'?' { color = c; }
                else if color != c { return false; }
            }
            i += p;
        }
    }
    true
}
fn solve(input: &[u8]) -> u64 {
    let mut total = 0u64;
    for line in input.split(|&b| b == b'\n') {
        let s = line.strip_suffix(b"\r").unwrap_or(line);
        if s.is_empty() { continue; }
        let mut ans = s.len();
        for p in 1..s.len() {
            if has_period(s, p) { ans = p; break; }
        }
        total += ans as u64;
    }
    total
}
fn main() {
    let path = env::args().nth(1).unwrap_or_else(|| "input.txt".into());
    let data = fs::read(path).unwrap();
    println!("{}", solve(&data));
}
''',
    (4, 2): r'''
use std::{env, fs};
fn solve(input: &[u8]) -> u64 {
    let s: Vec<u8> = input.iter().copied().filter(|b| !b.is_ascii_whitespace()).collect();
    let n = s.len();
    let mut seen_ver = vec![0usize; n];
    let mut seen_ch = vec![0u8; n];
    for p in 1..n {
        let mut ok = true;
        let mut r = 0usize;
        for &c in &s {
            if c != b'?' {
                if seen_ver[r] != p {
                    seen_ver[r] = p;
                    seen_ch[r] = c;
                } else if seen_ch[r] != c {
                    ok = false;
                    break;
                }
            }
            r += 1;
            if r == p { r = 0; }
        }
        if ok { return p as u64; }
    }
    n as u64
}
fn main() {
    let path = env::args().nth(1).unwrap_or_else(|| "input.txt".into());
    let reps: usize = env::args().nth(2).and_then(|s| s.parse().ok()).unwrap_or(1);
    let data = fs::read(path).unwrap();
    let mut ans = 0u64;
    for _ in 0..reps { ans = solve(&data); }
    println!("{}", ans);
}
''',
    (5, 1): r'''
use std::{collections::HashSet, env, fs};
enum Btn { Append(u64, u64), Mul(u64), Div(u64), Rep(Vec<u8>, Vec<u8>), Oct, Bksp }
fn parse_btns(input: &[u8]) -> Vec<Btn> {
    let mut out = Vec::new();
    let mut i = 0;
    while i < input.len() {
        if input[i] != b'[' { i += 1; continue; }
        let mut j = i + 1;
        while j < input.len() && input[j] != b']' { j += 1; }
        let tok = std::str::from_utf8(&input[i+1..j]).unwrap().trim();
        i = j + 1;
        if tok == "oct" { out.push(Btn::Oct); }
        else if tok == "bksp" { out.push(Btn::Bksp); }
        else if let Some(rest) = tok.strip_prefix('*') { out.push(Btn::Mul(rest.parse().unwrap())); }
        else if let Some(rest) = tok.strip_prefix('/') { out.push(Btn::Div(rest.parse().unwrap())); }
        else if let Some((a, b)) = tok.split_once("->") { out.push(Btn::Rep(a.as_bytes().to_vec(), b.as_bytes().to_vec())); }
        else { out.push(Btn::Append(tok.parse().unwrap(), 10u64.pow(tok.len() as u32))); }
    }
    out
}
fn apply(cur: u64, b: &Btn, src: &mut Vec<u8>, dst: &mut Vec<u8>) -> u64 {
    match b {
        Btn::Append(v, p10) => if cur == 0 { *v } else { cur * p10 + v },
        Btn::Mul(v) => cur * v,
        Btn::Div(v) => cur / v,
        Btn::Bksp => cur / 10,
        Btn::Oct => {
            if cur == 0 { return 0; }
            src.clear();
            let mut n = cur;
            while n > 0 { src.push((n % 8) as u8); n /= 8; }
            src.iter().rev().fold(0u64, |acc, &d| acc * 10 + d as u64)
        }
        Btn::Rep(from, to) => {
            use std::io::Write;
            src.clear();
            write!(src, "{}", cur).unwrap();
            dst.clear();
            let mut i = 0;
            while i < src.len() {
                if !from.is_empty() && i + from.len() <= src.len() && &src[i..i+from.len()] == from.as_slice() {
                    dst.extend_from_slice(to);
                    i += from.len();
                } else { dst.push(src[i]); i += 1; }
            }
            dst.iter().fold(0u64, |acc, &c| acc * 10 + (c - b'0') as u64)
        }
    }
}
fn solve(input: &[u8]) -> u64 {
    let btns = parse_btns(input);
    let mut vis: HashSet<u64> = HashSet::new();
    let mut fr = vec![0u64];
    vis.insert(0);
    let (mut src, mut dst) = (Vec::new(), Vec::new());
    for _ in 0..3 {
        let mut nf = Vec::new();
        for &cur in &fr {
            for b in &btns {
                let y = apply(cur, b, &mut src, &mut dst);
                if vis.insert(y) { nf.push(y); }
            }
        }
        fr = nf;
    }
    vis.into_iter().sum()
}
fn main() {
    let path = env::args().nth(1).unwrap_or_else(|| "input.txt".into());
    let data = fs::read(path).unwrap();
    println!("{}", solve(&data));
}
''',
    (5, 2): r'''
use std::{env, fs};
enum Btn { Append(u64, u64), Mul(u64), Div(u64), Rep(Vec<u8>, Vec<u8>), Oct, Bksp }
fn parse_btns(input: &[u8]) -> Vec<Btn> {
    let mut out = Vec::new();
    let mut i = 0;
    while i < input.len() {
        if input[i] != b'[' { i += 1; continue; }
        let mut j = i + 1;
        while j < input.len() && input[j] != b']' { j += 1; }
        let tok = std::str::from_utf8(&input[i+1..j]).unwrap().trim();
        i = j + 1;
        if tok == "oct" { out.push(Btn::Oct); }
        else if tok == "bksp" { out.push(Btn::Bksp); }
        else if let Some(rest) = tok.strip_prefix('*') { out.push(Btn::Mul(rest.parse().unwrap())); }
        else if let Some(rest) = tok.strip_prefix('/') { out.push(Btn::Div(rest.parse().unwrap())); }
        else if let Some((a, b)) = tok.split_once("->") { out.push(Btn::Rep(a.as_bytes().to_vec(), b.as_bytes().to_vec())); }
        else { out.push(Btn::Append(tok.parse().unwrap(), 10u64.pow(tok.len().min(5) as u32))); }
    }
    out
}
fn apply(cur: u64, b: &Btn, src: &mut Vec<u8>, dst: &mut Vec<u8>) -> u64 {
    let v = match b {
        Btn::Append(val, p10) => if cur == 0 { *val } else { cur * p10 + val },
        Btn::Mul(val) => cur * val,
        Btn::Div(val) => cur / val,
        Btn::Bksp => cur / 10,
        Btn::Oct => {
            if cur == 0 { 0 } else {
                src.clear();
                let mut n = cur;
                while n > 0 { src.push((n % 8) as u8); n /= 8; }
                let mut acc = 0u64;
                for &d in src.iter().rev() { acc = acc * 10 + d as u64; if acc > 9999 { break; } }
                acc
            }
        }
        Btn::Rep(from, to) => {
            src.clear();
            let mut n = cur;
            if n == 0 { src.push(b'0'); }
            else { while n > 0 { src.push(b'0' + (n % 10) as u8); n /= 10; } src.reverse(); }
            dst.clear();
            let mut i = 0;
            while i < src.len() {
                if !from.is_empty() && i + from.len() <= src.len() && &src[i..i+from.len()] == from.as_slice() {
                    dst.extend_from_slice(to);
                    i += from.len();
                } else { dst.push(src[i]); i += 1; }
            }
            let mut acc = 0u64;
            for &c in dst.iter() { acc = acc * 10 + (c - b'0') as u64; if acc > 9999 { break; } }
            acc
        }
    };
    if v > 9999 { cur } else { v }
}
fn solve(input: &[u8]) -> u64 {
    let btns = parse_btns(input);
    let mut vis = [0u8; 10000];
    let mut q = Vec::with_capacity(10000);
    vis[0] = 1;
    q.push(0u64);
    let (mut src, mut dst) = (Vec::with_capacity(16), Vec::with_capacity(16));
    let mut qh = 0;
    while qh < q.len() {
        let cur = q[qh];
        qh += 1;
        for b in &btns {
            let y = apply(cur, b, &mut src, &mut dst);
            if vis[y as usize] == 0 {
                vis[y as usize] = 1;
                q.push(y);
            }
        }
    }
    let mut total = 0u64;
    for i in 0..10000 { if vis[i] != 0 { total += i as u64; } }
    total
}
fn main() {
    let path = env::args().nth(1).unwrap_or_else(|| "input.txt".into());
    let reps: usize = env::args().nth(2).and_then(|s| s.parse().ok()).unwrap_or(1);
    let data = fs::read(path).unwrap();
    let mut ans = 0u64;
    for _ in 0..reps { ans = solve(&data); }
    println!("{}", ans);
}
''',
    (6, 1): r'''
use std::{collections::HashMap, env, fs};
fn solve(input: &str) -> u64 {
    let mut id_to_idx: HashMap<u64, usize> = HashMap::new();
    let mut idx_to_id: Vec<u64> = Vec::new();
    let mut edges: Vec<(usize, usize)> = Vec::new();
    let intern = |id: u64, m: &mut HashMap<u64, usize>, v: &mut Vec<u64>| -> usize {
        if let Some(&idx) = m.get(&id) { idx } else { let idx = v.len(); v.push(id); m.insert(id, idx); idx }
    };
    for line in input.lines() {
        let line = line.trim();
        if line.is_empty() { continue; }
        let (l, r) = line.split_once('-').unwrap();
        let u = intern(l.trim().parse().unwrap(), &mut id_to_idx, &mut idx_to_id);
        for tok in r.split(',') {
            let v = intern(tok.trim().parse().unwrap(), &mut id_to_idx, &mut idx_to_id);
            if u != v { edges.push((u, v)); edges.push((v, u)); }
        }
    }
    let n = idx_to_id.len();
    edges.sort_unstable();
    edges.dedup();
    let mut start = vec![0usize; n + 1];
    let mut adj = Vec::with_capacity(edges.len());
    let mut deg = vec![0usize; n];
    let mut cur_u = 0;
    for (u, v) in edges {
        while cur_u < u { cur_u += 1; start[cur_u] = adj.len(); }
        adj.push(v);
        deg[u] += 1;
    }
    while cur_u < n { cur_u += 1; start[cur_u] = adj.len(); }
    let mut dist = vec![usize::MAX; n];
    let mut q = Vec::with_capacity(n);
    for v in 0..n { if deg[v] <= 3 { dist[v] = 0; q.push(v); } }
    let mut qh = 0;
    while qh < q.len() {
        let u = q[qh]; qh += 1;
        let d = dist[u] + 1;
        for &nb in &adj[start[u]..start[u+1]] {
            if dist[nb] == usize::MAX { dist[nb] = d; q.push(nb); }
        }
    }
    let best = (0..n).max_by_key(|&v| dist[v]).unwrap();
    idx_to_id[best]
}
fn main() {
    let path = env::args().nth(1).unwrap_or_else(|| "input.txt".into());
    let data = fs::read_to_string(path).unwrap();
    println!("{}", solve(&data));
}
''',
    (6, 2): r'''
use std::{collections::HashMap, env, fs};
fn sym(r: i64, c: i64, k: usize) -> (i64, i64) {
    match k { 0=>(r,c), 1=>(r,-c), 2=>(-r,c), 3=>(-r,-c), 4=>(c,r), 5=>(c,-r), 6=>(-c,r), _=>(-c,-r) }
}
fn solve(input: &str) -> (i64, i64) {
    let mut id_to_idx: HashMap<u64, usize> = HashMap::new();
    let mut idx_to_id: Vec<u64> = Vec::new();
    let mut edges: Vec<(usize, usize)> = Vec::new();
    let intern = |id: u64, m: &mut HashMap<u64, usize>, v: &mut Vec<u64>| -> usize {
        if let Some(&idx) = m.get(&id) { idx } else { let idx = v.len(); v.push(id); m.insert(id, idx); idx }
    };
    for line in input.lines() {
        let line = line.trim();
        if line.is_empty() { continue; }
        let (l, r) = line.split_once('-').unwrap();
        let u = intern(l.trim().parse().unwrap(), &mut id_to_idx, &mut idx_to_id);
        for tok in r.split(',') {
            let v = intern(tok.trim().parse().unwrap(), &mut id_to_idx, &mut idx_to_id);
            if u != v { edges.push((u, v)); edges.push((v, u)); }
        }
    }
    let n = idx_to_id.len();
    edges.sort_unstable();
    edges.dedup();
    let mut start = vec![0usize; n + 1];
    let mut adj = Vec::with_capacity(edges.len());
    let mut deg = vec![0usize; n];
    let mut cur_u = 0;
    for (u, v) in edges {
        while cur_u < u { cur_u += 1; start[cur_u] = adj.len(); }
        adj.push(v);
        deg[u] += 1;
    }
    while cur_u < n { cur_u += 1; start[cur_u] = adj.len(); }
    let corner = (0..n).find(|&v| deg[v] == 2).unwrap();
    let mut placed = vec![false; n];
    let mut cr = vec![0i64; n];
    let mut cc = vec![0i64; n];
    placed[corner] = true;
    let mut prev_row = vec![corner];
    let mut cur = corner;
    loop {
        let nb = adj[start[cur]..start[cur+1]].iter().copied().find(|&v| !placed[v] && deg[v] <= 3).unwrap();
        placed[nb] = true;
        cc[nb] = prev_row.len() as i64;
        prev_row.push(nb);
        cur = nb;
        if deg[cur] == 2 { break; }
    }
    let side = prev_row.len();
    let mut cur_row = Vec::with_capacity(side);
    for r in 1..side {
        cur_row.clear();
        for c in 0..side {
            let above = prev_row[c];
            let nb = adj[start[above]..start[above+1]].iter().copied().find(|&v| !placed[v]).unwrap();
            placed[nb] = true;
            cr[nb] = r as i64;
            cc[nb] = c as i64;
            cur_row.push(nb);
        }
        std::mem::swap(&mut prev_row, &mut cur_row);
    }
    let (i1, i2, i3, iq) = (id_to_idx[&1], id_to_idx[&2], id_to_idx[&3], id_to_idx[&2026]);
    for k in 0..8 {
        let (t1x, t1y) = sym(cr[i1], cc[i1], k);
        let (dx, dy) = (47 - t1x, 30 - t1y);
        let (t2x, t2y) = sym(cr[i2], cc[i2], k);
        let (t3x, t3y) = sym(cr[i3], cc[i3], k);
        if (t2x + dx, t2y + dy) == (29, 59) && (t3x + dx, t3y + dy) == (56, 35) {
            let (tqx, tqy) = sym(cr[iq], cc[iq], k);
            return (tqx + dx, tqy + dy);
        }
    }
    (0, 0)
}
fn main() {
    let path = env::args().nth(1).unwrap_or_else(|| "input.txt".into());
    let data = fs::read_to_string(path).unwrap();
    let (x, y) = solve(&data);
    println!("{},{}", x, y);
}
''',
    (7, 1): r'''
use std::{collections::HashMap, env, fs};
enum Rule { None, At(i64, i64), From(i64, i64, usize), Between(usize, usize) }
fn intern<'a>(s: &'a str, p: &mut HashMap<&'a str, usize>, r: &mut Vec<Rule>) -> usize {
    if let Some(&id) = p.get(s) { id } else { let id = r.len(); p.insert(s, id); r.push(Rule::None); id }
}
fn solve(input: &str) -> (i64, i64) {
    let mut pool: HashMap<&str, usize> = HashMap::new();
    let mut rules: Vec<Rule> = Vec::new();
    for line in input.lines() {
        let line = line.trim();
        if line.is_empty() { continue; }
        if let Some((l, rhs)) = line.split_once(" is at ") {
            let (xs, ys) = rhs.split_once(',').unwrap();
            let id = intern(l.trim(), &mut pool, &mut rules);
            rules[id] = Rule::At(xs.trim().parse().unwrap(), ys.trim().parse().unwrap());
        } else if let Some((l, rhs)) = line.split_once(" is between ") {
            let (a, b) = rhs.split_once(" and ").unwrap();
            let id = intern(l.trim(), &mut pool, &mut rules);
            let aid = intern(a.trim(), &mut pool, &mut rules);
            let bid = intern(b.trim(), &mut pool, &mut rules);
            rules[id] = Rule::Between(aid, bid);
        } else if let Some((l, rhs)) = line.split_once(" is ") {
            let (dxy, src) = rhs.split_once(" from ").unwrap();
            let (xs, ys) = dxy.split_once(',').unwrap();
            let id = intern(l.trim(), &mut pool, &mut rules);
            let sid = intern(src.trim(), &mut pool, &mut rules);
            rules[id] = Rule::From(xs.trim().parse().unwrap(), ys.trim().parse().unwrap(), sid);
        }
    }
    let target = pool["SHOVEL"];
    let n = rules.len();
    let mut done = vec![false; n];
    let mut rx = vec![0i64; n];
    let mut ry = vec![0i64; n];
    let mut stack = vec![target];
    while let Some(&u) = stack.last() {
        if done[u] { stack.pop(); continue; }
        match rules[u] {
            Rule::At(x, y) => { rx[u] = x; ry[u] = y; done[u] = true; stack.pop(); }
            Rule::From(dx, dy, a) => {
                if !done[a] { stack.push(a); }
                else { rx[u] = rx[a] + dx; ry[u] = ry[a] + dy; done[u] = true; stack.pop(); }
            }
            Rule::Between(a, b) => {
                if !done[a] { stack.push(a); }
                else if !done[b] { stack.push(b); }
                else { rx[u] = rx[a] + (rx[b] - rx[a]) / 2; ry[u] = ry[a] + (ry[b] - ry[a]) / 2; done[u] = true; stack.pop(); }
            }
            Rule::None => { done[u] = true; stack.pop(); }
        }
    }
    (rx[target], ry[target])
}
fn main() {
    let path = env::args().nth(1).unwrap_or_else(|| "input.txt".into());
    let data = fs::read_to_string(path).unwrap();
    let (x, y) = solve(&data);
    println!("{},{}", x, y);
}
''',
    (7, 2): r'''
use std::{collections::HashMap, env, fs};
const MOD: i64 = 1_000_000_007;
#[inline] fn mod_norm(v: i64) -> i64 { let r = v % MOD; if r < 0 { r + MOD } else { r } }
#[inline] fn mod_sub(a: i64, b: i64) -> i64 { let r = a - b; if r < 0 { r + MOD } else { r } }
#[inline] fn mod_mul(a: i64, b: i64) -> i64 { (a * b) % MOD }
fn mod_pow(mut base: i64, mut exp: u64) -> i64 {
    base = mod_norm(base);
    let mut res = 1i64;
    while exp > 0 {
        if (exp & 1) != 0 { res = mod_mul(res, base); }
        base = mod_mul(base, base);
        exp >>= 1;
    }
    res
}
struct Eq { kind: u8, lhs: usize, a: usize, b: usize, rx: i64, ry: i64 }
fn intern<'a>(s: &'a str, p: &mut HashMap<&'a str, usize>, n: &mut usize) -> usize {
    if let Some(&id) = p.get(s) { id } else { let id = *n; *n += 1; p.insert(s, id); id }
}
fn solve(input: &str) -> (i64, i64) {
    let mut pool: HashMap<&str, usize> = HashMap::new();
    let mut ntot = 0usize;
    let mut eqs: Vec<Eq> = Vec::new();
    for line in input.lines() {
        let line = line.trim();
        if line.is_empty() { continue; }
        if let Some((l, rhs)) = line.split_once(" is at ") {
            let (xs, ys) = rhs.split_once(',').unwrap();
            let id = intern(l.trim(), &mut pool, &mut ntot);
            eqs.push(Eq { kind: 1, lhs: id, a: 0, b: 0, rx: xs.trim().parse().unwrap(), ry: ys.trim().parse().unwrap() });
        } else if let Some((l, rhs)) = line.split_once(" is between ") {
            let (a, b) = rhs.split_once(" and ").unwrap();
            let id = intern(l.trim(), &mut pool, &mut ntot);
            let aid = intern(a.trim(), &mut pool, &mut ntot);
            let bid = intern(b.trim(), &mut pool, &mut ntot);
            eqs.push(Eq { kind: 3, lhs: id, a: aid, b: bid, rx: 0, ry: 0 });
        } else if let Some((l, rhs)) = line.split_once(" is ") {
            let (dxy, src) = rhs.split_once(" from ").unwrap();
            let (xs, ys) = dxy.split_once(',').unwrap();
            let id = intern(l.trim(), &mut pool, &mut ntot);
            let sid = intern(src.trim(), &mut pool, &mut ntot);
            eqs.push(Eq { kind: 2, lhs: id, a: sid, b: 0, rx: xs.trim().parse().unwrap(), ry: ys.trim().parse().unwrap() });
        }
    }
    let target_id = pool["X"];
    let mut var_in = vec![false; ntot];
    let mut eq_in = vec![false; eqs.len()];
    var_in[target_id] = true;
    let mut changed = true;
    while changed {
        changed = false;
        for (ei, e) in eqs.iter().enumerate() {
            if eq_in[ei] { continue; }
            let touches = var_in[e.lhs] || (e.kind == 2 && var_in[e.a]) || (e.kind == 3 && (var_in[e.a] || var_in[e.b]));
            if touches {
                eq_in[ei] = true;
                if !var_in[e.lhs] { var_in[e.lhs] = true; changed = true; }
                if e.kind == 2 && !var_in[e.a] { var_in[e.a] = true; changed = true; }
                if e.kind == 3 {
                    if !var_in[e.a] { var_in[e.a] = true; changed = true; }
                    if !var_in[e.b] { var_in[e.b] = true; changed = true; }
                }
            }
        }
    }
    let mut col_of = vec![usize::MAX; ntot];
    let mut nvars = 0usize;
    for v in 0..ntot {
        if var_in[v] && v != target_id { col_of[v] = nvars; nvars += 1; }
    }
    let x_col = nvars;
    col_of[target_id] = x_col;
    nvars += 1;
    let nrows = eq_in.iter().filter(|&&b| b).count();
    let stride = nvars + 2;
    let mut mat = vec![0i64; nrows * stride];
    let mut ri = 0usize;
    for (ei, e) in eqs.iter().enumerate() {
        if !eq_in[ei] { continue; }
        let base = ri * stride;
        if e.kind == 1 {
            let c = col_of[e.lhs];
            mat[base + c] = mod_norm(mat[base + c] + 1);
            mat[base + nvars] = mod_norm(e.rx);
            mat[base + nvars + 1] = mod_norm(e.ry);
        } else if e.kind == 2 {
            let c1 = col_of[e.lhs]; let c2 = col_of[e.a];
            mat[base + c1] = mod_norm(mat[base + c1] + 1);
            mat[base + c2] = mod_norm(mat[base + c2] - 1);
            mat[base + nvars] = mod_norm(e.rx);
            mat[base + nvars + 1] = mod_norm(e.ry);
        } else {
            let c1 = col_of[e.lhs]; let c2 = col_of[e.a]; let c3 = col_of[e.b];
            mat[base + c1] = mod_norm(mat[base + c1] + 2);
            mat[base + c2] = mod_norm(mat[base + c2] - 1);
            mat[base + c3] = mod_norm(mat[base + c3] - 1);
        }
        ri += 1;
    }
    let mut piv_row = 0usize;
    let mut x_row = nrows;
    for col in 0..nvars {
        let mut found = nrows;
        for r in piv_row..nrows {
            if mat[r * stride + col] != 0 { found = r; break; }
        }
        if found == nrows { continue; }
        if found != piv_row {
            let b1 = piv_row * stride;
            let b2 = found * stride;
            for c in col..stride { mat.swap(b1 + c, b2 + c); }
        }
        let pbase = piv_row * stride;
        let inv = mod_pow(mat[pbase + col], (MOD - 2) as u64);
        if inv != 1 {
            for c in col..stride {
                let v = mat[pbase + c];
                if v != 0 { mat[pbase + c] = mod_mul(v, inv); }
            }
        }
        for rr in 0..nrows {
            if rr == piv_row { continue; }
            let rbase = rr * stride;
            let f = mat[rbase + col];
            if f == 0 { continue; }
            mat[rbase + col] = 0;
            for c in (col + 1)..stride {
                let pv = mat[pbase + c];
                if pv != 0 { mat[rbase + c] = mod_sub(mat[rbase + c], mod_mul(f, pv)); }
            }
        }
        if col == x_col { x_row = piv_row; }
        piv_row += 1;
        if piv_row == nrows { break; }
    }
    let mut ax = mat[x_row * stride + nvars];
    let mut ay = mat[x_row * stride + nvars + 1];
    if ax > MOD / 2 { ax -= MOD; }
    if ay > MOD / 2 { ay -= MOD; }
    (ax, ay)
}
fn main() {
    let path = env::args().nth(1).unwrap_or_else(|| "input.txt".into());
    let reps: usize = env::args().nth(2).and_then(|s| s.parse().ok()).unwrap_or(1);
    let data = fs::read_to_string(path).unwrap();
    let mut ans = (0i64, 0i64);
    for _ in 0..reps { ans = solve(&data); }
    println!("{},{}", ans.0, ans.1);
}
''',
    (8, 1): r'''
use std::{env, fs};
fn tri(n: u64) -> u64 { if n % 2 == 0 { (n / 2) * (n + 1) } else { n * ((n + 1) / 2) } }
fn find_step(target: u64) -> u64 {
    let (mut lo, mut hi) = (1u64, 4294967295u64);
    while lo < hi { let mid = lo + (hi - lo) / 2; if tri(mid) >= target { hi = mid; } else { lo = mid + 1; } }
    lo
}
fn solve(input: &str) -> String {
    let (mut seed, mut start, mut len) = (&b""[..], 1u64, 0u64);
    for line in input.lines() {
        let l = line.trim();
        if let Some(r) = l.strip_prefix("Seed:") { seed = r.trim().as_bytes(); }
        else if let Some(r) = l.strip_prefix("Password start:") { start = r.trim().parse().unwrap(); }
        else if let Some(r) = l.strip_prefix("Password length:") { len = r.trim().parse().unwrap(); }
    }
    let mut out = String::new();
    for i in 0..len {
        let mut pos = start + i;
        while pos > seed.len() as u64 {
            let t = pos - seed.len() as u64;
            let n = find_step(t);
            pos = 2 * n - (t - tri(n - 1));
        }
        out.push(seed[(pos - 1) as usize] as char);
    }
    out
}
fn main() {
    let path = env::args().nth(1).unwrap_or_else(|| "input.txt".into());
    let data = fs::read_to_string(path).unwrap();
    println!("{}", solve(&data));
}
''',
    (8, 2): r'''
use std::{env, fs};
fn tri(n: u64) -> u64 { if n % 2 == 0 { (n / 2) * (n + 1) } else { n * ((n + 1) / 2) } }
fn find_step(target: u64) -> u64 {
    let (mut lo, mut hi) = (1u64, 4294967295u64);
    while lo < hi { let mid = lo + (hi - lo) / 2; if tri(mid) >= target { hi = mid; } else { lo = mid + 1; } }
    lo
}
fn solve(input: &str) -> String {
    let (mut seed, mut start, mut len) = (&b""[..], 1u64, 0u64);
    for line in input.lines() {
        let l = line.trim();
        if let Some(r) = l.strip_prefix("Seed:") { seed = r.trim().as_bytes(); }
        else if let Some(r) = l.strip_prefix("Password start:") { start = r.trim().parse().unwrap(); }
        else if let Some(r) = l.strip_prefix("Password length:") { len = r.trim().parse().unwrap(); }
    }
    let start2 = start + 100_000_000_000_000;
    let mut out = String::new();
    for i in 0..len {
        let mut pos = start2 + i;
        while pos > seed.len() as u64 {
            let t = pos - seed.len() as u64;
            let n = find_step(t);
            pos = 2 * n - (t - tri(n - 1));
        }
        out.push(seed[(pos - 1) as usize] as char);
    }
    out
}
fn main() {
    let path = env::args().nth(1).unwrap_or_else(|| "input.txt".into());
    let data = fs::read_to_string(path).unwrap();
    println!("{}", solve(&data));
}
''',
}


def make_glyph_rep_wrapper(src: Path, out_glyph: Path) -> None:
    """Wrap solve_part2() in a repeat loop controlled by optional argv[1] (no I/O in loop)."""
    code = src.read_text()
    if "import std.fmt.{parse_u64" not in code:
        if "import std.fmt.{" in code:
            code = code.replace("import std.fmt.{", "import std.fmt.{parse_u64, ")
        else:
            code = "import std.fmt.{parse_u64}\n" + code
    old_main_idx = code.index("pub fn main(env: &Env)")
    head = code[:old_main_idx]
    if "-> Coords" in head:
        new_main = '''pub fn main(env: &Env) -> i32 ! IoError {
    var input: Owned<u8> = Owned.new()
    read_input(&env, &input)?
    var reps: u64 = 1
    if env.count() >= 2 {
        var rarg: Owned<u8> = Owned.new()
        _ = env.arg(1, &rarg)
        match parse_u64(rarg.view()) {
            ok v => { reps = v }
            err _ => {}
        }
    }
    var ans = Coords { x: 0, y: 0 }
    for _ in 0..reps {
        ans = solve_part2(input.view())
    }
    var out: Owned<u8> = Owned.new()
    signed(&out, ans.x)
    out.push(',')
    signed(&out, ans.y)
    writeln(out.view())?
    return 0
}
'''
    else:
        new_main = '''pub fn main(env: &Env) -> i32 ! IoError {
    var input: Owned<u8> = Owned.new()
    read_input(&env, &input)?
    var reps: u64 = 1
    if env.count() >= 2 {
        var rarg: Owned<u8> = Owned.new()
        _ = env.arg(1, &rarg)
        match parse_u64(rarg.view()) {
            ok v => { reps = v }
            err _ => {}
        }
    }
    var ans: u64 = 0
    for _ in 0..reps {
        ans = solve_part2(input.view())
    }
    print_u64(ans)?
    write("\\n")?
    return 0
}
'''
    out_glyph.write_text(head + new_main)


def compile_glyph(src: Path, c_out: Path, bin_gcc: Path, bin_clang: Path):
    rt_lib = GLYPHC.parent / "libglyph_rt.a"
    rt_in = str(rt_lib) if rt_lib.exists() else str(RT_DIR / "glyph_rt.c")

    t0 = time.perf_counter()
    subprocess.run([str(GLYPHC), "--main", "main", "--std", str(STD_DIR), "-o", str(c_out), str(src)], check=True)
    dt_glyphc = (time.perf_counter() - t0) * 1000.0

    t0 = time.perf_counter()
    subprocess.run(
        ["gcc", "-std=c99", "-O2", "-ffp-contract=off", f"-I{RT_DIR}", str(c_out), rt_in, "-o", str(bin_gcc)],
        check=True,
    )
    dt_gcc = (time.perf_counter() - t0) * 1000.0

    t0 = time.perf_counter()
    subprocess.run(
        [CLANG, "-std=c99", "-O2", "-ffp-contract=off", f"-I{RT_DIR}", str(c_out), rt_in, "-o", str(bin_clang)],
        check=True,
    )
    dt_clang = (time.perf_counter() - t0) * 1000.0
    return dt_glyphc, dt_gcc, dt_clang


def main():
    os.sched_setaffinity(0, {2})
    tmp = Path(tempfile.mkdtemp(prefix="aoc2026_rust_bench_"))

    g_gcc_bins, g_clang_bins, r_bins = {}, {}, {}
    g_gcc_ct, g_clang_ct, r_ct = 0.0, 0.0, 0.0
    g_sizes, r_sizes = [], []

    for d in range(1, 9):
        for p in (1, 2):
            src = ROOT / "2026" / f"{d:02d}" / f"part{p}.glyph"
            c_out = tmp / f"g_{d}_{p}.c"
            bg = tmp / f"g_gcc_{d}_{p}"
            bc = tmp / f"g_clang_{d}_{p}"
            dg, dgcc, dcl = compile_glyph(src, c_out, bg, bc)
            g_gcc_ct += dg + dgcc
            g_clang_ct += dg + dcl
            g_gcc_bins[(d, p)] = bg
            g_clang_bins[(d, p)] = bc
            g_sizes.append(bg.stat().st_size)

            rs = tmp / f"r_{d}_{p}.rs"
            rb = tmp / f"r_{d}_{p}"
            rs.write_text(RUST_SOLVERS[(d, p)])
            t0 = time.perf_counter()
            subprocess.run(["rustc", "-C", "opt-level=3", "-o", str(rb), str(rs)], check=True)
            r_ct += (time.perf_counter() - t0) * 1000.0
            r_bins[(d, p)] = rb
            r_sizes.append(rb.stat().st_size)

    print("=== 1. Build Time & Binary Size (All 16 AoC 2026 Parts) ===")
    print(f"  Glyph (glyphc + gcc -O2):   {g_gcc_ct/1000:.2f} s total ({g_gcc_ct/16:.0f} ms/bin) | median size {statistics.median(g_sizes)/1024:.1f} KiB")
    print(f"  Glyph (glyphc + clang -O2): {g_clang_ct/1000:.2f} s total ({g_clang_ct/16:.0f} ms/bin)")
    print(f"  Rust  (rustc -O):           {r_ct/1000:.2f} s total ({r_ct/16:.0f} ms/bin) | median size {statistics.median(r_sizes)/1024:.1f} KiB")

    print(f"\n=== 2. End-to-End CLI Wall Time (CPU 2 pinned, median of {N_RUNS} interleaved runs) ===")
    print("| Day | Part | Glyph gcc (ms) | Glyph clang (ms) | Rust -O (ms) | Best Glyph vs Rust |")
    print("|---:|---:|---:|---:|---:|---:|")
    tot_gg, tot_gc, tot_r = 0.0, 0.0, 0.0
    for d in range(1, 9):
        inp = ROOT / "2026" / f"{d:02d}" / "input.txt"
        for p in (1, 2):
            ag = subprocess.check_output([str(g_gcc_bins[(d, p)]), str(inp)], text=True).strip()
            ac = subprocess.check_output([str(g_clang_bins[(d, p)]), str(inp)], text=True).strip()
            ar = subprocess.check_output([str(r_bins[(d, p)]), str(inp)], text=True).strip()
            assert ag == ac == ar, f"Day {d} P{p} mismatch: {ag} / {ac} / {ar}"

            t_gg, t_gc, t_r = [], [], []
            for _ in range(N_RUNS):
                t0 = time.perf_counter()
                subprocess.run([str(g_gcc_bins[(d, p)]), str(inp)], stdout=subprocess.DEVNULL, check=True)
                t_gg.append((time.perf_counter() - t0) * 1000.0)

                t0 = time.perf_counter()
                subprocess.run([str(g_clang_bins[(d, p)]), str(inp)], stdout=subprocess.DEVNULL, check=True)
                t_gc.append((time.perf_counter() - t0) * 1000.0)

                t0 = time.perf_counter()
                subprocess.run([str(r_bins[(d, p)]), str(inp)], stdout=subprocess.DEVNULL, check=True)
                t_r.append((time.perf_counter() - t0) * 1000.0)

            mgg, mgc, mr = statistics.median(t_gg), statistics.median(t_gc), statistics.median(t_r)
            tot_gg += mgg; tot_gc += mgc; tot_r += mr
            best_g = min(mgg, mgc)
            ratio = best_g / mr
            print(f"| {d} | {p} | {mgg:.3f} | {mgc:.3f} | {mr:.3f} | {ratio:.2f}x |")

    print(f"| **Total** | **16** | **{tot_gg:.2f}** | **{tot_gc:.2f}** | **{tot_r:.2f}** | **{min(tot_gg, tot_gc)/tot_r:.2f}x** |")

    print("\n=== 3. Pure Compute-Only Time on the 4 Compute-Heavy Parts (zero execve, zero file I/O) ===")
    print("  Method: (T(K) - T(1)) / (K - 1) pinned to CPU 2, median of 7 interleaved rounds\n")
    print("| Puzzle | Glyph gcc -O2 (ms) | Glyph clang -O2 (ms) | Rust -O wrap (ms) | Rust -O checked (ms) | Best Glyph / Rust-wrap | Best Glyph / Rust-checked |")
    print("|---|---:|---:|---:|---:|---:|---:|")

    heavy = [(3, 2, 31), (4, 2, 31), (5, 2, 51), (7, 2, 16)]
    r_wrap_ratios, r_chk_ratios = [], []
    for d, p, K in heavy:
        inp = ROOT / "2026" / f"{d:02d}" / "input.txt"
        g_rep_src = tmp / f"g_rep_{d}_{p}.glyph"
        make_glyph_rep_wrapper(ROOT / "2026" / f"{d:02d}" / f"part{p}.glyph", g_rep_src)
        g_rep_c = tmp / f"g_rep_{d}_{p}.c"
        bg = tmp / f"g_rep_gcc_{d}_{p}"
        bc = tmp / f"g_rep_clang_{d}_{p}"
        compile_glyph(g_rep_src, g_rep_c, bg, bc)

        rs = tmp / f"r_{d}_{p}.rs"
        rb_wrap = r_bins[(d, p)]
        rb_chk = tmp / f"r_chk_{d}_{p}"
        subprocess.run(["rustc", "-C", "opt-level=3", "-C", "overflow-checks=yes", "-o", str(rb_chk), str(rs)], check=True)

        # Verify K-rep parity
        a1 = subprocess.check_output([str(bg), str(inp), str(K)], text=True).strip()
        a2 = subprocess.check_output([str(bc), str(inp), str(K)], text=True).strip()
        a3 = subprocess.check_output([str(rb_wrap), str(inp), str(K)], text=True).strip()
        a4 = subprocess.check_output([str(rb_chk), str(inp), str(K)], text=True).strip()
        assert a1 == a2 == a3 == a4

        arms = [("gg", bg), ("gc", bc), ("rw", rb_wrap), ("rc", rb_chk)]
        samples = {k: [] for k, _ in arms}
        for _ in range(7):
            for k, b in arms:
                t0 = time.perf_counter()
                subprocess.run([str(b), str(inp), "1"], stdout=subprocess.DEVNULL, check=True)
                t1 = time.perf_counter() - t0
                t0 = time.perf_counter()
                subprocess.run([str(b), str(inp), str(K)], stdout=subprocess.DEVNULL, check=True)
                tk = time.perf_counter() - t0
                samples[k].append(((tk - t1) / (K - 1)) * 1000.0)

        mgg = statistics.median(samples["gg"])
        mgc = statistics.median(samples["gc"])
        mrw = statistics.median(samples["rw"])
        mrc = statistics.median(samples["rc"])
        best_g = min(mgg, mgc)
        r_wrap_ratios.append(best_g / mrw)
        r_chk_ratios.append(best_g / mrc)
        print(f"| Day {d} P{p} | {mgg:.3f} | {mgc:.3f} | {mrw:.3f} | {mrc:.3f} | **{best_g/mrw:.2f}x** | **{best_g/mrc:.2f}x** |")

    gm_w = math.exp(sum(math.log(x) for x in r_wrap_ratios) / len(r_wrap_ratios))
    gm_c = math.exp(sum(math.log(x) for x in r_chk_ratios) / len(r_chk_ratios))
    print(f"\nCompute-only geomean (4 heavy parts): Best Glyph = {gm_w:.2f}x of Rust -O (wrapping) | {gm_c:.2f}x of Rust -O (checked)")


if __name__ == "__main__":
    main()
