#!/usr/bin/env python3
"""The mixed split with real processes on the fake GPU runtime:  run_split_tests.py OUTDIR   (build.sh OUTDIR first)

One process is the reference. Every split must give the same bytes."""
import filecmp
import json
import os
import random
import re
import signal
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "tools"))
from ncx_session import Engine  # noqa: E402

OUT = Path(sys.argv[1]).resolve()
NCX = OUT / "ncx"
W = OUT / "work"
KIND = os.environ.get("TOY", "gsq")  # the model file's formats: gsq (ISTA-DASLab), ud-q4 or ud-q8 (Unsloth, in two files)
TOY = W / ("toy.gguf" if KIND == "gsq" else f"toy-{KIND}-00001-of-00002.gguf")
BASE = ["--model", str(TOY), "--prompts", str(W / "prompts.json"), "--ctx", "8192", "--tmax", "512", "--kv", "bf16"]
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


def workers(kind: str = "front-stage") -> list[str]:
    r = subprocess.run(["pgrep", "-f", f"{NCX} {kind}"], capture_output=True, text=True)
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
    r = ncx("front-stage", *BASE, "--stage", "0/2", "--stage-layers", "0:3")
    check(r.returncode != 0 and "not by hand" in r.stderr, "refused: a worker started by hand", r.stderr[-200:])
    check(not workers(), "no worker is left behind")


class Serve(Engine):
    def __init__(self, *args: str, env: dict | None = None) -> None:
        self.log = open(W / "serve.log", "w+", encoding="utf-8")
        cmd = [str(NCX), "serve", "--model", str(TOY), "--ctx", "8192", "--tmax", "512", "--kv", "bf16", "--conversation-cache-mib", "0", *args]
        super().__init__(cmd, {**ENV, **(env or {})}, self.log)

    def end(self) -> int:
        rc = self.quit()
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


def test_wide() -> None:
    """Copied text is checked in windows of up to 32 rows (upstream 0.2.47): greedy, sampled, partly wrong, and in the middle of a session."""
    for cut in [(), (3,), (2, 3)]:
        for graphs in "0", "1":
            r = ncx("ident_wide", *BASE, "--first-prompt", "1", "--gen", "300", *front(*cut), env={"NCX_COMPARE_GRAPHS": graphs})
            check(r.returncode == 0 and " 0 rows differ" in r.stdout and "32 rows:" in r.stdout, f"ident_wide with {cut or 'one process'}, graphs {graphs}", r.stdout[-300:] + r.stderr[-200:])
    for card, bad in ("7", 0), ("8", 1):  # a fault on one card is found, and on that card
        gpus = front(2, 3)
        gpus[5], gpus[11] = "7", "8"
        r = ncx("ident_wide", *BASE, "--first-prompt", "1", "--gen", "300", *gpus, env={"FAKE_WIDE_FAULT": card})
        n = [int(ln.split("): ")[1].split()[0]) for ln in r.stdout.splitlines() if "that begin on stage" in ln]
        small = [ln for ln in r.stdout.splitlines() if " rows checked, " in ln and int(ln.split()[1]) <= 8]
        check(r.returncode == 3 and len(n) == 3 and n[bad] > 0 and sum(n) == n[bad] and all(" 0 differ" in ln for ln in small), f"ident_wide finds the fault on stage {bad}", r.stdout[-900:] + r.stderr[-200:])
    ids = prompts()[1]
    one = Serve("--spec", "0", "--ctx", "8192")
    want = one.ask(ids, 400)[0]
    hot = one.ask(ids, 300, "temperature=0.8 top_p=0.95 seed=7")[0]
    after = one.ask(ids + want + ids[:40], 60)[0]
    one.end()
    wrong = [t if i % 37 else 1500 for i, t in enumerate(want)]
    for cut in [(), (3,), (2, 3), (1, 1, 4)]:
        for more in ({}, {"NCX_OVERLAP_MTP": "1"}):
            if not cut and more:
                continue
            s = Serve("--spec", "1", *front(*cut), env={**more, "NCX_TEST_SLOW_WINDOW_MS": "3"})  # (long windows must be worth their time)
            got = [s.ask(ids, 400, "predict=" + ",".join(map(str, g)))[0] for g in (want, want, wrong)]
            got += [s.ask(ids, 300, "temperature=0.8 top_p=0.95 seed=7")[0], s.ask(ids + want + ids[:40], 60)[0]]
            rc = s.end()
            widest = max([int(ln.split("max_t=")[1]) for ln in s.err.splitlines() if "E9_WIDE_VERIFY" in ln] or [0])
            check(rc == 0 and got == [want, want, want, hot, after], f"workers {cut}, {more or 'as it is'}: the same answers", f"rc {rc} {[g == w for g, w in zip(got, [want, want, want, hot, after])]} {s.err[-300:]}")
            check(widest == 0 if more else widest > 16, "windows started ahead stay at 8 rows" if more else "windows of more than 16 rows", str(widest))
    (W / "wide.txt").write_text(" ".join(map(str, ids + want)))
    for place in ((), ("--draft-exe", str(NCX), "--draft-gpu", "0")):  # the toy drafter checks its cells after every long window
        s = Serve("--dmtp5", "toy", "--spec", "1", *place, *front(2, 3), env={"FAKE_TRUTH": str(W / "wide.txt"), "NCX_TEST_SLOW_WINDOW_MS": "3"})
        got = [s.ask(ids, 400, "predict=" + ",".join(map(str, g)))[0] for g in (want, wrong)] + [s.ask(ids, 400)[0], s.ask(ids + want + ids[:40], 60)[0]]
        check(s.end() == 0 and got == [want] * 3 + [after] and "E9_WIDE_VERIFY" in s.err and "[toy drafter]" not in s.err, f"with the drafter {'by itself' if place else 'on the host'}", s.err[-400:])


def test_server() -> None:
    """M2: the serve loop."""
    one = Serve("--spec", "0", "--prefix-cache", "0")
    want = talk(one)
    check(one.end() == 0 and [len(x) for x in want] == [50, 80, 80, 60, 60, 40], "one process serves")
    check(want[1] == want[2] and want[3] == want[4], "drafts do not change the answers of one process")
    for cut in [(3,), (6,), (2, 3)]:
        for spec in "0", "1":
            s = Serve("--spec", spec, *front(*cut), env={"NCX_STAGE_TIMES": "1"})
            got = talk(s)
            rc = s.end()
            check(got == want and rc == 0, f"same answers, workers {cut}, drafting {spec}", s.err[-300:])
            check(f"stages={len(cut) + 1} " in s.info and "layers=0:" in s.info, "the INFO line names the stages", s.info)
            rows = [float(ln.split(" of ")[1].split()[0]) for ln in s.err.splitlines() if "[split] stage 0:" in ln and "windows of" in ln]
            check(bool(rows) and (max(rows) > 1.5) == (spec == "1"), "times are recorded, long windows only with drafting", str(rows))
    for more in ({}, {"NCX_OVERLAP_MTP": "1"}):  # a card that waits for its window gets an empty kernel now and then, and no other time
        for every in "0.5", "0":
            s = Serve("--spec", "1", *front(2, 3), env={**more, "NCX_STAGE_TIMES": "1", "NCX_KEEP_GPU_AWAKE_EVERY_MS": every, "NCX_TEST_SLOW_WINDOW_MS": "5"})
            got = talk(s)
            time.sleep(1.5)
            rc = s.end()
            n = [sum(int(ln.split(": ")[1].split()[0]) for ln in s.err.splitlines() if f"[split] stage {k}:" in ln and "empty kernels" in ln) for k in range(3)]
            w = max(sum(int(ln.split(": ")[1].split()[0]) for ln in s.err.splitlines() if f"[split] stage {k}:" in ln and " windows" in ln) for k in range(3))
            check(got == want and rc == 0, f"kept awake every {every} ms, {more or 'in turn'}: the same answers", s.err[-300:])
            check(all(w < k < 60 * w for k in n) if every != "0" else n == [0, 0, 0], "and every stage counts its empty kernels", f"{n} in {w} windows")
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
        s = Serve("--spec", "1", *front(*cut), env={"NCX_TEST_WORKER_REFUSE_STEP": "20"})
        out, last = s.ask(a, 80)
        check(last.startswith("ERR mixed split: stage 0: refused for a test") and 0 < len(out) < 80, f"a refused step ends the request, workers {cut}", last)
        check(s.ask(b, 80)[0] == want and s.end() == 0, "and the next one is right")
    s = Serve("--spec", "1", *front(3))
    pid = int(workers()[0])
    t0 = time.time()
    out, last = s.ask(b, 4000, act=lambda: os.kill(pid, signal.SIGTERM))
    check(last.startswith("ERR mixed split: stage 0") and s.p.wait(60) != 0 and time.time() - t0 < 60, "a lost worker ends the request and the host", last)
    check(not workers(), "no worker is left behind")
    s = Serve("--spec", "1", *front(3), env={"NCX_WORKER_TIMEOUT_MS": "1500"})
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


