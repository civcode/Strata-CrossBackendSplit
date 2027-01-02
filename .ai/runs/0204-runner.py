#!/usr/bin/env python3
"""Report 0204: the output that is not finite (report 0203), before and after the change of the copy from RAM to the AMD cards.  Q2_0 on 1+2, 0203-runner.py's two agents.

    0204-runner.py prepare HIP      checks the new HIP engine and report 0203's configuration, writes one folder per run; exit 3: not as expected
    0204-runner.py series           the runs of PLAN in their order; what is done is skipped
    0204-runner.py run NAME         one of them
    0204-runner.py tables           the tables

One engine for all runs; only the environment differs:
  old-*    STRATA_MIXED_PINNED_RESTORE=0 (the copy as before)   STRATA_MIXED_SWAP_CHECK=1
  new-1,2  the new copy                                         STRATA_MIXED_SWAP_CHECK=1
  new-3,4  the new copy                                         no check: as it would be used
The check compares the K/V of both R9700s with the copy in RAM, byte by byte, after every park and every restore.
Nothing is stopped, repeated or added because of a result.  To stop after the current run: touch out/handoff-0204/stop"""
import importlib.util, json, os, re, statistics as S, subprocess, sys, time
from math import comb
from pathlib import Path
here = Path(__file__).resolve()
R = here.parents[2]
O, OLD = R / 'out/handoff-0204', R / 'out/handoff-0203'
spec = importlib.util.spec_from_file_location('r3', here.with_name('0203-runner.py')); r = importlib.util.module_from_spec(spec); spec.loader.exec_module(r)
b, m = r.b, r.m
CHECK, DIRECT = {'STRATA_MIXED_SWAP_CHECK': '1'}, {'STRATA_MIXED_PINNED_RESTORE': '0'}
PLAN = {'old-1': {**DIRECT, **CHECK}, 'new-1': CHECK, 'old-2': {**DIRECT, **CHECK}, 'new-2': CHECK, 'new-3': {}, 'new-4': {}}

KEPT = ('old-2',)      # all its requests are done; the after-run check then found page faults of an R9700 and the series ended. Its results count, it is not run again

def into(folder):
    r.O = b.O = m.O = folder; b.S = folder / 'sessions'

def prepare(hip):
    hip, src = Path(hip).resolve(), OLD / 'configs/switch.json'
    for x in (hip, src):
        if not x.is_file(): m.stop(f'missing: {x.name}')
    for word in (b'STRATA_MIXED_SWAP_CHECK', b'STRATA_MIXED_PINNED_RESTORE', b'swap check (%s)'):
        if word not in hip.read_bytes(): m.stop(f'this engine does not have {word.decode()}')
    base = json.loads(src.read_text())
    bad = [k for k in ('STRATA_MIXED_SWAP_CHECK', 'STRATA_MIXED_PINNED_RESTORE') if k in base['env']]
    if base['env'].get('HSA_ENABLE_SDMA') != '0' or base.get('layer_split') != '32' or 'q2_0' not in base.get('model_name', ''): bad.append('env, layer_split or model')
    if not Path(base['exe']).is_file() or not Path(base['args'][base['args'].index('--front-exe') + 1]).is_file(): bad.append('an engine of report 0198')
    if bad: m.stop("report 0203's configuration is not the expected one: " + ', '.join(bad))
    for name, env in PLAN.items():
        d = O / name; (d / 'configs').mkdir(parents=True, exist_ok=True)
        c = json.loads(json.dumps(base)); c['exe'] = str(hip); c['env'].update(env)
        c['cwd'], c['log'] = str(d / 'run-state/switch'), str(d / 'run-state/switch/engine.log')
        (d / 'configs/switch.json').write_text(json.dumps(c, indent=2) + '\n')
        print(f'{name}: ' + (' '.join(f'{k}={v}' for k, v in env.items()) or 'as it would be used'))

done = lambda name: (O / name / 'sessions/switch.done').is_file() or (name in KEPT and (O / name / 'sessions/switch.json').is_file())

def series():
    if any(not (O / n / 'configs/switch.json').is_file() for n in PLAN): raise SystemExit('run `prepare` first')
    for name in PLAN:
        if (O / 'stop').exists(): print('stop: found the file; nothing more is started', flush=True); return
        if done(name): print(f'{name}: done, skipped', flush=True); continue
        if (O / name / 'sessions/switch.txt').exists(): print(f'{name}: failed before; look at its results', flush=True); sys.exit(1)
        t = time.time()
        rc = subprocess.run([sys.executable, str(here), 'run', name], cwd=R).returncode
        ok = rc == 0 and done(name)
        print(f"{time.strftime('%H:%M')} {name}: exit {rc}, {'done' if ok else 'NOT DONE'}, {(time.time() - t) / 60:.1f} min", flush=True)
        if not ok: sys.exit(1)
    print('all done', flush=True)

