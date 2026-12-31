#!/usr/bin/env python3
"""Decode speed of the running server, by the length of the conversation and the temperature, and why:

    ncx_decode_speed.py run OUT.json [--url http://127.0.0.1:8090] [--log out/nano/triple-256k.log]
        [--sizes 1000,20000,60000,120000,200000] [--temps 0,1] [--repeats 2] [--tokens 800]
    ncx_decode_speed.py table OUT.json
    ncx_decode_speed.py log ENGINE.log          what an engine log tells about a session that is over (no server, no GPU)

Each request is C++ source of this repository, cut to the length, and a C++ task. tok/s = tokens per window / ms per window, so the
table says which of the two changes: fewer accepted drafts, or slower windows. Start the server with NCX_STAGE_TIMES=1 for the time on
each card. Shorter texts are the beginning of longer ones, so the prefill of every request is only what is new. Only numbers are kept."""
import argparse
import json
import re
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import replay_session  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
TASKS = ("Write a new C++20 class with its header and source file that collects the time of every step named in this code and prints a table of it. Give the whole code.",
         "Write a C++20 test program without libraries that checks the most error-prone function of this code with ten cases. Give the whole code.",
         "Write a C++20 command line tool that reads a log written by this code and prints the slowest ten steps. Give the whole code.")
STATS = re.compile(r"MTP_STATS used=(\d+) accepted=(\d+) drafted=(\d+) cycles=(\d+) emitted=(\d+)")
WINDOWS = re.compile(r"\[split\] stage \d+: (\d+) windows of ([\d.]+) rows, each: (.*) ms$", re.M)


def corpus() -> str:
    files = sorted(p for p in (REPO / "engine" / "src" / "nemochonk" / "ncx").iterdir() if p.suffix in (".inc", ".cu", ".hpp", ".cpp"))
    return "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in files)


def from_log(text: str) -> dict:
    """The counts of one request."""
    got = {}
    if m := STATS.search(text):
        used, accepted, drafted, cycles, emitted = map(int, m.groups())
        got = {"windows": cycles, "written": emitted, "drafted": drafted, "accepted": accepted, "windows_with_drafts": used}
    for m in WINDOWS.finditer(text):
        if "host with drafting" in m[3]:
            got.update(rows=float(m[2]), cards=[float(x) for x in re.findall(r"([\d.]+)(?: ms|$)", re.sub(r"stage \d+ |host with drafting ", "", m[3]))])
    return got


def ask(url: str, text: str, task: str, temp: float, seed: int, tokens: int) -> dict:
    body = {"model": "nano", "messages": [{"role": "user", "content": text + "\n\n" + task}], "max_tokens": tokens, "temperature": temp, "seed": seed,
            "stream": True, "stream_options": {"include_usage": True}}
    r = replay_session.send(url, "/v1/chat/completions", json.dumps(body).encode(), None)
    if r["error"]:
        sys.exit(f"ncx_decode_speed: {r['error']}")
    t, u = r["timings"] or {}, r["usage"] or {}
    return {"prompt": u.get("prompt_tokens"), "tokens": t.get("predicted_n"), "ms": t.get("predicted_ms"), "drafted": t.get("draft_n"),
            "accepted": t.get("draft_n_accepted"), "read": t.get("prompt_n"), "read_ms": t.get("prompt_ms"), "phases": replay_session.phases(r["chunks"])}


