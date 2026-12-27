#!/usr/bin/env python3
"""Report 0192: 1+1 with the R9700 limited to 16 GB (simulated), a context of 128K against 256K.  Four replays, fixed in advance; nothing else changes.

    0192-runner.py configs             checks report 0179's 16-off (what setup writes for this card), the engines and the recording, writes configs/; exit 3: not as expected
    0192-runner.py series              an idle minute (no model loaded), then the runs of PLAN that are not done, in that order
    0192-runner.py run NAME            one run (report 0164's runner, with its checks)
    0192-runner.py tables              the tables and the verdicts

The work: session-0156b from its start, 54 requests, all below 128K.  A series stops at the first run that fails or whose after-run check is not normal.
To stop after the current run: touch out/handoff-0192/stop
The verdict, fixed before the runs: a value differs if the means of the two pairs are more than 3% apart and both runs of one setting are above both of the other."""
import copy, json, os, re, runpy, statistics as S, subprocess, sys, time
from pathlib import Path
here = Path(__file__).resolve()
R = here.parents[2]
O = R / 'out/handoff-0192'
PLAN = {'128k-1': 131072, '256k-1': 262144, '256k-2': 262144, '128k-2': 131072}
SRC = R / 'out/handoff-0179/configs/16-off.json'
HIP, CUDA = R / 'out/handoff-0191/hip/strata', R / 'out/handoff-0190/cuda/strata'
REC = Path(os.environ.get('RECORDINGS', '~/workspace/strata-local-archive/recordings')).expanduser() / 'session-20261222T125524Z.jsonl'      # session-0156b
LIMIT, SMALL = 54, 131072
sys.path[:0] = [str(R / 'mixed_split/tools'), str(R / 'serve')]
folder = lambda name: O / f'replay-{name}'
read = lambda p: p.read_text(errors='replace') if p.is_file() else ''

def done(name):
    s = read(folder(name) / 'summary.md')
    return f'| {name} | 0 |' in s and '| normal |' in s

def stop(text):
    print(text); sys.exit(3)

def configs():
    old, opt = (runpy.run_path(str(here.with_name(f'{n}-configs.py')), run_name='configs') for n in ('0189', '0175'))
    for x in (HIP, CUDA, SRC, REC):
        if not x.is_file(): stop(f'missing: {x.name} ({x.parent.name})')
    c = json.loads(SRC.read_text())
    o, e = opt['options'](c['args']), c['env']
    want = {'--max-context': '262144', '--kv': 'int8', '--kv-resident': None, '--front-layers': '14', '--pipeline-windows': '0', '--vram-reserve-mib': '16950', 'front:--expert-cache': '7168',
            'front:--kv-resident': None}
    bad = [f'{k}: {o.get(k)}, expected {v}' for k, v in want.items() if o.get(k) != v]
    bad += [f'{k}: {e.get(k)}, expected {v}' for k, v in {'HSA_ENABLE_SDMA': '0', 'STRATA_MIXED_PF_PLAN': None}.items() if e.get(k) != v]
    bad += [f'drafting: {c.get("drafting")}'] if c.get('drafting') != 'mtp' else []
    if bad: stop("report 0179's 16-off is not the expected configuration: " + ', '.join(bad))
    dirs = c.get('lib_dirs') or []
    for card, a, b in (('HIP', 'engine', HIP), ('CUDA', 'engine-front', CUDA)):
        if old['libraries'](R / f'out/handoff-0176/clone/{a}/strata', dirs) != old['libraries'](b, dirs): stop(f"{card} engine: NOT the same library files as report 0176's")
        print(f"{card} engine: {b.parent.parent.name}, the same library files as report 0176's")
    import replay_session
    r = [(x.get('usage') or {}) for x in replay_session.load(REC)[:LIMIT]]
    most = max((u.get('prompt_tokens') or 0) + (u.get('completion_tokens') or 0) for u in r)
    print(f'recording: {len(r)} requests, the largest prompt with its answer {most:,} tokens')
    if len(r) != LIMIT or not 0 < most < SMALL - 8192: stop('the slice does not fit a context of 128K with 8,192 tokens to spare')
    (O / 'configs').mkdir(parents=True, exist_ok=True)
    for name, ctx in PLAN.items():
        d = copy.deepcopy(c)
        a = d['args']
        d['exe'] = str(HIP); a[old['host'](a, '--front-exe') + 1] = str(CUDA); a[old['host'](a, '--max-context') + 1] = str(ctx)
        for k in ('STRATA_MIXED_CKPT_AHEAD', 'STRATA_SPLIT_TIMING'): d['env'].pop(k, None)
        d['cwd'] = str(O / 'run-state' / name); d['log'] = str(O / 'run-state' / name / 'engine.log')
        (O / f'configs/{name}.json').write_text(json.dumps(d, indent=2) + '\n')
    print('options:', ', '.join(f'{k} {v}'.strip() for k, v in sorted(o.items()) if '/' not in v and k != '--max-context'))
    print('plan:', ', '.join(f'{n} (--max-context {v})' for n, v in PLAN.items()))

