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


class Serve:
    """`ncx serve` as Strata's server talks to it."""

    def __init__(self, *args: str, env: dict | None = None) -> None:
        self.log = open(W / "serve.log", "w+", encoding="utf-8")
        self.p = subprocess.Popen([str(NCX), "serve", "--model", str(W / "toy.gguf"), "--ctx", "8192", "--tmax", "512", "--kv", "bf16", "--conversation-cache-mib", "0", *args],
                                  env={**ENV, **(env or {})}, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.log, text=True, bufsize=1)
        self.info = ""
        for ln in self.p.stdout:
            self.info += ln if ln.startswith("INFO") else ""
            if ln.startswith("READY"):
                break

    def ask(self, ids: list[int], n: int, opts: str = "", stop_after: int = 0, act=None) -> tuple[list[int], str]:
        """The answer's tokens and the last line (DONE ..., ERR ..., or empty when the engine ended)."""
        self.p.stdin.write(f"GEN {n} {opts} {','.join(map(str, ids))}\n")
        out: list[int] = []
        self.resumed = 0
        for ln in self.p.stdout:
            if ln.startswith("RESUME "):
                self.resumed = int(ln.split()[1])
            elif ln.startswith("T "):
                out.append(int(ln.split()[1]))
                if stop_after and len(out) == stop_after:
                    self.p.stdin.write("STOP\n")
                if act and len(out) == 5:
                    act()
                    act = None
            elif ln.startswith(("DONE", "ERR")):
                return out, ln.strip()
        return out, ""

    def end(self, timeout: int = 90) -> int:
        try:
            self.p.stdin.write("QUIT\n")
            self.p.stdin.close()
        except OSError:
            pass
        rc = self.p.wait(timeout)
        self.log.seek(0)
        self.err = self.log.read()
        return rc


def prompts() -> list[list[int]]:
    return [p["ids"] for p in json.loads((W / "prompts.json").read_text())]


def talk(s: Serve) -> list[list[int]]:
    """Plain, drafted and sampled requests.  `predict` hands the drafter the answer with mistakes: long windows, some wrong."""
    a, b, c, _ = prompts()
    r = [s.ask(a, 50)[0], s.ask(b, 80)[0]]
    guess = [t if i % 11 else 1500 for i, t in enumerate(r[1])]
    r.append(s.ask(b, 80, "predict=" + ",".join(map(str, guess)))[0])
    r.append(s.ask(c, 60, "temperature=0.8 top_p=0.95 seed=7")[0])
    r.append(s.ask(c, 60, "temperature=0.8 top_p=0.95 seed=7 predict=" + ",".join(map(str, r[-1])))[0])
    r.append(s.ask(a + r[0] + b[1:200], 40)[0])
    return r


def test_windows() -> None:
    """M2: draft windows of 1 to 8 rows, right and wrong."""
    for cut in [(), (1,), (3,), (5,), (2, 3)]:
        r = ncx("ident2", *BASE, "--first-prompt", "1", "--gen", "300", *front(*cut))
        check(" 0 rows differ" in r.stdout, f"ident2 with {cut or 'one process'}", r.stdout[-200:] + r.stderr[-200:])
        r = ncx("spec2", *BASE, "--gen", "200", *front(*cut))
        check("identical for 4 of 4" in r.stdout, f"spec2 with {cut or 'one process'}", r.stdout[-300:] + r.stderr[-200:])


def test_server() -> None:
    """M2: the serve loop."""
    one = Serve("--spec", "0", "--prefix-cache", "0")
    want = talk(one)
    check(one.end() == 0 and [len(x) for x in want] == [50, 80, 80, 60, 60, 40], "one process serves")
    check(want[1] == want[2] and want[3] == want[4], "drafts do not change the answers of one process")
    for cut in [(3,), (6,), (2, 3)]:
        for spec in "0", "1":
            s = Serve("--spec", spec, *front(*cut), env={"NCX_SPLIT_TIME": "1"})
            got = talk(s)
            rc = s.end()
            check(got == want and rc == 0, f"same answers, workers {cut}, drafting {spec}", s.err[-300:])
            check(f"stages={len(cut) + 1} " in s.info and "layers=0:" in s.info, "the INFO line names the stages", s.info)
            rows = [float(ln.split(" of ")[1].split()[0]) for ln in s.err.splitlines() if "[split] stage 0:" in ln and "windows of" in ln]
            check(bool(rows) and (max(rows) > 1.5) == (spec == "1"), "times are recorded, long windows only with drafting", str(rows))
    s = Serve("--spec", "1", *front(3))
    a, b, _, _ = prompts()
    full = s.ask(a, 200)[0]
    out, last = s.ask(a, 200, stop_after=20)
    check(20 <= len(out) < 200 and out == full[:len(out)] and " stopped " in last, "a stop request ends the answer", last)
    check(s.ask([], 5)[1].startswith("ERR") and s.ask([999999999], 5)[1].startswith("ERR"), "bad requests are refused")
    check(s.ask(b, 80)[0] == want[1], "the next request is right")
    check(s.end() == 0 and not workers(), "QUIT ends both processes")


def test_failures() -> None:
    """M2: a stage that fails."""
    a, b, _, _ = prompts()
    one = Serve("--spec", "0", "--prefix-cache", "0")
    want = one.ask(b, 80)[0]
    one.end()
    for cut in [(3,), (2, 3)]:
        s = Serve("--spec", "1", *front(*cut), env={"NCX_SPLIT_TEST_REFUSE": "20"})
        out, last = s.ask(a, 80)
        check(last.startswith("ERR mixed split: stage 0: refused for a test") and 0 < len(out) < 80, f"a refused step ends the request, workers {cut}", last)
        check(s.ask(b, 80)[0] == want and s.end() == 0, "and the next one is right")
    s = Serve("--spec", "1", *front(3))
    pid = int(workers()[0])
    t0 = time.time()
    out, last = s.ask(b, 4000, act=lambda: os.kill(pid, signal.SIGTERM))
    check(last.startswith("ERR mixed split: stage 0") and s.p.wait(60) != 0 and time.time() - t0 < 60, "a lost worker ends the request and the host", last)
    check(not workers(), "no worker is left behind")
    s = Serve("--spec", "1", *front(3), env={"NCX_FRONT_TIMEOUT_MS": "1500"})
    pid = int(workers()[0])
    out, last = s.ask(b, 4000, act=lambda: os.kill(pid, signal.SIGSTOP))
    check("timed out" in last, "a worker that does not answer in time ends the request", last)
    os.kill(pid, signal.SIGCONT)
    check(s.p.wait(90) != 0 and not workers(), "both end once it goes on")
    s = Serve(*front(3))
    s.p.send_signal(signal.SIGTERM)
    s.p.wait(30)
    time.sleep(1.5)
    check(not workers(), "a worker ends when its host is gone")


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