def run(a: argparse.Namespace) -> None:
    code, rows, per_token = corpus(), [], 3.0
    log = Path(a.log) if a.log else None
    if log and not log.is_file():
        sys.exit(f"ncx_decode_speed: no log at {log}")
    ask(a.url, code[:2000], "Say yes.", 0, 0, 16)  # the first request after a start is slower
    for size in map(int, a.sizes.split(",")):
        for repeat in range(a.repeats):
            for temp in map(float, a.temps.split(",")):
                if size * per_token > len(code):
                    sys.exit(f"ncx_decode_speed: the source is too short for {size} tokens")
                at = log.stat().st_size if log else 0
                row = {"size": size, "temp": temp, "repeat": repeat, **ask(a.url, code[:int(size * per_token)], TASKS[repeat % len(TASKS)], temp, repeat + 1, a.tokens)}
                if log:
                    time.sleep(0.3)  # the engine writes its times after the answer's last line
                    with open(log, "rb") as f:
                        f.seek(at)
                        row.update(from_log(f.read().decode("utf-8", "replace")))
                rows.append(row)
                Path(a.out).write_text(json.dumps(rows, indent=1) + "\n", encoding="utf-8")
                print(f"{row['prompt']} tokens, temperature {temp:g}, {repeat + 1}: {row['tokens']} written, {1000 * row['tokens'] / row['ms']:.1f} tok/s", flush=True)
                per_token = size * per_token / row["prompt"] if size >= 1000 else per_token  # for the next size
    print("\n" + table(rows))


def table(rows: list[dict]) -> str:
    out = ["| Conversation | Temperature | tok/s (all) | Tokens per window | ms per window | Drafts accepted | Rows per window | ms: each card in order, the last with head and drafting |",
           "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for size, temp in dict.fromkeys((r["size"], r["temp"]) for r in rows):
        rs = [r for r in rows if (r["size"], r["temp"]) == (size, temp) and r["tokens"] and r["ms"]]
        if not rs:
            continue
        rates = [1000 * r["tokens"] / r["ms"] for r in rs]
        w = [r for r in rs if r.get("windows")]
        n = sum(r["windows"] for r in w)
        drafted = sum(r["drafted"] or 0 for r in rs)
        c = [r for r in rs if r.get("cards")]
        out.append(f"| {round(statistics.mean(r['prompt'] for r in rs)):,} | {temp:g} | {statistics.median(rates):.1f} ({', '.join(f'{x:.1f}' for x in rates)}) | "
                   + (f"{sum(r['written'] for r in w) / n:.2f} | {sum(r['ms'] for r in w) / n:.2f}" if n else "- | -") + " | "
                   + (f"{100 * sum(r['accepted'] or 0 for r in rs) / drafted:.0f}%" if drafted else "**none drafted**") + " | "
                   + (f"{statistics.mean(r['rows'] for r in c):.1f} | {' / '.join(f'{statistics.mean(x):.2f}' for x in zip(*(r['cards'] for r in c)))}" if c else "- | -") + " |")
    return "\n".join(out)


def old_log(path: str) -> str:
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    got = [tuple(map(int, m.groups())) for m in STATS.finditer(text)]
    out = [ln for ln in text.splitlines() if "speculative decode" in ln]
    if not got:
        return "\n".join([*out, "no request with drafts in this log"])
    used, accepted, drafted, windows, written = (sum(x) for x in zip(*got))
    each = sorted(w / n for _, _, _, n, w in got if n > 20)
    out.append(f"{len(got)} requests with drafts: {written:,} tokens in {windows:,} windows, {written / windows:.2f} per window; {100 * accepted / max(1, drafted):.0f}% of the drafts accepted; "
               f"{100 * used / windows:.0f}% of the windows had an MTP draft")
    if each:
        out.append(f"per request (more than 20 windows, {len(each)}): median {statistics.median(each):.2f} tokens per window, lowest {each[0]:.2f}, highest {each[-1]:.2f}")
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="what", required=True)
    r = sub.add_parser("run")
    r.add_argument("out")
    r.add_argument("--url", default="http://127.0.0.1:8090")
    r.add_argument("--log", help="the engine's log: windows and the time on each card")
    r.add_argument("--sizes", default="1000,20000,60000,120000,200000")
    r.add_argument("--temps", default="0,1")
    r.add_argument("--repeats", type=int, default=2)
    r.add_argument("--tokens", type=int, default=800)
    for name in ("table", "log"):
        sub.add_parser(name).add_argument("file")
    a = ap.parse_args()
    if a.what == "run":
        run(a)
    else:
        print(table(json.loads(Path(a.file).read_text(encoding="utf-8"))) if a.what == "table" else old_log(a.file))


if __name__ == "__main__":
    main()
