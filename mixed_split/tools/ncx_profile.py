#!/usr/bin/env python3
"""Where does the time of a decode go, on every card?

  ncx_profile.py timeline DIR [--json OUT.json]
        DIR holds the files of a run with NCX_SPLIT_TRACE=DIR (engine/src/nemochonk/ncx/ncx_trace.inc): the way of a window through
        the cards, how long every card works and waits, thinking and tool calls apart, and what windows started ahead bring
  ncx_profile.py report RUN
        everything about a run of ncx_profile_run.py: the timeline, and the kernels of every card that was profiled
  ncx_profile.py kernels DIR ROLE TRACE [--top 25]
        one card from inside. ROLE is host, stage-0 or stage-1; TRACE its kernels, from the same run:
        *_kernel_trace.csv of rocprofv3 --kernel-trace (AMD) or the .sqlite of nsys (NVIDIA, --cuda-graph-trace=node)

Times are averages in milliseconds per window. A traced run is slower: use its shares, not its speed."""
import argparse
import bisect
import csv
import json
import re
import sqlite3
import statistics
import sys
from collections import defaultdict
from pathlib import Path

PHASES = {0: "answer", 1: "thinking", 2: "tool calls"}
GROUPS = (("drafter", r"mtp|dmtp"), ("experts", r"expert|iq_w[12]|iq_tc|_w[12]_|colw2|combine|latent"), ("recurrent layers", r"gdp"),
          ("attention", r"mqa|dsa|tkp|topk_det|kv_cache|idx_k|attn"), ("router", r"router"), ("head and sampling", r"argmax|logit|row_max|hist|filter"),
          ("matrices of the trunk", r"gemv|gemm|quant_act|quant_x|_q8|iq6|linear|pp_xq|decode_iq"), ("residual and norms", r"wide_|norm|residual"), ("copies", r"copy|memcpy|fill|memset"))


def load(folder: str) -> tuple[dict, dict]:
    """{role: {kind: [line]}}, {role: clock offsets}; a line is a dict with pos, rows, a, b, c and t (seconds)."""
    got, clocks = {}, {}
    for p in sorted(Path(folder).glob("*-*.csv")):
        with open(p, encoding="utf-8") as f:
            head = f.readline()
            if not head.startswith("# role="):
                continue
            words = dict(w.split("=") for w in head[2:].split())
            role = words.pop("role")
            kinds = got.setdefault(role, defaultdict(list))
            clocks[role] = {k: float(v) for k, v in words.items()}
            for r in csv.DictReader(f):
                if r["t5"] is None:
                    continue  # the process ended in the middle of a line
                kinds[r["kind"]].append({"pos": int(r["pos"]), "rows": int(r["rows"]), "a": int(r["a"]), "b": int(r["b"]), "c": int(r["c"]), "t": [float(r[f"t{i}"]) * 1e-6 for i in range(6)]})
    if "host" not in got or not got["host"]["cycle"]:
        sys.exit(f"ncx_profile: no decode in {folder}")
    for kinds in got.values():
        for lines in kinds.values():
            lines.sort(key=lambda x: x["t"][0])
    return got, clocks


def union(spans: list[tuple[float, float]]) -> list[tuple[float, float]]:
    out: list[list[float]] = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1]:
            out[-1][1] = max(out[-1][1], b)
        elif b > a:
            out.append([a, b])
    return [(a, b) for a, b in out]


def inside(spans: list[tuple[float, float]], frame: list[tuple[float, float]]) -> float:
    """How much of `frame` the `spans` cover.  Both sorted and without overlaps."""
    total, i = 0.0, 0
    for a, b in frame:
        while i and spans[i - 1][1] > a:
            i -= 1
        while i < len(spans) and spans[i][1] <= a:
            i += 1
        while i < len(spans) and spans[i][0] < b:
            total += min(b, spans[i][1]) - max(a, spans[i][0])
            i += 1
    return total


def answers(cycles: list[dict], requests: list[dict]) -> list[list[dict]]:
    """The cycles of every request."""
    ends, out = [r["t"][2] for r in requests], defaultdict(list)
    for c in cycles:
        out[bisect.bisect_left(ends, c["t"][0])].append(c)
    return [out[k] for k in sorted(out)]


def mean(x) -> float:
    x = list(x)
    return statistics.fmean(x) if x else 0.0


