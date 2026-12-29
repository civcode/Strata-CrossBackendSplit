#!/usr/bin/env python3
"""Compare the cooling of the AMD cards: the same full load on one card after the other, with a report.

    python3 mixed_split/tools/card_cooling.py [--minutes 5] [--rounds 1] [--room 21.5]

The load is ncx's picture encoder (`vision-worker`), which gets the same full-size picture again and again. It needs about 4.5 GiB on
the card and runs beside a loaded model; do not use the model meanwhile. Twice a second it records temperatures, fan, power, clocks and the
driver's throttle reasons of every AMD card. Each card starts cooled down and is also recorded while it cools down again.

Result in out/cooling/<time>/: report.html (charts), report.md (table), samples.jsonl, result.json.

It ends a card's load by itself when the hotspot is 2 C above the card's own limit for 3 seconds, or the memory is at its limit.
Ctrl+C ends it cleanly. Nothing is killed, and no fan or power setting is changed."""
from __future__ import annotations

import argparse
import html
import json
import os
import signal
import socket
import statistics as st
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import system_probe as sp  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
MAGIC, HEAD = 0x4E435831, struct.Struct("<IIiidQ")  # ncx_pictures.inc, struct Frame
W, H = 1204, 1540  # a full page
# amdgpu_smu.h, SMU_THROTTLER_*_BIT
REASONS = {**{b: "power" for b in range(0, 8)}, **{b: "current" for b in range(16, 24)}, **{b: "temperature" for b in range(32, 48)}}
NAMES = {34: "memory", 35: "edge", 36: "hotspot", 38: "voltage regulator", 39: "voltage regulator", 40: "voltage regulator", 41: "voltage regulator", 44: "VR hot", 45: "VR hot", 47: "PROCHOT"}


def throttle(dev: Path) -> list[str] | None:
    """The reasons in the driver's gpu_metrics (format 1.3), None when it cannot be read."""
    try:
        raw = (dev / "gpu_metrics").read_bytes()
    except OSError:
        return None
    if len(raw) < 120 or raw[2] != 1 or raw[3] != 3:
        return None
    bits = struct.unpack_from("<Q", raw, 112)[0]
    if bits == 2**64 - 1:
        return None
    out = {REASONS.get(b, "other") + (f" ({NAMES[b]})" if b in NAMES else "") for b in range(64) if bits >> b & 1}
    return sorted(out)


def limits(dev: Path) -> dict:
    out = {}
    for kind, label in (("hot", "junction"), ("mem", "mem")):
        p = sp.hwmon_labelled(dev, "temp").get(label)
        out[kind] = sp.read_int(Path(str(p).replace("_input", "_crit")), 0.001) if p else None
    return out


def read_all(cards) -> dict:
    out = {}
    for c in cards:
        r = sp.read_amd(c)
        r["why"] = throttle(c[1])
        out[c[0]] = r
    return out


class Load:
    """The encoder on one card, fed from a thread."""

    def __init__(self, exe: str, vision: str, card: str) -> None:
        ours, theirs = socket.socketpair()
        env = {**os.environ, "HSA_ENABLE_SDMA": "0", "HIP_VISIBLE_DEVICES": card, "CUDA_VISIBLE_DEVICES": card}
        self.p = subprocess.Popen(["sh", "-c", f'exec "$0" "$@" 3<&{theirs.fileno()}', exe, "vision-worker", "--vision", vision, "--vision-idle", "60"],
                                  env=env, pass_fds=(theirs.fileno(),), stdin=subprocess.DEVNULL)
        theirs.close()
        self.s, self.done, self.error, self.halt = ours, [], "", threading.Event()
        self.s.settimeout(120)

    def read(self) -> tuple[bool, bytes, float]:
        def exact(n: int) -> bytes:
            out = bytearray()
            while len(out) < n:
                k = self.s.recv(min(n - len(out), 1 << 20))
                if not k:
                    raise OSError("the encoder ended")
                out += k
            return bytes(out)
        magic, failed, _, _, seconds, n = HEAD.unpack(exact(HEAD.size))
        if magic != MAGIC or n > 1 << 28:
            raise OSError("not the reply of an encoder")
        return bool(failed), exact(n), seconds

    def ready(self) -> None:
        failed, why, _ = self.read()
        if failed:
            raise OSError(why.decode(errors="replace"))

    def start(self) -> None:
        self.t = threading.Thread(target=self.feed, daemon=True)
        self.t.start()

    def feed(self) -> None:
        import random
        row = struct.pack(f"<{W}f", *(random.Random(1).uniform(-2, 2) for _ in range(W)))
        picture = b"".join(row[4 * (y % W):] + row[:4 * (y % W)] for y in range(H)) * 3
        try:
            while not self.halt.is_set():
                self.s.sendall(HEAD.pack(MAGIC, 0, H, W, 0.0, len(picture)) + picture)
                failed, out, seconds = self.read()
                if failed:
                    raise OSError(out.decode(errors="replace"))
                self.done.append((time.monotonic(), seconds))
        except OSError as e:
            self.error = str(e)

    def end(self) -> None:
        """The picture at hand is finished, then the closed socket ends the encoder."""
        self.halt.set()
        if hasattr(self, "t"):
            self.t.join(130)
        self.s.close()
        try:
            self.p.wait(30)
        except subprocess.TimeoutExpired:
            print(f"the encoder is still running, PID {self.p.pid}; it was not killed", file=sys.stderr)


