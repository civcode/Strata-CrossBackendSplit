#!/usr/bin/env python3
"""Check a run config of the Mistral split before it is started, and a start's log after it.

  ncx_check_launch.py CONFIG.json            the config: programs, builds, cards, safety settings
  ncx_check_launch.py CONFIG.json --log LOG  also: the engine really started as a split

ncx ignores options it does not know, so an engine without the split would start on one card without a word. No GPU is used."""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path


def value(args: list[str], flag: str, default: str = "") -> str:
    return next((args[i + 1] for i in range(len(args) - 1) if args[i] == flag), default)


def workers(args: list[str]) -> list[dict]:
    """The options after each --front-exe belong to that worker."""
    out: list[dict] = []
    for i, a in enumerate(args[:-1]):
        if a == "--front-exe":
            out.append({"exe": args[i + 1], "layers": 0, "gpu": "", "args": []})
        elif a in ("--front-layers", "--front-gpu", "--front-arg") and out:
            if a == "--front-arg":
                out[-1]["args"].append(args[i + 1])
            else:
                out[-1][a[8:]] = int(args[i + 1]) if a == "--front-layers" else args[i + 1]
    return out


def split_info(exe: str) -> dict:
    """What the program says about itself ({} when it has no split)."""
    try:
        r = subprocess.run([exe, "split-info"], capture_output=True, text=True, timeout=60)
        return json.loads(r.stdout) if r.returncode == 0 else {}
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return {}


def server_completes(model: str) -> bool:
    """Strata's server adds the drafter and the picture module for Strata's and ISTA-DASLab's files only (nemochonk_kind._is_ncx_model).
    For any other file, Unsloth's for example, it starts the engine without them and says nothing: they have to be in "args"."""
    name = model.rsplit("/", 1)[-1].lower()
    return name.endswith(".strata") or (name.startswith("nemochonk") and "gsq-rco" in name and name.endswith(".gguf"))


