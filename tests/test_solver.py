#!/usr/bin/env python3
"""Tests for main.py: official sample, boundaries, fuzz, file modes.

Run: python3 -m unittest discover -s tests -v   (from the build dir)
"""
import os
import random
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import main
from puzzle_gen import check_solution, make_puzzle, make_unique_puzzle, random_latin

BUILD_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SAMPLE_IN = """1
4 6
0 0 0 0
3 0 0 0
4 0 0 0
0 0 0 0
0 0 0 1
0 1 0 2
0 2 0 3
1 2 1 3
2 3 2 2
3 1 3 0
"""
SAMPLE_OUT = "1 2 3 4\n3 4 1 2\n4 3 2 1\n2 1 4 3\n"


def puzzle_text(puzzles):
    lines = [str(len(puzzles))]
    for n, grid, ineq in puzzles:
        lines.append(f"{n} {len(ineq)}")
        for r in range(n):
            lines.append(" ".join(map(str, grid[r * n:(r + 1) * n])))
        for e in ineq:
            lines.append(" ".join(map(str, e)))
    return "\n".join(lines) + "\n"


def parse_output(text, puzzles):
    ints = list(map(int, text.split()))
    sols, pos = [], 0
    for n, _grid, _ineq in puzzles:
        sols.append(ints[pos:pos + n * n])
        pos += n * n
    assert pos == len(ints), "output has wrong number of integers"
    return sols


class TestSample(unittest.TestCase):
    def test_sample_solve_text(self):
        self.assertEqual(main.solve_text(SAMPLE_IN), SAMPLE_OUT)

    def test_sample_stdin_subprocess(self):
        proc = subprocess.run(
            [sys.executable, os.path.join(BUILD_DIR, "main.py")],
            input=SAMPLE_IN, capture_output=True, text=True, timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, SAMPLE_OUT)

    def test_single_puzzle_without_t(self):
        body = SAMPLE_IN.split("\n", 1)[1]
        self.assertEqual(main.solve_text(body), SAMPLE_OUT)


class TestBoundaries(unittest.TestCase):
    def test_t32_mixed_sizes(self):
        rng = random.Random(1)
        puzzles = []
        for i in range(32):
            n = 4 + (i % 5)
            grid, ineq, _sol = make_puzzle(n, rng, 0.25, 0.3)
            puzzles.append((n, grid, ineq))
        sols = parse_output(main.solve_text(puzzle_text(puzzles)), puzzles)
        for (n, grid, ineq), sol in zip(puzzles, sols):
            self.assertTrue(check_solution(n, grid, ineq, sol))

    def test_n8_no_inequalities_no_givens(self):
        sols = main.solve_puzzle(8, [0] * 64, [], limit=1)
        self.assertTrue(check_solution(8, [0] * 64, [], sols[0]))

    def test_n8_fully_given_no_inequalities(self):
        rng = random.Random(2)
        sol = random_latin(8, rng)
        sols = main.solve_puzzle(8, sol[:], [], limit=1)
        self.assertEqual(sols[0], sol)

    def test_n4_fully_given_with_inequalities(self):
        rng = random.Random(3)
        grid, ineq, sol = make_puzzle(4, rng, 1.0, 1.0)
        self.assertEqual(main.solve_puzzle(4, grid, ineq, limit=1)[0], sol)

    def test_no_inequalities_sparse_givens(self):
        rng = random.Random(4)
        for n in (5, 6, 7, 8):
            grid, ineq, _sol = make_puzzle(n, rng, 0.3, 0.0)
            self.assertEqual(ineq, [])
            sols = main.solve_puzzle(n, grid, ineq, limit=1)
            self.assertTrue(check_solution(n, grid, ineq, sols[0]))

    def test_unsolvable_contradictory_givens(self):
        grid = [0] * 16
        grid[0] = grid[1] = 1  # duplicate in a row
        self.assertEqual(main.solve_puzzle(4, grid, [], limit=1), [])

    def test_unsolvable_inequality_cycle(self):
        ineq = [(0, 0, 0, 1), (0, 1, 0, 0)]
        self.assertEqual(main.solve_puzzle(4, [0] * 16, ineq, limit=1), [])

    def test_empty_input(self):
        self.assertEqual(main.solve_text(""), "")
        self.assertEqual(main.solve_text("0\n"), "")