def way(runs: list[list[dict]], stages: list[list[dict]]) -> tuple[list[tuple[str, float]], int, int]:
    """The parts of the windows that nobody had started ahead, one after the other."""
    parts, n, lost = defaultdict(float), 0, 0
    starts = [[w["t"][0] for w in s] for s in stages]
    for run in runs:
        for k, c in enumerate(run):
            if c["c"] & 1 or k + 1 == len(run) or not (stages and c["t"][2]):
                continue
            t, at, seen = c["t"], c["t"][1], []
            for s, first in zip(stages, starts):
                i = bisect.bisect_left(first, at - 2e-5)
                w = s[i] if i < len(s) and s[i]["pos"] == c["pos"] and s[i]["rows"] == c["rows"] and s[i]["t"][1] <= t[2] + 2e-5 else None
                if w is None:
                    break
                seen += [max(0.0, w["t"][0] - at), w["t"][1] - w["t"][0]]
                at = w["t"][1]
            if len(seen) != 2 * len(stages):
                lost += 1
                continue
            names = [x for i in range(len(stages)) for x in (f"hand-off to stage {i}", f"stage {i} works")]
            for name, v in [("drafting before the window", t[1] - t[0]), *zip(names, seen), ("hand-off to the host", max(0.0, t[2] - at)), ("host works, tokens known", t[3] - t[2]),
                            ("commit sent", t[4] - t[3]), ("drafter catches up", t[5] - t[4]), ("until the next window", run[k + 1]["t"][0] - t[5])]:
                parts[name] += v
            n += 1
    return [(k, 1e3 * v / max(1, n)) for k, v in parts.items()], n, lost


