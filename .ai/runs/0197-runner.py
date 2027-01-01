#!/usr/bin/env python3
"""Report 0197: windows of up to 8 tokens for copied text (--spec 8) against 5 (--spec 5, as setup writes it) on 1+2 (c3df14-32).  Ten runs, fixed in advance.
The drafter's own windows stay at 2 tokens (--mtp-max-t 2) in both; only text copied from the conversation can use the longer ones.

    0197-runner.py configs             checks report 0196's configuration of 1+2 and writes configs/; exit 3: not as expected
    0197-runner.py series              an idle minute (no model loaded), then the runs of PLAN that are not done, in that order
    0197-runner.py run NAME            one run
    0197-runner.py tables              the tables

  copy-5-1 ... copy-5-2      0197-copy.py: a file printed again with a small change, three files, and one text with nothing to copy
  replay-5-1 ... replay-8-3  a replay of session-0156b from its start, 54 requests, as in reports 0192 to 0196

A series stops at the first run that fails or whose after-run check is not normal.  To stop after the current run: touch out/handoff-0197/stop
The rule, fixed before the runs: 8 is recommended only if the tool calls of the replays are more than 3% faster with it and all its runs are above all runs with 5,
thinking is not more than 3% slower, J/tok is at most 2% higher, and there are no new errors."""
import copy, importlib.util, json, os, re, runpy, statistics as S, subprocess, sys, time
from pathlib import Path
here = Path(__file__).resolve()
R = here.parents[2]
O = R / 'out/handoff-0197'
def load(name):
    s = importlib.util.spec_from_file_location('m' + name.replace('-', '_'), here.with_name(name + '.py')); x = importlib.util.module_from_spec(s); s.loader.exec_module(x)
    return x
r96 = load('0196-runner')
m = r96.m
r96.O = m.O = O                                          # their folders, checks and values, for this handoff's runs
SRC = R / 'out/handoff-0196/configs/off-1.json'
COPY = ('copy-5-1', 'copy-8-1', 'copy-8-2', 'copy-5-2')
REPLAYS = ('replay-5-1', 'replay-8-1', 'replay-8-2', 'replay-5-2', 'replay-5-3', 'replay-8-3')
PLAN = COPY + REPLAYS
length = lambda name: name.split('-')[1]

def configs():
    import after_run
    c89, options = load('0189-configs'), load('0175-configs').options
    for x in (SRC, r96.CUDA, m.REC):
        if not x.is_file(): m.stop(f'missing: {x.name} ({x.parent.name})')
    c = json.loads(SRC.read_text())
    a, e, o = c['args'], c['env'], options(c['args'])
    bad = c89.wrong('12', c) + [f'{k}: {o.get(k)}, expected {v}' for k, v in {'--spec': '5', '--mtp-max-t': '2', 'front:--spec': None}.items() if o.get(k) != v]
    bad += [f'{k}: {o.get(k)}' for k, ok in {'--lookup-max-t': (None, '0', '5'), '--suffix-draft': (None, '3')}.items() if o.get(k) not in ok]      # else 5 is not the limit
    bad += [f'{k} is set' for k in (r96.KEY, 'STRATA_PIPELINE_DEBUG', 'STRATA_ENGINE_NICE') if k in e or k in os.environ]
    bad += [f'{k}: {e.get(k)}' for k, v in {'STRATA_MIXED_PF_PLAN': '700', 'STRATA_DECODE_TIMING': '1'}.items() if e.get(k) != v]
    for x, want in ((c['exe'], r96.HIP), (a[c89.host(a, '--front-exe') + 1], r96.CUDA)):
        if Path(x).resolve() != want.resolve() or not Path(x).is_file(): bad.append(f'engine {Path(x).parent.parent.name}')
    if bad: m.stop("report 0196's off-1 is not the expected configuration: " + ', '.join(bad))
    if left := after_run.leftovers(): m.stop('still running: ' + ', '.join(x.split(':')[0] for x in left))
    (O / 'configs').mkdir(parents=True, exist_ok=True)
    for name in PLAN:
        d = copy.deepcopy(c)
        d['args'][c89.host(d['args'], '--spec') + 1] = length(name)
        d['cwd'] = str(O / 'run-state' / name); d['log'] = str(O / 'run-state' / name / 'engine.log')
        (O / f'configs/{name}.json').write_text(json.dumps(d, indent=2) + '\n')
    print('options: ' + ', '.join(f'{k} {v}'.strip() for k, v in sorted(o.items()) if '/' not in v and k != '--spec'))
    print('plan: ' + ', '.join(f'{n} (--spec {length(n)})' for n in PLAN))

