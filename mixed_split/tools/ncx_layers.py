#!/usr/bin/env python3
"""The layers of a NemoChonk GGUF, and cuts for two cards, from the file's header only (no GPU, nothing loaded).

    python3 mixed_split/tools/ncx_layers.py MODEL.gguf            a table: mixer, feed-forward, size
    python3 mixed_split/tools/ncx_layers.py MODEL.gguf --cuts     only the cuts: "20 22 23"

A cut K gives the first card layers 0..K-1. `--cuts` names, for each kind of layer the second card can begin with (GDP, DSA,
one with experts), the cut that divides the size most evenly. One cut can serve only one kind, so there are three.
"""
from __future__ import annotations

import argparse
import re
import struct
import sys

SCALAR = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}
STRING, ARRAY = 8, 9


class Header:
    def __init__(self, f):
        self.f = f

    def num(self, fmt: str):
        size = struct.calcsize("<" + fmt)
        raw = self.f.read(size)
        if len(raw) != size:
            raise ValueError("the file ends inside its header")
        return struct.unpack("<" + fmt, raw)[0]

    def text(self) -> str:
        return self.f.read(self.num("Q")).decode("utf-8", "replace")

    def skip(self, kind: int) -> None:
        if kind == STRING:
            self.f.seek(self.num("Q"), 1)
        elif kind == ARRAY:
            inner, n = self.num("I"), self.num("Q")
            if inner in SCALAR:
                self.f.seek(SCALAR[inner] * n, 1)
            else:
                for _ in range(n):
                    self.skip(inner)
        elif kind in SCALAR:
            self.f.seek(SCALAR[kind], 1)
        else:
            raise ValueError(f"unknown value type {kind}")


def tensors(path: str) -> list:
    """[(name, bytes)]; a tensor's size is the distance to the next one, so it includes the padding."""
    with open(path, "rb") as f:
        h = Header(f)
        if f.read(4) != b"GGUF":
            raise ValueError("not a GGUF file")
        h.num("I")
        n_tensors, n_values = h.num("Q"), h.num("Q")
        align = 32
        for _ in range(n_values):
            key, kind = h.text(), h.num("I")
            if key == "general.alignment" and kind == 4:
                align = h.num("I")
            else:
                h.skip(kind)
        found = []
        for _ in range(n_tensors):
            name = h.text()
            f.seek(8 * h.num("I") + 4, 1)
            found.append((h.num("Q"), name))
        data = (f.tell() + align - 1) // align * align
        total = f.seek(0, 2) - data
    found.sort()
    ends = [o for o, _ in found[1:]] + [total]
    return [(name, end - off) for (off, name), end in zip(found, ends)]


def layers(path: str) -> list:
    """One dict per layer, in order: mixer ("GDP"/"DSA"), experts (bool), bytes."""
    by: dict = {}
    for name, size in tensors(path):
        m = re.match(r"blk\.(\d+)\.(.+)", name)
        if not m:
            continue
        d = by.setdefault(int(m[1]), {"mixer": "DSA", "experts": False, "bytes": 0})
        d["bytes"] += size
        if m[2] == "ssm_a.weight":
            d["mixer"] = "GDP"
        if m[2] == "ffn_up_exps.weight":
            d["experts"] = True
    if not by or sorted(by) != list(range(len(by))):
        raise ValueError("no layers blk.0 to blk.N found")
    return [by[i] for i in range(len(by))]


def cuts(ls: list) -> list:
    total, first, uneven = sum(x["bytes"] for x in ls), 0, {}
    for k in range(1, len(ls)):
        first += ls[k - 1]["bytes"]
        uneven[k] = abs(total - 2 * first)
    out: list = []
    for fits in (lambda x: x["mixer"] == "GDP", lambda x: x["mixer"] == "DSA", lambda x: x["experts"]):
        left = [k for k in uneven if k not in out and fits(ls[k])]
        if left:
            out.append(min(left, key=uneven.get))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("model")
    ap.add_argument("--cuts", action="store_true", help="print only the cuts, for a shell loop")
    a = ap.parse_args()
    try:
        ls = layers(a.model)
    except (OSError, ValueError) as e:
        print(f"{a.model}: {e}", file=sys.stderr)
        return 1
    ks = cuts(ls)
    if a.cuts:
        print(*ks)
        return 0
    gib, before = 1 << 30, 0
    print("layer  mixer  feed-forward   GiB   before it")
    for i, x in enumerate(ls):
        print(f"{i:5}  {x['mixer']}    {'experts' if x['experts'] else 'dense  '}      {x['bytes'] / gib:5.2f}   {before / gib:6.2f}"
              + ("   <- cut" if i in ks else ""))
        before += x["bytes"]
    print(f"{len(ls)} layers, {before / gib:.2f} GiB; cuts: {' '.join(map(str, ks))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