def session(s: Serve, turns: int = 14) -> tuple[list[list[int]], list[int]]:
    """An agent's session: the prompt grows by each answer and a tool result, sometimes goes back, sometimes another chat comes in."""
    corpus = prompts()[3]
    ids = corpus[:4200]  # past one checkpoint at 4,096 tokens
    answers_, resumed, at = [], [], 4200
    old: list[list[int]] = []
    for t in range(turns):
        if t in (5, 9):
            ids = old[t - 3] + corpus[100:140 + t]  # an earlier state goes on differently
        if t == 11:
            s.ask(prompts()[1], 10)  # another conversation takes the state away
        a = s.ask(ids, 30, "predict=" + ",".join(map(str, answers_[-1])) if answers_ and t % 2 else "")[0]
        answers_.append(a)
        resumed.append(s.resumed)
        old.append(ids + a)
        ids = ids + a + corpus[(at := (at + 97) % 4000):at + 60]
    return answers_, resumed


def test_sessions() -> None:
    """M3: checkpoints on every stage."""
    fresh = Serve("--spec", "0", "--prefix-cache", "0")
    want, none = session(fresh)
    fresh.end()
    one = Serve("--spec", "0")
    same, resumed = session(one)
    one.end()
    check(not any(none) and same == want and sum(r > 0 for r in resumed) >= 11, "one process: checkpoints do not change the answers", str(resumed))
    for cut in [(3,), (6,), (2, 3)]:
        for spec in "0", "1":
            s = Serve("--spec", spec, *front(*cut))
            got, r = session(s)
            check(s.end() == 0 and got == want, f"same answers as fresh reads, workers {cut}, drafting {spec}", s.err[-300:])
            check(r == resumed and "is lost" not in s.err, "it goes on from the same checkpoints as one process", f"{r} instead of {resumed}")
    few = Serve("--spec", "1", "--max-ckpts", "2")
    _, r2 = session(few)
    few.end()
    s = Serve("--spec", "1", "--max-ckpts", "2", *front(2, 3))
    got, r = session(s)
    check(s.end() == 0 and got == want and r == r2 and "is lost" not in s.err, "with room for two checkpoints only", f"{r} instead of {r2} {s.err[-200:]}")
    s = Serve("--spec", "1", *front(3), env={"NCX_TEST_LOSE_CHECKPOINT": "1"})
    got, r = session(s, 6)
    check(s.end() == 0 and got == want[:6] and not any(r) and "is lost, reading the prompt again" in s.err, "a lost part leads to a full read, not to a wrong answer", str(r))
    s = Serve("--spec", "1", *front(3), env={"NCX_TEST_WORKER_REFUSE_STEP": "60"})
    a = [s.ask(prompts()[1] + prompts()[0][:5 * i], 40) for i in range(1, 6)]
    check(sum(x[1].startswith("ERR") for x in a) == 1 and s.end() == 0, "a refused step in a session costs one request", str([x[1] for x in a]))


def test_ahead() -> None:
    """M5: prompts read ahead, every stage at a chunk of its own."""
    long = prompts()[3][:6100]  # 12 chunks, one checkpoint at 4,096 tokens
    one = Serve("--spec", "0", "--prefix-cache", "0")
    want = [one.ask(long[:n], 12)[0] for n in (6100, 1537, 1025, 1024, 700)]
    one.end()
    for cut in [(3,), (2, 3), (1, 1, 4)]:
        for on in "1", "0":
            s = Serve("--spec", "1", *front(*cut), env={"NCX_OVERLAP_PREFILL": on, "NCX_STAGE_TIMES": "1"})
            got = [s.ask(long[:n], 12)[0] for n in (6100, 1537, 1025, 1024, 700)]
            rc = s.end()
            check(rc == 0 and got == want and ("read ahead" in s.err) == (on == "1"), f"same answers, workers {cut}, read ahead {on}", s.err[-400:])
    took = {}
    for on in "1", "0":
        s = Serve("--spec", "0", *front(2, 3), env={"NCX_OVERLAP_PREFILL": on, "NCX_TEST_SLOW_PREFILL_MS": "100"})
        t = time.monotonic()
        got = s.ask(long, 12)[0]
        took[on] = time.monotonic() - t
        check(s.end() == 0 and got == want[0], f"slow workers, read ahead {on}")
    check(took["0"] > 2.0 and took["1"] < 0.7 * took["0"], "the workers read at the same time", str(took))
    for nth in (1, 2, 5, 11):  # the first worker refuses its n-th step
        s = Serve("--spec", "0", *front(2, 3), env={"NCX_TEST_WORKER_REFUSE_STEP": str(nth), "NCX_TEST_SLOW_PREFILL_MS": "20"})
        _, last = s.ask(long, 12)
        check(last.startswith("ERR mixed split: stage 0: refused for a test"), f"a chunk refused at step {nth} ends the request", last)
        check(s.ask(long, 12)[0] == want[0] and s.end() == 0, "and the next one is right")
    for stop_at in (0.05, 0.35, 0.8):
        s = Serve("--spec", "0", *front(2, 3), env={"NCX_TEST_SLOW_PREFILL_MS": "100"})
        timer = threading.Timer(stop_at, lambda: s.p.stdin.write("STOP\n"))
        timer.start()
        t = time.monotonic()
        _, last = s.ask(long, 12)
        took_s = time.monotonic() - t
        check(last.split()[5:6] == ["stopped"] and took_s < stop_at + 0.9, f"a stop after {stop_at} s", f"{last} {took_s:.2f} s")
        check(s.ask(long[:1537], 12)[0] == want[1] and s.ask(long, 12)[0] == want[0] and s.end() == 0, "and the next ones are right")
    for which, what in ((0, signal.SIGTERM), (1, signal.SIGTERM), (0, signal.SIGSTOP), (1, signal.SIGSTOP)):
        s = Serve("--spec", "0", *front(2, 3), env={"NCX_TEST_SLOW_PREFILL_MS": "150", "NCX_WORKER_TIMEOUT_MS": "2500"})
        pid = sorted(map(int, workers()))[which]
        threading.Timer(0.5, os.kill, (pid, what)).start()
        t = time.monotonic()
        _, last = s.ask(long, 12)
        took_s = time.monotonic() - t
        check(last.startswith("ERR mixed split") and took_s < (4 if what == signal.SIGTERM else 9), f"worker {which} gets {what.name} while it reads", f"{last} {took_s:.1f} s")
        os.kill(pid, signal.SIGCONT) if what == signal.SIGSTOP else None
        check(s.p.wait(60) != 0 and not workers(), "and all end")
    book = (prompts()[3] + prompts()[1]) * 8
    big = book[:30000]  # 59 chunks, checkpoints at 4,096, 8,192 ... 28,672

    def long_talk(s: Serve) -> tuple[list, list]:
        out, kept = [], []
        for ids in (big, big + book[5:900], big[:29000] + book[7:300], big[:21000] + book[3:5000], big[:4100] + book[9:3000], big):
            out.append(s.ask(ids, 12)[0])
            kept.append(s.resumed)
        return out, kept
    for room in ("12", "3"):
        one = Serve("--spec", "1", "--ctx", "32768", "--max-ckpts", room)
        want_long, kept = long_talk(one)
        one.end()
        for cut in [(3,), (2, 3)]:
            s = Serve("--spec", "1", "--ctx", "32768", "--max-ckpts", room, *front(*cut))
            got, k = long_talk(s)
            check(s.end() == 0 and got == want_long and k == kept and any(kept) and "is lost" not in s.err and "no checkpoint" not in s.err,
                  f"30,000 tokens, room for {room} checkpoints, workers {cut}", f"{k} instead of {kept} {s.err[-300:]}")
    s = Serve(*front(2, 3), env={"NCX_TEST_SLOW_PREFILL_MS": "150"})
    threading.Timer(0.5, s.p.send_signal, (signal.SIGTERM,)).start()
    s.ask(long, 12)
    s.p.wait(30)
    time.sleep(1.5)
    check(not workers(), "the workers end when the host is gone while they read")