class TestFuzz(unittest.TestCase):
    def test_random_puzzles_legal(self):
        rng = random.Random(20261217)
        checked = 0
        for n in (4, 5, 6, 7, 8):
            for given_frac, ineq_frac in (
                    (0.0, 0.55), (0.1, 0.15), (0.15, 0.35),
                    (0.35, 0.25), (0.6, 0.1), (0.0, 0.0)):
                for _ in range(12):
                    grid, ineq, _sol = make_puzzle(
                        n, rng, given_frac, ineq_frac)
                    sols = main.solve_puzzle(n, grid, ineq, limit=1)
                    self.assertTrue(
                        sols and check_solution(n, grid, ineq, sols[0]),
                        f"illegal: n={n} g={given_frac} k={ineq_frac}")
                    checked += 1
        self.assertEqual(checked, 360)

    def test_arbitrary_inequality_pairs(self):
        rng = random.Random(99)
        for n in (6, 7, 8):
            for _ in range(15):
                grid, ineq, _sol = make_puzzle(
                    n, rng, 0.1, 0.4, arbitrary=True)
                sols = main.solve_puzzle(n, grid, ineq, limit=1)
                self.assertTrue(sols and check_solution(n, grid, ineq, sols[0]))

    def test_minimal_unique_puzzles_exact(self):
        rng = random.Random(777)
        counter = lambda n, g, k: len(main.solve_puzzle(n, g, k, limit=2))
        for n in (5, 6, 7, 8):
            for _ in range(4):
                grid, ineq, sol = make_unique_puzzle(n, rng, counter)
                sols = main.solve_puzzle(n, grid, ineq, limit=2)
                self.assertEqual(len(sols), 1, "puzzle should be unique")
                self.assertEqual(sols[0], sol)


class TestFileModes(unittest.TestCase):
    def run_main(self, args, **kwargs):
        return subprocess.run(
            [sys.executable, os.path.join(BUILD_DIR, "main.py")] + args,
            capture_output=True, text=True, timeout=60, **kwargs)

    def test_file_in_out(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "in.txt")
            dst = os.path.join(tmp, "out.txt")
            with open(src, "w") as f:
                f.write(SAMPLE_IN)
            proc = self.run_main([src, dst])
            self.assertEqual(proc.returncode, 0, proc.stderr)
            with open(dst) as f:
                self.assertEqual(f.read(), SAMPLE_OUT)

    def test_file_to_stdout(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "in.txt")
            with open(src, "w") as f:
                f.write(SAMPLE_IN)
            proc = self.run_main([src])
            self.assertEqual(proc.stdout, SAMPLE_OUT)

    def test_directory_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            in_dir = os.path.join(tmp, "input")
            os.makedirs(in_dir)
            rng = random.Random(5)
            expected = {}
            for name in ("a", "b"):
                grid, ineq, _sol = make_puzzle(6, rng, 0.25, 0.3)
                text = puzzle_text([(6, grid, ineq)])
                with open(os.path.join(in_dir, name + ".in"), "w") as f:
                    f.write(text)
                expected[name] = (grid, ineq)
            proc = self.run_main([in_dir])
            self.assertEqual(proc.returncode, 0, proc.stderr)
            for name, (grid, ineq) in expected.items():
                out_path = os.path.join(tmp, "output", name + ".out")
                with open(out_path) as f:
                    sol = list(map(int, f.read().split()))
                self.assertTrue(check_solution(6, grid, ineq, sol))


if __name__ == "__main__":
    unittest.main()
