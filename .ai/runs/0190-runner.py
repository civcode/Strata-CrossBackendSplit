#!/usr/bin/env python3
"""Report 0190: its runs.  Each is one process with its own checks (report 0164's runner), on the engines built for this handoff.

    0190-runner.py configs HIP CUDA    checks report 0174's configurations and the engines, writes configs/ and prints the plan; exit 3: not as expected
    0190-runner.py series              every run that is not done, in the order of PLAN
    0190-runner.py run NAME            one run
    0190-runner.py tables              the tables of the runs that are done

probe-SETUP: 0190-probe.py, all ratios on one server.  SETUP-off, SETUP-on: a replay of the first live C++ session (report 0183, live-1), as today and with the ratio
that setup's probe chose; where the probe chose "as today" there is nothing to replay and both are left out.  A series stops at the first run that fails or whose
after-run check is not normal.  To stop after the current run: touch out/handoff-0190/stop"""
import copy, json, os, re, runpy, subprocess, sys, time
from pathlib import Path
here = Path(__file__).resolve()
R = here.parents[2]
O = R / 'out/handoff-0190'
RATIO = O / 'ratio'
SRC = {s: R / f'out/handoff-0174/configs/b-late-{s}.json' for s in ('12', '11-32', '11-16')}
PLAN = ['probe-12', 'probe-11-32', 'probe-11-16', '12-off', '12-on', '11-32-off', '11-32-on']
sys.path[:0] = [str(R / 'mixed_split/tools'), str(R / 'serve')]
old = runpy.run_path(str(here.with_name('0189-configs.py')), run_name='configs')
probe = runpy.run_path(str(here.with_name('0190-probe.py')), run_name='probe')
folder = lambda name: O / f'replay-{name}'
answers = lambda setup: folder(f'probe-{setup}') / f'results/probe-{setup}/probe.json'

def choice(setup):
    return probe['choose'](json.loads(answers(setup).read_text()))[0]

def done(name):
    p = folder(name) / 'summary.md'
    s = p.read_text() if p.is_file() else ''
    return f'| {name} | 0 |' in s and '| normal |' in s

def configs(exe):
    exe = [Path(x).resolve() for x in exe]
    for x in exe:
        if not x.is_file(): raise SystemExit(f'no engine {x}')
    (O / 'configs').mkdir(parents=True, exist_ok=True)
    RATIO.write_text('0\n')
    ref = [R / 'out/handoff-0176/clone/engine/strata', R / 'out/handoff-0176/clone/engine-front/strata']
    dirs = json.loads(SRC['12'].read_text()).get('lib_dirs') or []
    for card, a, b in zip(('HIP', 'CUDA'), ref, exe):
        x, y = old['libraries'](a, dirs), old['libraries'](b, dirs)
        print(f'{card} engine:', 'the same library files as report 0176\'s' if x == y else 'NOT the same library files as report 0176\'s')
        if x != y: sys.exit(3)
    for setup, src in SRC.items():
        c = json.loads(src.read_text())
        if bad := old['wrong'](setup, c):
            print(f'{setup} is not the tested configuration:', ', '.join(bad)); sys.exit(3)
        for name in (f'probe-{setup}', f'{setup}-off', f'{setup}-on'):
            if name not in PLAN: continue
            d = copy.deepcopy(c)
            a, e = d['args'], d['env']
            d['exe'] = str(exe[0]); a[old['host'](a, '--front-exe') + 1] = str(exe[1])
            for k in ('STRATA_MIXED_CKPT_AHEAD', 'STRATA_SPLIT_TIMING', 'STRATA_MIXED_PF_PLAN'): e.pop(k, None)
            if name.startswith('probe'):
                e['STRATA_MIXED_PF_PLAN'] = f'@{RATIO}'
                i = old['host'](a, '--conversation-cache-mib')      # nothing but the 50K tokens may be reused
                if i is not None: a[i + 1] = '0'
                else: a[old['host'](a, '--front-exe'):old['host'](a, '--front-exe')] = ['--conversation-cache-mib', '0']
            d['cwd'] = str(O / 'run-state' / name); d['log'] = str(O / 'run-state' / name / 'engine.log')
            (O / f'configs/{name}.json').write_text(json.dumps(d, indent=2) + '\n')
    print('plan:', ' '.join(PLAN))

def recording():
    (f,) = (R / 'out/handoff-0183/recordings/live-1').glob('session-*.jsonl')
    return f