def one(name):
    import bench_set
    r96.drop_cache(name)
    os.environ.update(HANDOFF='handoff-0197', RECORDING=str(m.REC), REPLAY_ARGS=f'--start 0 --limit {m.LIMIT} --as-live --length own --sampling recorded')
    if name in COPY:
        client = [bench_set.python(), str(here.with_name('0197-copy.py')), '--url', '{url}']
        bench_set.replay = lambda n, cfg, args, res, sdma_on=False: bench_set.served(n, cfg, res, sdma_on, client + ['--log', json.loads(Path(cfg).read_text())['log'], '--out', str(res)])
    sys.argv = [sys.argv[0], 'replay', name]
    runpy.run_path(str(here.with_name('0164-runner.py')), run_name='__main__')

def series():
    if any(not (O / f'configs/{n}.json').is_file() for n in PLAN): raise SystemExit('run `configs` first')
    idle = O / 'system-idle.jsonl'
    if not idle.is_file():                               # the CPU's base draw, for J/tok
        p = subprocess.Popen([sys.executable, str(R / 'mixed_split/tools/system_probe.py'), 'sample', '--out', str(idle), '--root', str(os.getpid())])
        time.sleep(float(os.environ.get('IDLE_S', 62)))
        p.terminate(); p.wait()                          # not a GPU process
    for name in PLAN:
        if (O / 'stop').exists(): print('stop: found the file; nothing more is started', flush=True); return
        if m.done(name): print(f'{name}: done, skipped', flush=True); continue
        s = m.read(m.folder(name) / 'summary.md')
        unusable = name in COPY and f'| {name} | 4 |' in s and '| normal |' in s
        if not unusable and m.folder(name).is_dir(): print(f'{name}: failed before; look at its summary.md', flush=True); sys.exit(1)
        if unusable: print(f'{name}: ran, not usable, skipped', flush=True); continue
        t = time.time()
        rc = subprocess.run([sys.executable, str(here), 'run', name], cwd=R).returncode
        ok, s = rc == 0 and m.done(name), m.read(m.folder(name) / 'summary.md')
        print(f"{time.strftime('%H:%M')} {name}: exit {rc}, {'done' if ok else 'NOT DONE'}, {(time.time() - t) / 60:.1f} min", flush=True)
        if not ok and name in COPY and f'| {name} | 4 |' in s and '| normal |' in s: print(f'{name}: not usable (exit 4), after-run check normal; the series goes on', flush=True); continue
        if not ok: sys.exit(1)
    print('all done', flush=True)

def values(name):
    v = r96.values(name)
    for k in ('empty kernels', 'rest of the second R9700 before a window, ms', 'rests of 2 ms / 5 ms and more'): v.pop(k, None)
    w = [(int(n), float(t), float(k)) for n, t, k in re.findall(r'decode timing: (\d+) windows, avg T ([\d.]+), ([\d.]+) tokens/window', r96.engine_log(name))]
    n = sum(x[0] for x in w)
    v['tokens checked per window'], v['tokens written per window'] = (sum(x[0] * x[i] for x in w) / n if n else None for i in (1, 2))
    return v

