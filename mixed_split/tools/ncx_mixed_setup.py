#!/usr/bin/env python3
"""Where to cut the model, and the run config for it.

  ncx_mixed_setup.py plan   BASE.json --stage EXE:CARD --stage EXE:CARD [--ctx N] [--keep-gib 0,4] [--measured LOG]
  ncx_mixed_setup.py config BASE.json OUT.json --stage EXE:CARD --stage EXE:CARD [--layers 13] [... as for plan]

BASE is a run config Strata's setup wrote for the model; it is only read. The stages are given in layer order, the last one is
the host. EXE is the absolute path of a split build, CARD the card's number in that build's runtime (CUDA or HIP).

`plan` asks each program what every range of layers would need on its card (`ncx plan-stages`: reads the card's free memory, loads
nothing) and lists the cuts that fit. Stop other programs on the cards first. The default is the cut whose busiest card works the
shortest time per step: an even load, so no card runs hotter and louder than it has to. `--balance memory` takes the cut that leaves the
most memory on its tightest card instead. `--keep-gib` leaves room for other programs, one number per card in the order of the stages.
`config` writes OUT for the default cut, or for --layers (the workers' layer counts, separated by commas).

The times are milliseconds per layer. Without more they are those of an RTX 4070 Ti SUPER and a Radeon AI PRO R9700 (report m0005). For
other cards give --layer-ms, or --measured with the engine log of a split of the same stages that ran with NCX_STAGE_TIMES=1."""
import argparse
import itertools
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from ncx_check_launch import problems, server_completes, split_info, value