def one(name):
    import cache_drop
    a = json.loads((O / f'configs/{name}.json').read_text())['args']
    cache_drop.drop(sorted({str(Path(a[i + 1]).parent if k != '--pack' else a[i + 1]) for i, k in enumerate(a[:-1]) if k in ('--native', '--ple-gguf', '--pack')}))
    os.environ.update(HANDOFF='handoff-0192', RECORDING=str(REC), REPLAY_ARGS=f'--start 0 --limit {LIMIT} --as-live --length own --sampling recorded')
    sys.argv = [sys.argv[0], 'replay', name]
    runpy.run_path(str(here.with_name('0164-runner.py')), run_name='__main__')

def series():
    if any(not (O / f'configs/{n}.json').is_file() for n in PLAN): raise SystemExit('run `configs` first')
    idle = O / 'system-idle.jsonl'
    if not idle.is_file():                               # the CPU's base draw, for J/tok
        p = subprocess.Popen([sys.executable, str(R / 'mixed_split/tools/system_probe.py'), 'sample', '--out', str(idle), '--root', str(os.getpid())])
        time.sleep(62)
        p.terminate(); p.wait()                          # not a GPU process
    for name in PLAN:
        if (O / 'stop').exists(): print('stop: found the file; nothing more is started', flush=True); return
        if done(name): print(f'{name}: done, skipped', flush=True); continue
        if folder(name).is_dir(): print(f'{name}: failed before; look at its summary.md', flush=True); sys.exit(1)
        t = time.time()
        rc = subprocess.run([sys.executable, str(here), 'run', name], cwd=R).returncode
        ok = rc == 0 and done(name)
        print(f"{time.strftime('%H:%M')} {name}: exit {rc}, {'done' if ok else 'NOT DONE'}, {(time.time() - t) / 60:.1f} min", flush=True)
        if not ok: sys.exit(1)
    print('all done', flush=True)

def values(name):
    import phase_tps, system_probe as sp
    q = folder(name) / f'results/{name}/replay'
    r = [x for x in map(json.loads, open(q / 'requests.jsonl')) if x.get('prompt_ms') is not None]
    p = phase_tps.stats_of(phase_tps.load_samples(q / 'phase_samples.jsonl')).as_dict()
    ph = lambda k, f: (p.get(k) or {}).get(f) or 0
    n, ms = sum(x['prompt_n'] or 0 for x in r), sum(x['prompt_ms'] for x in r)
    logs = [read(x) for x in (folder(name) / f'run-state/{name}/engine.log', O / f'run-state/{name}/engine.log')]
    engine = next((t for t in logs if t), '')
    server = read(folder(name) / f'results/{name}-server.log')
    t = engine or server
    hits = [(int(a), int(b)) for a, b in re.findall(r'decode expert cache hit rate: [\d.]+% \((\d+) hits / (\d+) lookups\)', t)]
    pause = [int(x) for x in re.findall(r'paused the GPU for (\d+) ms', t)]
    engine_facts = json.loads(read(folder(name) / f'results/{name}/engine.json') or '{}')
    dn, da = sum(x.get('draft_n') or 0 for x in r), sum(x.get('draft_accepted') or 0 for x in r)
    v = {'thinking, tok/s': ph('thinking', 'tps'), 'tool calls, tok/s': ph('writing tool calls', 'tps'), 'Prompts, average of all, tok/s': n / ms * 1000, 'reading, s': ms / 1000, 'new tokens': n,
         'thinking, tokens': ph('thinking', 'tokens'), 'tool calls, tokens': ph('writing tool calls', 'tokens'), 'answering, tokens': ph('answering', 'tokens'),
         'drafts accepted, %': 100 * da / dn if dn else None, 'expert hits in decode, %': 100 * sum(a for a, _ in hits) / sum(b for _, b in hits) if hits else None,
         'context the engine reports': engine_facts.get('max_context') or engine_facts.get('context'), 'expert slots in the log': ' / '.join(f'{int(x):,}' for x in re.findall(r'expert cache (\d+) slots, [\d.]+ GiB', t)) or '-',
         'K/V streaming': 'yes' if 'KV streaming:' in t else 'no', 'answers shortened to the context': len(re.findall(r'max_tokens \d+ shortened to', engine + server)),
         'prompt mismatches': sum(x.get('prompt_matches') is False for x in r), 'driver pauses': f'{len(pause)} / {sum(pause) / 1000:.1f} s',
         'non-finite, window or link errors': len(re.findall('(?i)non-finite logits|window never finished|link error', t))}
    f = next(iter(folder(name).glob('system-*.jsonl')), None)
    if f:
        rows, test = sp.load(f)[1], sp.test_of(f)
        idle = O / 'system-idle.jsonl'
        base = sp.idle_cpu_w(idle) if idle.is_file() else None
        e = sp.energy(rows, test, base)
        sel = [x for x in rows if test and test['t0'] <= x['t'] <= test['t1'] and not any(a <= x['t'] <= b for a, b in test['skip'])]
        for g in sorted({g['name'] for x in sel for g in x['gpu']}):
            mine = [y for x in sel for y in x['gpu'] if y['name'] == g]
            if max(y.get('vram_mib') or 0 for y in mine) >= sp.IN_USE_MIB:
                v[f'{g}: W (busy %), VRAM peak MiB'] = f"{sp.avg(y.get('w') for y in mine):.0f} ({sp.avg(y.get('busy') for y in mine):.0f}%), {sp.peak(y.get('vram_mib') for y in mine):,.0f}"
        v['CPU: W (busy %)'] = f"{sp.avg(x.get('cpu_w') for x in sel) or 0:.0f} ({sp.avg(x.get('cpu') for x in sel) or 0:.0f}%)"
        v['W, cards in use and CPU'] = (e['cards_kj'] + e['cpu_kj']) * 1000 / e['seconds'] if e else None
        v['J/tok*'] = e['j_per_token'] if e else None
    return v, r

