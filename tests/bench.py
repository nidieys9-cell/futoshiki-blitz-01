#!/usr/bin/env python3
"""Benchmark: v1 (tests/solver_v1.py) vs current main.py.

Usage: python3 tests/bench.py [--hard]
  default: random puzzles, N=4..8, varied given/inequality density
  --hard : also near-minimal unique-solution puzzles (slow to generate)
"""
import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import main as current
import solver_v1
from puzzle_gen import check_solution, make_puzzle, make_unique_puzzle


def build_sets(hard):
    rng = random.Random(20261217)
    sets = []
    for n in (4, 5, 6, 7, 8):
        for given_frac, ineq_frac, count in (
            (0.35, 0.25, 30),
            (0.15, 0.35, 30),
            (0.0, 0.55, 30),
            (0.10, 0.15, 30),
        ):
            puzzles = [make_puzzle(n, rng, given_frac, ineq_frac)
                       for _ in range(count)]
            sets.append((f"N={n} givens={given_frac} ineq={ineq_frac}", n, puzzles))
    # arbitrary (non-adjacent) inequality pairs
    puzzles = [make_puzzle(8, rng, 0.1, 0.4, arbitrary=True) for _ in range(30)]
    sets.append(("N=8 arbitrary-ineq", 8, puzzles))
    if hard:
        counter = lambda n, g, k: len(current.solve_puzzle(n, g, k, limit=2))
        for n, count in ((6, 10), (7, 10), (8, 10)):
            puzzles = []
            for _ in range(count):
                puzzles.append(make_unique_puzzle(n, rng, counter))
            sets.append((f"N={n} minimal-unique", n, puzzles))
    return sets


class _Timeout(Exception):
    pass


def time_solver(solve, n, puzzles, repeats=1, cap_per_puzzle=None):
    """Best total seconds over repeats; None if any puzzle exceeds the cap."""
    import signal

    best = None
    for _ in range(repeats):
        total = 0.0
        for grid, ineq, _sol in puzzles:
            if cap_per_puzzle:
                signal.signal(signal.SIGALRM,
                              lambda *_: (_ for _ in ()).throw(_Timeout()))
                signal.setitimer(signal.ITIMER_REAL, cap_per_puzzle)
            start = time.perf_counter()
            try:
                sols = solve(n, grid, ineq, limit=1)
            except _Timeout:
                return None
            finally:
                if cap_per_puzzle:
                    signal.setitimer(signal.ITIMER_REAL, 0)
            total += time.perf_counter() - start
            assert sols and check_solution(n, grid, ineq, sols[0]), "illegal solution"
        best = total if best is None else min(best, total)
    return best


def main_cli():
    hard = "--hard" in sys.argv
    sets = build_sets(hard)
    print(f"{'set':34s} {'count':>5s} {'v1 ms/puz':>10s} {'cur ms/puz':>11s} {'speedup':>8s}")
    total_v1 = total_cur = 0.0
    for label, n, puzzles in sets:
        t_v1 = time_solver(solver_v1.solve_puzzle, n, puzzles, repeats=1,
                           cap_per_puzzle=5.0)
        t_cur = time_solver(current.solve_puzzle, n, puzzles, repeats=3)
        total_cur += t_cur
        if t_v1 is None:
            print(f"{label:34s} {len(puzzles):5d} {'DNF>5s':>10s} "
                  f"{t_cur/len(puzzles)*1e3:11.3f} {'--':>8s}", flush=True)
        else:
            total_v1 += t_v1
            print(f"{label:34s} {len(puzzles):5d} {t_v1/len(puzzles)*1e3:10.3f} "
                  f"{t_cur/len(puzzles)*1e3:11.3f} {t_v1/max(t_cur,1e-9):7.2f}x",
                  flush=True)
    print(f"{'TOTAL':34s} {'':5s} {total_v1*1e3:10.1f} {total_cur*1e3:11.1f} "
          f"{total_v1/max(total_cur,1e-9):7.2f}x   (totals in ms)")


if __name__ == "__main__":
    main_cli()
