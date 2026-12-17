#!/usr/bin/env python3
"""Futoshiki Blitz: fastest inequality grid solver.

A Futoshiki puzzle is an N x N Latin square (each row/column contains
1..N exactly once) with some givens and inequality constraints
grid[r1][c1] < grid[r2][c2]. Each puzzle has a unique solution and the
score is total CPU time, so this solver is built for speed:

* bitmask domains (one int per cell, bit v-1 set <=> value v possible),
  with cached domain sizes so MRV branching never recounts bits
* inequality bound propagation: longest-chain lower/upper bounds up
  front, then arc consistency on every "<" edge (a < b prunes a to
  values below max(b) and b to values above min(a)) whenever a domain
  shrinks -- not only once a cell is assigned
* singleton elimination across row/column peers
* hidden singles in rows/columns, rescanned only in units containing a
  changed cell (dirty-unit tracking), with a bit-parallel unit scan
* MRV branching (smallest domain first, inequality-degree tie-break)
* restart policy: value-ordering luck dominates the tail on hard
  puzzles, so a search that exceeds a node budget restarts with a
  different value order (ascending, descending, middle-out, then
  deterministic shuffles) and a doubled budget

Input format: first integer T (number of puzzles); each puzzle is
  N K
  N rows of N integers (0 = empty, 1..N = given)
  K lines "r1 c1 r2 c2" meaning grid[r1][c1] < grid[r2][c2] (0-indexed)
Output: for each puzzle, N rows of space-separated integers.

Run modes:
  python3 main.py < sample.txt     # stdin -> stdout
  python3 main.py in.txt out.txt   # file -> file
  python3 main.py in.txt           # file -> stdout
  python3 main.py /input           # every <dir>/<id>.in -> sibling output/<id>.out
  python3 main.py                  # grader dir mode: $MAKEFUN_INPUT_DIR/*.in
                                   # -> $MAKEFUN_OUTPUT_DIR/<id>.out (defaults
                                   # /input -> /output); if no .in files there,
                                   # stdin -> stdout
"""
import sys

sys.setrecursionlimit(10000)

_STRUCT_CACHE = {}
_RESTART_BUDGET = 64  # search nodes before the first restart
_RESTART_ORDERS = ("asc", "desc", "mid", "shuf1", "shuf2", "shuf3", "shuf4")


