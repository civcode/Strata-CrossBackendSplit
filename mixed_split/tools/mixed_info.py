#!/usr/bin/env python3
"""The mixed split's facts for a report: the machine, both engines' builds, the run config and what the last server log says.

    python3 mixed_split/tools/mixed_info.py --hardware         # only the cards, drivers and versions, for the hardware table
    python3 mixed_split/tools/mixed_info.py                    # the newest strata-*.json here, its log
    python3 mixed_split/tools/mixed_info.py --config strata-x.json [--log strata-x.log] [--out info.md] [--json]

Works without a running server, so it also describes an install that does not start. Nothing is changed and no GPU
work is started: it reads files and asks nvidia-smi, amd-smi and journalctl. Home folders, user and host names, the
Strata folder, IP addresses and keys are replaced as in tools/strata_bench.py's reports, so the output can go into an
issue as it is. tools/strata_bench.py adds the same facts to its report for a cross-backend split config.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(HERE))
import strata_bench as sb  # noqa: E402  redaction, command calls and card detection, as in the benchmark's report

# CMake cache entries that decide what an engine is (the rest is the build's own detail)
BUILD_KEYS = re.compile(r"^(?P<key>CMAKE_BUILD_TYPE|CMAKE_(HIP|CUDA)_ARCHITECTURES|CMAKE_CUDA_COMPILER|CMAKE_HIP_COMPILER_ROCM_ROOT|"
                        r"STRATA_(ENABLE_HIP|ENABLE_CUDA|MIXED_SPLIT|MMQ|PREFILL_MMQ|MMQ_KQUANTS|Q6K_EXPERTS|PORTABLE|"
                        r"ISA_FLOOR|WINDOW_MAX_T|BUILD_TESTS)):[A-Z]+=(?P<value>.*)$")
# server log lines that describe the layout, the pipeline, the caches and failures
LOG_KEEP = re.compile(r"(?i)mixed split|cross-backend split|mixedgpu|front stage|layer split|pipeline-windows|two verifiers per stage|"
                      r"decodes serially|expert cache|non-finite|front pipeline host core|shared hand-off|"
                      r"\bERR\b|error|failed|refus|cannot|not supported")
KERNEL_KEEP = re.compile(r"(?i)NVRM|Xid|gfxhub|GCVM|page fault|Bad page|Oops|BUG:|ring .* timeout|"
                         r"amdgpu.*(error|fail|fault|timeout|reset|hang|wedged|lockup)|MES.*(fail|timeout|hang)|"
                         r"restore_userptr_worker|svm_range_restore_work")
CONFIG_OPTS = ("--front-layers", "--pipeline-windows", "--spec", "--mtp-max-t", "--spec-min-p", "--mtp-window",
               "--max-context", "--kv", "--kv-resident", "--vram-reserve-mib", "--layer-split", "--split-device",
               "--prefill", "--expert-cache")
CONFIG_FLAGS = ("--mmap-experts", "--vision", "--shared-expert-arena")


def read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


# ------------------------------------------------------------------------------------------------ the machine
def system_facts() -> dict:
    mem = {}
    for line in read(Path("/proc/meminfo")).splitlines():
        k, _, v = line.partition(":")
        if k in ("MemTotal", "MemAvailable", "SwapTotal", "SwapFree"):
            mem[k] = round(int(v.split()[0]) / 1048576, 1)       # GiB
    return {
        "os": f"{platform.system()} {platform.release()}",
        "distribution": next((ln.split("=", 1)[1].strip('"') for ln in read(Path("/etc/os-release")).splitlines()
                              if ln.startswith("PRETTY_NAME=")), None),
        "cpu": sb.cpu_name(), "threads": os.cpu_count(),
        "ram_gib": mem.get("MemTotal"), "ram_available_gib": mem.get("MemAvailable"),
        "swap_gib": mem.get("SwapTotal"),
        "swap_used_gib": round(mem["SwapTotal"] - mem["SwapFree"], 1) if "SwapTotal" in mem and "SwapFree" in mem else None,
        "shell_HSA_ENABLE_SDMA": os.environ.get("HSA_ENABLE_SDMA"),
        "shell_ROCM_PATH": os.environ.get("ROCM_PATH"),
        "shell_HIP_VISIBLE_DEVICES": os.environ.get("HIP_VISIBLE_DEVICES"),
        "shell_CUDA_VISIBLE_DEVICES": os.environ.get("CUDA_VISIBLE_DEVICES"),
    }


def gpu_facts() -> dict:
    nv = sb.gpu_info_local()
    nv_cards = [g for g in nv.get("gpus") or [] if "nvidia" in g.get("name", "").lower() or g.get("pcie")]
    maxgen = sb.run_cmd(["nvidia-smi", "--query-gpu=pcie.link.gen.max,pcie.link.width.max", "--format=csv,noheader,nounits"])
    for g, ln in zip(nv_cards, [x for x in maxgen.splitlines() if x.strip()]):     # an idle card drops to gen1
        gen, width = [x.strip() for x in (ln.split(",") + [""])[:2]]
        if gen.isdigit():
            g["pcie"] = f"gen{gen} x{width or '?'} (at most; {g.get('pcie', '?')} now)"
    return {"nvidia": [{k: v for k, v in g.items() if k not in ("power_draw_w", "temp_c", "pstate")} for g in nv_cards],
            "cuda_driver_supports": nv.get("cuda"), "amd": sb.amd_cards_local()}


def rocm_facts() -> dict:
    root = Path(os.environ.get("ROCM_PATH") or "/opt/rocm")
    version = read(root / ".info" / "version").strip() or None
    if version is None:
        m = re.search(r"ROCm version:\s*(\S+)", sb.run_cmd(["amd-smi", "version"]))
        version = m.group(1) if m else None
    real = root.resolve() if root.exists() else None
    return {"ROCm folder": str(root), **({"which is": str(real)} if real and real != root else {}), "ROCm version": version}


def cuda_toolkits() -> list[str]:
    found = []
    for nvcc in sorted({*Path("/usr/local").glob("cuda*/bin/nvcc"), *(Path(p) / "nvcc" for p in os.environ.get("PATH", "").split(":") if p)}):
        if nvcc.is_file():
            m = re.search(r"release (\S+?),", sb.run_cmd([str(nvcc), "--version"]))
            found.append(f"{nvcc.parent.parent} ({m.group(1) if m else 'version not read'})")
    return list(dict.fromkeys(found))


# ------------------------------------------------------------------------------------------------ the engines
def build_facts(exe: str | None, fallback: Path) -> dict | None:
    """An engine's build: setup's BUILD.json beside it, and the CMake cache of the folder it was built in."""
    if not exe:
        return None
    exe_p = Path(exe)
    out = {"exe": exe, "exists": exe_p.is_file()}
    stamp = exe_p.parent / "BUILD.json"
    if stamp.is_file():
        try:
            meta = json.loads(read(stamp))
            out["setup_stamp"] = {k: meta.get(k) for k in ("backend", "version", "archs", "mixed_split", "isa_floor",
                                                         "vision", "vision_portable", "role") if k in meta}
        except ValueError:
            pass
    for d in (exe_p.parent, exe_p.parent.parent, fallback):
        cache = d / "CMakeCache.txt"
        if cache.is_file():
            out["cmake_cache"] = str(cache)
            out["cmake"] = {m["key"]: m["value"] for m in map(BUILD_KEYS.match, read(cache).splitlines()) if m}
            break
    commit = exe_p.parent / "BUILD_COMMIT"
    if commit.is_file():
        out["build_commit"] = read(commit).strip()
    return out


def config_facts(cfg: dict) -> dict:
    args = [str(a) for a in cfg.get("args") or []]
    opts, front_args, i = {}, [], 0
    while i < len(args):                                     # the front stage's own words are not the host's options
        a = args[i]
        if a == "--front-arg" and i + 1 < len(args):
            front_args.append(args[i + 1])
            i += 2
            continue
        if a in CONFIG_OPTS and i + 1 < len(args):
            opts[a] = args[i + 1]
            i += 2
            continue
        if a in CONFIG_FLAGS:
            opts[a] = True
        i += 1
    return {"model_name": cfg.get("model_name"), "backend": cfg.get("backend"), "gpu": cfg.get("gpu"),
            "layer_split": cfg.get("layer_split"), "parallel": cfg.get("parallel"), "port": cfg.get("port"),
            "mixedgpu": "--front-exe" in args, "options": opts, "front_args": front_args,
            "env": cfg.get("env") or {}, "lib_dirs": cfg.get("lib_dirs")}


def launch_check(cfg: dict) -> str:
    try:
        import check_launch  # noqa: PLC0415  (mixed_split/tools)
        check_launch.check_config(cfg)
        return "passed"
    except ValueError as e:
        return f"refused: {e}"
    except Exception as e:                                  # noqa: BLE001 - the check's own trouble is a fact too
        return f"could not run: {type(e).__name__}: {e}"


# ------------------------------------------------------------------------------------------------ the logs
def log_facts(path: Path | None, tail: int = 40) -> dict | None:
    if path is None or not path.is_file():
        return None
    lines = read(path).splitlines()
    starts_at = [i for i, ln in enumerate(lines) if "engine started:" in ln]
    starts = len(starts_at)
    lines = lines[starts_at[-1]:] if starts_at else lines        # the newest server start only
    serial = {}
    for ln in lines:
        m = re.search(r"a request with (.+?) decodes serially", ln)
        if m:
            serial[m.group(1)] = serial.get(m.group(1), 0) + 1
    return {"path": str(path), "lines": len(lines), "server_starts": starts, "serial_decode_notices": serial,
            "key_lines": [ln for ln in lines if LOG_KEEP.search(ln) and "hit rate" not in ln][-120:],
            "hit_rates": [float(m.group(1)) for m in (re.search(r"decode expert cache hit rate: ([\d.]+)%", ln) for ln in lines) if m], "last_lines": lines[-tail:]}


def kernel_facts(limit: int = 60) -> list[str]:
    out = sb.run_cmd(["journalctl", "-k", "-b", "--no-pager", "-o", "short-iso"], timeout=20)
    lines = [ln for ln in out.splitlines() if KERNEL_KEEP.search(ln)]
    return [re.sub(r"^(\S+)\s+\S+\s+kernel:", r"\1 kernel:", ln) for ln in lines[-limit:]]   # the host name dropped


def git_facts() -> dict:
    def g(*a):
        try:
            r = subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=True, timeout=15)
            return r.stdout.strip() if r.returncode == 0 else None
        except (OSError, subprocess.SubprocessError):
            return None
    return {"commit": g("rev-parse", "--short=10", "HEAD"), "branch": g("rev-parse", "--abbrev-ref", "HEAD"),
            "describe": g("describe", "--tags", "--always"), "changed_files": len((g("status", "--porcelain", "--untracked-files=no") or "").splitlines())}


# ------------------------------------------------------------------------------------------------ together
def newest_config() -> Path | None:
    found = sb.find_configs(ROOT)
    return found[0] if found else None


def load_config(config: Path | None) -> dict:
    if config is not None and config.is_file():
        try:
            c = json.loads(read(config))
            return c if isinstance(c, dict) else {}
        except ValueError:
            pass
    return {}


def collect(config: Path | None = None, log: Path | None = None, kernel: bool = True, cfg: dict | None = None) -> dict:
    cfg = cfg if cfg is not None else load_config(config)
    args = [str(a) for a in cfg.get("args") or []]
    front = next((args[i + 1] for i, a in enumerate(args) if a == "--front-exe" and i + 1 < len(args)), None)
    if log is None and cfg.get("log"):
        log = Path(cfg["log"])
        if not log.is_absolute():
            log = Path(cfg.get("cwd") or ROOT) / log
    return {
        "tool": "mixed_split/tools/mixed_info.py", "git": git_facts(), "system": system_facts(), "gpus": gpu_facts(),
        "rocm": rocm_facts(), "cuda_toolkits": cuda_toolkits(),
        "config_file": str(config) if config else None, "config": config_facts(cfg) if cfg else None,
        "launch_check": launch_check(cfg) if cfg else None,
        "host_engine": build_facts(cfg.get("exe"), ROOT / "build-hip") if cfg else None,
        "front_engine": build_facts(front, ROOT / "build-front-cuda"),
        "server_log": log_facts(log), "kernel": kernel_facts() if kernel else None,
    }


def section(title: str, rows) -> list[str]:
    return [f"## {title}", ""] + rows + [""]


def kv(d: dict | None) -> list[str]:
    return [f"- {k}: {v}" for k, v in (d or {}).items() if v not in (None, "", [], {})] or ["- (not found)"]


def render(info: dict) -> str:
    L = ["# Mixed split info", "",
         f"`{info['tool']}`, commit {info['git'].get('commit')} ({info['git'].get('describe')}, "
         f"changed files: {info['git'].get('changed_files')}). Paths, names and keys are replaced.", ""]
    s = info["system"]
    L += section("System", kv(s))
    g = info["gpus"]
    rows = [f"- NVIDIA: {c.get('name')}, {c.get('vram_mib')} MiB, driver {c.get('driver')}, PCIe {c.get('pcie', '?')}"
            for c in g["nvidia"]] or ["- NVIDIA: none found (nvidia-smi)"]
    rows += [f"- AMD: {c.get('name')}, {c.get('vram_mib')} MiB, driver {c.get('driver')}, PCIe {c.get('pcie', '?')}"
             for c in g["amd"]] or ["- AMD: none found (amd-smi)"]
    rows += [f"- CUDA supported by the driver: {g.get('cuda_driver_supports')}"]
    L += section("Graphics cards", rows)
    L += section("Toolkits", kv(info["rocm"]) + [f"- CUDA toolkit: {t}" for t in info["cuda_toolkits"]])
    if info["config"]:
        c = info["config"]
        L += section(f"Run config ({Path(info['config_file']).name if info.get('config_file') else 'given'})",
                     kv({k: v for k, v in c.items() if k not in ("options", "env")}) +
                     [f"- option {k}: {v}" for k, v in c["options"].items()] +
                     [f"- env {k}={v}" for k, v in c["env"].items()] +
                     [f"- launch check: {info['launch_check']}"])
    for name, key in (("Host engine (HIP)", "host_engine"), ("Front-stage engine (CUDA)", "front_engine")):
        e = info.get(key)
        if e:
            L += section(name, kv({k: v for k, v in e.items() if k not in ("cmake", "setup_stamp")}) +
                         ([f"- setup: {e['setup_stamp']}"] if e.get("setup_stamp") else []) +
                         [f"- {k} = {v}" for k, v in (e.get("cmake") or {}).items()])
    lg = info.get("server_log")
    if lg:
        L += section("Server log", [f"- {lg['server_starts']} server starts in the log; below: the newest start, {lg['lines']} lines",
                                    f"- serial-decode notices (once per server start and reason): {lg['serial_decode_notices'] or 'none'}",
                                    f"- decode expert cache hit rate over {len(lg['hit_rates'])} requests: "
                                    + (f"lowest {min(lg['hit_rates'])}%, median {sorted(lg['hit_rates'])[len(lg['hit_rates']) // 2]}%"
                                       if lg['hit_rates'] else "none logged"),
                                    "", "Layout, pipeline, caches and errors:", "", "```text", *lg["key_lines"], "```",
                                    "", "Last lines:", "", "```text", *lg["last_lines"], "```"])
    if info.get("kernel") is not None:
        L += section("Kernel lines (this boot: GPU faults, timeouts, resets and the amdgpu work-queue warnings)",
                     ["```text", *(info["kernel"] or ["(none, or journalctl not readable)"]), "```"])
    return "\n".join(L).rstrip() + "\n"


def bench_section(cfg: dict) -> list[str]:
    """tools/strata_bench.py's report, for a cross-backend split config: both engines' builds, the toolkits and what the server log
    says about the layout, the pipeline, the caches and serial decoding (the report's own redaction applies)."""
    info = collect(cfg=cfg, kernel=False)
    L = ["## Cross-backend split", ""]
    for name, key in (("host engine (HIP)", "host_engine"), ("front-stage engine (CUDA)", "front_engine")):
        e = info.get(key) or {}
        opts = ", ".join(f"{k}={v}" for k, v in (e.get("cmake") or {}).items()) or \
            (str(e.get("setup_stamp")) if e.get("setup_stamp") else "build options not found")
        L.append(f"- {name}: {opts}")
    r = info["rocm"]
    L.append(f"- ROCm {r.get('ROCm version') or 'version not read'}; CUDA toolkits: {', '.join(info['cuda_toolkits']) or 'not found'}")
    c = info.get("config") or {}
    L.append("- options: " + ", ".join(f"{k} {v}" for k, v in c.get("options", {}).items())
             + (f"; front stage: {' '.join(c.get('front_args'))}" if c.get("front_args") else ""))
    lg = info.get("server_log")
    if lg:
        L.append(f"- serial-decode notices: {lg['serial_decode_notices'] or 'none'}")
        summary = layout_summary(lg["key_lines"], cfg, info)
        if summary:
            L += ["", "```text", *summary, "```",
                  "", "From the server log of this start; the full lines are in `engine-log-excerpt.txt`."]
    return L + [""]


def layout_summary(lines: list[str], cfg: dict, info: dict) -> list[str]:
    """Which card runs which layers, each card's expert cache, the hand-off memory and the decode mode, from the newest
    start's log lines.  The HIP process's log calls its own cards CUDA0, CUDA1, ... (Strata's HIP build reuses the CUDA
    code); here they are named as AMD cards."""
    def card(kind: str, i: int) -> str:
        cards = (info.get("gpus") or {}).get(kind) or []
        if kind == "amd":
            sel = cfg.get("gpu")
            sel = sel if isinstance(sel, list) else [sel] if isinstance(sel, int) else list(range(len(cards)))
            i = sel[i] if i < len(sel) else i
        name = cards[i]["name"] if i < len(cards) and cards[i].get("name") else ("NVIDIA card" if kind == "nvidia" else "AMD card")
        return name.replace("NVIDIA GeForce ", "").replace("AMD Radeon ", "Radeon ")
    caches = [(int(m.group(1)), m.group(2)) for m in (re.search(r"expert cache (\d+) slots, ([\d.]+) GiB of VRAM", ln) for ln in lines) if m]
    front = re.search(r"front stage started .*?: layers (\d+)-(\d+) there", "\n".join(lines))
    if not front or not caches:
        return []
    fa, fb = int(front.group(1)), int(front.group(2))
    later = {int(m.group(1)): (m.group(2), int(m.group(3)), m.group(4)) for m in
             (re.search(r"layer split: CUDA(\d+) runs layers (\d+-\d+), expert cache (\d+) slots \(([\d.]+) GiB\)", ln) for ln in lines) if m}
    first = {int(m.group(1)): m.group(2) for m in (re.search(r"layer split: CUDA(\d+) runs layers (\d+-\d+)$", ln) for ln in lines) if m}
    head = re.search(r"session \[\d+, (\d+)\) and the head", "\n".join(lines))
    n_layers = int(head.group(1)) if head else None
    nv_idx = 0
    fargs = [str(x) for x in cfg.get("args") or []]
    for i, x in enumerate(fargs[:-2]):
        if x == "--front-arg" and fargs[i + 1] == "--gpu" and fargs[i + 2] == "--front-arg" and i + 3 < len(fargs):
            nv_idx = int(fargs[i + 3]) if fargs[i + 3].isdigit() else 0
    rows = [(f"layers {fa}-{fb}", f"{card('nvidia', nv_idx)} (CUDA front stage)", caches[0])]
    host_cache = caches[1] if len(caches) > 1 else None
    if later or first:                                          # the AMD cards share the rest (vanilla's layer split)
        for i in sorted({*first, *later}):
            if i in later:
                rng, slots, gib = later[i]
                rows.append((f"layers {rng}", f"{card('amd', i)} #{i + 1} (HIP)", (slots, gib)))
            else:
                rows.append((f"layers {first[i]}", f"{card('amd', i)} #{i + 1} (HIP)", host_cache))
    else:                                                       # one AMD card holds the rest
        rows.append((f"layers {fb + 1}-{(n_layers - 1) if n_layers else 'end'}", f"{card('amd', 0)} (HIP)", host_cache))
    rows[-1] = (rows[-1][0], rows[-1][1] + " + output head", rows[-1][2])
    w1, w2 = max(len(r[0]) for r in rows), max(len(r[1]) for r in rows)
    out = []
    for n, (lay, who, cache) in enumerate(rows):
        c = f"expert cache {cache[0]:,} slots ({float(cache[1]):.1f} GiB)" if cache else "expert cache: not in the log"
        out.append(f"{'Layout:' if n == 0 else '':<10}{lay:<{w1}}  {who:<{w2}}  {c}")
    hand = re.search(r"shared hand-off memory ([\d.]+ MiB) \((\d+) window rows, (\d+) prompt rows\)", "\n".join(lines))
    if hand:
        out.append(f"{'Hand-off:':<10}{hand.group(1)} shared memory ({hand.group(2)} window rows, {int(hand.group(3)):,} prompt rows)")
    pw = (info.get("config") or {}).get("options", {}).get("--pipeline-windows")
    pipelined = any("two verifiers per stage" in ln for ln in lines) or str(pw) not in ("None", "0", "")
    serial = sum(1 for ln in lines if "decodes serially" in ln)
    out.append(f"{'Decode:':<10}" + (f"pipelined windows (--pipeline-windows {pw})" if pipelined else "serial windows (--pipeline-windows 0)")
               + (f"; requests with repetition penalties decode serially ({serial} notice{'s' if serial != 1 else ''})" if pipelined and serial else ""))
    return out


# ------------------------------------------------------------------------------------------------ the hardware report
# AMD chips that share the system's memory (strata_control/drafting.py IGPU_ARCHS): named, but not as a card of the split
BUILT_IN = ("gfx1035", "gfx1036", "gfx1037", "gfx1103", "gfx1150", "gfx1151", "gfx1152", "gfx90c")


def gfx_name(target: int) -> str:
    """KFD's gfx_target_version (120001) as the compiler writes it (gfx1201)."""
    return f"gfx{target // 10000}{target // 100 % 100:x}{target % 100:x}"


def kfd_archs(root: Path = Path("/sys/class/kfd/kfd/topology/nodes")) -> list[str]:
    out = []
    for node in sorted(root.glob("[0-9]*"), key=lambda p: int(p.name)):
        m = re.search(r"^gfx_target_version (\d+)$", read(node / "properties"), re.M)
        if m and int(m.group(1)):                              # 0: a processor
            out.append(gfx_name(int(m.group(1))))
    return out


def amd_without_smi() -> list[dict]:
    """The AMD cards from the kernel, for a PC without amd-smi (setup's own ROCm brings none)."""
    cards, seen = [], set()
    for dev in sorted(Path("/sys/class/drm").glob("card[0-9]*/device")):
        real = Path(os.path.realpath(dev))
        if real in seen or read(dev / "vendor").strip() != "0x1002":
            continue
        seen.add(real)
        m = re.search(r'"[^"]*" "[^"]*" "([^"]*)"', sb.run_cmd(["lspci", "-mm", "-s", real.name]))
        vram = read(dev / "mem_info_vram_total").strip()
        cards.append({"name": m.group(1) if m else "AMD GPU", "vram_mib": int(vram) >> 20 if vram.isdigit() else None,
                      "driver": "amdgpu in kernel " + platform.release()})
    return cards


def amd_hardware() -> list[dict]:
    cards = sb.amd_cards_local() or amd_without_smi()
    try:                                                       # the same call and order as sb.amd_cards_local
        smi = json.loads(sb.run_cmd(["amd-smi", "static", "--asic", "--json"]).strip() or "{}").get("gpu_data") or []
        archs = [str((e.get("asic") or {}).get("target_graphics_version") or "") for e in smi]
    except (ValueError, AttributeError):
        archs = []
    if len(archs) != len(cards) or not all(a.startswith("gfx") for a in archs):
        archs = kfd_archs()
        # another order than the cards': only used if it cannot name a card wrongly
        archs = archs if len(archs) == len(cards) and len(set(archs)) == 1 else [""] * len(cards)
    return [{**c, "arch": a, "built_in": a in BUILT_IN or (not a and (c.get("vram_mib") or 1 << 20) < 3000)} for c, a in zip(cards, archs)]


def nvidia_hardware(cards: list[dict], pci: Path = Path("/sys/bus/pci/devices")) -> list[dict]:
    """The cards with their architecture and the PCIe link of their slot.  nvidia-smi's maximum is the card's own (x16), not
    the slot's; the kernel names both ends of each link.  The PCI address is only used to find the card, never printed."""
    ask = lambda q: [x.strip() for x in sb.run_cmd(["nvidia-smi", f"--query-gpu={q}", "--format=csv,noheader"]).splitlines() if x.strip()]  # noqa: E731
    caps, ids, out = ask("compute_cap"), ask("pci.bus_id"), []
    for i, c in enumerate(cards):
        cap, bus = caps[i] if i < len(caps) else "", ids[i].lower() if i < len(ids) else ""
        dev = pci / re.sub(r"^0000(?=[0-9a-f]{4}:)", "", bus)                      # 00000000:04:00.0 -> 0000:04:00.0
        link = sb.amd_slot_link(Path(os.path.realpath(dev))) if bus and dev.exists() else None
        out.append({**c, "arch": "sm_" + cap.replace(".", "") if re.fullmatch(r"\d+\.\d", cap) else "", **({"pcie": link} if link else {})})
    return out


def rocm_version() -> str | None:
    v = rocm_facts().get("ROCm version")
    if v:
        return v
    wheel = next(iter(sorted((ROOT / ".venv").glob("lib/python3*/site-packages/rocm-*.dist-info"))), None)
    return f"{wheel.name[5:-10]} (setup's own)" if wheel else None


def toolkit_version(front: dict | None) -> str | None:
    """The CUDA toolkit the front stage was built with; without a build, the ones that are installed."""
    nvcc = ((front or {}).get("cmake") or {}).get("CMAKE_CUDA_COMPILER")
    m = re.search(r"release (\S+?),", sb.run_cmd([nvcc, "--version"])) if nvcc else None
    if m:
        return m.group(1)
    return ", ".join(dict.fromkeys(re.findall(r"\((\d[\d.]*)\)$", "\n".join(cuda_toolkits()), re.M))) or None


def pcie_text(link: str) -> str:
    """What the slot can do first: an idle card slows its link down, so the speed at this moment says little."""
    m = re.fullmatch(r"(.+?) \(the slot can do (.+)\)", link) or re.fullmatch(r"(?P<b>.+?) \(at most; (?P<a>.+) now\)", link)
    if not m:
        return link
    now, top = (m["a"], m["b"]) if "a" in m.groupdict() else m.groups()
    return top if now == top else f"{top} ({now} at the moment)"


def model_title(name: str | None) -> str:
    """The model as the README names it: "qwen3.8-flash-next-iq3_xxs" is Qwen3.8-Flash-Next; another one keeps its config's name."""
    known = {"qwen3.8-flash-next": "Qwen3.8-Flash-Next"}
    return next((t for k, t in known.items() if (name or "").lower().startswith(k)), name or "?")


def table_row(h: dict) -> str:
    """The row of the README's hardware table: model, NVIDIA, AMD, OS, CUDA, ROCm, status."""
    def names(cards):
        short = [re.sub(r"^Radeon (AI PRO |PRO |Pro )?", "", short_card(c.get("name"))) for c in cards]
        return " + ".join((f"{short.count(n)}× " if short.count(n) > 1 else "") + n for n in dict.fromkeys(short)) or "?"
    system = re.sub(r"(\d+\.\d+)\.\d+", r"\1", re.sub(r" (LTS|\(.*\))", "", h["distribution"] or "?"))
    rocm = re.match(r"\d+\.\d+", h["rocm"] or "")
    return "| " + " | ".join([model_title((h.get("config") or {}).get("model_name")), names(h["nvidia"]), names(h["amd"]), system.strip(), h["cuda_toolkit"] or "?", rocm.group(0) if rocm else "?", "STATUS"]) + " |"


def short_card(name: str) -> str:
    return re.sub(r"^(NVIDIA GeForce|NVIDIA|AMD) ", "", name or "?")


def grouped(cards: list[dict]) -> str:
    """"2x Radeon AI PRO R9700, 32 GB (gfx1201)": identical cards together."""
    texts = []
    for c in cards:
        gb = f", {round(c['vram_mib'] / 1024)} GB" if c.get("vram_mib") and not c.get("built_in") else ""      # built-in: a share of the RAM
        texts.append(short_card(c.get("name")) + gb + (f" ({c['arch']})" if c.get("arch") else ""))
    return " + ".join((f"{texts.count(t)}x " if texts.count(t) > 1 else "") + t for t in dict.fromkeys(texts)) or "none found"


def hardware(cfg: dict) -> dict:
    s, g, git = system_facts(), gpu_facts(), git_facts()
    amd = amd_hardware()
    front = build_facts(None if not cfg else next((str(b) for a, b in zip(cfg.get("args") or [], (cfg.get("args") or [])[1:]) if a == "--front-exe"), None),
                        ROOT / "build-front-cuda")
    c = config_facts(cfg) if cfg else None
    return {"nvidia": nvidia_hardware(g["nvidia"]), "amd": [x for x in amd if not x["built_in"]], "built_in": [x for x in amd if x["built_in"]],
            "nvidia_driver": next((x.get("driver") for x in g["nvidia"] if x.get("driver")), None), "cuda_driver_supports": g.get("cuda_driver_supports"),
            "amd_driver": next((x.get("driver") for x in amd if x.get("driver")), None), "cuda_toolkit": toolkit_version(front), "rocm": rocm_version(),
            "distribution": s["distribution"], "kernel": platform.release(), "cpu": s["cpu"], "threads": s["threads"], "ram_gib": s["ram_gib"], "swap_gib": s["swap_gib"],
            "version": f"{git.get('describe') or 'unknown'}" + (f", {git['changed_files']} changed files" if git.get("changed_files") else ""),
            "config": c if c and c["mixedgpu"] else None}


def render_hardware(h: dict) -> str:
    dash = lambda v: v if v not in (None, "") else "not found"  # noqa: E731
    pcie = lambda cards: "; ".join(f"{short_card(c.get('name'))}: {pcie_text(c['pcie'])}" for c in cards if c.get("pcie")) or "not read"  # noqa: E731
    c = h.get("config")
    rows = [("NVIDIA", grouped(h["nvidia"])), ("AMD", grouped(h["amd"])),
            *([("Built-in graphics (not used by the split)", grouped(h["built_in"]))] if h["built_in"] else []),
            ("PCIe", "; ".join(x for x in (pcie(h["nvidia"]), pcie(h["amd"])) if x != "not read") or "not read"),
            ("NVIDIA driver", f"{dash(h['nvidia_driver'])}" + (f" (supports CUDA {h['cuda_driver_supports']})" if h.get("cuda_driver_supports") else "")),
            ("CUDA toolkit", dash(h["cuda_toolkit"])), ("ROCm", dash(h["rocm"])), ("AMD driver", dash(h["amd_driver"])),
            ("System", f"{dash(h['distribution'])}, Linux {h['kernel']}"),
            ("Processor and memory", f"{dash(h['cpu'])}, {h['threads']} threads; {h['ram_gib']} GiB RAM, {h['swap_gib']} GiB swap"),
            ("Strata-CrossBackendSplit", h["version"])]
    if c:
        o = c["options"]
        rows.append(("Run config", ", ".join(x for x in (c.get("model_name"), f"{o.get('--front-layers')} layers on the NVIDIA card",
                                                         f"layer split {c['layer_split']}" if c.get("layer_split") else "", f"context {o.get('--max-context', 'default')}") if x)))
    L = ["### Hardware report", "", "| | |", "| --- | --- |", *(f"| {k} | {v} |" for k, v in rows), "",
         "Row for the hardware table:", "", "```text", table_row(h), "```", "",
         "**Status:** works / works with issues / does not work / not tried yet", "**What I tested:** ", "**Notes:** "]
    return "\n".join(L) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--config", type=Path, help="the run config (default: the newest strata-*.json in this checkout)")
    ap.add_argument("--log", type=Path, help="the server log (default: the config's \"log\")")
    ap.add_argument("--hardware", action="store_true", help="only the cards, drivers and versions, short enough to paste into an issue")
    ap.add_argument("--out", type=Path, help="write the report here (default: print it)")
    ap.add_argument("--json", action="store_true", help="JSON instead of Markdown")
    ap.add_argument("--no-kernel", action="store_true", help="leave out the kernel lines")
    a = ap.parse_args()
    config = a.config or newest_config()
    info = hardware(load_config(config)) if a.hardware else collect(config, a.log, kernel=not a.no_kernel)
    red = sb.redactor()
    text = json.dumps(sb.redact_obj(info, red), indent=1) if a.json else red((render_hardware if a.hardware else render)(info))
    if a.out:
        a.out.write_text(text, encoding="utf-8")
        print(f"written: {a.out}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
