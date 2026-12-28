#!/usr/bin/env python3
"""Where to cut the model, and the run config for it.

  ncx_mixed_setup.py plan   BASE.json --stage EXE:CARD --stage EXE:CARD [--ctx N] [--kv bf16]
  ncx_mixed_setup.py config BASE.json OUT.json --stage EXE:CARD --stage EXE:CARD [--layers 13] [--ctx N] [--kv bf16]

BASE is a run config Strata's setup wrote for the model; it is only read. The stages are given in layer order, the last one is
the host. EXE is the absolute path of a split build, CARD the card's number in that build's runtime (CUDA or HIP).

`plan` asks each program what every range of layers would need on its card (`ncx plan-stages`: reads the card's free memory, loads
nothing) and lists the cuts that fit. The default is the cut that leaves the most memory on its tightest card. Stop other programs
on the cards first. `config` writes OUT for the default cut, or for --layers (the workers' layer counts, separated by commas)."""
import argparse
import itertools
import json
import os
import subprocess
import sys
from pathlib import Path

from ncx_check_launch import problems, split_info, value

DRAFT_HOLD_GIB = 0.35  # Strata's server starts a drafting engine with --vram-gib = card less this (nemochonk_family.DRAFT_HOLD_DMTP5_GIB)
DROP = {"--serve": 0, "--vision": 1, "--vision-mode": 1, "--gpus": 1, "--gpu-ids": 1, "--peer-device": 1, "--peer-share0": 1, "--vram-gib": 1, "--vram-gib1": 1, "--ram-gib": 1,
        "--peer-auto": 0, "--peer-pool": 0, "--peer-staged": 0, "--conversation-cache-mib": 1, "--ctx": 1, "--tmax": 1, "--kv": 1, "--front-exe": 1, "--front-layers": 1,
        "--front-gpu": 1, "--front-arg": 1}

# Strata's server takes options that differ from "args_written" for changes by hand and sorts them by name. That tears the options of
# two workers apart, so a split's config has neither key: its "args" are final.
SERVER_KEYS = ("args_written", "user_args")


def kept_args(args: list[str]) -> list[str]:
    """The base config's arguments without those the split sets itself or cannot have."""
    out, i = [], 0
    while i < len(args):
        if args[i] in DROP:
            i += 1 + DROP[args[i]]
        else:
            out.append(args[i])
            i += 1
    return out


def stage_table(exe: str, card: str, model: str, ctx: int, tmax: int, kv: str, drafter: str) -> dict:
    cmd = [exe, "plan-stages", "--model", model, "--ctx", str(ctx), "--tmax", str(tmax), "--kv", kv, *(["--dmtp5", drafter] if drafter else [])]
    env = {**os.environ, "HSA_ENABLE_SDMA": "0", "CUDA_VISIBLE_DEVICES": card, "HIP_VISIBLE_DEVICES": card}
    r = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        sys.exit(f"{exe} on card {card}: {r.stderr.strip()[-500:]}")
    t = json.loads(r.stdout)
    t["ranges"] = {(b, e): (moe, spare) for b, e, moe, _, spare in t["ranges"]}
    return t


def cuts(tables: list[dict], hold: float) -> list[dict]:
    """Every way to cut that fits all cards, the one with the most room on its tightest card first."""
    n = tables[0]["layers"]
    less = max(0.0, tables[-1]["budget_gib"] - (tables[-1]["card_gib"] - hold))  # what the server's cap takes from the host
    out = []
    for at in itertools.combinations(range(1, n), len(tables) - 1):
        ends = [0, *at, n]
        parts = [t["ranges"][(ends[s], ends[s + 1])] for s, t in enumerate(tables)]
        spare = [round(p[1] - (less if s == len(tables) - 1 else 0.0), 2) for s, p in enumerate(parts)]
        if min(spare) >= 0:
            out.append({"layers": [ends[s + 1] - ends[s] for s in range(len(tables))], "expert_layers": [p[0] for p in parts], "spare_gib": spare})
    return sorted(out, key=lambda c: -min(c["spare_gib"]))