def problems(cfg: dict, info=split_info) -> list[str]:
    bad: list[str] = []
    args = [str(a) for a in cfg.get("args", [])]
    env = cfg.get("env") or {}
    if str(env.get("HSA_ENABLE_SDMA")) != "0":
        bad.append('"env" needs "HSA_ENABLE_SDMA": "0"')
    chats = str(value(args, "--conversation-cache-mib") or "")
    if not chats.isdigit():
        bad.append('"args" needs "--conversation-cache-mib" with a number; "0" keeps no other conversation')
    ws = workers(args)
    if not ws:
        bad.append("no --front-exe: this is not a split")
    if len(ws) > 1 and ("args_written" in cfg or cfg.get("user_args")):
        bad.append('remove "args_written" and "user_args": with them Strata\'s server sorts the options and mixes up the workers')
    exe = str(cfg.get("exe", ""))
    if not exe.startswith("/"):
        bad.append(f'"exe" must be the absolute path of the split build, not {exe!r}')
    host = info(exe) if exe.startswith("/") else {}
    if exe.startswith("/") and not host:
        bad.append(f"{exe} is not a build with the split")
    used: dict[tuple[str, str], str] = {}
    if host:
        gpu = cfg.get("gpus", cfg.get("gpu", 0))
        gpus = [str(g) for g in (gpu if isinstance(gpu, list) else [gpu])]
        if len(gpus) != 1:
            bad.append(f"the host runs on one card, the config names {gpus}")
        used[(host["backend"], gpus[0])] = "the host"
    for s, w in enumerate(ws):
        name = f"worker {s}"
        if not w["exe"].startswith("/"):
            bad.append(f"{name}: --front-exe must be an absolute path")
            continue
        i = info(w["exe"])
        if not i:
            bad.append(f"{name}: {w['exe']} is not a build with the split")
            continue
        if host and (i["protocol"], i["build"]) != (host["protocol"], host["build"]):
            bad.append(f"{name}: built from {i['build']}, the host from {host['build']}")
        if w["layers"] < 1:
            bad.append(f"{name}: no --front-layers")
        if not re.fullmatch(r"\d+", w["gpu"]):
            bad.append(f"{name}: --front-gpu must be one card number, not {w['gpu']!r}")
        elif (i["backend"], w["gpu"]) in used:
            bad.append(f"{name} and {used[(i['backend'], w['gpu'])]} use the same card ({i['backend']} {w['gpu']})")
        used[(i["backend"], w["gpu"])] = name
    for flag in ("--peer-auto", "--peer-device", "--gpus", "--gpu-ids"):
        if flag in args and not (flag == "--gpus" and value(args, flag) == "1"):
            bad.append(f"{flag} does not go together with a split")
    if "--draft-exe" in args:
        exe, card = value(args, "--draft-exe"), value(args, "--draft-gpu")
        i = info(exe) or {}
        if not str(card or "").isdigit():
            bad.append("the drafter has no --draft-gpu CARD")
        if not i.get("far_drafter") or (host and not host.get("far_drafter")):
            bad.append(f"the drafter cannot be a process of its own in this build: {exe}. Build both again, or leave it on the last card")
        elif host and i["build"] != host["build"]:
            bad.append(f"the drafter: built from {i['build']}, the host from {host['build']}")
        if not cfg.get("nemochonk_dmtp5") and "--dmtp5" not in args:
            bad.append("--draft-exe without a drafter: the config names no nemochonk_dmtp5")
    if not server_completes(value(args, "--model")):
        for key, flag in ("nemochonk_dmtp5", "--dmtp5"), ("nemochonk_vision", "--vision"):
            if cfg.get(key) and value(args, flag) != str(cfg[key]):
                bad.append(f'for this model file Strata\'s server does not pass on "{key}": "args" needs {flag} with the same file')
    elif "--vision" in args:
        bad.append('--vision does not belong in "args": name the picture module in "nemochonk_vision"')
    if chats.isdigit() and int(chats) > 0 and host and not host.get("chat_cache"):
        bad.append("this build of the split keeps no conversations in RAM: build it again, or set --conversation-cache-mib 0")
    if cfg.get("nemochonk_vision"):
        if host and not host.get("images"):
            bad.append("this build of the split reads no pictures: build it again, or leave out nemochonk_vision")
        if cfg.get("nemochonk_vision_device") not in ("cpu", "gpu"):
            bad.append('"nemochonk_vision_device" must be "cpu" or "gpu"')
        if "--vision-exe" in args:
            exe, card = value(args, "--vision-exe"), value(args, "--vision-gpu")
            if card != "cpu" and not str(card or "").isdigit():
                bad.append("the picture helper has no --vision-gpu CARD or cpu")
            can = "picture_helper_cpu" if card == "cpu" else "picture_helper"
            if not (info(exe) or {}).get(can) or (host and not host.get(can)):
                bad.append(f"no build with a picture helper: {exe}. Build both again, or encode pictures on the processor")
        if not Path(str(cfg["nemochonk_vision"])).is_file():
            bad.append(f"the picture module is not there: {cfg['nemochonk_vision']}")
    return bad


def log_problems(cfg: dict, log: str) -> list[str]:
    n = len(workers([str(a) for a in cfg.get("args", [])])) + 1
    bad = []
    if f"[ncx] mixed split: {n} stages linked" not in log:
        bad.append(f"the log does not say that {n} stages are linked")
    for s in range(n):
        if not re.search(rf"mixed split: stage {s}/{n} holds layers \d+:\d+ of \d+", log):
            bad.append(f"the log does not name the layers of stage {s}")
    chats = str(value([str(a) for a in cfg.get("args", [])], "--conversation-cache-mib") or "0")
    if "auto conversation cache" in log or ("conversation cache ON" in log) != (chats != "0"):
        bad.append(f"the conversation cache is not as the config says ({chats} MiB)")
    return bad


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("config")
    ap.add_argument("--log")
    a = ap.parse_args()
    cfg = json.loads(Path(a.config).expanduser().read_text(encoding="utf-8"))
    bad = problems(cfg)
    if a.log:
        bad += log_problems(cfg, Path(a.log).expanduser().read_text(encoding="utf-8", errors="replace"))
    for b in bad:
        print("PROBLEM  " + b)
    if not bad:
        print("ready: " + ", ".join(f"worker {s}: {w['layers']} layers on card {w['gpu']}" for s, w in enumerate(workers([str(x) for x in cfg["args"]]))) + ", the host has the rest")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