def test_write_ahead() -> None:
    """M7: windows started ahead, with drafts from the text and from a toy drafter that checks its own cells."""
    on = {"NCX_OVERLAP_MTP": "1", "NCX_STAGE_TIMES": "1"}

    def counts(s: Serve) -> tuple[int, int, int]:  # windows, started ahead, right
        n = [0, 0, 0]
        for ln in s.err.splitlines():
            if " started ahead, " in ln:
                n = [n[0] + int(ln.split(": ")[1].split()[0]), n[1] + int(ln.split("; ")[1].split()[0]), n[2] + int(ln.split("ahead, ")[1].split()[0])]
        return n[0], n[1], n[2]
    text = prompts()[3][:900]
    one = Serve("--spec", "0")
    want = one.ask(text, 300)[0]
    hot = one.ask(text, 200, "temperature=0.8 top_p=0.95 seed=7")[0]
    after = one.ask(text + want + text[:50], 30)[0]
    one.end()
    guess = "predict=" + ",".join(str(t if i % 17 else 1500) for i, t in enumerate(want))
    for cut in [(3,), (6,), (2, 3), (1, 1, 4)]:
        s = Serve("--spec", "1", *front(*cut), env=on)
        got = [s.ask(text, 300, guess)[0], s.ask(text + want + text[:50], 30)[0]]
        check(s.end() == 0 and got == [want, after], f"copied drafts, workers {cut}", s.err[-300:])
        n = counts(s)
        check(n[1] > 40 and n[2] > 0.25 * n[1], "many guesses are right", str(n))
    toy = ("--dmtp5", "toy", "--spec", "1")
    for name, words, right in (("truth", want, want), ("hot", hot, hot)):
        (W / f"{name}.txt").write_text(" ".join(map(str, text + right)))
    for cut in [(3,), (2, 3), (1, 1, 4)]:
        for more in ({}, {"NCX_TEST_WRONG_GUESS_EVERY": "3"}, {"NCX_TEST_WRONG_GUESS_EVERY": "1"}, {"NCX_OVERLAP_MTP_MIN_CHANCE": "0"}, {"NCX_MTP_DEPTH": "7", "NCX_DCUT": "0.1"}, {"NCX_MTP_DEPTH": "1"}, {"NCX_OVERLAP_MTP_DRAFTS": "1"},
                     {"NCX_OVERLAP_MTP_DRAFTS": "1,3", "NCX_OVERLAP_MTP_MIN_CHANCE": "0.15,0.05"}, {"NCX_KEEP_GPU_AWAKE_EVERY_MS": "0.5"},
                     {"NCX_KEEP_GPU_AWAKE_EVERY_MS": "0.5", "NCX_OVERLAP_MTP_MIN_CHANCE": "2"}):
            s = Serve(*toy, *front(*cut), env={**on, **more, "FAKE_TRUTH": str(W / "truth.txt")})
            got = [s.ask(text, 300)[0] for _ in range(2)] + [s.ask(text, 7)[0], s.ask(text, 1)[0], s.ask(text, 2)[0]]
            after_ = s.ask(text + want + text[:50], 30)[0] if not more else after
            rc = s.end()
            n = counts(s)
            check(rc == 0 and got == [want, want, want[:7], want[:1], want[:2]] and after_ == after, f"toy drafter, workers {cut}, {more or 'as it is'}", s.err[-300:])
            wrong = [ln for ln in s.err.splitlines() if "[toy drafter]" in ln]
            check(not wrong, "and every cell of the drafter is right", "\n".join(wrong[:4]))
            if more.get("NCX_OVERLAP_MTP_MIN_CHANCE") == "2":
                check(n[1] == 0 and n[2] == 0, "a limit no guess reaches: none is made", str(n))
            else:
                check(n[1] > 20 and (n[2] == 0 if more.get("NCX_TEST_WRONG_GUESS_EVERY") == "1" else 0 < n[2] < n[1]), "guesses are counted", str(n))
        s = Serve(*toy, *front(*cut), env={**on, "FAKE_TRUTH": str(W / "hot.txt")})
        got = s.ask(text, 200, "temperature=0.8 top_p=0.95 seed=7")[0]
        check(s.end() == 0 and got == hot and "[toy drafter]" not in s.err, f"sampled, workers {cut}", s.err[-300:])
    rows = {}
    for most in "1", "2", "7":  # how many guesses of the drafter a window holds, whether it was started ahead or not
        d = W / f"drafts{most}"
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir()
        s = Serve(*toy, *front(2, 3), env={**on, "NCX_OVERLAP_MTP_DRAFTS": most, "NCX_TRACE_DIR": str(d), "FAKE_TRUTH": str(W / "truth.txt")})
        got = s.ask(text, 300)[0]
        check(s.end() == 0 and got == want, f"at most {most} guesses: the same answer", s.err[-300:])
        lines = [ln.split(",") for ln in next(d.glob("host-*.csv")).read_text().splitlines() if ln.startswith("cycle,")]
        rows[most] = {early: max((int(x[2]) for x in lines if x[4] == "2" and int(x[5]) & 1 == early), default=0) for early in (0, 1)}
    check(rows["1"] == {0: 2, 1: 2} and rows["2"][1] == 3 and max(rows["7"].values()) > 3, "and no window of the drafter is longer", str(rows))  # (copied text may follow two guesses)
    took = {}
    for ahead in "1", "0":
        s = Serve("--spec", "1", *front(2, 3), env={"NCX_OVERLAP_MTP": ahead, "NCX_TEST_SLOW_WINDOW_MS": "15", "NCX_STAGE_TIMES": "1", "NCX_SPEC_WIDE_T": "8"})
        t = time.monotonic()
        got = s.ask(text, 300, "predict=" + ",".join(map(str, want)))[0]
        took[ahead] = time.monotonic() - t
        check(s.end() == 0 and got == want, f"slow workers, write ahead {ahead}")
    check(took["1"] < 0.75 * took["0"], "the stages work at the same time", str(took))
    for stage in "0", "1":
        s = Serve("--spec", "1", *front(2, 3), env={**on, "NCX_TEST_NO_ROOM_ON_STAGE": stage})
        got = [s.ask(text, 300, guess)[0] for _ in range(2)]
        check(s.end() == 0 and got == [want, want] and s.err.count("windows are not started ahead: ") == 1 and counts(s)[1] == 0, f"no room for the copy on stage {stage}: as before", s.err[-300:])
    for nth in (3, 11, 30):
        s = Serve(*toy, *front(2, 3), env={**on, "FAKE_TRUTH": str(W / "truth.txt"), "NCX_TEST_WORKER_REFUSE_STEP": str(nth)})
        _, last = s.ask(text, 300)
        check(last.startswith("ERR mixed split: stage 0: refused for a test") and s.ask(text, 300)[0] == want and s.end() == 0, f"a window refused at step {nth} costs one request", last)
    for which, what in ((0, signal.SIGTERM), (1, signal.SIGTERM), (0, signal.SIGSTOP), (1, signal.SIGSTOP)):
        s = Serve(*toy, *front(2, 3), env={**on, "FAKE_TRUTH": str(W / "truth.txt"), "NCX_WORKER_TIMEOUT_MS": "2000", "NCX_TEST_SLOW_WINDOW_MS": "10"})
        pid = sorted(map(int, workers()))[which]
        t = time.monotonic()
        _, last = s.ask(text, 300, act=lambda: os.kill(pid, what))
        check(last.startswith("ERR mixed split") and time.monotonic() - t < 9, f"worker {which} gets {what.name} while it writes", last)
        os.kill(pid, signal.SIGCONT) if what == signal.SIGSTOP else None
        check(s.p.wait(60) != 0 and not workers(), "and all end")
    s = Serve(*toy, *front(2, 3), env={**on, "FAKE_TRUTH": str(W / "truth.txt")})
    out, last = s.ask(text, 300, stop_after=40)
    check(out == want[:len(out)] and " stopped " in last and s.ask(text + want[:20] + text[:50], 30)[0] is not None and s.ask(text, 300)[0] == want and s.end() == 0, "a stop while windows are under way", last)