def make_config(base: dict, stages: list[tuple[str, str]], layers: list[int], ctx: int, tmax: int, kv: str, backend: str) -> dict:
    cfg = {k: v for k, v in base.items() if not k.startswith("nemochonk_vision") and k not in ("vision", "vision_device", "gpus", *SERVER_KEYS)}
    exe, card = stages[-1]
    args = [*kept_args([str(a) for a in base["args"]]), "--ctx", str(ctx), "--tmax", str(tmax), "--kv", kv, "--conversation-cache-mib", "0"]
    for (w_exe, w_card), k in zip(stages, layers):
        args += ["--front-exe", w_exe, "--front-layers", str(k), "--front-gpu", w_card]
    cfg.update(exe=exe, gpu=int(card), backend=backend, ctx=ctx, args=args, env={**(base.get("env") or {}), "HSA_ENABLE_SDMA": "0"})
    return cfg


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=("plan", "config"))
    ap.add_argument("base")
    ap.add_argument("out", nargs="?")
    ap.add_argument("--stage", action="append", required=True, metavar="EXE:CARD")
    ap.add_argument("--layers")
    ap.add_argument("--ctx", type=int)
    ap.add_argument("--tmax", type=int, default=2048)
    ap.add_argument("--kv", default="bf16")
    a = ap.parse_args()
    if (a.what == "config") != bool(a.out):
        ap.error("`config` needs OUT.json, `plan` does not take it")
    base = json.loads(Path(a.base).expanduser().read_text(encoding="utf-8"))
    args = [str(x) for x in base["args"]]
    model = value(args, "--model") or str(base.get("model", ""))
    drafter = str(base.get("nemochonk_dmtp5") or value(args, "--dmtp5"))
    ctx = a.ctx or int(value(args, "--ctx") or base.get("ctx") or 131072)
    stages = [tuple(s.rsplit(":", 1)) for s in a.stage]
    if len(stages) < 2 or any(len(s) != 2 or not s[1].isdigit() for s in stages):
        ap.error("give two or more --stage EXE:CARD, the last one is the host")
    infos = [split_info(e) for e, _ in stages]
    for (e, _), i in zip(stages, infos):
        if not i:
            sys.exit(f"{e} is not a build with the split")
    tables = [stage_table(e, c, model, ctx, a.tmax, a.kv, drafter if s == len(stages) - 1 else "") for s, (e, c) in enumerate(stages)]
    fits = cuts(tables, DRAFT_HOLD_GIB if drafter else 0.0)
    for s, t in enumerate(tables):
        print(f"stage {s}{' (host)' if s == len(tables) - 1 else ''}: {infos[s]['backend']} card {stages[s][1]}, {t['card_gib']:.1f} GiB, {t['budget_gib']:.1f} usable now")
    print(f"context {ctx}, cache {a.kv}, chunks of {a.tmax}, drafter {'on the host' if drafter else 'off'}: {len(fits)} cuts fit")
    print("  layers          expert layers   GiB left per card")
    for c in (sorted(fits, key=lambda c: c["layers"]) if len(stages) == 2 else fits[:12]):
        print(f"  {'+'.join(map(str, c['layers'])):15} {'+'.join(map(str, c['expert_layers'])):15} {' / '.join(f'{x:.2f}' for x in c['spare_gib'])}{'   <- default' if c is fits[0] else ''}")
    if not fits and not a.layers:
        return 1
    if a.what == "plan":
        return 0
    layers = [int(x) for x in a.layers.split(",")] if a.layers else fits[0]["layers"][:-1]
    if len(layers) != len(stages) - 1:
        sys.exit(f"--layers needs {len(stages) - 1} number(s), one per worker")
    if not any(c["layers"][:-1] == layers for c in fits):
        print(f"WARNING: {layers} does not fit by this estimate; the engine will refuse to start if that is true")
    cfg = make_config(base, stages, layers, ctx, a.tmax, a.kv, infos[-1]["backend"])
    out = Path(a.out).expanduser()
    if out.resolve() == Path(a.base).expanduser().resolve():
        sys.exit("OUT must not be BASE")
    out.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    bad = problems(cfg)
    for b in bad:
        print("PROBLEM  " + b)
    print(f"written: {out}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