def _structures(n):
    """Per-N precomputed tables: peers, units, masks (cached across puzzles)."""
    cached = _STRUCT_CACHE.get(n)
    if cached is not None:
        return cached
    cells = n * n
    full = (1 << n) - 1
    peers = []
    for i in range(cells):
        r, c = divmod(i, n)
        ps = [r * n + cc for cc in range(n) if cc != c]
        ps += [rr * n + c for rr in range(n) if rr != r]
        peers.append(tuple(ps))
    units = []
    for r in range(n):
        units.append(tuple(r * n + c for c in range(n)))
    for c in range(n):
        units.append(tuple(r * n + c for r in range(n)))
    # gt_mask[v]: values > v ; lt_mask[v]: values < v   (v in 1..n)
    gt_mask = [0] * (n + 2)
    lt_mask = [0] * (n + 2)
    for v in range(1, n + 1):
        gt_mask[v] = full & ~((1 << v) - 1)
        lt_mask[v] = (1 << (v - 1)) - 1
    # range_mask[lo][hi]: values lo..hi inclusive
    range_mask = [[0] * (n + 2) for _ in range(n + 2)]
    for lo in range(1, n + 1):
        mask = 0
        for hi in range(lo, n + 1):
            mask |= 1 << (hi - 1)
            range_mask[lo][hi] = mask
    cell_units = tuple((i // n, n + i % n) for i in range(cells))
    cached = (tuple(peers), tuple(units), full, gt_mask, lt_mask,
              range_mask, cell_units)
    _STRUCT_CACHE[n] = cached
    return cached


class _Restart(Exception):
    """Raised when a search exceeds its node budget."""


def solve_puzzle(n, grid, ineq, limit=1):
    """Return up to `limit` solutions, each a flat list of n*n ints."""
    peers, units, full, gt_mask, lt_mask, range_mask, cell_units = \
        _structures(n)
    cells = n * n

    greater = [[] for _ in range(cells)]  # greater[i]: cells that must exceed i
    smaller = [[] for _ in range(cells)]  # smaller[i]: cells that must be below i
    edges = []
    for r1, c1, r2, c2 in ineq:
        a = r1 * n + c1
        b = r2 * n + c2
        if a == b:
            continue
        greater[a].append(b)
        smaller[b].append(a)
        edges.append((a, b))
    greater = [tuple(g) for g in greater]
    smaller = [tuple(s) for s in smaller]
    degree = [len(greater[i]) + len(smaller[i]) for i in range(cells)]
    max_degree = max(degree) if degree else 0

    # Longest inequality chains give static lower/upper bounds per cell:
    # a chain of length L below a cell forces value >= L+1, etc.
    lo = [1] * cells
    hi = [n] * cells
    for _ in range(n):
        changed = False
        for a, b in edges:  # a < b
            if lo[b] <= lo[a]:
                lo[b] = lo[a] + 1
                changed = True
            if hi[a] >= hi[b]:
                hi[a] = hi[b] - 1
                changed = True
        if not changed:
            break

    domains0 = [0] * cells
    for i in range(cells):
        v = grid[i]
        if v:
            domains0[i] = 1 << (v - 1)
        else:
            domains0[i] = range_mask[lo[i]][hi[i]] if lo[i] <= hi[i] else 0
    sizes0 = [d.bit_count() for d in domains0]
    # Only givens and inequality endpoints can trigger initial pruning.
    initial = [i for i in range(cells) if grid[i] or degree[i]]

    solutions = []
    rank = None      # value-order rank table for the current attempt
    nodes = 0        # search nodes visited in the current attempt
    budget = None    # node budget for the current attempt (None = no cap)

    def propagate(domains, sizes, stack, dirty_all=False):
        """Arc consistency + singleton elimination + hidden singles.

        `stack` holds cells whose domain just changed. Hidden singles are
        only rescanned in rows/columns containing a changed cell (dirty
        units); the parent state was already at a fixpoint, so clean
        units cannot gain a hidden single. Returns False on
        contradiction. Mutates `domains` and `sizes`.
        """
        in_queue = bytearray(cells)
        dirty = bytearray(2 * n)
        if dirty_all:
            for u in range(2 * n):
                dirty[u] = 1
        for i in stack:
            in_queue[i] = 1
            ru, cu = cell_units[i]
            dirty[ru] = 1
            dirty[cu] = 1
        while True:
            while stack:
                i = stack.pop()
                in_queue[i] = 0
                d = domains[i]
                if d == 0:
                    return False
                if d & (d - 1) == 0:  # singleton: eliminate from peers
                    nd_peer = ~d
                    for p in peers[i]:
                        if domains[p] & d:
                            nd = domains[p] & nd_peer
                            if nd == 0:
                                return False
                            domains[p] = nd
                            sizes[p] = nd.bit_count()
                            ru, cu = cell_units[p]
                            dirty[ru] = 1
                            dirty[cu] = 1
                            if not in_queue[p]:
                                in_queue[p] = 1
                                stack.append(p)
                # Inequality arc consistency from i's current bounds.
                if greater[i]:
                    keep = gt_mask[(d & -d).bit_length()]  # neighbours > min(i)
                    for g in greater[i]:
                        nd = domains[g] & keep
                        if nd != domains[g]:
                            if nd == 0:
                                return False
                            domains[g] = nd
                            sizes[g] = nd.bit_count()
                            ru, cu = cell_units[g]
                            dirty[ru] = 1
                            dirty[cu] = 1
                            if not in_queue[g]:
                                in_queue[g] = 1
                                stack.append(g)
                if smaller[i]:
                    keep = lt_mask[d.bit_length()]  # neighbours < max(i)
                    for s in smaller[i]:
                        nd = domains[s] & keep
                        if nd != domains[s]:
                            if nd == 0:
                                return False
                            domains[s] = nd
                            sizes[s] = nd.bit_count()
                            ru, cu = cell_units[s]
                            dirty[ru] = 1
                            dirty[cu] = 1
                            if not in_queue[s]:
                                in_queue[s] = 1
                                stack.append(s)
            # Hidden singles in dirty units: a value possible in exactly
            # one cell of a row/column must go there (bit-parallel scan).
            dirty_units = [u for u in range(2 * n) if dirty[u]]
            if not dirty_units:
                return True
            for u in dirty_units:
                dirty[u] = 0
            for u in dirty_units:
                unit = units[u]
                seen_once = 0
                seen_twice = 0
                singleton_mask = 0
                for i in unit:
                    d = domains[i]
                    seen_twice |= seen_once & d
                    seen_once |= d
                    if d & (d - 1) == 0:
                        singleton_mask |= d
                if seen_once != full:
                    return False  # some value has no home in this unit
                hidden_bits = seen_once & ~seen_twice & ~singleton_mask
                while hidden_bits:
                    bit = hidden_bits & -hidden_bits
                    hidden_bits ^= bit
                    for i in unit:
                        if domains[i] & bit:
                            if domains[i] != bit:
                                domains[i] = bit
                                sizes[i] = 1
                                ru, cu = cell_units[i]
                                dirty[ru] = 1
                                dirty[cu] = 1
                                if not in_queue[i]:
                                    in_queue[i] = 1
                                    stack.append(i)
                            break

    def search(domains, sizes):
        nonlocal nodes
        if len(solutions) >= limit:
            return
        nodes += 1
        if budget is not None and nodes > budget:
            raise _Restart
        # MRV: smallest domain > 1; tie-break on inequality degree.
        best = -1
        best_size = n + 1
        best_degree = -1
        for i, size in enumerate(sizes):
            if 1 < size < best_size or (
                    size == best_size and degree[i] > best_degree):
                best, best_size, best_degree = i, size, degree[i]
                if size == 2 and degree[i] == max_degree:
                    break
        if best == -1:
            solutions.append([d.bit_length() for d in domains])
            return
        bits = []
        d = domains[best]
        while d:
            bit = d & -d
            d ^= bit
            bits.append(bit)
        if rank is not None and len(bits) > 1:
            bits.sort(key=rank.__getitem__)
        for bit in bits:
            child = domains[:]
            child_sizes = sizes[:]
            child[best] = bit
            child_sizes[best] = 1
            if propagate(child, child_sizes, [best]):
                search(child, child_sizes)
            if len(solutions) >= limit:
                return

    def rank_table(order):
        """rank[bit] = position of that value in the attempt's try-order."""
        values = list(range(1, n + 1))
        if order == "desc":
            values.reverse()
        elif order == "mid":
            mid = (n + 1) / 2
            values.sort(key=lambda v: abs(v - mid))
        elif order.startswith("shuf"):
            seed = int(order[4:]) * 2654435761 & 0xFFFFFFFF
            for i in range(len(values) - 1, 0, -1):
                seed = (seed * 1664525 + 1013904223) & 0xFFFFFFFF
                j = seed % (i + 1)
                values[i], values[j] = values[j], values[i]
        table = [0] * ((1 << (n - 1)) + 1)
        for pos, v in enumerate(values):
            table[1 << (v - 1)] = pos
        return table

    if limit == 1:
        # Restart policy (see module docstring). The last attempt is
        # uncapped, so termination/correctness never depends on budgets.
        cap = _RESTART_BUDGET
        for attempt, order in enumerate(_RESTART_ORDERS):
            rank = rank_table(order) if order != "asc" else None
            nodes = 0
            budget = cap if attempt < len(_RESTART_ORDERS) - 1 else None
            domains = domains0[:]
            sizes = sizes0[:]
            try:
                if propagate(domains, sizes, initial[:], dirty_all=True):
                    search(domains, sizes)
                return solutions
            except _Restart:
                solutions.clear()
                cap *= 2
        return solutions
    if propagate(domains0, sizes0, initial, dirty_all=True):
        search(domains0, sizes0)
    return solutions


def parse_puzzles(ints):
    """Parse ints into [(n, flat_grid, ineq_list), ...]; None if malformed."""
    if not ints:
        return []
    pos = 1
    puzzles = []
    try:
        for _ in range(ints[0]):
            n, k = ints[pos], ints[pos + 1]
            pos += 2
            grid = ints[pos:pos + n * n]
            if len(grid) < n * n:
                return None
            pos += n * n
            ineq = []
            for _ in range(k):
                ineq.append(tuple(ints[pos:pos + 4]))
                pos += 4
            puzzles.append((n, grid, ineq))
    except IndexError:
        return None
    if pos != len(ints):
        return None
    return puzzles


def solve_text(text):
    ints = list(map(int, text.split()))
    puzzles = parse_puzzles(ints)
    if puzzles is None:  # tolerate a single puzzle without the leading T
        puzzles = parse_puzzles([1] + ints) or []
    out_lines = []
    for n, grid, ineq in puzzles:
        sol = solve_puzzle(n, grid, ineq, limit=1)[0]
        for r in range(n):
            out_lines.append(" ".join(map(str, sol[r * n:(r + 1) * n])))
    return "\n".join(out_lines) + ("\n" if out_lines else "")


def _solve_dir(in_dir, out_dir):
    import os

    os.makedirs(out_dir, exist_ok=True)
    for name in sorted(os.listdir(in_dir)):
        if name.endswith(".in"):
            with open(os.path.join(in_dir, name)) as f:
                result = solve_text(f.read())
            with open(os.path.join(out_dir, name[:-3] + ".out"), "w") as f:
                f.write(result)


def main(argv):
    import os

    args = argv[1:]
    if len(args) >= 2:
        with open(args[0]) as f:
            result = solve_text(f.read())
        with open(args[1], "w") as f:
            f.write(result)
        return 0
    if len(args) == 1 and os.path.isdir(args[0]):
        in_dir = args[0]
        out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or os.path.join(
            os.path.dirname(os.path.abspath(in_dir)), "output")
        _solve_dir(in_dir, out_dir)
        return 0
    if len(args) == 1:
        with open(args[0]) as f:
            sys.stdout.write(solve_text(f.read()))
        return 0
    # No arguments: grader dir mode if the input dir holds .in files,
    # else stdin/stdout. grade-local passes the dirs via environment
    # variables; the real grader uses /input -> /output.
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR") or "/input"
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    if os.path.isdir(in_dir) and any(
            name.endswith(".in") for name in os.listdir(in_dir)):
        _solve_dir(in_dir, out_dir)
        return 0
    sys.stdout.write(solve_text(sys.stdin.read()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
