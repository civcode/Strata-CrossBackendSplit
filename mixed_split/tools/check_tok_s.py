#!/usr/bin/env python3
"""Is Strata's tok/s right?  Recorded replays, measured again with the receiver's clock.  Needs no server and no card.

    check_tok_s.py DIR [DIR ...]        every requests.jsonl of replay_session.py below these folders

  Strata     its own tokens / its own time ("timings" of the API, taken by the engine)
  received   the tokens of "usage" / the time from the first to the last piece of the answer, by the clock of the program that received it
  pieces     the pieces of the stream / the same time: what a display shows that takes every piece for one token
  tok/piece  how many tokens a piece holds on average
  with wait  the tokens / the whole request, with reading the prompt: what a display shows that starts its clock when the request is sent

Tokens are counted by Strata in all but "pieces"."""
import json
import sys
from pathlib import Path


def rates(rows: list[dict]) -> dict | None:
    """Sums over the requests that have all figures and at least two pieces."""
    n = own_n = own_s = got_s = wall = pieces = 0
    for r in rows:
        count = sum(p["chunks"] for p in (r.get("phases") or {}).values())
        if r.get("error") or not r.get("completion_tokens") or not r.get("predicted_ms") or not r.get("predicted_n") or count < 2:
            continue
        n += r["completion_tokens"]
        own_n += r["predicted_n"]
        own_s += r["predicted_ms"] / 1000
        got_s += sum(p["seconds"] for p in r["phases"].values())
        wall += r["wall_s"]
        pieces += count
    if not n or not got_s:
        return None
    return {"strata": own_n / own_s, "received": n / got_s, "pieces": pieces / got_s, "per_piece": n / pieces, "with_wait": n / wall}


def main(args: list[str]) -> int:
    files = sorted({f for a in args for f in Path(a).expanduser().rglob("requests.jsonl")})
    if not files:
        sys.exit(__doc__ if not args else "check_tok_s: no requests.jsonl there")
    print(f"{'run':40} {'Strata':>8} {'received':>9} {'differs':>8} {'pieces':>8} {'tok/piece':>10} {'with wait':>10}")
    for f in files:
        r = rates([json.loads(ln) for ln in f.read_text(encoding="utf-8").splitlines() if ln.strip()])
        name = "/".join(f.parent.parts[-2:])[-40:]
        if r is None:
            print(f"{name:40} no usable request")
            continue
        print(f"{name:40} {r['strata']:8.1f} {r['received']:9.1f} {100 * (r['received'] / r['strata'] - 1):+7.1f}% {r['pieces']:8.1f} {r['per_piece']:10.2f} {r['with_wait']:10.1f}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
