#!/usr/bin/env python3
"""Start a config of `./mistral5-nano` so that it can be profiled; Ctrl+C or SIGTERM ends it like `./mistral5-nano`.

  ./mistral5-nano triple-256k --build prof --dry-run            writes out/nano/triple-256k.json, starts nothing
  ncx_profile_run.py out/nano/triple-256k.json DIR     the timeline of all processes (NCX_TRACE_DIR), next to no cost
       --amd        also every kernel of every AMD process, with rocprofv3 (ROCPROFV3=/path/to/it when it is not in PATH)
       --nvidia     also every kernel of the 4070's stage, with nsys (NSYS=/path/to/it)
       --port 8090
  ncx_profile.py report DIR                            all tables, after it has ended

DIR gets run.json, engine.log, console.log, trace/, amd/ and nvidia-stage-N.*  None of it holds text of a conversation, except the
two logs, which hold what they always do.  rocprofv3 closes the descriptor a worker talks to its host through when it starts it, so
its settings are taken over and the engine is started directly.  The profilers write their files when the engine ends: this waits
for them, up to 15 minutes, and the server does not kill an engine that is still writing."""
import argparse
import importlib.machinery
import importlib.util
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE))
import ncx_check_launch as check  # noqa: E402


def find(name: str) -> str:
    got = os.environ.get(name.upper()) or shutil.which(name) or next((str(p) for p in (Path("/opt/rocm/bin") / name,) if p.exists()), "")
    if not got:
        sys.exit(f"ncx_profile_run: {name} is not in PATH; give {name.upper()}=/path/to/{name}")
    return got


def profiler_env(rocprof: str, folder: Path) -> dict[str, str]:
    """What rocprofv3 puts into the environment of a program it starts."""
    known = subprocess.run([rocprof, "--help"], capture_output=True, text=True, timeout=120).stdout
    quiet = ["--disable-signal-handlers"] if "--disable-signal-handlers" in known else []
    with tempfile.TemporaryDirectory() as t:
        f = Path(t) / "env.json"
        subprocess.run([rocprof, "--kernel-trace", *quiet, "--output-format", "csv", "-d", str(folder / "amd"), "-o", "%pid%", "--", sys.executable, "-c",
                        "import json,os,sys; json.dump(dict(os.environ), open(sys.argv[1], 'w'))", str(f)], check=True, timeout=300, stdout=subprocess.DEVNULL)
        env = json.loads(f.read_text(encoding="utf-8"))
    new = {k: v for k, v in env.items() if os.environ.get(k) != v and k not in ("_", "PWD", "OLDPWD", "SHLVL")}
    if not any("rocprof" in v for v in (new.get("LD_PRELOAD", ""), new.get("ROCP_TOOL_LIBRARIES", ""))):
        sys.exit(f"ncx_profile_run: {rocprof} did not name its library; it set {', '.join(sorted(new)) or 'nothing'}")
    return new


def script(path: Path, text: str) -> str:
    path.write_text("#!/bin/sh\n" + text, encoding="utf-8")
    path.chmod(0o755)
    return str(path)