def tables():
    import system_probe as sp
    cell = lambda x: '-' if x is None else x if isinstance(x, str) else f'{x:,}' if isinstance(x, int) else f'{x:,.{0 if x >= 500 else 1 if x >= 20 else 2}f}'
    got = [n for n in COPY if m.done(n)]
    if not got and not any(m.done(n) for n in REPLAYS): raise SystemExit('no run is done')
    if got:
        rows = {n: [r for r in json.loads((m.folder(n) / f'results/{n}/copy.json').read_text()) if r['round'] > 0] for n in got}
        print('## Requests that copy text: tok/s, median of four rounds\n\n| text | ' + ' | '.join(f'{n} (--spec {length(n)})' for n in sorted(got)) + ' | 8 against 5, means | tokens a window, 5 / 8 | same answer |\n|---|' + '---:|' * (len(got) + 3))
        for t in dict.fromkeys(r['text'] for v in rows.values() for r in v):
            tps = {n: S.median(1000 * r['n'] / r['ms'] for r in rows[n] if r['text'] == t) for n in got}
            tpw = {k: [r['n'] / r['windows'] for n in got if length(n) == k for r in rows[n] if r['text'] == t and r['windows']] for k in '58'}
            side = {k: [tps[n] for n in got if length(n) == k] for k in '58'}
            ans = {k: {r['answer'] for n in got if length(n) == k for r in rows[n] if r['text'] == t} for k in '58'}
            print(f'| {t} | ' + ' | '.join(f'{tps[n]:.1f}' for n in sorted(got)) + f" | {100 * (S.mean(side['8']) / S.mean(side['5']) - 1):+.1f}%" * bool(side['5'] and side['8']) + ' | -' * (not (side['5'] and side['8']))
                  + ' | ' + ' / '.join(f'{S.mean(tpw[k]):.2f}' if tpw[k] else '-' for k in '58') + f" | {'yes' if len(ans['5'] | ans['8']) == 1 else f'''{len(ans['5'])} different with 5, {len(ans['8'])} with 8, {len(ans['5'] & ans['8'])} in both'''} |")
        ends = sorted({f"{n}: {r['text']}" for n in got for r in rows[n] if r['end'] != 'stop' and r['text'] != 'new code'})
        if ends: print('\nnot written to the end: ' + ', '.join(ends))
    names = sorted(n for n in REPLAYS if m.done(n))
    if names:
        V = {n: values(n) for n in names}
        print('\n## Replays of the C++ session\n')
        if len(names) == len(REPLAYS):
            print('| | 5, three runs | 8, three runs | 8 against 5 | more than 3% and all runs apart |\n|---|---:|---:|---:|---|')
            for k in ('thinking, tok/s', 'tool calls, tok/s', 'Prompts, average of all, tok/s', 'reading, s', 'tokens written per window', 'ms per window', 'W, cards in use and CPU', 'J/tok*'):
                a, b = ([V[n][k] for n in names if length(n) == w] for w in '85')
                if None in a + b: print(f'| {k} | - | - | - | |'); continue
                d = 100 * (S.mean(a) / S.mean(b) - 1)
                print(f"| {k} | {' / '.join(map(cell, b))} | {' / '.join(map(cell, a))} | {d:+.1f}% | " + ('yes' if abs(d) > 3 and (min(a) > max(b) or max(a) < min(b)) else 'no') + ' |')
        else: print('not all six replays are done: no comparison')
        print('\n| | ' + ' | '.join(names) + ' |\n|---|' + '---:|' * len(names))
        for k in dict.fromkeys(k for n in names for k in V[n]): print(f'| {k} | ' + ' | '.join(cell(V[n].get(k)) for n in names) + ' |')
        idle = O / 'system-idle.jsonl'
        if idle.is_file() and sp.idle_cpu_w(idle): print('\n' + sp.jtok_note(sp.idle_cpu_w(idle)))

if __name__ == '__main__':
    a = sys.argv[1:]
    if a == ['configs']: configs()
    elif a == ['series']: series()
    elif len(a) == 2 and a[0] == 'run' and a[1] in PLAN: one(a[1])
    elif a == ['tables']: tables()
    else: raise SystemExit(__doc__)
