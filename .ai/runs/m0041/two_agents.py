#!/usr/bin/env python3
"""Two agents at the same time on one server with one slot (handoff m0041; after .ai/runs/0203-runner.py on `main`).

    two_agents.py series                 quiet, fast, then the wrong answers again, alone; what is done is skipped
    two_agents.py run quiet|fast|again   one of them
    two_agents.py tables                 the tables

While one agent is answered the other one already waits, so the conversations change after every answer. Each has 180 turns (TURNS=N), in
this order, again and again:
  on      goes on; asks for a code that stands in its text: checked
  agent   goes on; thinking, the server's own sampling, up to 400 tokens: as a coding agent writes
  back    goes back behind the last answer and asks for a code: checked
Every turn brings 3 to 74 new lines, every twentieth 600. Above 180,000 (north) or 120,000 tokens (south) an agent starts again from its first text.
All codes are made up and different; north's are even, south's odd. `again` asks the wrong answers once more on a fresh server without the
conversation cache: wrong there too means that the model is the likely reason, not the change of the conversation.

Nothing is stopped or repeated because of a finding. The server is stopped with SIGINT only, also when a card is too hot (.ai/PROJECT.md).
To stop after the current run: touch out/handoff-m0041/stop"""
import glob
import json
import os
import random
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

R = Path(__file__).resolve().parents[3]
O = Path(os.environ.get("OUT_DIR") or R / "out" / "handoff-m0041").resolve()
TOOLS = R / "mixed_split" / "tools"
sys.path.insert(0, str(TOOLS))
import after_run  # noqa: E402

PORT = int(os.environ.get("PORT", 8080))
URL = f"http://127.0.0.1:{PORT}"
TURNS = int(os.environ.get("TURNS", 180))
BUILD = os.environ.get("BUILD", "check")
START = [str(R / "mistral5-nano"), "triple-256k", "--build", BUILD, "--port", str(PORT)]
NANO_LOG = R / "out" / "nano" / "triple-256k.log"
if os.environ.get("TRIAL"):  # a stand-in server, to try this script without a card
    START, NANO_LOG = json.loads(os.environ["TRIAL"]), O / "trial.log"
RUNS = {"quiet": [], "fast": ["--fast"]}
HOT, HOT_FOR = 112, 3.0
PLACES = "harbour mill tower bridge garden station library quarry chapel market orchard lighthouse".split()
NUMBER = re.compile(r"(?<!\d)\d{7}(?!\d)")
read = lambda p: p.read_text(encoding="utf-8", errors="replace") if p.is_file() else ""
say = lambda *x: print(time.strftime("%H:%M:%S"), *x, flush=True)


class Agent:
    def __init__(self, name: str, entries: int, limit: int, odd: int) -> None:
        self.name, self.limit, self.odd, self.rnd, self.next, self.prompt, self.ever = name, limit, odd, random.Random(name), 1, 0, set()
        text, self.first_codes = self.text(entries)
        self.first = [{"role": "user", "content": f"Register {name}.\n{text}\n\nKeep it in mind. Answer with one word: ready."}]
        self.restarts = -1
        self.restart()

    def restart(self) -> None:
        self.head, self.codes, self.tail, self.tail_codes = list(self.first), dict(self.first_codes), [], {}
        self.restarts += 1

    def text(self, n: int) -> tuple[str, dict[int, int]]:
        codes = {}
        for i in range(self.next, self.next + n):
            while (c := self.rnd.randrange(1000000, 9999999, 2) + self.odd) in self.ever:
                pass
            codes[i] = c
            self.ever.add(c)
        self.next += n
        return "\n".join(f"Entry {i}: the {self.rnd.choice(PLACES)} has the code {c}." for i, c in codes.items()), codes

    def turn(self, i: int) -> tuple[str, list[dict], list[int]]:
        """(kind, the messages, the codes asked for)"""
        kind = ("on", "agent", "back")[i % 3]
        if self.prompt > self.limit:
            self.restart()
        if kind != "back":  # the last question and answer stay; otherwise they are dropped
            self.head += self.tail
            self.codes.update(self.tail_codes)
        more, codes = self.text(600 if i % 20 == 19 else self.rnd.choice((3, 10, 30, 74)))
        entry = self.rnd.choice(sorted(self.codes))
        question = ("Which places have the most entries in this part, and is there anything odd in the codes? Think about it, then answer in a few sentences." if kind == "agent"
                    else f"Write the code of entry {entry} first, only the number, then the codes of the last three entries, one per line.")
        self.new, self.new_codes = {"role": "user", "content": f"More entries.\n{more}\n\n{question}"}, codes
        return kind, self.head + [self.new], [self.codes[entry], *list(codes.values())[-3:]]

    def answered(self, text: str, thought: str) -> None:
        self.tail = [self.new, {"role": "assistant", "content": text or "One moment.", **({"reasoning_content": thought} if thought else {})}]
        self.tail_codes = self.new_codes