DRAFT_HOLD_GIB = 0.35  # Strata's server starts a drafting engine with --vram-gib = card less this (nemochonk_family.DRAFT_HOLD_DMTP5_GIB)
HELPER_HOLD_GIB = 4.4  # the same in a helper process, with the process's own share of the card
VISION_HOLD_GIB = 4.1  # the encoder on the host's card: 2.2 GiB at rest, 4.0 at the peak (report m0007)
LAYER_MS = {"cuda": 0.26, "hip": 0.40}  # per layer and drafting window of about 4 rows, report m0005
HOST_MS = 2.0  # head, sampling and drafter, on the last stage
HEAD_MS = 0.6  # the same with the drafter on another card (assumed; report m0038: counted as 2.0, the last card got too few layers)
DROP = {"--serve": 0, "--vision": 1, "--vision-mode": 1, "--gpus": 1, "--gpu-ids": 1, "--peer-device": 1, "--peer-share0": 1, "--vram-gib": 1, "--vram-gib1": 1, "--ram-gib": 1,
        "--peer-auto": 0, "--peer-pool": 0, "--peer-staged": 0, "--conversation-cache-mib": 1, "--draft-exe": 1, "--draft-gpu": 1, "--conversation-cache-slots": 1, "--conversation-cache-min-tokens": 1, "--ctx": 1, "--tmax": 1, "--kv": 1, "--front-exe": 1, "--front-layers": 1,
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


def without(args: list[str], flag: str) -> list[str]:
    """`args` without this option and its value."""
    return [a for i, a in enumerate(args) if a != flag and (i == 0 or args[i - 1] != flag)]


def stage_table(exe: str, card: str, model: str, ctx: int, tmax: int, kv: str, drafter: str) -> dict:
    cmd = [exe, "plan-stages", "--model", model, "--ctx", str(ctx), "--tmax", str(tmax), "--kv", kv, *(["--dmtp5", drafter] if drafter else [])]
    env = {**os.environ, "HSA_ENABLE_SDMA": "0", "CUDA_VISIBLE_DEVICES": card, "HIP_VISIBLE_DEVICES": card}
    r = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        sys.exit(f"{exe} on card {card}: {r.stderr.strip()[-500:]}")
    t = json.loads(r.stdout)
    t["ranges"] = {(b, e): (moe, spare) for b, e, moe, _, spare in t["ranges"]}
    return t


def stage_times(layers: list[int], layer_ms: list[float], host_ms: float) -> list[float]:
    return [round(n * ms + (host_ms if s == len(layers) - 1 else 0.0), 2) for s, (n, ms) in enumerate(zip(layers, layer_ms))]


def measured_layer_ms(log: str, stages: int, host_ms: float = HOST_MS) -> list[float]:
    """Milliseconds per layer of every stage, from the last start in an engine log written with NCX_STAGE_TIMES=1."""
    starts = [m.start() for m in re.finditer(r"mixed split: stage 0/\d+ started ", log)]
    log = log[starts[-1]:] if starts else log
    layers = {int(s): int(n) for s, n in re.findall(r"mixed split: stage (\d+)/\d+ started \(PID \d+, card [^,]*, (\d+) layers\)", log)}
    host = re.search(rf"mixed split: stage {stages - 1}/{stages} holds layers (\d+):(\d+) of", log)
    if host:
        layers[stages - 1] = int(host[2]) - int(host[1])
    if sorted(layers) != list(range(stages)):
        raise ValueError(f"the log's last start is not a split with {stages} stages")
    total, windows = [0.0] * stages, 0
    for n, waits, own in re.findall(rf"\[split\] stage {stages - 1}: (\d+) windows of [\d.]+ rows, each: (.*?)host with drafting ([\d.]+) ms", log):
        for s, ms in re.findall(r"stage (\d+) ([\d.]+) ms", waits):
            total[int(s)] += int(n) * float(ms)
        total[-1] += int(n) * float(own)
        windows += int(n)
    if windows < 100:
        raise ValueError(f"only {windows} drafting windows in the log's last start; run it with NCX_STAGE_TIMES=1 and a longer answer")
    per = [(t / windows - (host_ms if s == stages - 1 else 0.0)) / layers[s] for s, t in enumerate(total)]
    if min(per) <= 0:
        raise ValueError("a stage's time in the log is not longer than the host's fixed share")
    return [round(x, 3) for x in per]


def cuts(tables: list[dict], hold: float, layer_ms: list[float] | None = None, host_ms: float = HOST_MS, keep: list[float] | None = None) -> list[dict]:
    """Every way to cut that fits all cards. With layer_ms the one with the shortest longest stage comes first (within 0.1 ms the one with
    more room), without it the one with the most room on its tightest card. `keep`: GiB to leave free per card."""
    keep = keep or [0.0] * len(tables)
    n = tables[0]["layers"]
    less = max(0.0, tables[-1]["budget_gib"] - (tables[-1]["card_gib"] - hold))  # what the server's cap takes from the host
    out = []
    for at in itertools.combinations(range(1, n), len(tables) - 1):
        ends = [0, *at, n]
        parts = [t["ranges"][(ends[s], ends[s + 1])] for s, t in enumerate(tables)]
        spare = [round(p[1] - (less if s == len(tables) - 1 else 0.0), 2) for s, p in enumerate(parts)]
        if all(x >= k for x, k in zip(spare, keep)):
            layers = [ends[s + 1] - ends[s] for s in range(len(tables))]
            out.append({"layers": layers, "expert_layers": [p[0] for p in parts], "spare_gib": spare, "ms": stage_times(layers, layer_ms, host_ms) if layer_ms else []})
    room = lambda c: min(x - k for x, k in zip(c["spare_gib"], keep))
    if not layer_ms or not out:
        return sorted(out, key=lambda c: -room(c))
    best = min(max(c["ms"]) for c in out)
    return sorted(out, key=lambda c: (max(0.0, round(max(c["ms"]) - best - 0.1, 2)), -room(c)))


def make_config(base: dict, stages: list[tuple[str, str]], layers: list[int], ctx: int, tmax: int, kv: str, backend: str, vision: str = "", vision_device: str = "cpu", vision_idle: float = 60, chats_mib: int = 0, drafter: tuple[str, str] | None = None) -> dict:
    cfg = {k: v for k, v in base.items() if not k.startswith("nemochonk_vision") and k not in ("vision", "vision_device", "gpus", *SERVER_KEYS)}
    exe, card = stages[-1]
    args = [*kept_args([str(a) for a in base["args"]]), "--ctx", str(ctx), "--tmax", str(tmax), "--kv", kv, "--conversation-cache-mib", str(chats_mib)]
    for (w_exe, w_card), k in zip(stages, layers):
        args += ["--front-exe", w_exe, "--front-layers", str(k), "--front-gpu", w_card]
    cfg.update(exe=exe, gpu=int(card), backend=backend, ctx=ctx, args=args, env={**(base.get("env") or {}), "HSA_ENABLE_SDMA": "0"})
    if vision:  # the server adds --vision. "cpu" and "gpu": in the host process from its start, on the processor or on the host's card; EXE:CARD and EXE:cpu: a helper process, only there while it is needed
        helper = vision_device not in ("cpu", "gpu")
        cfg |= {"nemochonk_vision": vision, "nemochonk_vision_device": "cpu" if helper else vision_device, "nemochonk_vision_ram_gib": 2.0 if vision_device.endswith("cpu") else 0.0}
        if helper:
            exe, card = vision_device.rsplit(":", 1)
            args += ["--vision-exe", exe, "--vision-gpu", card, "--vision-idle", f"{vision_idle:g}"]
            if (exe, card) in stages and split_info(exe).get("backend") == "cuda":  # else an NVIDIA stage fills the helper's room with its speed cache (R4 experts)
                cfg["env"]["NCX_R4_EXPERTS"] = "0"
    if drafter and drafter != stages[-1]:  # a process of its own on that card; without it the drafter is in the host's
        args += ["--draft-exe", drafter[0], "--draft-gpu", drafter[1]]
        if drafter in stages and split_info(drafter[0]).get("backend") == "cuda":  # as above: 2 GiB must stay free
            cfg["env"]["NCX_R4_EXPERTS"] = "0"
    if not server_completes(value(args, "--model")):  # the server would leave both out (Unsloth's files)
        for key, flag in ("nemochonk_dmtp5", "--dmtp5"), ("nemochonk_vision", "--vision"):
            if cfg.get(key):
                args[:] = [*without(args, flag), flag, str(cfg[key])]
        if cfg.get("nemochonk_vision"):
            args += ["--vision-mode", cfg["nemochonk_vision_device"]]
    return cfg


def numbers(ap: argparse.ArgumentParser, flag: str, text: str, n: int) -> list[float]:
    try:
        out = [float(x) for x in text.split(",")]
    except ValueError:
        out = []
    if len(out) != n or min(out, default=-1) < 0:
        ap.error(f"{flag} needs {n} numbers separated by commas, one per --stage")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=("plan", "config"))
    ap.add_argument("base")
    ap.add_argument("out", nargs="?")
    ap.add_argument("--stage", action="append", required=True, metavar="EXE:CARD")
    ap.add_argument("--layers")
    ap.add_argument("--balance", choices=("time", "memory"), default="time")
    ap.add_argument("--keep-gib", help="GiB to leave free per card, for example 0,4,4")
    ap.add_argument("--layer-ms", help="milliseconds per layer and card, for example 0.26,0.4,0.4")
    ap.add_argument("--host-ms", type=float, default=HOST_MS)
    ap.add_argument("--measured", metavar="LOG", help="take the times from this engine log")
    ap.add_argument("--ctx", type=int)
    ap.add_argument("--tmax", type=int, default=2048)
    ap.add_argument("--kv", default="bf16")
    ap.add_argument("--vision", metavar="FILE", default="", help="NemoChonk-Nano-95B-A7B-Vision.strata: the model reads pictures, too")
    ap.add_argument("--vision-device", default="cpu", metavar="cpu|EXE:cpu|EXE:CARD|gpu", help="where pictures are encoded: the processor or a card; with EXE by a helper process that is loaded only when it is needed")
    ap.add_argument("--chats", type=float, default=0, metavar="GIB", help="RAM for conversations that are not the current one, all processes together; 0: none is kept")
    ap.add_argument("--drafter", default="", metavar="EXE:CARD", help="the card of the MTP drafter (2.2 GiB); without it the last stage's")
    ap.add_argument("--vision-idle", type=float, default=60, help="seconds without a picture after which the helper ends and frees its memory; below 0: never")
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
    keep = numbers(ap, "--keep-gib", a.keep_gib, len(stages)) if a.keep_gib else None
    if a.vision and a.vision_device not in ("cpu", "gpu"):
        exe, _, card = a.vision_device.rpartition(":")
        where = (split_info(exe).get("backend"), card)
        if not (card.isdigit() or card == "cpu") or not where[0]:
            ap.error("--vision-device needs cpu, gpu, EXE:cpu or EXE:CARD with a build of the split")
        shared = [s for s, (i, (_, c)) in enumerate(zip(infos, stages)) if (i["backend"], c) == where]
        for s in shared:  # the helper gets its room beside the layers of that stage
            keep = keep or [0.0] * len(stages)
            keep[s] += HELPER_HOLD_GIB
    source = "given"
    if a.measured:
        try:
            layer_ms = measured_layer_ms(Path(a.measured).expanduser().read_text(encoding="utf-8", errors="replace"), len(stages), a.host_ms)
        except (OSError, ValueError) as e:
            sys.exit(f"--measured: {e}")
        source = "measured"
    elif a.layer_ms:
        layer_ms = numbers(ap, "--layer-ms", a.layer_ms, len(stages))
    else:
        layer_ms, source = [LAYER_MS.get(i["backend"], 0.4) for i in infos], "assumed: RTX 4070 Ti SUPER, Radeon AI PRO R9700"
    by_time = a.balance == "time"
    fits = cuts(tables, (DRAFT_HOLD_GIB if drafter else 0.0) + (VISION_HOLD_GIB if a.vision and a.vision_device == "gpu" else 0.0), layer_ms if by_time else None, a.host_ms, keep)
    for s, t in enumerate(tables):
        print(f"stage {s}{' (host)' if s == len(tables) - 1 else ''}: {infos[s]['backend']} card {stages[s][1]}, {t['card_gib']:.1f} GiB, {t['budget_gib']:.1f} usable now")
    print(f"context {ctx}, cache {a.kv}, chunks of {a.tmax}, drafter {'on the host' if drafter else 'off'}: {len(fits)} cuts fit")
    if by_time:
        print(f"even load: {' / '.join(f'{x:g}' for x in layer_ms)} ms per layer ({source}), {a.host_ms:g} ms more on the host")
    if keep:
        print(f"left free on purpose: {' / '.join(f'{x:g}' for x in keep)} GiB")
    print("  layers          expert layers   GiB left per card" + ("       ms per window and card" if by_time else ""))
    for c in (sorted(fits, key=lambda c: c["layers"]) if len(stages) == 2 else fits[:12]):
        print(f"  {'+'.join(map(str, c['layers'])):15} {'+'.join(map(str, c['expert_layers'])):15} {' / '.join(f'{x:.2f}' for x in c['spare_gib']):22} {' / '.join(f'{x:.1f}' for x in c['ms'])}{'   <- default' if c is fits[0] else ''}")
    if not fits and not a.layers:
        return 1
    if a.what == "plan":
        return 0
    layers = [int(x) for x in a.layers.split(",")] if a.layers else fits[0]["layers"][:-1]
    if len(layers) != len(stages) - 1:
        sys.exit(f"--layers needs {len(stages) - 1} number(s), one per worker")
    if not any(c["layers"][:-1] == layers for c in fits):
        print(f"WARNING: {layers} does not fit by this estimate{' or leaves less free than --keep-gib' if keep else ''}; the engine refuses to start if the memory is not enough")
    exe, _, card = a.drafter.rpartition(":")
    if a.drafter and not (exe and card.isdigit()):
        ap.error("--drafter needs EXE:CARD")
    drafter = (exe, card) if a.drafter else None
    cfg = make_config(base, stages, layers, ctx, a.tmax, a.kv, infos[-1]["backend"], str(Path(a.vision).expanduser().resolve()) if a.vision else "", a.vision_device, a.vision_idle, round(a.chats * 1024), drafter)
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
