#!/usr/bin/env python3
"""Report 0200: UD-Q4_K_XL on 1+2 with a seventh layer on the 4070, and three ways to hold the experts that are not in VRAM.  Seven replays, fixed in advance.

    0200-runner.py configs      from report 0199's overlapped configuration, writes configs/; exit 3: not as expected
    0200-runner.py series       the runs of PLAN that are not done, in that order
    0200-runner.py run NAME     one run
    0200-runner.py tables       the tables and the verdicts

  6-ram     report 0199's configuration: layers 0-5 on the 4070, the other experts in a page-locked RAM copy
  7-ram     layers 0-6 on the 4070, all 3,584 experts; the rest as 6-ram
  7-free    7-ram, the RAM copy not page-locked (STRATA_RESIDENT_PIN=0), so the driver need not stop the cards when Linux moves it
  7-file    7-ram without a RAM copy: read from the model files (--mmap-experts), which Linux keeps in free RAM after the first read
All: session-0156b, 54 requests, as in report 0199, whose `overlap` is 6-ram's first run.
To stop after the current run: touch out/handoff-0200/stop
The verdict, fixed before the runs: a value differs if the means of the two pairs are more than 3% apart and both runs of one are above both of the other; for the driver
pauses only the second condition counts."""
import copy, importlib.util, json, os, re, runpy, signal, statistics as S, subprocess, sys, time
from pathlib import Path
here = Path(__file__).resolve()
R = here.parents[2]
O, OLD = R / 'out/handoff-0200', R / 'out/handoff-0199'
def load(name):
    s = importlib.util.spec_from_file_location('m' + name.replace('-', '_'), here.with_name(name + '.py')); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
    return m
q = load('0199-runner')
m = q.m
m.O = O
PLAN = ('7-ram-1', '7-free-1', '7-file-1', '6-ram-2', '7-file-2', '7-free-2', '7-ram-2')
KINDS = ('6-ram', '7-ram', '7-free', '7-file')
KEEP = re.compile(r'RAM budget|resident RAM mode|lend region|expert cache|ranked pairs|VRAM free|WARNING|page-locked|pageable|file tier|GPU caches|routing-aware|prefill plan|LOW|MTP drafter', re.I)

def configs():
    src = OLD / 'configs/overlap.json'
    if not src.is_file(): m.stop("report 0199's configuration is missing")
    m.O = OLD; known = m.done('overlap'); m.O = O
    if not known: m.stop("report 0199's overlap run is missing")
    c = json.loads(src.read_text())
    opt = q.b.load('0175-configs').options
    o = opt(c['args'])
    want = {'--front-layers': '6', 'front:--expert-cache': '3072', '--resident-budget-gib': '30', '--pipeline-windows': '2', '--max-context': '262144'}
    bad = [f'{k}: {o.get(k)}, expected {v}' for k, v in want.items() if o.get(k) != v]
    if c['env'].get('HSA_ENABLE_SDMA') != '0' or c.get('layer_split') != '27' or 'STRATA_RESIDENT_PIN' in c['env']: bad.append('env or layer_split')
    bad += [f'missing: {Path(p).name}' for p in (c['exe'], o['--front-exe'], o['--native'], o['--pack']) if not Path(p).exists()]
    if bad: m.stop("report 0199's configuration is not the expected one: " + '; '.join(bad))
    (O / 'configs').mkdir(parents=True, exist_ok=True)
    for name in PLAN:
        n = copy.deepcopy(c); a = n['args']
        if name[0] == '7':
            q.put(a, '--front-layers', '7')
            for i, x in enumerate(a):
                if x == '3072' and a[i - 1] == '--front-arg' and a[i - 2] == '--expert-cache': a[i] = '3584'
        if name.startswith('7-free'): n['env']['STRATA_RESIDENT_PIN'] = '0'
        if name.startswith('7-file'): q.cut(a, '--resident-budget-gib', 1); a.append('--mmap-experts')
        n['cwd'] = str(O / 'run-state' / name); n['log'] = str(O / 'run-state' / name / 'engine.log')
        (O / f'configs/{name}.json').write_text(json.dumps(n, indent=2) + '\n')
        o = opt(a)
        print(f"{name}: front layers {o['--front-layers']}, its expert cache {o['front:--expert-cache']}, RAM copy {o.get('--resident-budget-gib', 'none')}, mmap {'yes' if '--mmap-experts' in o else 'no'}, "
              f"page-locked {n['env'].get('STRATA_RESIDENT_PIN', 'as usual')}, split {n['layer_split']}")

def one(name):
    import cache_drop
    a = json.loads((O / f'configs/{name}.json').read_text())['args']
    cache_drop.drop(sorted({str(Path(a[i + 1]).parent if k != '--pack' else a[i + 1]) for i, k in enumerate(a[:-1]) if k in ('--native', '--pack')}))
    probe = subprocess.Popen([sys.executable, str(R / 'mixed_split/tools/pause_probe.py'), 'sample', '--out', str(O / f'pauses-{name}.jsonl')])      # reads /proc and /sys only
    os.environ.update(HANDOFF='handoff-0200', RECORDING=str(m.REC), REPLAY_ARGS=f'--start 0 --limit {m.LIMIT} --as-live --length own --sampling recorded')
    sys.argv = [sys.argv[0], 'replay', name]
    try: runpy.run_path(str(here.with_name('0164-runner.py')), run_name='__main__')
    finally: probe.send_signal(signal.SIGINT); probe.wait()

