"""2026 Day 9: Peaceful Parlor — linear-time O(R*C) worklist propagation."""

import sys

CHAR_MASK = {"|": 5, "-": 10, "F": 6, "7": 12, "L": 3, "J": 9, "#": 255, ".": 0}
POP4 = (0, 1, 1, 2, 1, 2, 2, 3, 1, 2, 2, 3, 2, 3, 3, 4)
MASK_COST = (0, 0, 0, 11, 0, 2, 5, 0, 0, 13, 3, 0, 7, 0, 0, 0)


def parse(text: str):
    return [line.strip() for line in text.splitlines() if line.strip()]


def part1(lines: list[str]) -> int:
    rows = len(lines)
    if rows == 0:
        return 0
    cols = len(lines[0])
    n = rows * cols
    mask = bytearray(n)
    cm = CHAR_MASK
    idx = 0
    for line in lines:
        for ch in line:
            mask[idx] = cm[ch]
            idx += 1

    must = bytearray(n)
    forb = bytearray(n)
    pop4 = POP4
    queue: list[int] = []
    q_append = queue.append

    for r in range(rows):
        row_off = r * cols
        for c in range(cols):
            u = row_off + c
            if mask[u] != 0:
                continue
            m = 0
            f = 0
            if r == 0:
                f |= 1
            else:
                nm = mask[u - cols]
                if nm == 255:
                    f |= 1
                elif nm != 0:
                    if nm & 4:
                        m |= 1
                    else:
                        f |= 1
            if c + 1 == cols:
                f |= 2
            else:
                nm = mask[u + 1]
                if nm == 255:
                    f |= 2
                elif nm != 0:
                    if nm & 8:
                        m |= 2
                    else:
                        f |= 2
            if r + 1 == rows:
                f |= 4
            else:
                nm = mask[u + cols]
                if nm == 255:
                    f |= 4
                elif nm != 0:
                    if nm & 1:
                        m |= 4
                    else:
                        f |= 4
            if c == 0:
                f |= 8
            else:
                nm = mask[u - 1]
                if nm == 255:
                    f |= 8
                elif nm != 0:
                    if nm & 2:
                        m |= 8
                    else:
                        f |= 8
            must[u] = m
            forb[u] = f
            if pop4[m] == 2:
                mask[u] = m
                q_append(u)
            elif pop4[f] == 2:
                mask[u] = 15 ^ f
                q_append(u)

    head = 0
    while head < len(queue):
        u = queue[head]
        head += 1
        m = mask[u]
        r, c = divmod(u, cols)

        if r > 0:
            nb = u - cols
            if mask[nb] == 0:
                if m & 1:
                    nv = must[nb] | 4
                    must[nb] = nv
                    if pop4[nv] == 2:
                        mask[nb] = nv
                        q_append(nb)
                else:
                    nv = forb[nb] | 4
                    forb[nb] = nv
                    if pop4[nv] == 2:
                        mask[nb] = 15 ^ nv
                        q_append(nb)
        if c + 1 < cols:
            nb = u + 1
            if mask[nb] == 0:
                if m & 2:
                    nv = must[nb] | 8
                    must[nb] = nv
                    if pop4[nv] == 2:
                        mask[nb] = nv
                        q_append(nb)
                else:
                    nv = forb[nb] | 8
                    forb[nb] = nv
                    if pop4[nv] == 2:
                        mask[nb] = 15 ^ nv
                        q_append(nb)
        if r + 1 < rows:
            nb = u + cols
            if mask[nb] == 0:
                if m & 4:
                    nv = must[nb] | 1
                    must[nb] = nv
                    if pop4[nv] == 2:
                        mask[nb] = nv
                        q_append(nb)
                else:
                    nv = forb[nb] | 1
                    forb[nb] = nv
                    if pop4[nv] == 2:
                        mask[nb] = 15 ^ nv
                        q_append(nb)
        if c > 0:
            nb = u - 1
            if mask[nb] == 0:
                if m & 8:
                    nv = must[nb] | 2
                    must[nb] = nv
                    if pop4[nv] == 2:
                        mask[nb] = nv
                        q_append(nb)
                else:
                    nv = forb[nb] | 2
                    forb[nb] = nv
                    if pop4[nv] == 2:
                        mask[nb] = 15 ^ nv
                        q_append(nb)

    mc = MASK_COST
    total = 0
    for r in range(rows):
        row_off = r * cols
        base_r = 1 + r
        for c in range(cols):
            mv = mask[row_off + c]
            if mv < 16:
                cost = mc[mv]
                if cost:
                    total += cost * (base_r + 1000 * c)
    return total