def rows_of(run: dict, frm: float) -> list[dict]:
    return [r for r in run["rows"] if frm <= r["t"] <= run["load_s"]]


def summary(run: dict) -> dict:
    short = run["load_s"] < 20  # ended early: every reading counts
    rows, tail = rows_of(run, 0.0 if short else 10.0), rows_of(run, 0.0 if short else max(10.0, run["load_s"] - 60))

    def mean(k, rs=tail):
        v = [r[k] for r in rs if r.get(k) is not None]
        return round(st.fmean(v), 1) if v else None

    def top(k):
        return max((r[k] for r in run["rows"] if r.get(k) is not None), default=None)
    known = [r["why"] for r in rows if r["why"] is not None]
    why = {}
    for w in {x for r in known for x in r}:
        why[w] = round(100 * sum(w in r for r in known) / len(known), 1)
    pics = [s for _, s in run["pictures"]]
    limit, cap = run["limits"]["hot"], run["watt_limit"]
    held = [r for r in rows if any(w.startswith("temperature") for w in r["why"] or []) and ((limit and (r["junction"] or 0) >= limit - 2) or "power" not in r["why"])]
    hot, edge = mean("junction"), mean("temp")
    return {"card": run["card"], "round": run["round"], "load_s": round(run["load_s"]), "ended": run["ended"], "watt": mean("w"), "watt_limit": run["watt_limit"], "hot": hot, "hot_max": top("junction"),
            "hot_limit": run["limits"]["hot"], "edge": edge, "gap": round(hot - edge, 1) if None not in (hot, edge) else None, "memory": mean("mem_temp"), "fan_rpm": mean("fan_rpm"),
            "fan_pct": mean("fan_pct"), "mhz": mean("sclk_mhz"), "mhz_start": mean("sclk_mhz", [r for r in rows if r["t"] < 25]), "db": mean("db"), "why": why if known else None, "slowed": round(100 * len(held) / len(rows), 1) if rows else None, "power_kept": round(100 * mean("w") / cap) if cap and mean("w") else None,
            "s_first": round(st.median(pics[1:4]), 2) if len(pics) > 3 else None, "s_last": round(st.median(pics[-3:]), 2) if len(pics) > 3 else None, "pictures": len(pics)}


def verdict(s: dict) -> str:
    """The driver's flag alone proves nothing: it is set as soon as a regulator acts by 1% (ThrottlingPercentage != 0), on a cool card, too."""
    if s["why"] is None:
        return "the driver names no reasons; compare power, clock and time per picture"
    room = f", {s['hot_limit'] - s['hot_max']:.0f} °C below its limit at the hottest moment" if s["hot_limit"] and s["hot_max"] else ""
    if s["slowed"] and s["slowed"] >= 5:
        return f"slowed down by heat in {s['slowed']:g}% of the time"
    if s["power_kept"] and s["power_kept"] >= 95:
        return f"not slowed down by heat: it kept {s['power_kept']}% of its power limit{room}"
    return f"no slowdown by heat seen{room}"


def flags(s: dict) -> str | None:
    return None if s["why"] is None else ", ".join(f"{k} {v:g}%" for k, v in sorted(s["why"].items())) or "none"