def one(name):
    import bench_set, cache_drop
    path = O / f'configs/{name}.json'
    c = json.loads(path.read_text())
    if name.endswith('-on'):
        c['env']['STRATA_MIXED_PF_PLAN'] = str(choice(name[:-3]))
        path.write_text(json.dumps(c, indent=2) + '\n')
    a = c['args']
    cache_drop.drop(sorted({str(Path(a[i + 1]).parent if k != '--pack' else a[i + 1]) for i, k in enumerate(a[:-1]) if k in ('--native', '--ple-gguf', '--pack')}))
    os.environ.update(HANDOFF='handoff-0190', RECORDING=str(recording()), REPLAY_ARGS='--as-live --length own --sampling recorded')
    if name.startswith('probe'):
        client = [bench_set.python(), str(here.with_name('0190-probe.py')), '--url', '{url}', '--ratio-file', str(RATIO), *([] if name == 'probe-12' else ['--large'])]
        bench_set.replay = lambda n, cfg, args, res, sdma_on=False: bench_set.served(n, cfg, res, sdma_on, client + ['--out', str(res)])
    sys.argv = [sys.argv[0], 'replay', name]
    runpy.run_path(str(here.with_name('0164-runner.py')), run_name='__main__')

def series():
    recording()
    for name in PLAN:
        if (O / 'stop').exists(): print('stop: found the file; nothing more is started', flush=True); return
        if done(name): print(f'{name}: done, skipped', flush=True); continue
        if folder(name).is_dir(): print(f'{name}: failed before; look at its summary.md', flush=True); sys.exit(1)
        if not name.startswith('probe') and choice(name.rsplit('-', 1)[0]) == 0:
            print(f'{name}: left out, the probe chose "as today"', flush=True); continue
        t = time.time()
        rc = subprocess.run([sys.executable, str(here), 'run', name], cwd=R).returncode
        ok = rc == 0 and done(name)
        print(f"{time.strftime('%H:%M')} {name}: exit {rc}, {'done' if ok else 'NOT DONE'}, {(time.time() - t) / 60:.1f} min", flush=True)
        if not ok: sys.exit(1)
    print('all done', flush=True)

def watts(name, spans):
    """[(seconds, joules, {card: joules}, {card: busy % x seconds})] of each span (from, to), the cards in use and the CPU package, from the run's system probe.
    A sample covers the dt before its time; the cards' firmware averages over about a second, so a short span takes some of its neighbours' power."""
    import system_probe as sp
    (f,) = folder(name).glob('system-*.jsonl')
    rows, vram = [r for r in sp.load(f)[1] if r.get('cpu_w') is not None and r.get('dt')], {}
    for r in rows:
        for g in r['gpu']: vram[g['name']] = max(vram.get(g['name'], 0), g.get('vram_mib') or 0)
    out = []
    for a, b in spans:
        sec, j, busy = 0.0, {}, {}
        for r in rows:
            d = min(b, r['t']) - max(a, r['t'] - r['dt'])
            if d <= 0: continue
            sec += d; j['CPU'] = j.get('CPU', 0) + r['cpu_w'] * d
            for g in r['gpu']:
                if vram[g['name']] < sp.IN_USE_MIB: continue
                j[g['name']] = j.get(g['name'], 0) + (g.get('w') or 0) * d
                busy[g['name']] = busy.get(g['name'], 0) + (g.get('busy') or 0) * d
        out.append((sec, sum(j.values()), j, busy))
    return out

def probe_power(name):
    """One block = one ratio's requests of one round: the same texts and questions for every ratio."""
    import statistics as S
    rows = [r for r in json.loads(answers(name[6:]).read_text()) if r['round'] > 0]
    if not all('t0' in r for r in rows): print('\npower: the probe did not note its times'); return
    print('\n| power, median (range) of four blocks with the same texts | block, s | W, all | J | ' + 'W by card (busy %) |\n|---|---:|---:|---:|---|')
    for q in probe['RATIOS']:
        block = {}
        for r in rows:
            if r['ratio'] == q: block.setdefault(r['round'], []).append(r)
        v = watts(name, [(min(r['t0'] for r in b), max(r['t1'] for r in b)) for b in block.values()])
        cell = lambda x, d=0: f'{S.median(x):,.{d}f} ({min(x):,.{d}f}-{max(x):,.{d}f})'
        cards = '; '.join(f"{c} {S.median([j[c] / s for s, _, j, _ in v]):.0f}" + (f" ({S.median([b[c] / s for s, _, _, b in v]):.0f}%)" if c != 'CPU' else '') for c in sorted(v[0][2]))
        print(f"| {'as today' if q == 0 else f'ratio {q}'} | {cell([x[0] for x in v], 1)} | {cell([x[1] / x[0] for x in v])} | {cell([x[1] for x in v])} | {cards} |")