def test_chats() -> None:
    """M6: whole conversations kept in RAM, every stage its part."""
    corpus = prompts()[3]
    starts = [corpus[:4300], prompts()[1] + corpus[200:1400], prompts()[2] + corpus[900:3300], prompts()[0] + corpus[50:1300]]
    order = [0, 1, 0, 2, 1, 0, 0, 3, 2, 1, 3, 0, 2, 0, 1]

    def chats(s: Serve, go_back: bool = True) -> tuple[list, list]:
        ids, out, kept = [list(x) for x in starts], [], []
        for turn, k in enumerate(order):
            if go_back and turn == 11:
                ids[k] = ids[k][:4250] + corpus[7:60]  # an earlier state of a kept conversation goes on differently
            a = s.ask(ids[k], 25)[0]
            out.append(a)
            kept.append(s.resumed)
            ids[k] += a + corpus[turn * 30:turn * 30 + 40]
        return out, kept

    fresh = Serve("--spec", "0", "--prefix-cache", "0")
    want, _ = chats(fresh)
    fresh.end()
    off = Serve("--spec", "0", *front(3))
    got, without = chats(off)
    off.end()
    check(got == want and sum(k > 0 for k in without) <= 2, "without the cache every change of the conversation reads all of it", str(without))
    for room in (("8000",), ("8000", "--conversation-cache-slots", "2")):
        cache = ("--conversation-cache-mib", *room)
        one = Serve("--spec", "1", *cache)
        same, kept = chats(one)
        one.end()
        check(same == want and sum(k > 0 for k in kept) >= (10 if len(room) == 1 else 3), f"one process, cache {' '.join(room)}", str(kept))
        for cut in [(3,), (6,), (2, 3), (1, 1, 4)]:
            for spec in "0", "1":
                s = Serve("--spec", spec, *cache, *front(*cut))
                got, k = chats(s)
                rc = s.end()
                here = [int(ln.split("kept: ")[1].split(",")[0]) for ln in s.err.splitlines() if "conversations kept: " in ln]
                check(len(here) >= 5 * len(cut) and max(here) <= (2 if len(room) > 1 else 5), "every stage drops what the host drops", str(here))
                check(rc == 0 and got == want and k == kept and "is lost" not in s.err and "not kept" not in s.err and "conversation_cache_mib=8000" in s.info,
                      f"the same with workers {cut}, drafting {spec}, cache {' '.join(room)}", f"{k} instead of {kept}, same {got == want}\n{s.err[-300:]}")
    used = [float(ln.split("used=")[1].split("/")[0]) for ln in s.err.splitlines() if "used=" in ln]
    s = Serve("--spec", "0", "--conversation-cache-mib", "60", *front(2, 3))
    got, k = chats(s)
    s.end()
    small = [float(ln.split("used=")[1].split("/")[0]) for ln in s.err.splitlines() if "used=" in ln]
    workers_mib = [float(ln.split(", ")[1].split()[0]) for ln in s.err.splitlines() if "conversations kept: " in ln]
    check(got == want and max(workers_mib, default=0) < 60 and max(small, default=0) <= 60 < max(used) and sum(x > 0 for x in k) < sum(x > 0 for x in kept) + 3, "a small budget holds for all processes together", f"{small} {used} {k}")
    s = Serve("--spec", "0", "--conversation-cache-mib", "8000", *front(2, 3), env={"NCX_TEST_LOSE_CONVERSATION": "1"})
    got, k = chats(s)
    check(s.end() == 0 and got == want and "is lost, reading the prompt again" in s.err, "a lost part leads to a full read, not to a wrong answer", str(k))
    for nth in (9, 14, 40):
        s = Serve("--spec", "0", "--conversation-cache-mib", "8000", *front(2, 3), env={"NCX_TEST_WORKER_REFUSE_STEP": str(nth)})
        got, _ = chats(s, False)
        bad = [i for i, x in enumerate(got) if len(x) < 25]
        s2 = s.ask(starts[1], 25)[0]
        check(s.end() == 0 and len(bad) == 1 and s2 == want[1], f"a step refused at {nth} costs one request, and kept conversations stay right", f"{bad} {s.err[-200:]}")
    s = Serve("--spec", "0", "--conversation-cache-mib", "8000", *front(2, 3), env={"NCX_TEST_SLOW_PREFILL_MS": "60"})
    first = s.ask(starts[0], 25)[0]
    threading.Timer(0.25, lambda: s.p.stdin.write("STOP\n")).start()
    _, last = s.ask(starts[2], 25)
    b = s.ask(starts[1], 25)[0]
    check(last.split()[5:6] == ["stopped"] and b == want[1] and s.ask(starts[0] + first + corpus[:40], 25)[0] == want[2] and s.resumed > 4300 and s.end() == 0,
          "a prompt stopped half way is not kept, the conversation before it is", f"{last} {s.resumed}")


