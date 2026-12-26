"""Sliding 15-Puzzle Blitz: exact fastest solver.

Reads the single input file in /input (1 to 14 boards, four lines of four
numbers each, 0 is the blank) and writes one line per board to
/output/<id>.out: the fewest moves that solve the board.

Method
------
A* search (bucket priority queue on f = g + h, deepest node first within an
f level, closed set) guided by additive (disjoint) pattern databases.

The tiles are split into three groups of five:

    A = {1, 2, 5, 6, 9}      B = {3, 4, 7, 8, 12}     C = {10, 11, 13, 14, 15}

For a group, the pattern database stores, for every arrangement of the
blank and the group's five tiles, the fewest moves of that group's tiles
that bring them home (moving a tile of another group costs 0 in that
group's abstract space, moving a group tile costs 1).  Every real move
moves exactly one tile, so it is charged to exactly one group, and the
sum of the three table values never overestimates the true distance.
The heuristic is also consistent: one move changes exactly one group's
value, by at most the move's cost.

A second reading of the same tables comes from transposing the board
(the transpose fixes the blank's home cell, so the transposed groups
{1, 5, 2, 6, 3}, {9, 13, 10, 14, 15}, {7, 11, 4, 8, 12} are another
partition of the tiles, and by symmetry their pattern databases are the
same tables read with transposed coordinates).  The search uses the
maximum of the two readings, evaluated lazily: nodes enter the queue
with the first reading as their bound and are re-queued with the larger
bound if the second reading, checked when the node is popped, is bigger.
Both readings are admissible and consistent, so the first time the
solved board is popped its g is the fewest possible moves: every
shorter length has been searched to its end.

Only two tables are stored.  Group B is the mirror image of group A, so
B (and its transpose reading) is read from A's table with mirrored
coordinates.  A stored entry is (table value - Manhattan sum of the
group) / 2, which is an integer in 0..5; entries are packed two per byte
in reversed-nibble key order, LZMA-compressed and base85-encoded in
table.txt (see build_tables.py, which rebuilds that file from scratch).
The bound is Manhattan total + 2 * (sum of the three stored entries).
"""

import base64
import lzma
import os
import sys

# ---------------------------------------------------------------- tables

def _load_tables():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "table.txt")
    with open(path, "rb") as fh:
        lines = fh.read().split()
    return tuple(lzma.decompress(base64.b85decode(line)) for line in lines)


TABLE_A, TABLE_C = _load_tables()
# Table used for each of the three groups of the first reading.
GROUP_TABLES = (TABLE_A, TABLE_A, TABLE_C)
# Table used for each group of the transpose reading.
TRANSPOSE_TABLES = (TABLE_A, TABLE_A, TABLE_C)

# ------------------------------------------------------------- geometry

# Cell transforms.  A cell is r * 4 + c.
ID = list(range(16))
MIRROR = [(r * 4 + (3 - c)) for r in range(4) for c in range(4)]
TRANSPOSE = [(c * 4 + r) for r in range(4) for c in range(4)]
MIRROR_TRANSPOSE = [MIRROR[TRANSPOSE[cell]] for cell in range(16)]

# The six pattern keys maintained per node.  Each entry is
# (tiles in slot order, coordinate transform, table).  A key packs the
# transformed blank cell in bits 0-3 and the transformed position of the
# slot-i tile in bits 4+4i .. 7+4i.
KEY_DEFS = (
    ((1, 2, 5, 6, 9), ID, TABLE_A),            # group A
    ((4, 3, 8, 7, 12), MIRROR, TABLE_A),       # group B, mirrored into A
    ((10, 11, 13, 14, 15), ID, TABLE_C),       # group C
    ((1, 5, 2, 6, 3), TRANSPOSE, TABLE_A),     # transpose of A
    ((13, 9, 14, 10, 15), MIRROR_TRANSPOSE, TABLE_A),  # transpose of B
    ((7, 11, 4, 8, 12), TRANSPOSE, TABLE_C),   # transpose of C
)

