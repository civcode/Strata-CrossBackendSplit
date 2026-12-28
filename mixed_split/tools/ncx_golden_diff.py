#!/usr/bin/env python3
"""How far apart are two sets of ncx golden files?  ncx_golden_diff.py DIR_A DIR_B [DIR_C ...]

Every directory after the first is compared with it: the share of positions with the same first choice, and the difference of the
log probabilities of A's 64 best tokens (those B lists, too). Use it where identical files cannot be expected: cards of two makers.
The mixed pair should be no further from one card than the other card alone is."""
import math
import struct
import sys
from pathlib import Path

POS = struct.Struct("<f64i64f64f")


def read(path: Path) -> list[tuple[int, dict[int, float]]]:
    data = path.read_bytes()
    n = struct.unpack_from("<i", data)[0]
    if len(data) != 4 + n * POS.size:
        raise ValueError(f"{path} is not a complete golden file")
    out = []
    for p in range(n):
        v = POS.unpack_from(data, 4 + p * POS.size)
        ids, vals = v[1:65], v[65:129]
        out.append((ids[max(range(64), key=lambda i: vals[i])], {t: x - v[0] for t, x in zip(ids, vals)}))
    return out


def compare(a: Path, b: Path) -> dict:
    same = total = 0
    diffs: list[float] = []
    names = sorted(p.name for p in a.glob("*.bin"))
    for name in names:
        x, y = read(a / name), read(b / name)
        if len(x) != len(y):
            raise ValueError(f"{name}: {len(x)} and {len(y)} positions")
        for (ta, la), (tb, lb) in zip(x, y):
            total += 1
            same += ta == tb
            diffs += [abs(la[t] - lb[t]) for t in la if t in lb and la[t] > -10]
    diffs.sort()
    at = lambda q: diffs[min(len(diffs) - 1, math.floor(q * len(diffs)))] if diffs else 0.0  # noqa: E731
    return {"files": len(names), "positions": total, "same": same / max(1, total), "median": at(0.5), "p99": at(0.99), "max": at(1.0)}


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    print("against", sys.argv[1])
    print(f"{'':40} positions  same first choice  |dlogp| median      99%      max")
    for d in sys.argv[2:]:
        r = compare(Path(sys.argv[1]), Path(d))
        print(f"{d[-40:]:40} {r['positions']:9} {r['same']:17.4%} {r['median']:15.5f} {r['p99']:8.5f} {r['max']:8.5f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
