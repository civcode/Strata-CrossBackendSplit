#!/usr/bin/env python3
"""An agent-like session against `ncx serve`, without Strata's server, and the comparison of two of them.

  ncx_session.py run CONFIG.json OUT.json [--turns 40] [--start 20000] [--answer 200] [--grow 1500] [--fresh] [--no-drafts]
  ncx_session.py run CONFIG.json OUT.json --chats 4 [--alone] [--turns 5] ...
  ncx_session.py compare A.json B.json
  ncx_session.py ident CONFIG.json [--start 23400] [--gen 300]

`run` starts the engine of a run config (exe, args, env, gpu) and sends the same requests every time: the prompt grows by each
answer and a made-up tool result, sometimes goes back to an earlier state, sometimes another conversation comes between.
Greedy, token IDs from a fixed seed. `--fresh` turns checkpoints off, `--no-drafts` drafting. The engine gets QUIT at the end
and is never killed.

`--chats N` holds N conversations of --start, 2x, 3x ... tokens and changes to the next one after every answer, --turns times
round. `--alone` sends the same requests one conversation after the other: the reference, because there every turn goes on from
the live state. With the conversation cache both must be identical. (Without it a change reads the whole prompt again, the
written tokens then go through the prompt's kernels, and the answers may differ.) RAM is the PSS of the engine and its workers.

`ident` runs the engine's `ident_wide` with the same config: do windows of 1 to 32 rows give the bits of single steps, and if not,
on which card does it begin? NCX_COMPARE_WINDOWS=2,5,3 sets the window sizes, NCX_COMPARE_GRAPHS=1 the server's captured graphs.

Compare a split with one process that got the same requests with the same options. A comparison with `--fresh` only says
something when one process passes it too: written tokens and prompt tokens go through different kernels."""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from ncx_prompts import prompt


class Engine:
    """`ncx serve` as Strata's server talks to it."""

    def __init__(self, cmd: list[str], env: dict, log) -> None:
        self.p = subprocess.Popen(cmd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, text=True, bufsize=1)
        self.info, self.resumed = "", 0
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

    def quit(self, timeout: int = 90) -> int:
        try:
            self.p.stdin.write("QUIT\n")
            self.p.stdin.close()
        except OSError:
            pass
        return self.p.wait(timeout)


def command(cfg: dict, fresh: bool, drafts: bool) -> tuple[list[str], dict]:
    args = [str(a) for a in cfg["args"] if str(a) != "--serve"]
    if "--conversation-cache-mib" not in args:
        args += ["--conversation-cache-mib", "0"]
    if fresh:
        args += ["--prefix-cache", "0"]
    if not drafts:
        args += ["--spec", "0"]
    env = {**os.environ, **{k: str(v) for k, v in (cfg.get("env") or {}).items()}}
    if env.get("HSA_ENABLE_SDMA") != "0":
        sys.exit('the config\'s "env" needs "HSA_ENABLE_SDMA": "0"')
    gpu = cfg.get("gpu", 0)
    gpu = str(gpu[0] if isinstance(gpu, list) else gpu)
    env["HIP_VISIBLE_DEVICES" if str(cfg.get("backend", "")).lower() in ("hip", "rocm") else "CUDA_VISIBLE_DEVICES"] = gpu
    return [cfg["exe"], "serve", *args], env


def ram_mib(root: int) -> int:
    """PSS of a process and its children."""
    kids: dict[int, list[int]] = {}
    for d in Path("/proc").glob("[0-9]*"):
        try:
            kids.setdefault(int((d / "stat").read_text().rsplit(")", 1)[1].split()[1]), []).append(int(d.name))
        except (OSError, IndexError, ValueError):
            continue
    total, todo = 0, [root]
    while todo:
        p = todo.pop()
        todo += kids.get(p, [])
        try:
            total += int(next(ln for ln in Path(f"/proc/{p}/smaps_rollup").read_text().splitlines() if ln.startswith("Pss:")).split()[1])
        except (OSError, StopIteration):
            continue
    return total // 1024


def chats(a, e) -> list[dict]:
    size = [a.start * (k + 1) for k in range(a.chats)]
    corpus = [prompt(size[k] + a.turns * a.grow + 100, 21 + k) for k in range(a.chats)]
    ids, rows = [c[:n] for c, n in zip(corpus, size)], []
    order = [(t, k) for t in range(a.turns) for k in range(a.chats)]
    for t, k in sorted(order, key=lambda x: (x[1], x[0])) if a.alone else order:
        t0 = time.time()
        tok, last = e.ask(ids[k], a.answer)
        f = last.split()
        row = {"chat": k, "turn": t, "prompt": len(ids[k]), "resumed": e.resumed, "tokens": tok, "seconds": round(time.time() - t0, 3), "end": last, "ram_mib": ram_mib(e.p.pid)}
        if f[:1] == ["DONE"]:
            row |= {"read_ms": float(f[3]), "write_ms": float(f[4]), "first_s": round(row["seconds"] - float(f[4]) / 1e3, 3)}
        rows.append(row)
        print(f"round {t:2} chat {k}: {row['prompt']:7} tokens, {e.resumed:7} kept, first token after {row.get('first_s', 0):6.2f} s, RAM {row['ram_mib'] / 1024:5.1f} GiB, {last[:50]}", flush=True)
        if not last:
            break
        at = size[k] + t * a.grow
        ids[k] = ids[k] + tok + corpus[k][at:at + a.grow]
    return rows