def send(messages: list[dict], n: int, as_agent: bool) -> tuple[str, str, dict]:
    body = {"model": "strata", "messages": messages, "max_tokens": n, "chat_template_kwargs": {"enable_thinking": as_agent}}
    if not as_agent:
        body["temperature"] = 0
    t = time.time()
    with urllib.request.urlopen(urllib.request.Request(URL + "/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"}), timeout=900) as x:
        d = json.loads(x.read())
    u, g, m = d.get("usage") or {}, d.get("timings") or {}, d["choices"][0]["message"]
    return (m.get("content") or "").strip(), (m.get("reasoning_content") or "").strip(), {
        "prompt": u.get("prompt_tokens") or 0, "cached": (u.get("prompt_tokens_details") or {}).get("cached_tokens") or 0, "written": u.get("completion_tokens") or 0,
        "tok_s": round(g.get("predicted_per_second") or 0, 1), "s": round(time.time() - t, 2)}


def judge(text: str, want: list[int], other: set[int]) -> dict:
    numbers = [int(x) for x in NUMBER.findall(text)]
    return {"right": numbers[:1] == want[:1], "last_three": numbers[1:4] == want[1:], "mixed_up": sum(x in other for x in numbers)}


class Server:
    """mistral5-nano with what has to be watched beside it. Ended with SIGINT, never killed."""

    def __init__(self, folder: Path, more: list[str], check: bool) -> None:
        self.folder, self.hot, self.done = folder, "", False
        self.before = after_run.begin()
        env = {k: v for k, v in os.environ.items() if not k.startswith("NCX_")} | {"HSA_ENABLE_SDMA": "0"} | ({"NCX_CHECK_VALUES": "1"} if check else {})
        self.out = open(folder / "console.log", "wb")
        self.p = subprocess.Popen([*START, *more], cwd=R, env=env, stdout=self.out, stderr=subprocess.STDOUT, start_new_session=True)
        probe = lambda tool, out: subprocess.Popen([sys.executable, str(TOOLS / tool), "sample", "--out", str(folder / out)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.probes = [probe("system_probe.py", "system.jsonl"), probe("pause_probe.py", "pauses.jsonl")]
        threading.Thread(target=self.watch, daemon=True).start()

    def watch(self) -> None:
        crit = [int(read(Path(f))) / 1000 for f in glob.glob("/sys/class/drm/card*/device/hwmon/hwmon*/temp3_crit") if read(Path(f)).strip().isdigit()]
        limit, since, at = min(crit, default=1e9), None, 0
        while not self.done:
            time.sleep(0.5)
            f = self.folder / "system.jsonl"
            if not f.is_file():
                continue
            with open(f, "rb") as x:
                x.seek(at)
                new = x.read()
            end = new.rfind(b"\n") + 1
            at += end
            for ln in new[:end].splitlines():
                try:
                    d = json.loads(ln)
                except ValueError:
                    continue
                amd = [g for g in d.get("gpu") or [] if str(g.get("name", "")).startswith("amd")]
                over = [g for g in amd if (g.get("junction") or 0) >= HOT]
                since = (since or d["t"]) if over else None
                full = [g for g in amd if (g.get("mem_temp") or 0) >= limit]
                if not self.hot and (full or (since and d["t"] - since >= HOT_FOR)):
                    self.hot = f"{(full or over)[0]['name']} reached its temperature limit"
                    say(self.hot + ": the server is stopped")
                    self.interrupt()

    def ready(self, seconds: float = 300) -> bool:
        end = time.time() + seconds
        while time.time() < end and self.p.poll() is None:
            try:
                with urllib.request.urlopen(URL + "/v1/models", timeout=5) as x:
                    if x.status == 200:
                        return True
            except OSError:
                time.sleep(1)
        return False

    def interrupt(self) -> None:
        if self.p.poll() is None and not getattr(self, "told", False):
            self.told = True
            self.p.send_signal(signal.SIGINT)

    def end(self) -> dict:
        self.interrupt()
        try:
            rc = self.p.wait(180)
        except subprocess.TimeoutExpired:
            rc = None  # still running: reported, not killed
        self.done = True
        for x in self.probes:
            x.send_signal(signal.SIGINT)
            x.wait(20)
        self.out.close()
        if NANO_LOG.is_file():
            shutil.copy(NANO_LOG, self.folder / "engine.log")
        try:
            found = after_run.end(self.before)[0]
        except after_run.CheckError:
            time.sleep(5)
            found = after_run.end(self.before)[0]
        if rc is None:
            found.append("the server is still running after 180 s")
        return {"after_run": found, "hot": self.hot, "exit": rc}


def two_agents(name: str) -> int:
    D = O / name
    if D.exists():
        say(f"{name}: the folder of an earlier try is still there")
        return 3
    D.mkdir(parents=True)
    s, rows, wrong, res = Server(D, RUNS[name], True), [], [], {"turns": TURNS}
    t0 = time.time()
    if s.ready():
        res["load_s"] = round(time.time() - t0, 1)
        say(f"{name}: ready after {res['load_s']} s")
        agents = [Agent("north", 3600, 180000, 0), Agent("south", 2000, 120000, 1)]
        lock, waiting, in_a_row = threading.Lock(), [0], [0]
        lines = open(D / "turns.jsonl", "w", encoding="utf-8")

        def work(x: Agent, other: Agent) -> None:
            def one(row: dict, messages: list[dict], n: int, as_agent: bool) -> tuple[str, str]:
                text = thought = ""
                with lock:
                    waiting[0] += 1
                    row["other_waits"] = waiting[0] > 1
                try:
                    text, thought, got = send(messages, n, as_agent)
                    row.update(got)
                    x.prompt = got["prompt"]
                except Exception as e:  # noqa: BLE001  a failed request is a result
                    row["error"] = f"{type(e).__name__}: {e}"[:200]
                    say(f"{name}: {row}")
                row["end"] = round(time.time(), 2)
                with lock:
                    waiting[0] -= 1
                    in_a_row[0] = in_a_row[0] + 1 if "error" in row else 0
                return text, thought

            def keep(row: dict) -> None:
                with lock:
                    rows.append(row)
                    lines.write(json.dumps(row) + "\n")
                    lines.flush()
                    if len(rows) % 40 == 0:
                        log = read(NANO_LOG)
                        say(f"{name}: {len(rows)} requests, {len(re.findall('conv-cache: restored', log))} restores, {sum('error' in y for y in rows)} failed, {sum(y.get('right') is False for y in rows)} wrong, "
                            f"{len(findings(log))} findings of the check, longest prompt {max(y.get('prompt', 0) for y in rows):,}")

            row = {"agent": x.name, "kind": "first", "n": -1}
            text, thought = one(row, x.first, 8, False)
            keep(row)
            x.first.append({"role": "assistant", "content": text or "ready"})
            x.restarts = -1
            x.restart()
            for i in range(TURNS):
                if in_a_row[0] >= 6 or s.hot or s.p.poll() is not None:
                    return  # the server has gone
                kind, messages, want = x.turn(i)
                row = {"agent": x.name, "kind": kind, "n": i, "restarts": x.restarts}
                text, thought = one(row, messages, 400 if kind == "agent" else 80, kind == "agent")
                if "error" not in row:
                    got = judge(text if kind != "agent" else thought + "\n" + text, want, other.ever)
                    row.update(got if kind != "agent" else {"mixed_up": got["mixed_up"]})
                    row["empty"] = not (text or thought)
                    if row.get("right") is False or row["mixed_up"]:
                        wrong.append({"row": row, "messages": messages, "want": want, "answer": text[:120], "kind": kind})
                keep(row)
                x.answered(text, thought)

        ts = [threading.Thread(target=work, args=(x, y)) for x, y in (agents, agents[::-1])]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        lines.close()
        res["minutes"] = round((time.time() - t0) / 60, 1)
    else:
        res["error"] = "the server did not become ready"
        say(f"{name}: {res['error']}")
    res.update(s.end())
    (D / "wrong.json").write_text(json.dumps(wrong) + "\n", encoding="utf-8")
    (D / "summary.json").write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    say(f"{name}: {len(rows)} requests; after-run check: {'; '.join(res['after_run']) or 'normal'}")
    if res["after_run"] or res["hot"] or res.get("error") or len(rows) < 2 * (TURNS + 1):
        return 3
    (D / "done").write_text("done\n")
    return 0


def again() -> int:
    """The checked answers that were wrong, alone: a fresh server, no conversation cache, no check of the values."""
    D = O / "again"
    if D.exists():
        say("again: the folder of an earlier try is still there")
        return 3
    D.mkdir(parents=True)
    todo = [(n, w) for n in RUNS for w in [y for y in json.loads(read(O / n / "wrong.json") or "[]") if y["kind"] != "agent"][:12]]
    res, rows = {}, []
    if todo:
        s = Server(D, ["--conversation-cache-gib", "0"], False)
        if s.ready():
            for n, w in todo:
                row = {"run": n, "agent": w["row"]["agent"], "n": w["row"]["n"], "kind": w["kind"], "prompt_then": w["row"]["prompt"], "then": w["answer"]}
                try:
                    text, _, got = send(w["messages"], 80, False)
                    row.update(got, now=text[:120], same=text[:120] == w["answer"], **judge(text, w["want"], set()))
                except Exception as e:  # noqa: BLE001
                    row["error"] = f"{type(e).__name__}: {e}"[:200]
                rows.append(row)
                say(f"again: {n} {row['agent']} turn {row['n']}: {'failed' if 'error' in row else 'right' if row['right'] else 'wrong again'}")
        else:
            res["error"] = "the server did not become ready"
        res.update(s.end())
    (D / "rows.json").write_text(json.dumps(rows, indent=1) + "\n", encoding="utf-8")
    (D / "summary.json").write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    if res.get("after_run") or res.get("hot") or res.get("error"):
        return 3
    (D / "done").write_text("done\n")
    return 0


def findings(log: str) -> list[str]:
    return [ln for ln in log.splitlines() if "[ncx] check: " in ln and "; so far " not in ln]


def totals(log: str) -> dict[str, str]:
    return {m[1]: m[2] for m in re.finditer(r"\[ncx\] check: (stage \d+|drafter): .*?; so far (.*)", log)}


def tables() -> None:
    print("## Passed or not\n\n| | Wanted | " + " | ".join(RUNS) + " |\n|---|---|" + "---|" * len(RUNS))
    data = {}
    for n in RUNS:
        rows = [json.loads(x) for x in read(O / n / "turns.jsonl").splitlines()]
        data[n] = (rows, read(O / n / "engine.log"), json.loads(read(O / n / "summary.json") or "{}"))

    def line(what: str, want: str, f) -> None:
        print(f"| {what} | {want} | " + " | ".join(str(f(*data[n])) if data[n][0] else "no run" for n in RUNS) + " |")

    def total(log: str, k: int) -> str:
        got = [[int(x) for x in re.findall(r"(\d+) (?:copies|bytes differ|changed in RAM|rows|not finite)", v)] for v in totals(log).values()]
        return f"{sum(x[k] for x in got):,} in {len(got)} processes" if got else "**no line of the check**"

    line("Requests", f"{2 * (TURNS + 1)}", lambda r, g, s: len(r))
    line("Conversations restored from RAM", "300 or more", lambda r, g, s: len(re.findall("conv-cache: restored", g)))
    line("Rows that are not finite", "0", lambda r, g, s: total(g, 4))
    line("Bytes that differ after a copy", "0", lambda r, g, s: total(g, 1))
    line("Conversations changed while they waited in RAM", "0", lambda r, g, s: total(g, 2))
    line("Answers with a code of the other agent", "0", lambda r, g, s: sum(bool(x.get("mixed_up")) for x in r))
    line("Failed requests", "0", lambda r, g, s: sum("error" in x for x in r))
    line("Empty answers", "0", lambda r, g, s: sum(bool(x.get("empty")) for x in r))
    line("Wrong answers", "see below", lambda r, g, s: f"{sum(x.get('right') is False for x in r)} of {sum('right' in x for x in r)}")
    line("Kernel, leftovers, temperature", "normal", lambda r, g, s: "; ".join([*s.get("after_run", []), *([s["hot"]] if s.get("hot") else [])]) or "normal")
    print("\n## What was checked\n\n| | " + " | ".join(RUNS) + " |\n|---|" + "---|" * len(RUNS))
    info = lambda what, f: print(f"| {what} | " + " | ".join(str(f(*data[n])) if data[n][0] else "no run" for n in RUNS) + " |")
    info("Copies compared", lambda r, g, s: total(g, 0))
    info("Rows looked at", lambda r, g, s: total(g, 3))
    info("Conversations stored", lambda r, g, s: len(re.findall("conv-cache: parked", g)))
    info("The other agent already waited, or came meanwhile", lambda r, g, s: f"{sum(x['other_waits'] for x in r)} of {len(r)}")
    info("Longest prompt", lambda r, g, s: f"{max(x.get('prompt', 0) for x in r):,}")
    info("Restarts from the first text", lambda r, g, s: sum(max((x.get("restarts", 0) for x in r if x["agent"] == a), default=0) for a in ("north", "south")))
    info("Parts lost, conversations not kept", lambda r, g, s: f"{len(re.findall('is lost', g))}, {len(re.findall('is not kept', g))}")
    info("Lowest free RAM, GiB", lambda r, g, s: s.get("ram_low", "-"))
    info("Minutes, without loading", lambda r, g, s: s.get("minutes", "-"))
    print("\n## Turns\n\n| Run | Kind | Turns | First code right | Last three right | Nothing reused | Written, median | Seconds with waiting, median |\n|---|---|---:|---:|---:|---:|---:|---:|")
    mid = lambda xs: f"{sorted(xs)[len(xs) // 2]:,}" if xs else "-"
    for n in RUNS:
        for k in ("on", "agent", "back"):
            z = [x for x in data[n][0] if x["kind"] == k and "error" not in x]
            share = lambda key: f"{sum(x[key] for x in z)} of {len(z)}" if k != "agent" else "-"
            print(f"| {n} | {k} | {len(z)} | {share('right')} | {share('last_three')} | {sum(not x['cached'] for x in z)} | {mid([x['written'] for x in z])} | {mid([x['s'] for x in z])} |")
    for n in RUNS:
        for ln in findings(data[n][1])[:40]:
            print(f"\n- {n}: {ln.split('] check: ', 1)[1]}")
        p = O / n / "pauses.jsonl"
        if p.is_file():
            t = subprocess.run([sys.executable, str(TOOLS / "pause_probe.py"), "report", str(p)], capture_output=True, text=True).stdout
            print(f"\n{n}, driver pauses: " + next((x for x in t.splitlines() if x.startswith("seconds sampled")), "not read"))
    rows = json.loads(read(O / "again" / "rows.json") or "[]")
    print(f"\n## The wrong answers again, alone ({len(rows)})\n")
    if rows:
        print("| Run | Agent, turn, kind | Prompt | Alone | The same words |\n|---|---|---:|---|---|")
        for x in rows:
            print(f"| {x['run']} | {x['agent']}, {x['n']}, {x['kind']} | {x['prompt_then']:,} | {'failed' if 'error' in x else '**right**' if x['right'] else 'wrong again'} | {'yes' if x.get('same') else 'no'} |")


def main() -> int:
    a = sys.argv[1:]
    done = lambda n: (O / n / "done").is_file()
    if a == ["series"]:
        for n in (*RUNS, "again"):
            if (O / "stop").exists():
                say("found the file `stop`: nothing more is started")
                return 0
            if done(n):
                say(f"{n}: done, skipped")
                continue
            rc = subprocess.run([sys.executable, str(Path(__file__).resolve()), "run", n], cwd=R).returncode
            say(f"{n}: exit {rc}")
            if rc:
                return rc
        say("all done")
        return 0
    if len(a) == 2 and a[0] == "run" and a[1] in RUNS:
        rc = two_agents(a[1])
        p = O / a[1] / "summary.json"
        low = [json.loads(x).get("mem", {}).get("available") for x in read(O / a[1] / "system.jsonl").splitlines()[1:-1] if x.startswith("{")]
        low = [x for x in low if x]
        if low:
            p.write_text(json.dumps(json.loads(read(p)) | {"ram_low": round(min(low) / 1024, 1)}, indent=1) + "\n")
        return rc
    if a == ["run", "again"]:
        return again()
    if a == ["tables"]:
        tables()
        return 0
    raise SystemExit(__doc__)


if __name__ == "__main__":
    sys.exit(main())
