"""Random Futoshiki puzzle generation + legality checking (test/bench only)."""
import random


def random_latin(n, rng):
    """Random Latin square (flat list) via randomized backtracking."""
    grid = [0] * (n * n)
    row_used = [0] * n
    col_used = [0] * n
    full = (1 << n) - 1
    order = list(range(n * n))

    def fill(idx):
        if idx == n * n:
            return True
        # pick unfilled cell with fewest candidates (keeps generation fast)
        best, best_mask, best_size = -1, 0, n + 1
        for i in order:
            if grid[i] == 0:
                r, c = divmod(i, n)
                mask = full & ~row_used[r] & ~col_used[c]
                size = mask.bit_count()
                if size < best_size:
                    best, best_mask, best_size = i, mask, size
                    if size <= 1:
                        break
        if best_size == 0:
            return False
        r, c = divmod(best, n)
        values = [v for v in range(1, n + 1) if best_mask >> (v - 1) & 1]
        rng.shuffle(values)
        for v in values:
            bit = 1 << (v - 1)
            grid[best] = v
            row_used[r] |= bit
            col_used[c] |= bit
            if fill(idx + 1):
                return True
            grid[best] = 0
            row_used[r] &= ~bit
            col_used[c] &= ~bit
        return False

    assert fill(0)
    return grid


def adjacent_pairs(n):
    pairs = []
    for r in range(n):
        for c in range(n):
            if c + 1 < n:
                pairs.append((r * n + c, r * n + c + 1))
            if r + 1 < n:
                pairs.append((r * n + c, (r + 1) * n + c))
    return pairs


def orient(solution, pairs):
    """Turn cell pairs into (r1,c1,r2,c2) with grid[r1][c1] < grid[r2][c2]."""
    n = int(len(solution) ** 0.5)
    ineq = []
    for a, b in pairs:
        if solution[a] > solution[b]:
            a, b = b, a
        ineq.append((a // n, a % n, b // n, b % n))
    return ineq


def make_puzzle(n, rng, given_frac, ineq_frac, arbitrary=False):
    """Puzzle with random givens/inequalities; at least one solution exists."""
    solution = random_latin(n, rng)
    grid = [v if rng.random() < given_frac else 0 for v in solution]
    if arbitrary:
        cells = list(range(n * n))
        pairs = set()
        target = int(ineq_frac * 2 * n * (n - 1))
        while len(pairs) < target:
            a, b = rng.sample(cells, 2)
            if solution[a] != solution[b]:  # equal values cannot be ordered
                pairs.add((min(a, b), max(a, b)))
        pairs = list(pairs)
    else:
        pairs = [p for p in adjacent_pairs(n) if rng.random() < ineq_frac]
    return grid, orient(solution, pairs), solution


def make_unique_puzzle(n, rng, count_solutions, remove_ineq=True):
    """Greedily strip givens (and inequalities) while the solution stays unique.

    count_solutions(n, grid, ineq) must return the number of solutions capped
    at 2. Produces hard, near-minimal puzzles.
    """
    solution = random_latin(n, rng)
    grid = solution[:]
    pairs = adjacent_pairs(n)
    ineq = orient(solution, pairs)

    clues = [("g", i) for i in range(n * n)]
    if remove_ineq:
        clues += [("k", i) for i in range(len(ineq))]
    rng.shuffle(clues)
    removed_ineq = set()
    for kind, i in clues:
        if kind == "g":
            saved = grid[i]
            grid[i] = 0
            cur_ineq = [e for j, e in enumerate(ineq) if j not in removed_ineq]
            if count_solutions(n, grid, cur_ineq) != 1:
                grid[i] = saved
        else:
            removed_ineq.add(i)
            cur_ineq = [e for j, e in enumerate(ineq) if j not in removed_ineq]
            if count_solutions(n, grid, cur_ineq) != 1:
                removed_ineq.discard(i)
    cur_ineq = [e for j, e in enumerate(ineq) if j not in removed_ineq]
    return grid, cur_ineq, solution


def check_solution(n, grid, ineq, sol):
    """True iff sol is a complete legal completion respecting givens/ineq."""
    if sol is None or len(sol) != n * n:
        return False
    want = set(range(1, n + 1))
    for r in range(n):
        if set(sol[r * n:(r + 1) * n]) != want:
            return False
    for c in range(n):
        if set(sol[r * n + c] for r in range(n)) != want:
            return False
    for i, v in enumerate(grid):
        if v and sol[i] != v:
            return False
    for r1, c1, r2, c2 in ineq:
        if not sol[r1 * n + c1] < sol[r2 * n + c2]:
            return False
    return True