SWAP = re.compile(r'swap check \((parked|restored)\): (AMD|NVIDIA) card (\d+), (\d+) tokens, (\d+) MiB compared: (\d+) bytes differ, (\d+) values not finite(.*)')
def facts(name):
    into(O / name)
    log = m.read(O / name / 'run-state/switch/engine.log'); turns = json.loads((O / name / 'sessions/switch.json').read_text())['turns']
    ev, back = r.events('switch')
    asked = [x for x in turns if 'right' in x]
    checks = [(w, maker, int(c), int(n), int(mib), int(d), int(nf), rest) for w, maker, c, n, mib, d, nf, rest in SWAP.findall(log) if maker == 'AMD']
    ms = [(int(n), float(t)) for n, t in re.findall(r'conversation cache: restored (\d+) tokens \([^)]*\) in ([\d.]+) ms', log)]
    pauses = [int(x) for x in re.findall(r'paused the GPU for (\d+) ms', log)]
    return dict(events=ev, restores=len(back), requests=len(turns), failed=sum('error' in x for x in turns), wrong=sum(not x['right'] for x in asked), asked=len(asked), checks=checks,
                per100k=S.median(t / n * 1e5 for n, t in ms) if ms else None, turns=turns, pauses=pauses,
                kv=[l.split('): ', 1)[-1] for l in log.splitlines() if 'finite check (event)' in l and 'K/V in VRAM' in l])

def tables():
    F = {n: facts(n) for n in PLAN if done(n)}
    if not F: raise SystemExit('nothing is done')
    print('## The runs\n\n| Run | Copy to the card | **Events (#879)** | Requests / restores | **Swaps checked on the R9700s: with a difference** | Bytes that differ | Wrong answers | Failed requests | Driver pauses |\n|---|---|---:|---:|---:|---:|---:|---:|---:|')
    for n, f in F.items():
        bad = [c for c in f['checks'] if c[5] or c[6]]
        say = f"{len(f['checks']):,}: **{len(bad)}** | {sum(c[5] for c in f['checks']):,}" if f['checks'] else 'no check | -'
        print(f"| {n}{' (page faults in the after-run check)' if n in KEPT and not (O / n / 'sessions/switch.done').is_file() else ''} | {'direct, as before' if n.startswith('old') else 'page-locked buffers'} | **{len(f['events'])}** | {f['requests']} / {f['restores']} | {say} | {f['wrong']} of {f['asked']} | {f['failed']} | {len(f['pauses'])}, {sum(f['pauses']) / 1000:.1f} s |")
    for way in ('old', 'new'):
        g = [f for n, f in F.items() if n.startswith(way)]
        if g: print(f"| **{way}, all** | | **{sum(len(f['events']) for f in g)}** | {sum(f['requests'] for f in g):,} / {sum(f['restores'] for f in g):,} | {sum(len(f['checks']) for f in g):,}: **{sum(bool(c[5] or c[6]) for f in g for c in f['checks'])}** | {sum(c[5] for f in g for c in f['checks']):,} | {sum(f['wrong'] for f in g)} of {sum(f['asked'] for f in g)} | {sum(f['failed'] for f in g)} | |")
    o, w = ([f for n, f in F.items() if n.startswith(x)] for x in ('old', 'new'))
    if o and w:
        def fisher(a, n, c, k):           # one-sided: this few or fewer in the second group, if both had the same rate
            t = a + c
            return sum(comb(k, i) * comb(n, t - i) for i in range(0, c + 1) if 0 <= t - i <= n) / comb(n + k, t)
        print(f"\nBy chance alone, if the change did nothing: events {100 * fisher(sum(len(f['events']) for f in o), sum(f['restores'] for f in o), sum(len(f['events']) for f in w), sum(f['restores'] for f in w)):.2g}%, "
              f"wrong answers {100 * fisher(sum(f['wrong'] for f in o), sum(f['asked'] for f in o), sum(f['wrong'] for f in w), sum(f['asked'] for f in w)):.2g}%.")
    print('\n## The swaps with a difference\n')
    rows = [f'| {n} | {c[0]} | {c[2]} | {c[3]:,} | {c[5]:,} | {c[6]:,} | {c[7].strip("; ")} |' for n, f in F.items() for c in f['checks'] if c[5] or c[6]]
    print('\n'.join(['| Run | When | R9700 | Tokens | Bytes | Not finite | Where |', '|---|---|---:|---:|---:|---:|---|', *rows[:60]]) if rows else 'None.')
    if len(rows) > 60: print(f'\n... and {len(rows) - 60} more.')
    print('\n## The events\n')
    for n, f in F.items():
        for w, pos, last in f['events']: print(f'- {n}: in a {w} window at position {pos:,}; the last restore before it: {last}')
        for l in f['kv']:
            if ': 0 values not finite' not in l: print(f'  - {l}')
    if not any(f['events'] for f in F.values()): print('None.')
    print('\n## What the change costs\n\n| Run | Restore, ms per 100,000 tokens, median | ' + ' | '.join(f'{k}: seconds with waiting, median' for k in ('on', 'agent', 'back')) + ' |\n|---|---:|---:|---:|---:|')
    for n, f in F.items():
        mid = lambda k: S.median([x['s'] for x in f['turns'] if x['kind'] == k and 'error' not in x] or [0])
        print(f"| {n} | {f['per100k'] or 0:.0f}{' (with the check)' if f['checks'] else ''} | " + ' | '.join(f'{mid(k):.1f}' for k in ('on', 'agent', 'back')) + ' |')

def run(name):
    into(O / name)
    return r.switch()

if __name__ == '__main__':
    venv = R / '.venv/bin/python'                        # as in 0199-runner.py
    if sys.argv[1:2] in (['series'], ['run']) and sys.prefix == sys.base_prefix and venv.is_file(): os.execv(str(venv), [str(venv), str(here), *sys.argv[1:]])
    a = sys.argv[1:]
    if a[:1] == ['prepare'] and len(a) == 2: prepare(a[1])
    elif a == ['series']: series()
    elif a[:1] == ['run'] and len(a) == 2 and a[1] in PLAN: sys.exit(run(a[1]))
    elif a == ['tables']: tables()
    else: raise SystemExit(__doc__)