def make(cfg: dict, folder: Path, amd: dict[str, str] | None, nsys: str, info=check.split_info) -> dict:
    """The config with the timeline and, if asked for, the profilers."""
    cfg = json.loads(json.dumps(cfg))
    (folder / "trace").mkdir(parents=True, exist_ok=True)
    cfg["log"] = str(folder / "engine.log")
    cfg["env"].update({"NCX_TRACE_DIR": str(folder / "trace"), "NCX_PROFILER_EXIT": "1", "NCX_SPLIT_TRACE": str(folder / "trace"), "NCX_SOFT_EXIT": "1"})  # and as builds up to `awake` call them
    args, stage = cfg["args"], -1
    if amd:
        cfg["env"].update(amd)
    for i, a in enumerate(args[:-1]):
        stage += a == "--front-exe"
        if a not in ("--front-exe", "--draft-exe", "--vision-exe") or not (exe := str(args[i + 1])).startswith("/"):
            continue
        real, _, tail = exe.partition(":") if a == "--vision-exe" else (exe, "", "")
        if info(real).get("backend") != "cuda":
            continue
        start = ["exec"]
        if amd:  # AMD's library stays out of the NVIDIA processes
            start += ["env", *(x for k in amd if k not in os.environ for x in ("-u", k)), *(f"{k}={os.environ[k]}" for k in amd if k in os.environ)]
        plain = f'{shlex.join([*start, real])} "$@"\n'
        name = f"nvidia-stage-{stage}" if a == "--front-exe" else "nvidia" + a[1:-4]
        if nsys and a == "--front-exe":
            run = shlex.join([*start, nsys, "profile", "--trace=cuda", "--sample=none", "--cpuctxsw=none", "--cuda-graph-trace=node", "--force-overwrite=true", "-o", str(folder / name), real])
            plain = f'if [ "$1" = front-stage ]; then {run} "$@"; fi\n{plain}'
        elif not amd:
            continue
        args[i + 1] = script(folder / f"{name}.sh", plain) + (":" + tail if tail else "")
    return cfg


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("config")
    ap.add_argument("folder")
    ap.add_argument("--amd", action="store_true")
    ap.add_argument("--nvidia", action="store_true")
    ap.add_argument("--port", type=int, default=8090)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    folder = Path(a.folder).resolve()
    if folder.exists() and any(folder.iterdir()):
        sys.exit(f"ncx_profile_run: {a.folder} is not empty; every run needs its own folder")
    folder.mkdir(parents=True, exist_ok=True)
    cfg = json.loads(Path(a.config).read_text(encoding="utf-8"))
    if not (check.split_info(cfg["exe"]).get("trace")):
        sys.exit("ncx_profile_run: these builds know no timeline (./mistral5-nano NAME --build prof --dry-run)")
    nsys = find("nsys") if a.nvidia else ""
    cfg = make(cfg, folder, profiler_env(find("rocprofv3"), folder) if a.amd else None, nsys)
    bad = check.problems(cfg)
    if bad:
        sys.exit("ncx_profile_run: the config is not right:\n  " + "\n  ".join(bad))
    run = folder / "run.json"
    run.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    print(f"profile: {run}", flush=True)
    if a.dry_run:
        return 0
    loader = importlib.machinery.SourceFileLoader("nano", str(ROOT / "mistral5-nano"))
    nano = importlib.util.module_from_spec(importlib.util.spec_from_loader("nano", loader))
    loader.exec_module(nano)
    running = nano.after_run.leftovers()
    if running:
        sys.exit("ncx_profile_run: a Strata engine or server is already running:\n  " + "\n  ".join(running))
    if not nano.port_free(a.port):
        sys.exit(f"ncx_profile_run: port {a.port} is in use")
    os.environ["STRATA_ENGINE_QUIT_WAIT_S"] = "900"  # before it, the server ends the engine by force after 20 s
    rc = nano.serve([str(ROOT / "terminal" / ".venv" / "bin" / "python"), str(ROOT / "terminal" / "serve" / "server.py"), "--engine", "strata", "--config", str(run), "--port", str(a.port), "--any-model"], folder / "console.log")
    until = time.monotonic() + 900
    while (left := nano.after_run.leftovers()) and time.monotonic() < until:
        time.sleep(1)
    if left:
        print("profile: still running, not signalled:\n  " + "\n  ".join(left), flush=True)
        return 1
    if nsys:
        for f in folder.glob("nvidia-*.sh"):
            rep = f.with_suffix(".nsys-rep")
            for _ in range(300):  # nsys writes it after the worker has ended
                if rep.exists():
                    break
                time.sleep(1)
            subprocess.run([nsys, "export", "--type", "sqlite", "--force-overwrite=true", "-o", str(f.with_suffix(".sqlite")), str(rep)], check=True)
    print(f"profile: written to {a.folder}", flush=True)
    return rc


if __name__ == "__main__":
    sys.exit(main())