def run(a) -> int:
    cfg = json.loads(Path(a.config).expanduser().read_text(encoding="utf-8"))
    cmd, env = command(cfg, a.fresh, not a.no_drafts)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    corpus = prompt(a.start + a.turns * a.grow + 4000, 11)
    ids, at, old, rows = corpus[:a.start], a.start, [], []
    with open(out.with_suffix(".log"), "w", encoding="utf-8") as log:
        e = Engine(cmd, env, log)
        print(e.info.strip() or "the engine did not start, see " + str(out.with_suffix(".log")))
        if a.chats > 1 and e.info:
            rows = chats(a, e)
        for t in range(a.turns if e.info and a.chats < 2 else 0):
            if t % 9 == 6:
                ids = old[t - 3] + corpus[at:at + a.grow // 2]  # an earlier state goes on differently
            if t % 13 == 11:
                e.ask(corpus[50:4000], 20)  # another conversation takes the state away
            t0 = time.time()
            tok, last = e.ask(ids, a.answer)
            f = last.split()
            row = {"turn": t, "prompt": len(ids), "resumed": e.resumed, "tokens": tok, "seconds": round(time.time() - t0, 3), "end": last}
            if f[:1] == ["DONE"]:
                row |= {"read_ms": float(f[3]), "write_ms": float(f[4])}
            rows.append(row)
            print(f"turn {t:3}: {len(ids):7} tokens, {e.resumed:7} kept, {len(tok):5} written, {last[:60]}", flush=True)
            if not last:
                break
            old.append(ids + tok)
            ids = ids + tok + corpus[at:at + a.grow]
            at += a.grow
        rc = e.quit()
    out.write_text(json.dumps({"config": a.config, "fresh": a.fresh, "drafts": not a.no_drafts, "info": e.info, "exit": rc, "turns": rows}), encoding="utf-8")
    ok = rc == 0 and len(rows) == a.turns * max(1, a.chats) and all(r["end"].startswith("DONE") for r in rows)
    print(("complete" if ok else "NOT COMPLETE") + f", exit code {rc}: {out}")
    return 0 if ok else 1


def ident(a) -> int:
    cmd, env = command(json.loads(Path(a.config).expanduser().read_text(encoding="utf-8")), False, True)
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "p.json").write_text(json.dumps([{"id": "session", "ids": prompt(a.start, 11)}]), encoding="utf-8")
        return subprocess.run([cmd[0], "ident_wide", *cmd[2:], "--prompts", str(Path(d) / "p.json"), "--first-prompt", "0", "--gen", str(a.gen)], env=env).returncode


def compare(a) -> int:
    x, y = (json.loads(Path(p).read_text(encoding="utf-8"))["turns"] for p in (a.a, a.b))
    if x and "chat" in x[0]:  # the order of the conversations does not matter
        x, y = (sorted(v, key=lambda r: (r["chat"], r["turn"])) for v in (x, y))
    bad = 0
    for r, s in zip(x, y):
        words = []
        if r["prompt"] != s["prompt"] or r["tokens"] != s["tokens"]:
            n = next((i for i, (p, q) in enumerate(zip(r["tokens"], s["tokens"])) if p != q), min(len(r["tokens"]), len(s["tokens"])))
            words.append("the prompts differ" if r["prompt"] != s["prompt"] else f"the answers differ from token {n} of {len(r['tokens'])}")
        if r["resumed"] != s["resumed"]:
            words.append(f"resumed at {r['resumed']} and {s['resumed']}")
        bad += bool(words)
        if words:
            print((f"chat {r['chat']} " if "chat" in r else "") + f"turn {r['turn']}: " + ", ".join(words))
            if r["tokens"] != s["tokens"]:
                print("(the later prompts contain this answer, so they differ, too)")
                break
    bad += len(x) != len(y)
    print("identical" if not bad else "NOT identical", f"({len(x)} and {len(y)} turns)")
    return 1 if bad else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("config")
    r.add_argument("out")
    for name, default in (("turns", 40), ("start", 20000), ("answer", 200), ("grow", 1500), ("chats", 1)):
        r.add_argument(f"--{name}", type=int, default=default)
    r.add_argument("--fresh", action="store_true")
    r.add_argument("--no-drafts", action="store_true")
    r.add_argument("--alone", action="store_true")
    c = sub.add_parser("compare")
    c.add_argument("a")
    c.add_argument("b")
    i = sub.add_parser("ident")
    i.add_argument("config")
    i.add_argument("--start", type=int, default=23400)
    i.add_argument("--gen", type=int, default=300)
    a = ap.parse_args()
    return {"run": run, "compare": compare, "ident": ident}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