def tables():
    import phase_tps, statistics as S
    log = lambda n: ''.join(p.read_text(errors='replace') for p in (folder(n) / f'run-state/{n}/engine.log', folder(n) / f'results/{n}-server.log') if p.is_file())
    for setup in SRC:
        if done(f'probe-{setup}'):
            print(f'\n## {setup}: new tokens behind 50K, median (range) of four\n')
            probe['show'](answers(setup))
            cut = sorted({(int(q), int(c)) for _, c, q in re.findall(r'mixed split: (\d+) prompt tokens in (\d+)-token chunks \(STRATA_MIXED_PF_PLAN (\d+)\)', log(f'probe-{setup}'))})
            print('chunks used:', '; '.join(f"ratio {q}: {', '.join(str(c) for r, c in cut if r == q)}" for q in sorted({q for q, _ in cut})) or 'none')
            probe_power(f'probe-{setup}')
    rows, reads, power = [], [], []
    for name in PLAN[3:]:
        q = folder(name) / f'results/{name}/replay'
        if not done(name) or not (q / 'requests.jsonl').is_file(): continue
        r = [x for x in map(json.loads, open(q / 'requests.jsonl')) if x.get('prompt_ms') is not None]
        p = phase_tps.stats_of(phase_tps.load_samples(q / 'phase_samples.jsonl')).as_dict()
        ph = lambda k: f"{(p.get(k) or {}).get('tps') or 0:.1f}"
        n, ms = sum(x['prompt_n'] or 0 for x in r), sum(x['prompt_ms'] for x in r)
        t = log(name)
        pause = [int(x) for x in re.findall(r'paused the GPU for (\d+) ms', t)]
        rows.append([name, f"{n / ms * 1000:,.0f}", f'{ms / 1000:.1f}', f'{n:,}', ph('thinking'), ph('writing tool calls'), len(re.findall('STRATA_MIXED_PF_PLAN', t)),
                     sum(x.get('prompt_matches') is False for x in r), f'{len(pause)} / {sum(pause) / 1000:.1f} s', len(re.findall('(?i)non-finite|window never finished|link error', t))])
        band = lambda a, b: [x['prompt_ms'] / 1000 for x in r if a <= (x['prompt_n'] or 0) < b]
        pair = name[:-3] + 'on' if name.endswith('-off') else name[:-2] + 'off'
        twin = folder(pair) / f'results/{pair}/replay/requests.jsonl'
        other = {x['n']: x.get('prompt_n') for x in map(json.loads, open(twin))} if twin.is_file() else None      # only what both runs read alike
        long = [x for x in r if (x['prompt_n'] or 0) >= 1000 and x.get('t_start') and (other is None or other.get(x['n']) == x['prompt_n'])]
        v = watts(name, [(x['t_start'], x['t_start'] + x['prompt_ms'] / 1000) for x in long])
        s, k = sum(x[0] for x in v), sum(x['prompt_n'] for x in long)
        if s: power.append([name, len(v), f'{s:.1f}', f'{sum(x[1] for x in v) / s:.0f}', f'{sum(x[1] for x in v) / k * 1000:.0f}',
                            '; '.join(f'{c} {sum(x[2].get(c, 0) for x in v) / s:.0f}' + (f' ({sum(x[3].get(c, 0) for x in v) / s:.0f}%)' if c != 'CPU' else '') for c in sorted(v[0][2]))])
        reads.append([name, *(f'{len(v)}: {sum(v):.1f} s, median {S.median(v):.2f}' if v else '-' for v in (band(0, 1000), band(1000, 4000), band(4000, 10 ** 9)))])
    table = lambda head, body: print('\n| ' + ' | '.join(head) + ' |\n|---|' + '---:|' * (len(head) - 1) + ''.join('\n| ' + ' | '.join(map(str, b)) + ' |' for b in body))
    if rows:
        print('\n## Replays of the first live C++ session')
        table(['run', 'Prompts, average of all, tok/s', 'reading, s', 'new tokens', 'thinking, tok/s', 'tool calls, tok/s', 'planned reads', 'prompt mismatches', 'pauses', 'errors in the log'], rows)
        table(['reads by new tokens', 'under 1,000', '1,000 to 4,000', '4,000 and more'], reads)
        table(['power while reading 1,000 new tokens and more, requests alike in both runs', 'reads', 's', 'W, all', 'J per 1,000 new tokens', 'W by card (busy %)'], power)

if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) == 3 and a[0] == 'configs': configs(a[1:])
    elif a == ['series']: series()
    elif len(a) == 2 and a[0] == 'run' and a[1] in PLAN: one(a[1])
    elif a == ['tables']: tables()
    else: raise SystemExit(__doc__)
