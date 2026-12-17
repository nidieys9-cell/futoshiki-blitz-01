#!/usr/bin/env python3
"""Futoshiki Blitz solver (v1: backtracking + basic constraint propagation).

Input (stdin or file): first integer T, then T puzzles. Each puzzle:
  N K
  N rows of N integers (0 = empty, 1..N = given)
  K lines: r1 c1 r2 c2  meaning grid[r1][c1] < grid[r2][c2] (0-indexed)
Output: for each puzzle, N rows of space-separated integers.
"""
import sys

sys.setrecursionlimit(10000)


def solve_puzzle(n, grid, ineq, limit=1):
    """Return up to `limit` solutions, each a flat list of n*n ints."""
    cells = n * n
    full = (1 << n) - 1
    peers = []
    for i in range(cells):
        r, c = divmod(i, n)
        ps = [r * n + cc for cc in range(n) if cc != c]
        ps += [rr * n + c for rr in range(n) if rr != r]
        peers.append(tuple(ps))
    greater = [[] for _ in range(cells)]  # greater[i]: cells that must exceed i
    smaller = [[] for _ in range(cells)]  # smaller[i]: cells that must be below i
    for r1, c1, r2, c2 in ineq:
        a, b = r1 * n + c1, r2 * n + c2
        greater[a].append(b)
        smaller[b].append(a)

    domains0 = [full] * cells
    for i, v in enumerate(grid):
        if v:
            domains0[i] = 1 << (v - 1)

    solutions = []

    def propagate(domains, stack):
        while stack:
            i = stack.pop()
            d = domains[i]
            if d == 0:
                return False
            if d & (d - 1) == 0:  # singleton: eliminate from row/col peers
                for p in peers[i]:
                    if domains[p] & d:
                        domains[p] &= ~d
                        if domains[p] == 0:
                            return False
                        stack.append(p)
                v = d.bit_length()
                for g in greater[i]:  # g > v
                    nd = domains[g] & (full << v)
                    if nd != domains[g]:
                        if nd == 0:
                            return False
                        domains[g] = nd
                        stack.append(g)
                for s in smaller[i]:  # s < v
                    nd = domains[s] & ((1 << (v - 1)) - 1)
                    if nd != domains[s]:
                        if nd == 0:
                            return False
                        domains[s] = nd
                        stack.append(s)
        return True

    def search(domains):
        if len(solutions) >= limit:
            return
        # MRV: smallest domain with >1 candidate
        best, best_size = -1, n + 1
        for i, d in enumerate(domains):
            size = d.bit_count()
            if 1 < size < best_size:
                best, best_size = i, size
                if size == 2:
                    break
        if best == -1:
            solutions.append([d.bit_length() for d in domains])
            return
        d = domains[best]
        while d:
            bit = d & -d
            d ^= bit
            child = domains[:]
            child[best] = bit
            if propagate(child, [best]):
                search(child)
            if len(solutions) >= limit:
                return

    if propagate(domains0, list(range(cells))):
        search(domains0)
    return solutions


def parse_puzzles(ints):
    """Parse ints into [(n, flat_grid, ineq_list), ...]; None if malformed."""
    if not ints:
        return []
    pos = 0
    t = ints[pos]
    pos += 1
    puzzles = []
    try:
        for _ in range(t):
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
        sols = solve_puzzle(n, grid, ineq, limit=1)
        sol = sols[0]
        for r in range(n):
            out_lines.append(" ".join(map(str, sol[r * n:(r + 1) * n])))
    return "\n".join(out_lines) + ("\n" if out_lines else "")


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
        out_dir = os.path.join(os.path.dirname(os.path.abspath(in_dir)), "output")
        os.makedirs(out_dir, exist_ok=True)
        for name in sorted(os.listdir(in_dir)):
            if name.endswith(".in"):
                with open(os.path.join(in_dir, name)) as f:
                    result = solve_text(f.read())
                with open(os.path.join(out_dir, name[:-3] + ".out"), "w") as f:
                    f.write(result)
        return 0
    if len(args) == 1:
        with open(args[0]) as f:
            sys.stdout.write(solve_text(f.read()))
        return 0
    # No arguments: file mode if /input holds .in files, else stdin/stdout.
    if os.path.isdir("/input"):
        names = [x for x in os.listdir("/input") if x.endswith(".in")]
        if names:
            os.makedirs("/output", exist_ok=True)
            for name in sorted(names):
                with open(os.path.join("/input", name)) as f:
                    result = solve_text(f.read())
                with open(os.path.join("/output", name[:-3] + ".out"), "w") as f:
                    f.write(result)
            return 0
    sys.stdout.write(solve_text(sys.stdin.read()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
