#!/usr/bin/env python3
"""The mixed split with real processes on the fake GPU runtime:  run_split_tests.py OUTDIR   (build.sh OUTDIR first)

One process is the reference. Every split must give the same bytes."""
import filecmp
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = Path(sys.argv[1]).resolve()
NCX = OUT / "ncx"
W = OUT / "work"
BASE = ["--model", str(W / "toy.gguf"), "--prompts", str(W / "prompts.json"), "--ctx", "8192", "--tmax", "512", "--kv", "bf16"]
ENV = {**os.environ, "HSA_ENABLE_SDMA": "0"}
failed = 0


def check(ok: bool, what: str, detail: str = "") -> bool:
    global failed
    failed += not ok
    print(("ok      " if ok else "FAILED  ") + what + (f"\n        {detail}" if detail and not ok else ""), flush=True)
    return ok


def front(*layers: int, exe: Path = NCX, extra: tuple = ()) -> list[str]:
    a: list[str] = []
    for k in layers:
        a += ["--front-exe", str(exe), "--front-layers", str(k), "--front-gpu", "0"]
        for x in extra:
            a += ["--front-arg", x]
    return a


def ncx(*args: str, env: dict | None = None, timeout: int = 180) -> subprocess.CompletedProcess:
    return subprocess.run([str(NCX), *args], env={**ENV, **(env or {})}, capture_output=True, text=True, timeout=timeout)


def answers(r: subprocess.CompletedProcess) -> list[str]:
    return [ln.split(") :")[-1] for ln in r.stdout.splitlines() if ln.startswith("GEN ")]


def workers() -> list[str]:
    r = subprocess.run(["pgrep", "-f", f"{NCX} front-stage"], capture_output=True, text=True)
    return r.stdout.split()


def test_exact() -> None:
    """M1: prompts and plain steps, any cut, two to four stages."""
    one = ncx("gen", *BASE, "--gen", "60")
    want = answers(one)
    check(one.returncode == 0 and len(want) == 4 and len(set(want)) == 4, "one process answers", one.stderr[-300:])
    (W / "g1").mkdir(exist_ok=True)
    check(ncx("golden", *BASE, "--out", str(W / "g1")).returncode == 0, "one process writes golden files")
    for cut in [(1,), (2,), (3,), (4,), (5,), (6,), (7,), (2, 3), (1, 1, 4)]:
        r = ncx("gen", *BASE, "--gen", "60", *front(*cut))
        check(answers(r) == want, f"same answers with workers holding {cut} layers", r.stderr[-300:])
    for cut in [(1,), (3,), (2, 4)]:
        d = W / f"g{'-'.join(map(str, cut))}"
        d.mkdir(exist_ok=True)
        ncx("golden", *BASE, "--out", str(d), *front(*cut))
        same = filecmp.cmpfiles(W / "g1", d, [p.name for p in (W / "g1").iterdir()], shallow=False)
        check(len(same[0]) == 4, f"golden files byte-identical with {cut}", str(same))
    check(not workers(), "no worker is left behind")


def test_refusals() -> None:
    """A wrong set-up ends with a message that names the cause."""
    def refused(what: str, words: str, *args: str, env: dict | None = None, cmd: str = "gen") -> None:
        r = ncx(cmd, *BASE, "--gen", "2", *args, env=env)
        check(r.returncode != 0 and words in r.stderr and not answers(r), f"refused: {what}", f"rc {r.returncode}: {r.stderr[-400:]}")
    refused("all layers on the worker", "at least one must stay for the host", *front(8))
    refused("a worker without layers", "no --front-layers", "--front-exe", str(NCX), "--front-gpu", "0")
    refused("a worker without a card", "no --front-gpu", "--front-exe", str(NCX), "--front-layers", "2")
    refused("an option before --front-exe", "comes before --front-exe", "--front-layers", "2", *front(2))
    refused("a relative program path", "must be absolute", "--front-exe", "ncx", "--front-layers", "2", "--front-gpu", "0")
    refused("a program that is not ncx", "worker", *front(2, exe=Path("/bin/false")))
    refused("another chunk size on the worker", "chunk_rows: 256 here, 512 there", *front(2, extra=("--tmax", "256")))
    refused("another cache format on the worker", "kv_type", *front(2, extra=("--kv", "q8_0")))
    refused("another context on the worker", "max_context", *front(2, extra=("--ctx", "4096")))
    refused("too little memory", "GiB are missing", *front(3), env={"FAKE_GPU_GIB": "1.9"})
    refused("the conversation cache", "conversation cache", *front(3), "--conversation-cache-mib", "1024")
    r = ncx("front-stage", *BASE, "--stage", "0/2", "--stage-layers", "0:3")
    check(r.returncode != 0 and "not by hand" in r.stderr, "refused: a worker started by hand", r.stderr[-200:])
    check(not workers(), "no worker is left behind")


def main() -> int:
    W.mkdir(exist_ok=True)
    if not (W / "toy.gguf").exists():
        subprocess.run([sys.executable, str(HERE / "make_toy_gguf.py"), str(W / "toy.gguf")], check=True)
    subprocess.run([sys.executable, str(HERE.parent.parent / "tools" / "ncx_prompts.py"), str(W / "prompts.json")], check=True)
    only = sys.argv[2:]
    for name, f in list(globals().items()):
        if name.startswith("test_") and (not only or name[5:] in only):
            print(f"-- {f.__doc__}")
            f()
    print("all passed" if not failed else f"{failed} FAILED")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
