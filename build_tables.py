"""Rebuild table.txt from scratch (offline; not used by main.py).

For each stored group (A = 1,2,5,6,9 and C = 10,11,13,14,15) this runs a
0-1 BFS over the abstract space of (blank, positions of the five group
tiles): sliding a group tile costs 1, sliding any other tile (the blank
moving through a non-group cell) costs 0.  The distance of an abstract
state is the fewest group-tile moves that bring the group home.

The stored entry for a state is (distance - Manhattan sum of the group)
// 2, an integer in 0..5.  Entries are laid out by reversed-nibble key
(blank in the low nibble, then the five tile positions), packed two per
byte, LZMA-compressed and base85-encoded, one table per line.

Pure Python: expect a few minutes per table.
"""

import base64
import lzma
import os
from collections import deque

NEIGHBORS = (
    (1, 4), (0, 2, 5), (1, 3, 6), (2, 7),
    (0, 5, 8), (1, 4, 6, 9), (2, 5, 7, 10), (3, 6, 11),
    (4, 9, 12), (5, 8, 10, 13), (6, 9, 11, 14), (7, 10, 15),
    (8, 13), (9, 12, 14), (10, 13, 15), (11, 14),
)

GROUPS = ((1, 2, 5, 6, 9), (10, 11, 13, 14, 15))


def build_group(tiles):
    homes = [t - 1 for t in tiles]
    manhattan = [
        [abs(cell // 4 - home // 4) + abs(cell % 4 - home % 4)
         for cell in range(16)]
        for home in homes
    ]
    dist = bytearray(b"\xff" * (1 << 24))
    diff = bytearray(1 << 24)  # indexed by reversed-nibble key
    queue = deque()
    used = set(homes)
    for blank in range(16):
        if blank in used:
            continue
        key = blank << 20
        for i, home in enumerate(homes):
            key |= home << (16 - 4 * i)
        dist[key] = 0
        queue.append(key)
    while queue:
        key = queue.popleft()
        d = dist[key]
        blank = key >> 20
        p0 = (key >> 16) & 15
        p1 = (key >> 12) & 15
        p2 = (key >> 8) & 15
        p3 = (key >> 4) & 15
        p4 = key & 15
        # Record the stored entry for this state.  A state can be queued
        # again with a smaller distance; the last write before the queue
        # empties is not guaranteed final, so entries are (re)written on
        # every pop and fixed up below from the final distances of the
        # states whose entry could be stale.
        rk = blank | (p0 << 4) | (p1 << 8) | (p2 << 12) | (p3 << 16) | (p4 << 20)
        md = (manhattan[0][p0] + manhattan[1][p1] + manhattan[2][p2]
              + manhattan[3][p3] + manhattan[4][p4])
        diff[rk] = (d - md) // 2
        positions = (p0, p1, p2, p3, p4)
        for nb in NEIGHBORS[blank]:
            slot = -1
            for i in range(5):
                if positions[i] == nb:
                    slot = i
                    break
            if slot >= 0:
                shift = 16 - 4 * slot
                nkey = (key & ~(15 << 20) & ~(15 << shift)) | (nb << 20) | (blank << shift)
                nd = d + 1
                if nd < dist[nkey]:
                    dist[nkey] = nd
                    queue.append(nkey)
            else:
                nkey = (key & ~(15 << 20)) | (nb << 20)
                if d < dist[nkey]:
                    dist[nkey] = d
                    queue.appendleft(nkey)
    # Fix-up pass: recompute every entry from the final distances.  This
    # walks the abstract states by their tile positions and blank cell,
    # which is exactly the set of valid keys.
    for p0 in range(16):
        for p1 in range(16):
            if p1 == p0:
                continue
            for p2 in range(16):
                if p2 == p0 or p2 == p1:
                    continue
                for p3 in range(16):
                    if p3 == p0 or p3 == p1 or p3 == p2:
                        continue
                    base = (p0 << 16) | (p1 << 12) | (p2 << 8) | (p3 << 4)
                    md_base = (manhattan[0][p0] + manhattan[1][p1]
                               + manhattan[2][p2] + manhattan[3][p3])
                    taken = {p0, p1, p2, p3}
                    for p4 in range(16):
                        if p4 in taken:
                            continue
                        md = md_base + manhattan[4][p4]
                        key_base = base | p4
                        rk_base = (p0 << 4) | (p1 << 8) | (p2 << 12) | (p3 << 16) | (p4 << 20)
                        for blank in range(16):
                            if blank in taken or blank == p4:
                                continue
                            d = dist[key_base | (blank << 20)]
                            diff[rk_base | blank] = (d - md) // 2
    # Pack two entries per byte: byte i holds entries 2i (low) and 2i+1.
    low = int.from_bytes(diff[0::2], "little")
    high = int.from_bytes(diff[1::2], "little")
    return (low | (high << 4)).to_bytes(1 << 23, "little")


def main():
    lines = []
    for tiles in GROUPS:
        packed = build_group(tiles)
        compressed = lzma.compress(packed, preset=9 | lzma.PRESET_EXTREME)
        lines.append(base64.b85encode(compressed).decode("ascii"))
        print(tiles, "packed", len(packed), "compressed", len(compressed))
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "table.txt")
    with open(path, "w", encoding="ascii", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")
    print("wrote", path)


if __name__ == "__main__":
    main()