def series():
    if any(not (O / f'configs/{n}.json').is_file() for n in PLAN): raise SystemExit('run `configs` first')
    for name in PLAN:
        if (O / 'stop').exists(): print('stop: found the file; nothing more is started', flush=True); return
        if m.done(name): print(f'{name}: done, skipped', flush=True); continue
        if m.folder(name).is_dir(): print(f'{name}: failed before; look at its summary.md', flush=True); sys.exit(1)
        t = time.time()
        rc = subprocess.run([sys.executable, str(here), 'run', name], cwd=R).returncode
        ok = rc == 0 and m.done(name)
        print(f"{time.strftime('%H:%M')} {name}: exit {rc}, {'done' if ok else 'NOT DONE'}, {(time.time() - t) / 60:.1f} min", flush=True)
        if not ok: sys.exit(1)
    print('all done', flush=True)

def values(root, name):
    m.O = root
    try:
        v = m.values(name)[0]
        t = '\n'.join(m.read(x) for x in (m.folder(name) / f'run-state/{name}/engine.log', root / f'run-state/{name}/engine.log') if x.is_file())
        t = t or m.read(m.folder(name) / f'results/{name}-server.log')
    finally: m.O = O
    for k, w in (('during requests', 'during this request'), ('between requests', 'between requests')):
        p = [int(x) for x in re.findall(r'paused the GPU for (\d+) ms ' + w, t)]
        v[f'driver pauses {k}, s'] = round(sum(p) / 1000, 1)
    (O / 'lines').mkdir(exist_ok=True)
    (O / f'lines/{name}.txt').write_text(q.b.tidy('\n'.join(x for x in t.splitlines() if KEEP.search(x)) + '\n'))
    return v

def tables():
    V = {n: values(O, n) for n in PLAN if m.done(n)}
    if not V: raise SystemExit('no run is done')
    V['6-ram-1'] = values(OLD, 'overlap')
    of = lambda kind: [V[f'{kind}-{i}'] for i in (1, 2) if f'{kind}-{i}' in V]
    cell = lambda x: '-' if x is None else x if isinstance(x, str) else f'{x:,}' if isinstance(x, int) else f'{x:,.1f}'
    print('## The verdicts\n\nBoth runs of each, then the difference of the means.\n')
    for a, c, text in (('7-ram', '6-ram', 'The seventh layer on the 4070'), ('7-free', '7-ram', 'The RAM copy not page-locked'), ('7-file', '7-ram', 'From the model files, no RAM copy')):
        x, y = of(a), of(c)
        if len(x) < 2 or len(y) < 2: print(f'### {text}: not all runs are done\n'); continue
        print(f'### {text}\n\n| | {a} | {c} | | |\n|---|---:|---:|---:|---|')
        for k, lower in (('thinking, tok/s', 0), ('tool calls, tok/s', 0), ('Prompts, average of all, tok/s', 0), ('driver pauses during requests, s', 1)):
            p, r = [v[k] for v in x], [v[k] for v in y]
            apart = min(p) > max(r) or max(p) < min(r)
            if lower: d, big = f'{S.mean(p) - S.mean(r):+.1f} s', True
            else: z = 100 * (S.mean(p) / S.mean(r) - 1); d, big = f'{z:+.1f}%', abs(z) > 3
            word = 'undecided' if not (apart and big) else f'{a} better' if (S.mean(p) > S.mean(r)) != bool(lower) else f'{c} better'
            print(f"| {k} | {' / '.join(map(cell, p))} | {' / '.join(map(cell, r))} | {d} | {word} |")
        print()
    names = [f'{k}-{i}' for k in KINDS for i in (1, 2) if f'{k}-{i}' in V]
    print('## The runs\n\n| | ' + ' | '.join(names) + ' |\n|---|' + '---:|' * len(names))
    for k in dict.fromkeys(k for n in names for k in V[n]): print(f'| {k} | ' + ' | '.join(cell(V[n].get(k)) for n in names) + ' |')
    print('\n`6-ram-1` is the overlapped run of report 0199.')

if __name__ == '__main__':
    venv = R / '.venv/bin/python'                        # as in 0199-runner.py: the server and the replay inherit this Python
    if sys.argv[1:2] in (['series'], ['run']) and sys.prefix == sys.base_prefix and venv.is_file(): os.execv(str(venv), [str(venv), str(here), *sys.argv[1:]])
    a = sys.argv[1:]
    if a == ['configs']: configs()
    elif a == ['series']: series()
    elif len(a) == 2 and a[0] == 'run' and a[1] in PLAN: one(a[1])
    elif a == ['tables']: tables()
    else: raise SystemExit(__doc__)