HEADS = [("card", "Card"), ("round", "Round"), ("verdict", "Throttling"), ("watt", "Power, W"), ("watt_limit", "Power limit, W"), ("hot", "Hotspot, °C"), ("hot_max", "Hotspot max, °C"), ("edge", "Edge, °C"),
         ("gap", "Hotspot minus edge, K"), ("memory", "Memory, °C"), ("fan_rpm", "Fan, RPM"), ("fan_pct", "Fan, %"), ("mhz_start", "Clock at the start, MHz"), ("mhz", "Clock at the end, MHz"),
         ("s_first", "Seconds per picture, first"), ("s_last", "Seconds per picture, last"), ("db", "Sound, dB(A)"), ("load_s", "Load, s"), ("ended", "Ended by"), ("flags", "Driver flags, share of the time")]


def table(sums: list[dict]) -> list[list[str]]:
    """One line per value, one column per run."""
    out = []
    for key, name in HEADS:
        vals = [verdict(s) if key == "verdict" else flags(s) if key == "flags" else s.get(key) for s in sums]
        if any(v is not None for v in vals):
            out.append([name] + ["–" if v is None else f"{v:g}" if isinstance(v, float) else str(v) for v in vals])
    return out


PANELS = [("junction", "Hotspot, °C"), ("gap", "Hotspot minus edge, K"), ("fan_rpm", "Fan, RPM"), ("w", "Power, W"), ("sclk_mhz", "Clock, MHz")]
PAGE = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Cooling of the AMD cards</title><style>
:root{color-scheme:light dark;--s:#fff;--p:#f9f9f9;--t:#191919;--u:#666;--g:#e7e7e7;--a:#c2c2c2;--c0:#257de0;--c1:#f47230;--c2:#00b894}
@media(prefers-color-scheme:dark){:root{--s:#191919;--p:#0b0b0b;--t:#efefef;--u:#9c9c9c;--g:#303030;--a:#474747;--c0:#338ced;--c1:#e76624;--c2:#00a888}}
body{font:15px/1.5 system-ui,sans-serif;background:var(--p);color:var(--t);margin:0 auto;max-width:960px;padding:24px 16px}h1{font-size:22px;margin:0 0 4px}h2{font-size:15px;margin:20px 0 2px}
p{margin:4px 0}.u,.k{color:var(--u)}.k span{display:inline-block;width:18px;height:0;border-top:2px solid;vertical-align:middle;margin:0 6px 0 0}.k b{font-weight:400;margin-right:18px}
.box{background:var(--s);border:1px solid var(--g);border-radius:8px;padding:12px;position:relative}svg{display:block;width:100%;height:auto;touch-action:pan-y}text{font:12px system-ui,sans-serif;fill:var(--u)}
.wrap{overflow-x:auto}table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}td,th{text-align:left;padding:5px 10px 5px 0;border-bottom:1px solid var(--g);vertical-align:top}th{font-weight:600}
#tip{position:absolute;pointer-events:none;background:var(--s);border:1px solid var(--a);border-radius:6px;padding:6px 9px;font-size:13px;display:none;white-space:nowrap}@media print{body{background:#fff}#tip{display:none!important}}</style>
<h1>Cooling of the AMD cards</h1><p class="u" id="sub"></p><div id="say"></div>
<h2>Course of the load</h2><p class="k" id="key"></p><div class="box" id="box"><div id="charts"></div><div id="tip"></div></div>
<h2>Values</h2><p class="u">Means of the last minute of load, unless named otherwise.</p><div class="wrap"><table id="tab"></table></div><p class="u" id="foot"></p>
<script>const D=__DATA__;
const $=i=>document.getElementById(i),E=(n,a,p)=>{const e=document.createElementNS('http://www.w3.org/2000/svg',n);for(const k in a)e.setAttribute(k,a[k]);p&&p.append(e);return e};
$('sub').textContent=D.sub;$('foot').textContent=D.foot;D.say.forEach(t=>{const p=document.createElement('p');p.textContent=t;$('say').append(p)});
D.runs.forEach((r,i)=>{const s=document.createElement('span'),b=document.createElement('b');s.style.borderColor=`var(--c${i})`;b.append(s,r.name);$('key').append(b)});
D.table.forEach((r,i)=>{const tr=document.createElement('tr');r.forEach((c,j)=>{const d=document.createElement(i&&j?'td':'th');d.textContent=c;tr.append(d)});$('tab').append(tr)});
const W=900,L=52,R=14,T=24,PH=118,xm=Math.max(...D.runs.map(r=>r.t.at(-1))),x=t=>L+(W-L-R)*t/xm,lines=[];
D.panels.forEach((p,n)=>{const last=n==D.panels.length-1,hh=T+PH+(last?34:10),v=D.runs.flatMap(r=>r[p.key]).filter(a=>a!=null);if(!v.length)return;
 let lo=p.zero?0:Math.min(...v),hi=Math.max(...v,p.limit??-1e9);const st=(d=>{const m=10**Math.floor(Math.log10(d));return[1,2,5,10].map(k=>k*m).find(k=>k>=d)})((hi-lo||1)/3);lo=Math.floor(lo/st)*st;hi=Math.ceil(hi/st)*st;
 const y=a=>T+PH*(1-(a-lo)/(hi-lo)),s=E('svg',{viewBox:`0 0 ${W} ${hh}`,role:'img','aria-label':p.name});E('text',{x:0,y:13,style:'fill:var(--t);font-weight:600'},s).textContent=p.name;
 for(let a=lo;a<=hi+st/9;a+=st){E('line',{x1:L,x2:W-R,y1:y(a),y2:y(a),stroke:a==lo?'var(--a)':'var(--g)'},s);E('text',{x:L-8,y:y(a)+4,'text-anchor':'end'},s).textContent=a.toLocaleString('en')}
 if(p.limit!=null){E('line',{x1:L,x2:W-R,y1:y(p.limit),y2:y(p.limit),stroke:'var(--u)','stroke-width':1.5,'stroke-dasharray':'6 4'},s);E('text',{x:W-R,y:y(p.limit)-5,'text-anchor':'end'},s).textContent='limit '+p.limit}
 if(last){const m=xm>420?120:60;for(let t=0;t<=xm;t+=m)E('text',{x:x(t),y:T+PH+17,'text-anchor':'middle'},s).textContent=t/60+' min'}
 D.runs.forEach((r,i)=>{E('line',{x1:x(r.load),x2:x(r.load),y1:T,y2:T+PH,stroke:'var(--a)'},s);let d='',pen=0;r.t.forEach((t,k)=>{const a=r[p.key][k];if(a==null){pen=0;return}d+=(pen?'L':'M')+x(t).toFixed(1)+' '+y(a).toFixed(1);pen=1});
  E('path',{d,fill:'none',stroke:`var(--c${i})`,'stroke-width':2,'stroke-linejoin':'round','stroke-linecap':'round'},s)});
 if(!n)E('text',{x:x(D.runs[0].load)+5,y:T+11},s).textContent='load ends';
 lines.push(E('line',{y1:T,y2:T+PH,stroke:'var(--u)',visibility:'hidden'},s));$('charts').append(s)});
$('charts').onpointermove=e=>{const b=$('charts').getBoundingClientRect(),t=((e.clientX-b.left)*W/b.width-L)/(W-L-R)*xm;if(t<0||t>xm)return $('charts').onpointerleave();
 lines.forEach(l=>{l.setAttribute('x1',x(t));l.setAttribute('x2',x(t));l.setAttribute('visibility','visible')});const q=$('tip');q.textContent='';const h=document.createElement('div');h.className='u';h.textContent=`${Math.floor(t/60)}:${String(Math.floor(t%60)).padStart(2,'0')} min`;q.append(h);
 D.runs.forEach((r,i)=>{let k=r.t.findIndex(a=>a>=t);if(k<0)k=r.t.length-1;const d=document.createElement('div'),m=document.createElement('span'),b=document.createElement('b');m.style.cssText=`display:inline-block;width:14px;border-top:2px solid var(--c${i});vertical-align:middle;margin-right:6px`;
  b.textContent=[r.junction[k]+' °C',r.fan_rpm[k]+' RPM',r.w[k]+' W',r.sclk_mhz[k]+' MHz'].join(' · ');d.append(m,b,' '+r.name);q.append(d)});
 q.style.display='block';const o=$('box').getBoundingClientRect(),X=e.clientX-o.left;q.style.left=(X>o.width/2?X-q.offsetWidth-14:X+14)+'px';q.style.top=(e.clientY-o.top+14)+'px'};
$('charts').onpointerleave=()=>{lines.forEach(l=>l.setAttribute('visibility','hidden'));$('tip').style.display='none'};
</script></html>"""


def again(out: Path) -> tuple[list[dict], float | None, dict]:
    """The runs of a finished test, from its files."""
    old = json.loads((out / "result.json").read_text())
    rows: dict = {}
    for line in (out / "samples.jsonl").read_text().splitlines():
        r = json.loads(line)
        rows.setdefault((r["round"], r["name"]), []).append(r)
    runs = [{"card": name, "round": rnd, "rows": rs, "limits": {"hot": s["hot_limit"]}, "watt_limit": s["watt_limit"], "ended": s["ended"], "load_s": s["load_s"], "pictures": [],
             "kept": {k: s[k] for k in ("s_first", "s_last", "pictures")}} for ((rnd, name), rs), s in zip(rows.items(), old["runs"])]
    return runs, old["room"], {r["card"]: s["card"] for r, s in zip(runs, old["runs"])}


def write(out: Path, runs: list[dict], room: float | None, names: dict) -> list[dict]:
    sums = [{**summary(r), **r.get("kept", {})} for r in runs]
    for s in sums:
        s["card"] = names[s["card"]]
    (out / "result.json").write_text(json.dumps({"room": room, "runs": sums}, indent=2) + "\n")
    head = ["", *(f"{s['card']}" + (f", round {s['round']}" if max(x["round"] for x in runs) > 1 else "") for s in sums)]
    body = [r for r in table(sums) if r[0] not in ("Card", "Round")]
    when = time.strftime("%Y-%m-%d %H:%M", time.localtime((out / "samples.jsonl").stat().st_mtime if (out / "samples.jsonl").exists() else None))
    sub = f"{when}. The same picture encoder on one card after the other, {round(runs[0]['load_s'])} s each." + (f" Room: {room:g} °C." if room is not None else "")
    say = [f"{s['card']}: {verdict(s)}." for s in sums]
    foot = "A large hotspot-minus-edge gap at the same power speaks for poor contact between chip and cooler; hotspot and edge both high speak for too little air. A driver flag only says that a regulator is active, from 1% on; the verdict therefore goes by power, hotspot and the card's limit."
    md = [f"# Cooling of the AMD cards\n\n{sub}\n", *(f"- {x}" for x in say), "", "Means of the last minute of load, unless named otherwise.\n", "| " + " | ".join(head) + " |", "|" + " --- |" * len(head)]
    md += ["| " + " | ".join(r) + " |" for r in body]
    (out / "report.md").write_text("\n".join([*md, "", foot, ""]), encoding="utf-8")
    first = [r for r in runs if r["round"] == 1]
    drawn = []
    for r in first:
        d = {"name": names[r["card"]], "load": r["load_s"], "t": [round(x["t"], 1) for x in r["rows"]]}
        for k, _ in PANELS:
            d[k] = [(round(x["junction"] - x["temp"], 1) if None not in (x["junction"], x["temp"]) else None) if k == "gap" else (round(x[k]) if x.get(k) is not None else None) for x in r["rows"]]
        drawn.append(d)
    top = {"junction": runs[0]["limits"]["hot"], "w": runs[0]["watt_limit"] if len({r["watt_limit"] for r in runs}) == 1 else None}
    data = {"sub": sub, "say": say, "foot": foot, "runs": drawn, "table": [head, *body], "panels": [{"key": k, "name": n, "zero": k != "junction", "limit": top.get(k)} for k, n in PANELS]}
    (out / "report.html").write_text(PAGE.replace("__DATA__", json.dumps(data).replace("</", "<\\/")), encoding="utf-8")
    return sums


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cards", default="0,1", help="the cards' numbers in ROCm, in the order of the first round")
    ap.add_argument("--minutes", type=float, default=5)
    ap.add_argument("--rounds", type=int, default=1, help="2: the second round in reverse order, against the influence of the order")
    ap.add_argument("--room", type=float, help="room temperature in C, for the report")
    ap.add_argument("--exe", default=str(ROOT / "build-ncx-hip-pictures" / "strata-nemochonk"))
    ap.add_argument("--vision", default="~/data/models/nemochonk/NemoChonk-Nano-95B-A7B-Vision.strata")
    ap.add_argument("--cool-below", type=float, default=45, help="hotspot of all cards before a load starts")
    ap.add_argument("--cool-minutes", type=float, default=2, help="how long the cooling down is recorded")
    ap.add_argument("--out")
    ap.add_argument("--sys", default="/sys", help=argparse.SUPPRESS)
    ap.add_argument("--again", metavar="FOLDER", help="no test: write the report of a finished one anew")
    a = ap.parse_args()
    if a.again:
        out = Path(a.again)
        for s in write(out, *again(out)):
            print(f"{s['card']}: {verdict(s)}")
        print(f"report: {out / 'report.html'}")
        return 0
    vision, order = str(Path(a.vision).expanduser()), a.cards.split(",")
    for f in (a.exe, vision):
        if not Path(f).is_file():
            sys.exit(f"not there: {f}")
    cards = sp.amd_cards(Path(a.sys))
    if len(cards) < len(order):
        sys.exit(f"{len(cards)} AMD cards found, {len(order)} asked for")
    out = Path(a.out) if a.out else ROOT / "out" / "cooling" / time.strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True, exist_ok=True)
    asked = threading.Event()
    for s in (signal.SIGINT, signal.SIGTERM):
        signal.signal(s, lambda *_: asked.set())
    sound = sp.Sound()
    sound.start()
    runs, names = [], {}
    log = open(out / "samples.jsonl", "w", encoding="utf-8")
    try:
        for rnd, card in [(n + 1, c) for n in range(a.rounds) for c in (order if n % 2 == 0 else order[::-1])]:
            until, said = time.monotonic() + 600, False
            while not asked.is_set() and any((r["junction"] or 0) > a.cool_below for r in read_all(cards).values()):
                if not said:
                    print(f"waiting until every hotspot is below {a.cool_below:g} C", flush=True)
                    said = True
                if time.monotonic() > until:
                    print("still warmer after 10 minutes; going on", flush=True)
                    break
                asked.wait(2)
            if asked.is_set():
                break
            before = read_all(cards)
            load = Load(a.exe, vision, card)
            run = None
            try:
                load.ready()
                now = read_all(cards)
                name = max(now, key=lambda n: (now[n]["vram_mib"] or 0) - (before[n]["vram_mib"] or 0))
                if (now[name]["vram_mib"] or 0) - (before[name]["vram_mib"] or 0) < 500:
                    raise OSError("no card's memory use grew: which card is it?")
                dev = next(c[1] for c in cards if c[0] == name)
                names[name] = f"R9700 {int(card) + 1} ({name.split(':', 2)[2]})"
                lim = limits(dev)
                run = {"card": name, "round": rnd, "rows": [], "limits": lim, "watt_limit": now[name]["w_cap"], "ended": "time", "load_s": 0.0}
                print(f"round {rnd}: {names[name]}, {a.minutes:g} minutes", flush=True)
                load.start()
                t0, hot_since, shown = time.monotonic(), None, 0.0

                def sample() -> dict:
                    r = {"t": round(time.monotonic() - t0, 2), **read_all(cards)[name], "db": (sound.latest() or {}).get("db")}
                    run["rows"].append(r)
                    log.write(json.dumps({"round": rnd, **r}) + "\n")
                    return r
                while (t := time.monotonic() - t0) < a.minutes * 60:
                    r = sample()
                    hot, mem = r["junction"] or 0, r["mem_temp"] or 0
                    hot_since = (hot_since or t) if lim["hot"] and hot >= lim["hot"] + 2 else None
                    stop = "Ctrl+C" if asked.is_set() else f"error: {load.error}" if load.error else "hotspot limit" if hot_since is not None and t - hot_since >= 3 else "memory limit" if lim["mem"] and mem >= lim["mem"] else ""
                    if stop:
                        run["ended"] = stop
                        break
                    if t - shown >= 15:
                        shown = t
                        print(f"  {t:4.0f} s  hotspot {hot:.0f}  edge {r['temp'] or 0:.0f}  memory {mem:.0f} C  fan {r['fan_rpm'] or 0:.0f} RPM  {r['w'] or 0:.0f} W  {r['sclk_mhz'] or 0:.0f} MHz  {', '.join(r['why'] or []) or '-'}", flush=True)
                    asked.wait(0.5)
                run["load_s"] = time.monotonic() - t0
            except OSError as e:
                print(f"card {card}: {e}", file=sys.stderr)
            finally:
                ending = threading.Thread(target=load.end)
                ending.start()
            if run and run["rows"]:
                run["pictures"] = load.done
                runs.append(run)
                while time.monotonic() - t0 - run["load_s"] < a.cool_minutes * 60 and not asked.is_set():
                    sample()
                    asked.wait(1)
            ending.join()
            if asked.is_set():
                break
    finally:
        sound.stop()
        log.close()
    if not runs:
        return 1
    for s in write(out, runs, a.room, names):
        print(f"{s['card']}: {verdict(s)}")
    print(f"report: {out / 'report.html'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
