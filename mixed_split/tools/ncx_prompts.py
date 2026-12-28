#!/usr/bin/env python3
"""Write a prompts file for ncx's own tests (golden, gen, ident2, spec2):  ncx_prompts.py OUT.json [--sizes 40,600,5000]

The prompts are token IDs made from a fixed seed, not text: the tests compare numbers between two runs, so any valid IDs
do, and no tokenizer is needed. Each prompt repeats parts of itself, so the drafter's history lookup has something to
find. The same arguments always give the same file."""
import argparse
import json
import random

FIRST, LAST = 1000, 262143  # below FIRST are control tokens (10 is the image placeholder, 2 ends an answer)


def prompt(n: int, seed: int) -> list[int]:
    rng = random.Random(seed)
    words = [rng.randint(FIRST, LAST) for _ in range(400)]
    ids: list[int] = [1]
    while len(ids) < n:
        if len(ids) > 64 and rng.random() < 0.3:  # an earlier passage again
            at = rng.randrange(1, len(ids) - 32)
            ids += ids[at:at + rng.randint(12, 32)]
        else:
            ids += [rng.choice(words) for _ in range(rng.randint(4, 20))]
    return ids[:n]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out")
    ap.add_argument("--sizes", default="40,600,2049,5000", help="tokens per prompt (default: %(default)s)")
    ap.add_argument("--seed", type=int, default=5)
    a = ap.parse_args()
    sizes = [int(s) for s in a.sizes.split(",")]
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump([{"id": f"p{i}-{n}", "ids": prompt(n, a.seed + i)} for i, n in enumerate(sizes)], f)
    print(f"{a.out}: {len(sizes)} prompts, {sum(sizes)} tokens")


if __name__ == "__main__":
    main()