NEIGHBORS = (
    (1, 4), (0, 2, 5), (1, 3, 6), (2, 7),
    (0, 5, 8), (1, 4, 6, 9), (2, 5, 7, 10), (3, 6, 11),
    (4, 9, 12), (5, 8, 10, 13), (6, 9, 11, 14), (7, 10, 15),
    (8, 13), (9, 12, 14), (10, 13, 15), (11, 14),
)

# Manhattan distance of tile t (1..15) sitting on each cell.
MANHATTAN = [None] + [
    [abs(cell // 4 - (t - 1) // 4) + abs(cell % 4 - (t - 1) % 4)
     for cell in range(16)]
    for t in range(1, 16)
]

# Which first-reading group each tile belongs to.
TILE_GROUP = [0] * 16
for _gi, _tiles in enumerate((KEY_DEFS[0][0], KEY_DEFS[1][0], KEY_DEFS[2][0])):
    for _t in _tiles:
        TILE_GROUP[_t] = _gi


def _build_moves():
    """MOVES[blank] = tuple of (neighbour, neighbour shift, per-tile data).

    Per-tile data for tile t sliding from neighbour into blank is
    (keyfield mask, group, keyfield shift of the group key, Manhattan
    delta).  XOR-ing the node's keyfield with the mask updates all six
    pattern keys for the move at once: the blank nibble of every key,
    plus the moved tile's nibble in the two keys that contain it.
    """
    slot = []
    for tiles, _perm, _table in KEY_DEFS:
        row = [-1] * 16
        for i, t in enumerate(tiles):
            row[t] = i
        slot.append(row)
    moves = []
    for blank in range(16):
        entries = []
        for nb in NEIGHBORS[blank]:
            per_tile = []
            for t in range(16):
                if t == 0:
                    per_tile.append((0, 0, 0, 0))
                    continue
                mask = 0
                for j, (_tiles, perm, _table) in enumerate(KEY_DEFS):
                    mask |= (perm[blank] ^ perm[nb]) << (24 * j)
                    i = slot[j][t]
                    if i >= 0:
                        mask |= (perm[nb] ^ perm[blank]) << (24 * j + 4 + 4 * i)
                gi = TILE_GROUP[t]
                per_tile.append(
                    (mask, gi, 24 * gi, MANHATTAN[t][blank] - MANHATTAN[t][nb]))
            entries.append((nb, 4 * nb, tuple(per_tile)))
        moves.append(tuple(entries))
    return moves


MOVES = _build_moves()

# Bucket queue: BUCKETS[f][h] is a stack of node ids.  Within one f the
# smallest h (deepest node) is opened first.  Children of a node opened
# at f have bound f or f + 2 under the first reading, so the f pointer
# only moves forward; the lazy transpose re-queue also lands ahead.
BUCKETS = [[[] for _ in range(80)] for _ in range(128)]


def _entry(table, key):
    """Stored (value - Manhattan) / 2 for a pattern key."""
    return (table[key >> 1] >> ((key & 1) << 2)) & 15


def solve(board):
    """Fewest moves solving one board (tuple/list of 16 numbers)."""
    pos = [0] * 16
    packed = 0
    for i, t in enumerate(board):
        pos[t] = i
        packed |= t << (4 * i)
    blank = pos[0]
    md = 0
    for t in range(1, 16):
        md += MANHATTAN[t][pos[t]]

    keyfield = 0
    diffs = [0, 0, 0]
    for j, (tiles, perm, table) in enumerate(KEY_DEFS):
        key = perm[blank]
        for i, t in enumerate(tiles):
            key |= perm[pos[t]] << (4 + 4 * i)
        keyfield |= key << (24 * j)
        if j < 3:
            diffs[j] = _entry(table, key)
    h = md + 2 * (diffs[0] + diffs[1] + diffs[2])

    # Node storage in parallel lists.  Meta packs, from bit 0:
    # blank 4, previous blank 4, g 7, h 7, group diffs 3x3, Manhattan 7,
    # transpose-checked flag 1.
    packeds = [packed]
    metas = [blank | (blank << 4) | (h << 15)
             | (diffs[0] << 22) | (diffs[1] << 25) | (diffs[2] << 28)
             | (md << 31)]
    keyfields = [keyfield]
    p_append = packeds.append
    m_append = metas.append
    k_append = keyfields.append

    buckets = BUCKETS
    buckets[h][h].append(0)
    closed = set()
    closed_add = closed.add
    tables = GROUP_TABLES
    t_tables = TRANSPOSE_TABLES
    moves = MOVES

    f = h
    cur_h = h
    max_f = h
    next_id = 1
    while f < 128:
        row = buckets[f]
        while cur_h < 80 and not row[cur_h]:
            cur_h += 1
        if cur_h >= 80:
            f += 1
            cur_h = 0
            continue
        nid = row[cur_h].pop()
        packed = packeds[nid]
        if packed in closed:
            continue
        meta = metas[nid]
        h = (meta >> 15) & 127
        g = (meta >> 8) & 127
        if h == 0:
            for ff in range(f, max_f + 1):
                r = buckets[ff]
                for hh in range(80):
                    if r[hh]:
                        r[hh].clear()
            return g
        keyfield = keyfields[nid]
        if not (meta >> 38) & 1:
            # Lazy transpose reading: re-queue if it raises the bound.
            md = (meta >> 31) & 127
            key = (keyfield >> 72) & 0xFFFFFF
            s = md + 2 * ((TABLE_A[key >> 1] >> ((key & 1) << 2)) & 15)
            key = (keyfield >> 96) & 0xFFFFFF
            s += 2 * ((TABLE_A[key >> 1] >> ((key & 1) << 2)) & 15)
            key = (keyfield >> 120) & 0xFFFFFF
            s += 2 * ((TABLE_C[key >> 1] >> ((key & 1) << 2)) & 15)
            if g + s > f:
                metas[nid] = meta | (1 << 38)
                nf = g + s
                if nf > max_f:
                    max_f = nf
                buckets[nf][s].append(nid)
                continue
        closed_add(packed)
        blank = meta & 15
        prev = (meta >> 4) & 15
        md = (meta >> 31) & 127
        diff_bits = meta >> 22
        ng = g + 1
        blank_shift = 4 * blank
        for nb, nb_shift, per_tile in moves[blank]:
            if nb == prev:
                continue
            t = (packed >> nb_shift) & 15
            mask, gi, kshift, md_delta = per_tile[t]
            nkeyfield = keyfield ^ mask
            key = (nkeyfield >> kshift) & 0xFFFFFF
            table = tables[gi]
            ndiff = (table[key >> 1] >> ((key & 1) << 2)) & 15
            nh = h + md_delta + 2 * (ndiff - ((diff_bits >> (3 * gi)) & 7))
            nf = ng + nh
            if nf < f:
                nf = f
            if nf > max_f:
                max_f = nf
            p_append(packed ^ (t << nb_shift) ^ (t << blank_shift))
            ndiff_bits = (diff_bits & 0x1FF & ~(7 << (3 * gi))) | (ndiff << (3 * gi))
            m_append(nb | (blank << 4) | (ng << 8) | (nh << 15)
                     | (ndiff_bits << 22) | ((md + md_delta) << 31))
            k_append(nkeyfield)
            buckets[nf][nh].append(next_id)
            next_id += 1
            if nf == f and nh < cur_h:
                cur_h = nh
    raise ValueError("board cannot be solved")


def main(argv):
    if len(argv) >= 3:
        in_path, out_path = argv[1], argv[2]
    else:
        names = sorted(os.listdir("/input"))
        in_path = os.path.join("/input", names[0])
        stem = names[0][:-3] if names[0].endswith(".in") else names[0]
        out_path = os.path.join("/output", stem + ".out")
    with open(in_path, "rb") as fh:
        numbers = list(map(int, fh.read().split()))
    answers = [solve(numbers[i:i + 16]) for i in range(0, len(numbers), 16)]
    out_dir = os.path.dirname(out_path)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    with open(out_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("".join("%d\n" % a for a in answers))


if __name__ == "__main__":
    main(sys.argv)