def timeline(folder: str) -> tuple[str, dict]:
    got, _ = load(folder)
    host = got["host"]
    cycles, requests = host["cycle"], host["request"]
    runs = answers(cycles, requests)
    names = sorted(r for r in got if r.startswith("stage-"))
    stages = [got[r]["window"] for r in names]
    frame = union([(r[0]["t"][0], r[-1]["t"][5]) for r in runs])
    total = sum(b - a for a, b in frame)
    out, data = [], {}

    out += ["## Decode", "", "| Phase | Tokens | Windows | tok/s | Tokens per window | ms per window | Drafts accepted | Rows per window |", "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    spent, phase_rows = defaultdict(float), defaultdict(list)
    for run in runs:
        for k, c in enumerate(run):
            p = c["c"] >> 4
            spent[p] += (run[k + 1]["t"][0] if k + 1 < len(run) else c["t"][5]) - c["t"][0]
            phase_rows[p].append(c)
    for p in [*sorted(phase_rows, reverse=True), None]:
        cs = cycles if p is None else phase_rows[p]
        s = sum(spent.values()) if p is None else spent[p]
        tok, drafts = sum(c["a"] + 1 for c in cs), sum(c["rows"] - 1 for c in cs)
        row = {"tokens": tok, "windows": len(cs), "tok_s": tok / s, "tokens_per_window": tok / len(cs), "ms_per_window": 1e3 * s / len(cs), "accepted": sum(c["a"] for c in cs) / max(1, drafts), "rows": mean(c["rows"] for c in cs)}
        name = "all" if p is None else PHASES.get(p, str(p))
        data.setdefault("decode", {})[name] = row
        out.append(f"| {name} | {tok:,} | {len(cs):,} | {row['tok_s']:.1f} | {row['tokens_per_window']:.2f} | {row['ms_per_window']:.2f} | {100 * row['accepted']:.0f}% | {row['rows']:.2f} |")

    parts, n, lost = way(runs, stages)
    if n:
        s = sum(v for _, v in parts)
        out += ["", f"## The way of a window that was not started ahead ({n:,} windows{f', {lost} more could not be matched' if lost else ''})", "", "| Part | ms | Share |", "| --- | ---: | ---: |"]
        out += [f"| {k} | {v:.2f} | {100 * v / s:.0f}% |" for k, v in parts] + [f"| **together** | **{s:.2f}** | |"]
        data["way"] = dict(parts)

    busy = {r: union([(w["t"][0], w["t"][1]) for w in got[r]["window"]]) for r in names}
    own = "drafter" not in got  # the host's card also drafts
    busy["host"] = union([x for c in cycles for x in (((c["t"][2] or c["t"][1]), c["t"][3]), *(((c["t"][0], c["t"][1]), (c["t"][4], c["t"][5])) if own else ()))])
    if not own:
        busy["drafter"] = union([(w["t"][0], w["t"][1]) for w in got["drafter"]["step"]])
    out += ["", "## Work and waiting during decode", "", "| Process | Works | Waits | ms of work per window |", "| --- | ---: | ---: | ---: |"]
    for r, spans in busy.items():
        x = inside(spans, frame)
        data.setdefault("works", {})[r] = x / total
        out.append(f"| {r}{' (with drafting)' if r == 'host' and own else ''} | {100 * x / total:.0f}% | {100 - 100 * x / total:.0f}% | {1e3 * x / len(cycles):.2f} |")
    every = sorted(busy)
    marks = sorted((t, d, r) for r in every for a, b in busy[r] for t, d in ((a, 1), (b, -1)))
    level, at, held = defaultdict(int), None, defaultdict(float)
    for t, d, r in marks:  # how many work at the same time (the drafter counts with its card's stage)
        if at is not None:
            held[len({k for k, v in level.items() if v and k != "drafter"})] += inside([(at, t)], [f for f in frame if f[1] > at and f[0] < t]) if t - at < 1 else 0
        level[r] += d
        at = t
    known = sum(held.values()) or 1
    data["at_once"] = {k: v / known for k, v in sorted(held.items())}
    out += ["", "Cards at work at the same time: " + ", ".join(f"{k}: {100 * v / known:.0f}%" for k, v in sorted(held.items())) + "."]

    if any(c["c"] & 2 for c in cycles):
        out += ["", "## Windows started ahead", "", "| Phase | Started for the next window | of them right | ms until known: started ahead | not started ahead |", "| --- | ---: | ---: | ---: | ---: |"]
        for p in [*sorted(phase_rows, reverse=True), None]:
            started = right = many = 0
            gap = {0: [], 1: []}
            for run in runs:
                for c, d in zip(run, run[1:]):
                    if p is not None and c["c"] >> 4 != p:
                        continue
                    many += 1
                    started += c["c"] >> 1 & 1
                    right += d["c"] & 1
                    gap[d["c"] & 1].append(d["t"][3] - c["t"][3])
            name = "all" if p is None else PHASES.get(p, str(p))
            data.setdefault("ahead", {})[name] = {"started": started / max(1, many), "right": right / max(1, started), "ms_ahead": 1e3 * mean(gap[1]), "ms_fresh": 1e3 * mean(gap[0])}
            out.append(f"| {name} | {100 * started / max(1, many):.0f}% | {100 * right / max(1, started):.0f}% | {1e3 * mean(gap[1]):.2f} | {1e3 * mean(gap[0]):.2f} |")

    chunks = {r: [w for w in got[r]["chunk"] if w["rows"] >= 256] for r in names}
    if any(chunks.values()):  # does a chunk take longer the further it is into the prompt, and on which card?
        out += ["", "## Prefill, by the place in the prompt", "", "us per token. 'One every': the pace of the chunks; when no stage is near it, the host sets it.", "",
                "| Tokens before the chunk | Chunks | One every | " + " | ".join(names) + " |", "| --- | ---: | ---: |" + " ---: |" * len(names)]
        for a, b in ((0, 16), (16, 32), (32, 64), (64, 96), (96, 128), (128, 192), (192, 1024)):
            mine = {r: [w for w in ws if a * 1024 <= w["pos"] < b * 1024] for r, ws in chunks.items()}
            tok = {r: sum(w["rows"] for w in ws) for r, ws in mine.items()}
            if not all(tok.values()):
                continue
            first = chunks[names[0]]
            pace = [(y["t"][0] - x["t"][0], x["rows"]) for x, y in zip(first, first[1:]) if a * 1024 <= x["pos"] < b * 1024 and y["pos"] == x["pos"] + x["rows"]]
            row = {r: 1e6 * sum(w["t"][1] - w["t"][0] for w in ws) / tok[r] for r, ws in mine.items()}
            row["pace"] = 1e6 * sum(x for x, _ in pace) / max(1, sum(n for _, n in pace))
            name = f"{a}K to {b}K" if b < 1024 else f"over {a}K"
            data.setdefault("prefill", {})[name] = row
            out.append(f"| {name} | {len(mine[names[0]])} | {row['pace']:.1f} | " + " | ".join(f"{row[r]:.1f}" for r in names) + " |")

    if requests:
        prefill, decode = sum(r["t"][1] - r["t"][0] for r in requests), sum(r["t"][2] - r["t"][1] for r in requests)
        between = [b["t"][0] - a["t"][2] for a, b in zip(requests, requests[1:])]
        data["requests"] = {"n": len(requests), "prefill_s": prefill, "decode_s": decode, "between_s": sum(between), "new_prompt_tokens": sum(r["b"] - r["a"] for r in requests)}
        out += ["", "## Requests", "", f"{len(requests)} requests: prefill {prefill:.1f} s for {data['requests']['new_prompt_tokens']:,} new tokens, decode {decode:.1f} s, between requests {sum(between):.1f} s "
                f"(median {1e3 * statistics.median(between) if between else 0:.0f} ms)."]
    return "\n".join(out), data


def kernel_spans(path: str) -> tuple[list[tuple[float, float, str]], tuple[str, ...]]:
    """(start, end, name) in seconds, and the clocks they may be in."""
    if path.endswith(".csv"):
        with open(path, encoding="utf-8", newline="") as f:
            return [(float(r["Start_Timestamp"]) * 1e-9, float(r["End_Timestamp"]) * 1e-9, r["Kernel_Name"]) for r in csv.DictReader(f)], ("boottime_us", "monotonic_us", "realtime_us")
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    tables = {r[0] for r in db.execute("select name from sqlite_master where type='table'")}
    zero = db.execute("select utcEpochNs from TARGET_INFO_SESSION_START_TIME").fetchone()[0] * 1e-9
    got = [(zero + a * 1e-9, zero + b * 1e-9, n) for a, b, n in db.execute("select k.start, k.end, s.value from CUPTI_ACTIVITY_KIND_KERNEL k join StringIds s on s.id = k.shortName")]
    if "CUPTI_ACTIVITY_KIND_MEMCPY" in tables:
        got += [(zero + a * 1e-9, zero + b * 1e-9, f"memcpy kind {k}") for a, b, k in db.execute("select start, end, copyKind from CUPTI_ACTIVITY_KIND_MEMCPY")]
    db.close()
    return got, ("realtime_us",)


def short(name: str) -> str:
    if m := re.match(r"Cijk_\w*?_(MT\d+x\d+x\d+)", name):  # a matrix product of rocBLAS: its name holds 1,000 letters of settings
        return "rocblas_gemm_" + m[1]
    name = re.sub(r"\[clone [^]]*\]|\.kd$", "", name)
    name = re.sub(r"<.*", "", re.sub(r"\(.*", "", name)).strip()
    return re.sub(r"^(void |__device_stub__)", "", name).split("::")[-1].strip() or "?"


def group(name: str) -> str:
    return next((g for g, words in GROUPS if re.search(words, name, re.I)), "other")


def settle(lie: list[tuple[float, float]], frame: list[tuple[float, float]]) -> float:
    """nsys gives the start of its clock less exactly than a window is long: the shift (up to 50 ms) with which the kernels lie best in the steps."""
    blocks: list[list[float]] = []
    for a, b in lie:
        if blocks and a - blocks[-1][1] < 1e-4:
            blocks[-1][1] = b
        elif len(blocks) < 20000:
            blocks.append([a, b])
        else:
            break
    at = 0.0
    for step in (1e-3, 1e-4, 1e-5):
        got = [(inside([(a + at + k * step, b + at + k * step) for a, b in blocks], frame), k) for k in range(*((-50, 51) if step == 1e-3 else (-12, 13)))]
        best = max(g for g, _ in got)
        good = [k for g, k in got if g >= best * 0.99999]
        at += (good[0] + good[-1]) / 2 * step
    return at


def kernels(folder: str, role: str, path: str, top: int) -> tuple[str, dict]:
    got, clocks = load(folder)
    if role not in got:
        sys.exit(f"ncx_profile: no {role} in {folder}, only {', '.join(sorted(got))}")
    if role == "host":
        frames = {"windows": [(c["t"][2] or c["t"][1], c["t"][3]) for c in got["host"]["cycle"]], "drafting and catching up": [x for c in got["host"]["cycle"] for x in ((c["t"][0], c["t"][1]), (c["t"][4], c["t"][5]))]}
    else:
        frames = {"windows": [(w["t"][0], w["t"][1]) for w in got[role]["window"]]}
        for title, far in ("prompt chunks before 64K", False), ("prompt chunks after 64K", True):
            frames[title] = [(w["t"][0], w["t"][1]) for w in got[role]["chunk"] if w["rows"] >= 256 and (w["pos"] >= 65536) == far]
    spans, may = kernel_spans(path)
    everything = union([x for f in frames.values() for x in f] + [(w["t"][0], w["t"][1]) for w in got[role]["chunk"]])
    best = None
    for clock in may:  # the clock under which most of the kernels lie inside this process's own steps
        d = (clocks[role][clock] - clocks[role]["monotonic_us"]) * 1e-6
        lie = union([(a - d, b - d) for a, b, _ in spans])
        share = inside(lie, everything) / max(1e-9, sum(b - a for a, b in lie))
        if best is None or share > best[0]:
            best = (share, clock, d)
    share, clock, d = best
    if len(may) == 1:
        d -= settle(union([(a - d, b - d) for a, b, _ in spans]), everything)
        lie = union([(a - d, b - d) for a, b, _ in spans])
        share = inside(lie, everything) / max(1e-9, sum(b - a for a, b in lie))
    spans = sorted((a - d, b - d, short(n)) for a, b, n in spans)
    starts, out, data = [s[0] for s in spans], [], {"clock": clock, "share_inside": share}
    out += [f"{len(spans):,} kernels; {100 * share:.0f}% of their time lies in the steps of {role} (clock: {clock[:-3]})." + ("" if share > 0.5 or role == "host" else " **That is little: do both files belong to the same run?**")]
    for title, frame in frames.items():
        frame = [f for f in frame if f[1] > f[0]]
        if not frame:
            continue
        n = len(got["host"]["cycle"]) if role == "host" else len(frame)
        whole = sum(b - a for a, b in frame)
        work = small = large = edge = count = 0.0
        by = defaultdict(lambda: [0, 0.0])
        for a, b in frame:
            i = max(0, bisect.bisect_left(starts, a) - 1)
            mine = []
            while i < len(spans) and spans[i][0] < b:
                if spans[i][1] > a:
                    mine.append((max(a, spans[i][0]), min(b, spans[i][1])))
                    by[spans[i][2]][0] += 1
                    by[spans[i][2]][1] += mine[-1][1] - mine[-1][0]
                i += 1
            u = union(mine)
            count += len(mine)
            work += sum(y - x for x, y in u)
            if not u:
                edge += b - a
                continue
            edge += u[0][0] - a + b - u[-1][1]
            for (_, x), (y, _) in zip(u, u[1:]):
                if y - x < 1e-4:
                    small += y - x
                else:
                    large += y - x
        row = {"ms": 1e3 * whole / n, "kernels": count / n, "work": work / whole, "small_gaps": small / whole, "large_gaps": large / whole, "edges": edge / whole}
        data[title] = row
        out += ["", f"## {title[0].upper() + title[1:]}: {row['ms']:.2f} ms, {row['kernels']:.0f} kernels each", "", "| | ms | Share |", "| --- | ---: | ---: |"]
        out += [f"| {k} | {1e3 * v / n:.2f} | {100 * v / whole:.0f}% |" for k, v in (("kernels run", work), ("gaps below 0.1 ms between them", small), ("longer gaps", large), ("before the first and after the last (copies, waiting, processor)", edge))]
        sums = defaultdict(float)
        for k, (_, s) in by.items():
            sums[group(k)] += s
        data[title]["groups_ms"] = {k: 1e3 * v / n for k, v in sums.items()}
        out += ["", "| Kind of work | ms | Share of the kernels |", "| --- | ---: | ---: |"] + [f"| {k} | {1e3 * v / n:.2f} | {100 * v / sum(sums.values()):.0f}% |" for k, v in sorted(sums.items(), key=lambda x: -x[1])]
        out += ["", "| Kernel | Kind | Calls | us each | ms |", "| --- | --- | ---: | ---: | ---: |"]
        out += [f"| `{k}` | {group(k)} | {c / n:.1f} | {1e6 * s / c:.1f} | {1e3 * s / n:.3f} |" for k, (c, s) in sorted(by.items(), key=lambda x: -x[1][1])[:top]]
    return "\n".join(out), data


def report(run: str, top: int) -> tuple[str, dict]:
    run = Path(run)
    text, data = timeline(str(run / "trace"))
    out, data = ["# Timeline", "", text], {"timeline": data}
    found = [(f.name.rsplit("-", 1)[0], next(run.glob(f"amd/**/{f.stem.rsplit('-', 1)[1]}_kernel_trace.csv"), None)) for f in sorted((run / "trace").glob("*-*.csv"))]
    found += [(f.stem.removeprefix("nvidia-"), f) for f in sorted(run.glob("nvidia-stage-*.sqlite"))]
    for role, f in found:
        if f:
            text, data[role] = kernels(str(run / "trace"), role, str(f), top)
            out += ["", f"# Kernels of {role}", "", text]
    return "\n".join(out), data


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="what", required=True)
    t = sub.add_parser("timeline")
    k = sub.add_parser("kernels")
    r = sub.add_parser("report")
    r.add_argument("--top", type=int, default=25)
    for p in t, k, r:
        p.add_argument("folder")
        p.add_argument("--json")
    k.add_argument("role")
    k.add_argument("trace")
    k.add_argument("--top", type=int, default=25)
    a = ap.parse_args()
    text, data = timeline(a.folder) if a.what == "timeline" else report(a.folder, a.top) if a.what == "report" else kernels(a.folder, a.role, a.trace, a.top)
    print(text)
    if a.json:
        Path(a.json).write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