def part2(lines: list[str]) -> int:
    rows = len(lines)
    if rows == 0:
        return 0
    cols = len(lines[0])
    n = rows * cols
    cm = CHAR_MASK
    init_mask = bytearray(n)
    is_obs = bytearray(n)
    total_traces = 0
    idx = 0
    for line in lines:
        for ch in line:
            m = cm[ch]
            init_mask[idx] = m
            if m == 255:
                is_obs[idx] = 1
            else:
                total_traces += 1
            idx += 1

    # Edge states: 0=unknown, 1=forbidden, 2=connected
    h = bytearray(rows * (cols + 1))
    v = bytearray((rows + 1) * cols)
    ones = bytearray(n)
    zeros = bytearray(n)
    other_end = list(range(n))
    comp_len = [1] * n

    qu: list[int] = []
    qw: list[int] = []
    qv: list[int] = []
    qu_a, qw_a, qv_a = qu.append, qw.append, qv.append

    def push_h(h_idx: int, u: int, w: int, val: int) -> None:
        if h[h_idx] == 0:
            h[h_idx] = val
            qu_a(u)
            qw_a(w)
            qv_a(val)

    def push_v(v_idx: int, u: int, w: int, val: int) -> None:
        if v[v_idx] == 0:
            v[v_idx] = val
            qu_a(u)
            qw_a(w)
            qv_a(val)

    for r in range(rows):
        row_h = r * (cols + 1)
        row_u = r * cols
        push_h(row_h, -1, row_u, 1)
        push_h(row_h + cols, row_u + cols - 1, -1, 1)
    for c in range(cols):
        push_v(c, -1, c, 1)
        push_v(rows * cols + c, (rows - 1) * cols + c, -1, 1)

    for r in range(rows):
        row_u = r * cols
        for c in range(cols):
            u = row_u + c
            m = init_mask[u]
            if m == 0:
                continue
            up = u - cols if r > 0 else -1
            rt = u + 1 if c + 1 < cols else -1
            dn = u + cols if r + 1 < rows else -1
            lt = u - 1 if c > 0 else -1
            if m == 255:
                push_v(u, up, u, 1)
                push_h(u + r + 1, u, rt, 1)
                push_v(u + cols, u, dn, 1)
                push_h(u + r, lt, u, 1)
            else:
                push_v(u, up, u, 2 if (m & 1) else 1)
                push_h(u + r + 1, u, rt, 2 if (m & 2) else 1)
                push_v(u + cols, u, dn, 2 if (m & 4) else 1)
                push_h(u + r, lt, u, 2 if (m & 8) else 1)

    def check_cell(u: int) -> None:
        o = ones[u]
        z = zeros[u]
        if o == 2 and z < 2:
            fv = 1
        elif z == 2 and o < 2:
            fv = 2
        else:
            return
        r, c = divmod(u, cols)
        if v[u] == 0:
            push_v(u, u - cols if r > 0 else -1, u, fv)
        he = u + r + 1
        if h[he] == 0:
            push_h(he, u, u + 1 if c + 1 < cols else -1, fv)
        vs = u + cols
        if v[vs] == 0:
            push_v(vs, u, u + cols if r + 1 < rows else -1, fv)
        hw = u + r
        if h[hw] == 0:
            push_h(hw, u - 1 if c > 0 else -1, u, fv)

    head = 0
    while head < len(qu):
        ua = qu[head]
        ub = qw[head]
        val = qv[head]
        head += 1

        if ua >= 0 and not is_obs[ua]:
            if val == 2:
                ones[ua] += 1
            else:
                zeros[ua] += 1
            check_cell(ua)
        if ub >= 0 and not is_obs[ub]:
            if val == 2:
                ones[ub] += 1
            else:
                zeros[ub] += 1
            check_cell(ub)

        if val == 2 and ua >= 0 and ub >= 0:
            if other_end[ua] != ub:
                end_a = other_end[ua]
                end_b = other_end[ub]
                nlen = comp_len[ua] + comp_len[ub]
                other_end[end_a] = end_b
                other_end[end_b] = end_a
                comp_len[end_a] = nlen
                comp_len[end_b] = nlen

                if nlen < total_traces:
                    lo, hi = (end_a, end_b) if end_a < end_b else (end_b, end_a)
                    diff = hi - lo
                    if diff == cols:
                        if v[hi] == 0:
                            push_v(hi, lo, hi, 1)
                    elif diff == 1:
                        r_hi = hi // cols
                        if hi - r_hi * cols != 0:
                            h_idx = hi + r_hi
                            if h[h_idx] == 0:
                                push_h(h_idx, lo, hi, 1)

    mc = MASK_COST
    total = 0
    for r in range(rows):
        row_u = r * cols
        base_r = 1 + r
        for c in range(cols):
            u = row_u + c
            if is_obs[u]:
                continue
            m = 0
            if v[u] == 2:
                m |= 1
            if h[u + r + 1] == 2:
                m |= 2
            if v[u + cols] == 2:
                m |= 4
            if h[u + r] == 2:
                m |= 8
            cost = mc[m]
            if cost:
                total += cost * (base_r + 1000 * c)
    return total


if __name__ == "__main__":
    part = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    path = sys.argv[2] if len(sys.argv) > 2 else "input.txt"
    data = parse(open(path).read())
    print(part1(data) if part == 1 else part2(data))