def verdict(a, b, lower=False):
    """a: the two runs at 128K, b: at 256K"""
    d = 100 * (S.mean(a) / S.mean(b) - 1)
    apart = min(a) > max(b) or max(a) < min(b)
    return f"{d:+.1f}%", ('undecided' if abs(d) <= 3 or not apart else '128K better' if (d > 0) != lower else '256K better')

def tables():
    import system_probe as sp
    names = [n for n in PLAN if done(n)]
    if not names: raise SystemExit('no run is done')
    V, REQ = {}, {}
    for n in names: V[n], REQ[n] = values(n)
    order = sorted(names, key=lambda n: (PLAN[n], n))
    cell = lambda x: '-' if x is None else x if isinstance(x, str) else f'{x:,}' if isinstance(x, int) else f'{x:,.{0 if x >= 500 else 1 if x >= 20 else 2}f}'
    keys = list(dict.fromkeys(k for n in order for k in V[n]))
    if len(names) == len(PLAN):
        print('## The verdicts\n\n| | 128K, both runs | 256K, both runs | difference of the means | |\n|---|---:|---:|---:|---|')
        for k, lower in (('thinking, tok/s', False), ('tool calls, tok/s', False), ('Prompts, average of all, tok/s', False), ('reading, s', True)):
            a, b = ([V[n][k] for n in order if PLAN[n] == c] for c in sorted(set(PLAN.values())))
            print(f"| {k} | {' / '.join(map(cell, a))} | {' / '.join(map(cell, b))} | " + ' | '.join(verdict(a, b, lower)) + ' |')
    else: print('not all runs are done: no verdict')
    print('\n## The runs\n\n| | ' + ' | '.join(order) + ' |\n|---|' + '---:|' * len(order))
    for k in keys: print(f'| {k} | ' + ' | '.join(cell(V[n].get(k)) for n in order) + ' |')
    idle = O / 'system-idle.jsonl'
    if idle.is_file() and sp.idle_cpu_w(idle): print('\n' + sp.jtok_note(sp.idle_cpu_w(idle)) + ' The 16 GB are simulated.')
    print('\n## Reads by new tokens: number, median s\n\n| | ' + ' | '.join(order) + ' |\n|---|' + '---:|' * len(order))
    for lo, hi, text in ((0, 300, 'under 300'), (300, 800, '300 to 800'), (800, 2000, '800 to 2,000'), (2000, 10 ** 9, '2,000 and more')):
        x = {n: [q['prompt_ms'] / 1000 for q in REQ[n] if lo <= (q['prompt_n'] or 0) < hi] for n in order}
        print(f'| {text} | ' + ' | '.join(f'{len(x[n])}: {S.median(x[n]):.2f}' if x[n] else '-' for n in order) + ' |')

if __name__ == '__main__':
    a = sys.argv[1:]
    if a == ['configs']: configs()
    elif a == ['series']: series()
    elif len(a) == 2 and a[0] == 'run' and a[1] in PLAN: one(a[1])
    elif a == ['tables']: tables()
    else: raise SystemExit(__doc__)