def test_values() -> None:
    """NCX_CHECK_VALUES: says nothing when all is well, finds one damaged value in any place, and never changes an answer."""
    corpus = prompts()[3]
    starts = [corpus[:4300], prompts()[1] + corpus[200:1400]]
    dmtp = ("--dmtp5", str(W / "toy.strata")) if (W / "toy.strata").exists() else ("--dmtp5", "toy")
    far = ("--draft-exe", str(NCX), "--draft-gpu", "0")

    def swaps(*args: str, env: dict | None = None) -> tuple[list, list[int], Serve]:
        s = Serve("--conversation-cache-mib", "8000", *args, env=env)
        ids, out, kept = [list(x) for x in starts], [], []
        for turn in range(8):
            k = turn % 2
            if turn == 5:
                ids[k] = ids[k][:len(starts[k])] + corpus[7:40]  # back behind the last answers
            a = s.ask(ids[k], 20)[0]
            out.append(a)
            kept.append(s.resumed)
            ids[k] += a + corpus[turn * 30:turn * 30 + 40]
        check(s.end() == 0, "ends by itself", s.err[-300:])
        return out, kept, s

    on = {"NCX_CHECK_VALUES": "1"}
    lines = lambda s: [ln for ln in s.err.splitlines() if "] check: " in ln]
    found = lambda s: [ln for ln in lines(s) if "so far" not in ln]
    last = lambda s, who: next((ln for ln in reversed(lines(s)) if f"check: {who}: " in ln and "so far" in ln), "")
    for name, args in {"one process": ("--spec", "1"), "three stages": ("--spec", "1", *front(2, 3)), "drafter of its own": ("--spec", "1", *dmtp, *far, *front(2, 3)),
                       "windows ahead": ("--spec", "1", *dmtp, *far, *front(2, 3))}.items():
        more = {"NCX_OVERLAP_MTP": "1"} if name == "windows ahead" else {}
        want, kept, s = swaps(*args, env=more)
        check(not lines(s), f"{name}: silent when it is off", str(lines(s)[:2]))
        got, k, s = swaps(*args, env={**more, **on})
        who = ["stage 0"] + (["stage 1", "stage 2"] if "--front-exe" in args else []) + (["drafter"] if "--draft-exe" in args else [])
        check(got == want and k == kept and not found(s), f"{name}: the same answers, nothing found", f"{k} {kept} {found(s)[:3]}")
        for w in who:
            ln = last(s, w)
            n = [int(x) for x in re.findall(r"(\d+) (?:copies|bytes differ|changed in RAM|rows|not finite)", ln)]
            check(len(n) == 5 and n[0] > 0 and n[1:3] == [0, 0] and n[4] == 0 and (n[3] > 0 or w == "drafter"), f"{name}: {w} has counted its copies and rows", ln or "no line")
        if name in ("one process", "three stages", "windows ahead"):
            for w in who:
                for what, say in {"card": "COPY DIFFERS", "ram": "COPY DIFFERS", "wait": "CHANGED IN RAM", "rows": "NOT FINITE"}.items():
                    if w == "drafter" and what in ("wait", "rows"):
                        continue
                    _, _, s = swaps(*args, env={**more, **on, "NCX_TEST_DAMAGE": f"{w.split()[-1]}:{what}"})
                    hit = found(s)
                    check(any(say in x and f"check: {w}: " in x for x in hit), f"{name}: a damaged value in {w}, {what}", str(hit[:3]))


def test_agent() -> None:
    """An agent's long chat: earlier thinking is left out, or an earlier message changes.  Kept conversations are replaced all the time;
    the host once went on from one that was gone ("the two sessions are out of step", overnight run of 2026-12-30)."""
    corpus = prompts()[3] * 4
    for seed, room in ((1, "6"), (2, "16"), (3, "3")):
        r = random.Random(seed)
        fresh = Serve("--spec", "0", "--ctx", "32768", "--prefix-cache", "0")
        s = Serve("--spec", "0", "--ctx", "32768", "--conversation-cache-mib", "8000", "--max-ckpts", room, *front(2, 3))
        ids, bad, resumed = corpus[:4500], [], 0
        for turn in range(30):
            n = r.choice([25, 60, 1100])
            a, done = s.ask(ids, n)
            resumed += s.resumed > 0
            if a != fresh.ask(ids, n)[0]:
                bad.append(f"turn {turn}: {done[:160]}")
            k, m = r.random(), r.randrange(2000)
            if k < .4:
                ids = ids + a + corpus[m:m + 200]
            elif k < .8:
                ids = ids + corpus[m:m + r.choice([100, 1200])]  # without the answer
            else:
                ids = ids[:r.randrange(4200, max(4300, len(ids)))] + corpus[m:m + 1100]
            if len(ids) > 26000:
                ids = corpus[:4500]
        fresh.end()
        check(s.end() == 0 and not bad and resumed > 20 and "is lost" not in s.err, f"an agent's chat of 30 turns, {room} checkpoints", f"{bad} {resumed}")


def test_drafter() -> None:
    """M8: the drafter in a process of its own.  The toy drafter checks its cells there, too."""
    far = ("--draft-exe", str(NCX), "--draft-gpu", "0")
    toy = ("--dmtp5", "toy", "--spec", "1", "--ctx", "32768")
    corpus = prompts()[3] * 4
    ids = prompts()[0]

    def truth(name: str, text: list[int]) -> dict:
        (W / f"{name}.txt").write_text(" ".join(map(str, text)))
        return {"FAKE_TRUTH": str(W / f"{name}.txt")}

    def wrong(s: Serve) -> str:
        return "\n".join([ln for ln in s.err.splitlines() if "[toy drafter]" in ln][:4])

    one = Serve("--spec", "0", "--ctx", "32768")
    want = one.ask(ids, 300)[0]
    after = one.ask(ids + want + ids[:50], 30)[0]
    long = corpus[:9000]  # longer than the drafter's 8,192 cells
    want_long = one.ask(long, 120)[0]
    hot = one.ask(ids, 200, "temperature=0.8 top_p=0.95 seed=7")[0]
    one.end()
    env = {**truth("far", ids + want), "NCX_TEST_SLOW_WINDOW_MS": "3"}  # (drafts must be worth their time)
    for cut in [(), (3,), (2, 3), (1, 1, 4)]:
        for more in ({}, {"NCX_OVERLAP_MTP": "1"}, {"NCX_OVERLAP_MTP": "1", "NCX_TEST_WRONG_GUESS_EVERY": "3", "NCX_MTP_DEPTH": "7", "NCX_DCUT": "0.1"}):
            if not cut and more:
                continue
            s = Serve(*toy, *far, *front(*cut), env={**env, **more})
            got, drafted = [], []
            for n in (300, 300, 7, 1, 2):
                a, done = s.ask(ids, n)
                got.append(a)
                drafted.append(int(done.split()[7]))
            got.append(s.ask(ids + want + ids[:50], 30)[0])
            rc = s.end()
            check(rc == 0 and got == [want, want, want[:7], want[:1], want[:2], after] and min(drafted[:2]) > (20 if cut else 0), f"workers {cut}, {more or 'as it is'}", f"{drafted} {s.err[-300:]}")
            check(not wrong(s) and "drafter: a process of its own" in s.err, "and every cell is right", wrong(s))
    s = Serve(*toy, *far, *front(2, 3), env=truth("far-hot", ids + hot))
    got = s.ask(ids, 200, "temperature=0.8 top_p=0.95 seed=7")[0]
    check(s.end() == 0 and got == hot and not wrong(s), "sampled", wrong(s))
    for ahead in "1", "0":
        s = Serve(*toy, *far, *front(2, 3), env={**truth("far-long", long + want_long), "NCX_OVERLAP_PREFILL": ahead, "NCX_TEST_SLOW_WINDOW_MS": "3"})
        got, done = s.ask(long, 120)
        check(s.end() == 0 and got == want_long and not wrong(s) and int(done.split()[7]) > 10, f"a prompt longer than its cells, read ahead {ahead}", f"{done} {wrong(s)}")
    # two conversations in turn: the cells are kept with them, so there are drafts right after going back
    other = corpus[300:4900]
    for place in ((), far):
        first = Serve("--spec", "0", "--ctx", "32768")
        text = corpus[:4500]
        a1 = first.ask(text, 40)[0]
        b1 = first.ask(other, 40)[0]
        a2 = first.ask(text + a1 + corpus[50:90], 60)[0]
        first.end()
        s = Serve(*toy, *place, *front(2, 3), "--conversation-cache-mib", "8000", env={**truth("far-chat", text + a1), "NCX_TEST_SLOW_WINDOW_MS": "3"})
        got = [s.ask(text, 40)[0]]
        truth("far-chat", other + b1)  # (read again with every request)
        got.append(s.ask(other, 40)[0])
        truth("far-chat", text + a1 + corpus[50:90] + a2)
        a, done = s.ask(text + a1 + corpus[50:90], 60)
        back = s.resumed
        check(s.end() == 0 and got + [a] == [a1, b1, a2] and back >= 4500 and int(done.split()[7]) > 5 and not wrong(s), f"a kept conversation, the drafter {'by itself' if place else 'on the host'}", f"{back} {done} {wrong(s)}")
    # lost: the answers go on without it, and the process ends
    for what, words, extra in (("DIE", "it has ended", {}), ("HANG", "no reply in time", {"NCX_DRAFTER_TIMEOUT_MS": "500"})):
        for more in ({}, {"NCX_OVERLAP_MTP": "1"}):
            for nth in ("1", "2", "25"):
                s = Serve(*toy, *far, *front(2, 3), "--conversation-cache-mib", "8000", env={**env, **more, **extra, f"NCX_TEST_DRAFTER_{what}": nth})
                got = [s.ask(ids, 300)[0], s.ask(corpus[:1500], 20)[0], s.ask(ids + want + ids[:50], 30)[0]]
                rc = s.end()
                check(rc == 0 and got[0] == want and got[2] == after and s.err.count("written without it") == 1 and words in s.err, f"{what} at draft {nth} {more or ''}", f"rc {rc} {[len(g) for g in got]} {s.err[-300:]}")
    time.sleep(0.2)
    check(not workers() and not workers("draft-worker"), "no process is left behind")
    # a file in the real format: the real loader in an engine without layers, and the real draft steps (what they draft means nothing)
    subprocess.run([sys.executable, str(HERE / "make_toy_dmtp.py"), str(W / "toy.strata")], check=True, stdout=subprocess.DEVNULL)
    for place in ((), far):
        s = Serve("--dmtp5", str(W / "toy.strata"), "--spec", "1", *place, *front(2, 3), "--conversation-cache-mib", "8000", env={"NCX_TEST_SLOW_WINDOW_MS": "3", "NCX_STAGE_TIMES": "1"})
        got = [s.ask(ids, 300)[0], s.ask(corpus[:4500], 20)[0], s.ask(ids + want + ids[:50], 30)[0]]
        for n in (17, 18, 26, 33, 34, 135, 147, 160, 300):  # the cells of a prompt come in batches: other kernels for up to 8 rows, 9 to 31, and more (report m0020)
            s.ask(corpus[100 + n:100 + 2 * n], 5)
        check(s.end() == 0 and "[fake card]" not in s.err and "written without it" not in s.err and got[0] == want and got[2] == after and "512/512 experts" in s.err and (not place or "[split] drafter: " in s.err), f"the real loader and draft steps, {'by itself' if place else 'on the host'}", s.err[-300:])
    # it cannot start: said, and nothing runs
    for words, args, more in (("it could not be loaded", ("--dmtp5", "/nowhere"), {}), ("GiB free on its card", ("--dmtp5", "toy"), {"NCX_DRAFTER_MIN_FREE_GIB": "900"})):
        r = ncx("serve", "--model", str(TOY), "--ctx", "8192", "--tmax", "512", "--kv", "bf16", *args, *far, *front(2, 3), env=more)
        check(r.returncode == 1 and words in r.stderr and "drafter on card 0" in r.stderr and not workers() and not workers("draft-worker"), f"no start: {words}", f"{r.returncode} {r.stderr[-300:]}")
    r = ncx("serve", "--model", str(TOY), *far)
    check(r.returncode == 2 and "--draft-exe goes with" in r.stderr, "the options without a drafter are refused", r.stderr[-200:])
    r = ncx("draft-worker", "--model", str(TOY), "--dmtp5", "toy")
    check(r.returncode == 2 and "not by hand" in r.stderr, "it is not started by hand", r.stderr[-200:])


