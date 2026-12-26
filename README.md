# Sliding 15-Puzzle Blitz: Fastest Solver

[![make.fun · u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012](https://make.fun/badge/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012.svg)](https://make.fun/bounty/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012)
[![rank](https://make.fun/badge/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012/Mitselwixel/sliding-15-puzzle-blitz/rank.svg)](https://make.fun/bounty/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012)
[![reward](https://make.fun/badge/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012/Mitselwixel/sliding-15-puzzle-blitz/reward.svg)](https://make.fun/bounty/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012)

Entry for the make.fun bounty
[Sliding 15-Puzzle Blitz: Fastest Solver](https://make.fun/c/u-bryanphan-sliding-15-puzzle-blitz-fastest-solver-15911012).

`main.py` reads the single file in `/input` (1–14 boards, each four lines
of four numbers, `0` is the blank) and writes one line per board to
`/output/<id>.out`: the fewest moves that solve the board. Every answer
is proven optimal by the search itself, not guessed.

## Approach

- **Additive pattern databases.** The tiles are split into three groups
  of five: `{1,2,5,6,9}`, `{3,4,7,8,12}`, `{10,11,13,14,15}`. For each
  group, a precomputed table gives, for every arrangement of the blank
  and the group's tiles, the fewest moves of that group's tiles that
  bring them home (moves of other tiles cost 0 in the abstract space).
  Each real move is charged to exactly one group, so the sum of the
  three values is an admissible, consistent heuristic.
- **Transpose reading.** Transposing the board gives a second partition
  of the tiles whose pattern databases are the same tables read with
  transposed coordinates. The search bound is the maximum of the two
  readings, with the second reading evaluated lazily when a node is
  popped from the queue.
- **A\* with a bucket queue** on `f = g + h`, deepest node first within
  an `f` level, plus a closed set. The first time the solved board is
  popped, its `g` is optimal.
- **Compact tables.** Only two tables are stored (the second group is
  the mirror image of the first and is read from its table with mirrored
  coordinates). A stored entry is `(table value − Manhattan sum) / 2`
  ∈ 0..5, packed two per byte, LZMA-compressed and base85-encoded in
  `table.txt` (~542 KB). `build_tables.py` rebuilds `table.txt` from
  scratch in pure Python (0–1 BFS over each abstract space); it is not
  run during grading.

## Files

- `main.py` — the solver (Python 3 standard library only).
- `table.txt` — the two pattern-database tables, base85 text.
- `build_tables.py` — offline table generator (provenance).
- `LICENSE` — MIT.
