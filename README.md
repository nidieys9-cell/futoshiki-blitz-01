[![make.fun](https://make.fun/badge/u-bryanphan-futoshiki-blitz-fastest-inequality-grid-e089a989.svg)](https://make.fun/bounty/u-bryanphan-futoshiki-blitz-fastest-inequality-grid-e089a989)
[![make.fun rank](https://make.fun/badge/u-bryanphan-futoshiki-blitz-fastest-inequality-grid-e089a989/nidieys9-cell/futoshiki-blitz-01/rank.svg)](https://make.fun/bounty/u-bryanphan-futoshiki-blitz-fastest-inequality-grid-e089a989)
[![make.fun reward](https://make.fun/badge/u-bryanphan-futoshiki-blitz-fastest-inequality-grid-e089a989/nidieys9-cell/futoshiki-blitz-01/reward.svg)](https://make.fun/bounty/u-bryanphan-futoshiki-blitz-fastest-inequality-grid-e089a989)

# Futoshiki Blitz: Fastest Inequality Grid Solver

A speed-focused Futoshiki solver in pure Python (standard library only).
Each puzzle is an N x N Latin square (every row/column contains 1..N
exactly once) with givens and inequality constraints
`grid[r1][c1] < grid[r2][c2]`, and has a unique solution. Scoring is
total CPU time, so the solver is built to minimize it.

## Run

```bash
python3 main.py < sample.txt     # stdin -> stdout
python3 main.py in.txt out.txt   # file -> file
python3 main.py in.txt           # file -> stdout
python3 main.py /input           # every /input/<id>.in -> sibling output/<id>.out
python3 main.py                  # $MAKEFUN_INPUT_DIR/*.in -> $MAKEFUN_OUTPUT_DIR
                                 # (defaults /input -> /output) if .in files
                                 # exist there, otherwise stdin -> stdout
```

The no-argument mode covers both conventions: grader file batches
(directories from `MAKEFUN_INPUT_DIR` / `MAKEFUN_OUTPUT_DIR`, defaulting
to `/input` -> `/output`), and the stdin/stdout sample format.

## Input / output format

Input: first integer `T` (1..32 puzzles). Each puzzle:

```
N K
<N rows of N integers: 0 = empty, 1..N = given>
<K lines "r1 c1 r2 c2" meaning grid[r1][c1] < grid[r2][c2], 0-indexed>
```

Output: for each puzzle, N rows of space-separated integers.
(A single puzzle without the leading `T` is also tolerated.)

Sample:

```
$ printf '1\n4 6\n0 0 0 0\n3 0 0 0\n4 0 0 0\n0 0 0 0\n0 0 0 1\n0 1 0 2\n0 2 0 3\n1 2 1 3\n2 3 2 2\n3 1 3 0\n' | python3 main.py
1 2 3 4
3 4 1 2
4 3 2 1
2 1 4 3
```

## Algorithm

Constraint propagation + MRV search over bitmask domains:

- **Bitmask domains**: one int per cell (bit `v-1` set <=> value `v`
  possible), with cached domain sizes so branching never recounts bits.
  Per-N tables (peers, units, masks) are precomputed once and reused
  across puzzles.
- **Inequality bounds**: longest-chain lower/upper bounds per cell up
  front, then arc consistency on every `<` edge whenever a domain
  shrinks (`a < b` prunes `a` to values below `max(b)` and `b` to
  values above `min(a)`) — not only once a cell is assigned. This was
  the single biggest win: puzzles with few givens and many inequalities
  went from seconds (or worse) to well under a millisecond.
- **Singleton elimination** across row/column peers.
- **Hidden singles** in rows/columns, rescanned only in units that
  contain a changed cell (dirty-unit tracking), using a bit-parallel
  scan per unit. Hidden singles roughly halve solve time on hard
  N=7/8 puzzles; dirty-unit tracking keeps their overhead low on easy
  ones.
- **MRV branching**: smallest domain first, inequality-degree
  tie-break.
- **Restart policy**: on hard puzzles, value-ordering luck dominates
  the tail (the same puzzle can take 1 ms or 70 ms depending on the
  order values are tried). A search that exceeds a 64-node budget
  restarts with a different value order (ascending, descending,
  middle-out, then deterministic shuffles) and a doubled budget; the
  final attempt is uncapped. In local benchmarks this cut total time
  ~15% and the worst single puzzle from ~67 ms to ~24 ms.

Things tried and rejected after benchmarking: naked pairs and dynamic
degree tie-breaks (overhead exceeded node savings), least-constraining
value order (helps some sets, catastrophic on others).

## Benchmarks

Local machine, Python 3.12. `tests/bench.py --hard` regenerates these
sets (seeded): random puzzles at varied given/inequality densities,
arbitrary (non-adjacent) inequality pairs, and near-minimal
unique-solution puzzles (givens/inequalities greedily stripped while
the solution stays unique). v1 is the first iteration (backtracking +
singleton-only propagation, kept in `tests/solver_v1.py`); v2 is
`main.py`. Times are ms per puzzle, best of repeats; every solution is
verified legal.

| set | v1 | v2 | speedup |
|---|---|---|---|
| N=6, 0% givens, 55% ineq | 9.59 | 0.31 | 31x |
| N=7, 15% givens, 35% ineq | 4.18 | 0.39 | 11x |
| N=7, 0% givens, 55% ineq | DNF (>5 s/puzzle) | 0.64 | — |
| N=8, 35% givens, 25% ineq | 0.59 | 0.34 | 1.7x |
| N=8, 15% givens, 35% ineq | 123.61 | 0.65 | 191x |
| N=8, 0% givens, 55% ineq | DNF (>5 s/puzzle) | 1.94 | — |
| N=8, arbitrary ineq pairs | 385.70 | 0.80 | 480x |
| N=8, minimal unique | 35.48 | 0.84 | 42x |

Across all 24 benchmark sets (720 puzzles) v2 totals ~258 ms vs
~17.9 s for v1 on the sets v1 finished at all (~69x, understated
because the two DNF sets are excluded from the v1 total). Small/easy
puzzles (N<=5) are ~0.05–0.17 ms either way.

End-to-end: a batch of T=32 minimal-unique N=8 puzzles through
`python3 main.py` on stdin takes ~54 ms wall clock including
interpreter startup.

## Tests

```bash
python3 -m unittest discover -s tests -v   # 17 tests
python3 tests/bench.py [--hard]            # v1 vs v2 benchmark
```

Tests cover the official sample (via `solve_text` and via stdin
subprocess), boundaries (T=32 mixed sizes, N=8 with no inequalities /
no givens / fully given, unsolvable inputs, empty input), randomized
fuzz legality checks across N=4..8 and densities (including arbitrary
inequality pairs), exact-solution checks on minimal unique puzzles,
and all file/directory run modes.

## License

MIT — see `LICENSE`.