def picture(name: str, w: int, h: int, seed: int) -> tuple[Path, list[int]]:
    """A file with noise, and its tokens in the prompt: per row of cells one [IMG] each and an [IMG_BREAK], at the end [IMG_END]."""
    p = W / f"{name}.ppm"
    p.write_bytes(b"P6 %d %d 255\n" % (w, h) + random.Random(seed).randbytes(w * h * 3))
    ids = ([10] * (w // 28) + [12]) * (h // 28)
    return p, ids[:-1] + [13]


def test_pictures() -> None:
    """Pictures: encoded by the host, put into the prompt by the first stage."""
    cat, dog, wide = picture("cat", 84, 84, 1), picture("dog", 84, 84, 2), picture("wide", 28 * 40, 28 * 30, 3)  # 9, 9 and 1,200 cells
    text = [t for t in prompts()[3] if t > 100]
    split_enc = ("--vision", str(TOY))  # a split picks the processor by itself
    enc = (*split_enc, "--vision-mode", "cpu")

    def talk_pictures(s: Serve) -> tuple[list, list]:
        out, kept = [], []

        def ask(ids: list[int], *files: tuple, n: int = 30) -> list[int]:
            a, last = s.ask(ids, n, " ".join(f"image={f[0]}" for f in files))
            out.append(a if last.startswith("DONE") else last)
            kept.append(s.resumed)
            return a
        one = text[:300] + cat[1] + text[300:400]
        a = ask(one, cat)
        ask(text[:300] + dog[1] + text[300:400], dog)  # the same tokens, another picture
        ask(text[:300] + cat[1] + text[300:400], cat)
        two = one + a + text[400:460]
        b = ask(two, cat)  # the picture is in the kept part
        three = two + b + dog[1] + text[460:500]
        c = ask(three, cat, dog)  # one kept, one new
        ask(text[:200], n=20)  # another conversation without a picture
        ask(three + c + text[500:540], cat, dog)
        ask(text[:505] + cat[1] + wide[1] + dog[1] + text[505:600], cat, wide, dog)  # over several prompt chunks of 512
        ask(text[:300] + cat[1][:-2] + [13] + text[300:320], cat)  # a cell too few: refused
        ask(one, cat)
        return out, kept
    fresh = Serve("--spec", "0", "--prefix-cache", "0", *enc)
    want, _ = talk_pictures(fresh)
    check(fresh.end() == 0 and "images=1" in fresh.info, "one process reads pictures", fresh.info + fresh.err[-300:])
    check(want[0] != want[1] and want[0] == want[2] == want[9] and str(want[8]).startswith("ERR image_token_count"), "the picture decides the answer", str(want)[:300])
    one = Serve("--spec", "0", *enc)
    same, kept = talk_pictures(one)
    check(one.end() == 0 and same == want and kept[3] > 300, "one process with checkpoints", str(kept))
    for cut in [(1,), (3,), (6,), (2, 3)]:
        for spec in "0", "1":
            s = Serve("--spec", spec, *split_enc, *front(*cut))
            got, k = talk_pictures(s)
            check(s.end() == 0 and got == want and "images=1" in s.info, f"same answers, workers {cut}, drafting {spec}", s.err[-300:])
            check(k == kept and "is lost" not in s.err, "it goes on from the same checkpoints", f"{k} instead of {kept}")
    s = Serve("--spec", "1", *enc, *front(2, 3), env={"NCX_TEST_LOSE_CHECKPOINT": "1"})
    got, k = talk_pictures(s)
    check(s.end() == 0 and got == want and not any(k), "a lost part: every picture is read again", str(k))
    s = Serve("--spec", "1", *enc, *front(3), env={"NCX_TEST_WORKER_REFUSE_STEP": "4"})
    got, _ = talk_pictures(s)
    bad = [i for i, (g, w) in enumerate(zip(got, want)) if g != w]
    check(s.end() == 0 and len(bad) >= 1 and all(str(got[i]).startswith("ERR") for i in bad[:1]) and got[-1] == want[-1], "after a refused step the next pictures are right", str(bad))
    s = Serve("--spec", "1", *front(3))
    check(s.ask(text[:20] + cat[1], 5, f"image={cat[0]}")[1].startswith("ERR images_not_enabled") and s.end() == 0, "without --vision a picture is refused")
    r = ncx("gen", *BASE, "--gen", "5", *enc, *front(3))
    check(r.returncode != 0 and "only with serve" in r.stderr, "only the server reads pictures", r.stderr[-200:])

    print("-- Pictures: encoded by a helper on any card.")
    helper = (*split_enc, "--vision-exe", str(NCX), "--vision-gpu", "1")

    def helpers() -> list[str]:
        out = []
        for d in Path("/proc").glob("[0-9]*"):
            try:
                c = (d / "cmdline").read_bytes().split(b"\0")
            except OSError:
                continue
            if len(c) > 1 and c[0] == str(NCX).encode() and c[1] == b"vision-worker":
                out.append(d.name)
        return out

    def with_helper(what: str, *args: str, env: dict | None = None, cut: tuple = (2, 3), starts: range = range(1, 2), says: str = "on card 1") -> str:
        s = Serve("--spec", "1", *helper, *args, *(front(*cut) if cut else ()), env=env)
        got, _ = talk_pictures(s)
        rc = s.end()
        n = s.err.count("helper started")
        check(rc == 0 and got == want and says in s.err and n in starts, what, f"exit {rc}, {n} starts, same {got == want}\n" + s.err[-500:])
        return s.err
    with_helper("one process, encoder on another card", cut=())
    with_helper("three stages, encoder on a card of its own")
    with_helper("it ends for want of work and starts again", "--vision-idle", "0.001", starts=range(2, 99))
    log = with_helper("it stays when asked to", "--vision-idle", "-1")
    check(log.index("helper started") < log.index("[ncx] picture "), "and starts with the engine")
    with_helper("too little free memory: the processor", env={"NCX_VISION_MIN_FREE_GIB": "1000"}, starts=range(0, 1), says="GiB free, 1000.0 needed; the processor encodes")
    for fault, words, starts in (("load", "no load, for a test", range(0, 1)), ("exit", "ended while starting", range(0, 1)), ("error", "no picture, for a test", range(2, 99)),
                                 ("hang", "no reply in time", range(1, 99))):
        with_helper(f"helper fault `{fault}`: the processor", env={"NCX_FAKE_VISION": fault, "NCX_VISION_TIMEOUT_S": "2"}, starts=starts, says=words)
    with_helper("helper fault `die`: a new one does it", env={"NCX_FAKE_VISION": "die"}, starts=range(2, 99))
    on_cpu = ("--vision-gpu", "cpu")
    log = with_helper("on the processor, loaded when needed", *on_cpu, says="helper started on the processor")
    check("vision encoder on" not in log and log.index("pictures: on the processor, loaded when one comes") < log.index("helper started"), "and the engine starts without it")
    log = with_helper("on the processor, freed and loaded again", *on_cpu, "--vision-idle", "0.001", starts=range(2, 99), says="the helper had ended; a new one starts")
    with_helper("on the processor it asks for no card memory", *on_cpu, env={"NCX_VISION_MIN_FREE_GIB": "1000"}, says="on the processor")
    with_helper("a helper on the processor that dies: a new one", *on_cpu, env={"NCX_FAKE_VISION": "die-cpu"}, starts=range(2, 99), says="the helper had ended")
    with_helper("one that cannot load: the engine itself", *on_cpu, env={"NCX_FAKE_VISION": "exit-cpu"}, starts=range(0, 1), says="the engine itself encodes this one")

    def gone(seconds: float) -> bool:
        until = time.monotonic() + seconds
        while helpers() and time.monotonic() < until:
            time.sleep(0.05)
        return not helpers()
    for how in ("STOP", "QUIT", "SIGTERM"):  # the second picture takes 12 s
        s = Serve("--spec", "0", *helper, *on_cpu, *front(3), env={"NCX_FAKE_VISION": "slow-cpu"})
        s.ask(text[:200] + cat[1], 5, f"image={cat[0]}")

        def act() -> None:
            if how == "SIGTERM":
                s.p.terminate()
            else:
                s.p.stdin.write("STOP\n" if how == "STOP" else "STOP\nQUIT\n")
        timer = threading.Timer(1.0, act)
        timer.start()
        t = time.monotonic()
        _, last = s.ask(text[:200] + dog[1], 5, f"image={dog[0]}")
        took = time.monotonic() - t
        if how == "STOP":
            check(last.split()[5:6] == ["stopped"] and took < 4, "a stopped picture on the processor is given up", f"{last} {took:.1f} s")
            again, last = s.ask(text[:200] + dog[1], 5, f"image={dog[0]}")
            check(last.startswith("DONE") and len(again) == 5, "and the next one is encoded by a new helper", last)
            check(s.end() == 0 and gone(1), "and all end")
        else:
            rc = s.p.wait(10)
            check(took < 4 and time.monotonic() - t < 6 and gone(1) and (rc == 0) == (how == "QUIT"), f"{how} while a picture is encoded on the processor: engine and helper end at once",
                  f"exit {rc}, {took:.1f} s, helpers {helpers()}")
            s.end()
    long = [t for t in prompts()[3] if t > 100][:1500]
    seen = []
    for cache in ("0", "8000"):
        s = Serve("--spec", "0", *split_enc, *front(2, 3), "--conversation-cache-mib", cache)
        out, kept = [], []
        talks = [long + pic[1] + long[:200] for pic in (cat, dog, wide)]
        for _ in range(3):
            for k, pic in enumerate((cat, dog, wide)):
                out.append(s.ask(talks[k], 20, f"image={pic[0]}")[0])
                kept.append(s.resumed)
                talks[k] += out[-1] + long[40:70]
        check(s.end() == 0, "conversations with pictures", s.err[-200:])
        seen.append((out, kept))
    check(seen[0][0] == seen[1][0] and not any(seen[0][1]) and all(seen[1][1][3:]), "kept conversations with other pictures and the same words are told apart", str(seen))
    s = Serve("--spec", "0", *split_enc, "--vision-exe", "/nowhere/ncx", "--vision-gpu", "1", *front(3))
    got, _ = talk_pictures(s)
    check(s.end() == 0 and got == want and "cannot start" in s.err, "a program that is not there: the processor")
    for _ in range(100):
        if not helpers():
            break
        time.sleep(0.1)
    check(not helpers(), "no helper is left", str(helpers()))
    r = ncx("vision-worker", "--vision", str(TOY))
    check(r.returncode == 2 and "not by hand" in r.stderr, "a helper by hand is refused")


def test_tools() -> None:
    """The launch check and the session tool on a real start."""
    args = [*BASE[:2], *BASE[4:]]
    split = {"exe": str(NCX), "gpu": 1, "env": {"HSA_ENABLE_SDMA": "0"}, "args": [*args, "--conversation-cache-mib", "0", *front(3)]}
    (W / "split.json").write_text(json.dumps(split))
    (W / "one.json").write_text(json.dumps({**split, "args": args}))
    tool = [sys.executable, str(HERE.parent.parent / "tools" / "ncx_session.py")]
    small = ["--turns", "14", "--start", "4300", "--answer", "20", "--grow", "60"]
    for name in "one", "split":
        r = subprocess.run([*tool, "run", str(W / f"{name}.json"), str(W / f"{name}-out.json"), *small], capture_output=True, text=True)
        check(r.returncode == 0 and "complete" in r.stdout, f"a session with {name}.json", r.stdout[-300:] + r.stderr[-300:])
    r = subprocess.run([*tool, "compare", str(W / "one-out.json"), str(W / "split-out.json")], capture_output=True, text=True)
    check(r.returncode == 0, "both sessions are identical", r.stdout)
    r = subprocess.run([*tool, "ident", str(W / "split.json"), "--start", "4300", "--gen", "120"], capture_output=True, text=True, env={**os.environ, "NCX_COMPARE_GRAPHS": "1", "NCX_COMPARE_WINDOWS": "16,5,1"})
    check(r.returncode == 0 and " 0 rows differ" in r.stdout, "windows give the bits of single steps in a long prompt", r.stdout[-300:] + r.stderr[-300:])
    chk = [sys.executable, str(HERE.parent.parent / "tools" / "ncx_check_launch.py")]
    r = subprocess.run([*chk, str(W / "split.json"), "--log", str(W / "split-out.log")], capture_output=True, text=True)
    check(r.returncode == 0, "the launch check accepts config and log", r.stdout + r.stderr)
    r = subprocess.run([*chk, str(W / "split.json"), "--log", str(W / "one-out.log")], capture_output=True, text=True)
    check(r.returncode == 1 and "linked" in r.stdout, "and refuses the log of one process", r.stdout)
    kept = {**split, "args": [*args, "--conversation-cache-mib", "4000", *front(3)]}
    (W / "kept.json").write_text(json.dumps(kept))
    small = ["--chats", "3", "--turns", "4", "--start", "1500", "--answer", "20", "--grow", "60"]
    for name, more in (("kept", []), ("split", ["--alone"])):
        r = subprocess.run([*tool, "run", str(W / f"{name}.json"), str(W / f"{name}-chats.json"), *small, *more], capture_output=True, text=True)
        rows = json.loads((W / f"{name}-chats.json").read_text())["turns"]
        check(r.returncode == 0 and sum(x["resumed"] > 0 for x in rows) == 9 and all(x["ram_mib"] > 10 for x in rows), f"three chats with {name}.json", r.stdout[-400:] + r.stderr[-300:])
    r = subprocess.run([*tool, "compare", str(W / "kept-chats.json"), str(W / "split-chats.json")], capture_output=True, text=True)
    check(r.returncode == 0, "changing the chat gives the answers of chats that were never left", r.stdout)
    r = subprocess.run([*chk, str(W / "kept.json"), "--log", str(W / "kept-chats.log")], capture_output=True, text=True)
    check(r.returncode == 0, "the launch check accepts the conversation cache", r.stdout + r.stderr)


def test_profile() -> None:
    """NCX_TRACE_DIR: every process writes its times, the answers stay, and ncx_profile.py makes tables of them."""
    tool = [sys.executable, str(HERE.parent.parent / "tools" / "ncx_profile.py")]
    text = prompts()[3][:900]
    one = Serve("--spec", "0")
    want = one.ask(text, 300)[0]
    one.end()
    (W / "traced.txt").write_text(" ".join(map(str, text + want)))
    far = ("--draft-exe", str(NCX), "--draft-gpu", "0")
    for name, args, env in (("in turn", (), {}), ("overlapped", (), {"NCX_OVERLAP_MTP": "1"}), ("overlapped, drafter apart", far, {"NCX_OVERLAP_MTP": "1"})):
        d = W / "trace"
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir()
        s = Serve("--dmtp5", "toy", "--spec", "1", *args, *front(2, 3), env={**env, "FAKE_TRUTH": str(W / "traced.txt"), "NCX_TEST_SLOW_WINDOW_MS": "4", "NCX_TRACE_DIR": str(d), "NCX_PROFILER_EXIT": "1"})
        got = [s.ask(text, 300)[0] for _ in range(2)]
        check(s.end() == 0 and got == [want, want], f"{name}: the same answers and a soft end", s.err[-300:])
        roles = {"host", "stage-0", "stage-1", *(("drafter",) if args else ())}
        check({p.name.rsplit("-", 1)[0] for p in d.glob("*.csv")} == roles, "a file of every process", str(sorted(d.glob("*"))))
        r = subprocess.run([*tool, "timeline", str(d), "--json", str(W / "trace.json")], capture_output=True, text=True)
        x = json.loads((W / "trace.json").read_text()) if r.returncode == 0 else {}
        check(r.returncode == 0 and abs(x["decode"]["all"]["tokens"] - 598) <= 2 and x["requests"]["n"] == 2, "every token is counted", r.stdout[-900:] + r.stderr[-300:])
        if not x:
            continue
        w = x["works"]
        check(3.9 < x["way"]["stage 0 works"] < 9 and 3.9 < x["way"]["stage 1 works"] < 9, "a stage's work is what it takes", str(x["way"]))
        check(("ahead" in x) == bool(env) and (w["stage-0"] + w["stage-1"] < 1.02 if not env else x["at_once"].get("2", 0) > 0.05), "stages work at the same time only with overlap", str(w) + str(x["at_once"]))
        with open(W / "k_kernel_trace.csv", "w", encoding="utf-8") as f:  # kernels as rocprofv3 writes them, two in every window of stage 0
            f.write('"Kernel_Name","Start_Timestamp","End_Timestamp"\n')
            head, *lines = next(d.glob("stage-0-*.csv")).read_text().splitlines()
            off = float(head.split("boottime_us=")[1].split()[0]) - float(head.split("monotonic_us=")[1].split()[0])
            for ln in lines[1:]:
                c = ln.split(",")
                if c[0] == "window":
                    a, b = (1e3 * (float(v) + off) for v in c[6:8])
                    for n, u, v in ("void ncx::k_gdp_verify_ro(int)", a + 1e5, a + 1.1e6), ("void ncx::k_expert_combine<4>(int) [clone .kd]", a + 1.12e6, b - 1e5):
                        f.write(f'"{n}",{u:.0f},{v:.0f}\n')
        r = subprocess.run([*tool, "kernels", str(d), "stage-0", str(W / "k_kernel_trace.csv"), "--json", str(W / "k.json")], capture_output=True, text=True)
        k = json.loads((W / "k.json").read_text())["windows"] if r.returncode == 0 else {}
        check(r.returncode == 0 and k["kernels"] == 2 and 0.98 < k["groups_ms"]["recurrent layers"] < 1.02 and k["work"] > 0.8 and 0 < k["small_gaps"] < 0.02, "kernels are put into their windows", r.stdout[-900:] + r.stderr[-300:])


def test_placement() -> None:
    """M4: the planner agrees with what really loads."""
    def plan(gib: float) -> tuple[dict, dict]:
        t = json.loads(ncx("plan-stages", *BASE, env={"FAKE_GPU_GIB": f"{gib:.3f}"}).stdout)
        return t, {(b, e): s for b, e, _, _, s in t["ranges"]}

    t, spare = plan(16)
    check(t["layers"] == 8 and len(spare) == 36 and abs(spare[(0, 3)] - spare[(0, 4)]) < 0.2, "every range is listed")
    # a card with just enough and one with just too little for layers 0:3
    for more, fits in (0.02, True), (-0.03, False):
        gib = 16 - spare[(0, 3)] + more
        gib += more - plan(gib)[1][(0, 3)]  # (the engine keeps a smaller reserve on a small card)
        now = plan(gib)[1][(0, 3)]
        check(abs(now - more) < 0.01, f"on a card of {gib:.2f} GiB it says {more:+.2f}", str(now))
        w = (W / "small.sh")
        w.write_text(f"#!/bin/sh\nFAKE_GPU_GIB={gib:.3f} exec {NCX} \"$@\"\n")
        w.chmod(0o755)
        r = ncx("gen", *BASE, "--gen", "5", *front(3, exe=w))
        check((r.returncode == 0) == fits and ("GiB are missing" in r.stderr) != fits, "and the worker " + ("loads" if fits else "refuses"), r.stderr[-300:])
    base = {"arch": "nemochonk", "exe": "component:strata-nemochonk", "args": ["--model", str(TOY), "--ctx", "8192"]}
    (W / "base.json").write_text(json.dumps(base))
    tool = [sys.executable, str(HERE.parent.parent / "tools" / "ncx_mixed_setup.py")]
    r = subprocess.run([*tool, "config", str(W / "base.json"), str(W / "made.json"), "--stage", f"{NCX}:0", "--stage", f"{NCX}:1", "--stage", f"{NCX}:2", "--tmax", "512"],
                       capture_output=True, text=True, env=ENV)
    check(r.returncode == 0 and "<- default" in r.stdout, "the setup tool writes a config", r.stdout + r.stderr)
    r = subprocess.run([sys.executable, str(HERE.parent.parent / "tools" / "ncx_session.py"), "run", str(W / "made.json"), str(W / "made-out.json"), "--turns", "3", "--start", "300", "--answer", "20",
                        "--grow", "60"], capture_output=True, text=True, env=ENV)
    check(r.returncode == 0 and "stages=3" in r.stdout, "and it starts", r.stdout + r.stderr)


def main() -> int:
    W.mkdir(exist_ok=True)
    if not TOY.exists():
        subprocess.run([sys.executable, str(HERE / "make_toy_gguf.py"), str(TOY), KIND], check=True)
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
