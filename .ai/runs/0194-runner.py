#!/usr/bin/env python3
"""Report 0194: the quick benchmark with prompts up to 256K on four setups, each with 16 and with 8 CPU cores.  Eight runs, fixed in advance.

    0194-runner.py configs             checks the CPU, the source configurations and the engines, writes configs/; exit 3: not as expected
    0194-runner.py series [N]          the runs of PLAN that are not done, in that order; N: how often each test is made in a run (1 if not given)
    0194-runner.py run NAME N          one run (report 0164's runner, with its checks)
    0194-runner.py tables              the tables

  nv      the 4070 alone (report 0180's nv-live)
  r9700   one whole R9700: setup's 1+1 without the 4070, as handoff 0188 agreed it
  11-16   setup's 1+1, the R9700 limited to 16 GB (simulated)
  11-32   setup's 1+1, with STRATA_MIXED_PF_PLAN=700 as setup writes it for a 32 GB card
  c16     as the engine does it by itself: main thread on CPU 0, 15 workers on 1-15; the 4070's process of a 1+1 on the second threads of the same cores
  c8      --pool-cores 1-7: main thread on CPU 0, 7 workers on 1-7; the 4070's process likewise on 16 and 17-23

A series stops at the first run that fails, whose after-run check is not normal, or whose engines name another placement than planned.
To stop after the current run: touch out/handoff-0194/stop"""
import copy, importlib.util, json, os, re, runpy, statistics as S, subprocess, sys, time
from pathlib import Path
here = Path(__file__).resolve()
R = here.parents[2]
O = R / 'out/handoff-0194'
def load(name):
    s = importlib.util.spec_from_file_location('m' + name.replace('-', ''), here.with_name(name + '.py')); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
    return m
SETUPS = {'nv': '4070 alone', 'r9700': 'one R9700', '11-16': '1+1, 16 GB (simulated)', '11-32': '1+1, 32 GB'}
PLAN = ('nv-c16', 'nv-c8', 'r9700-c8', 'r9700-c16', '11-16-c16', '11-16-c8', '11-32-c8', '11-32-c16')      # both of a setup one after the other, the first one alternates
HIP, CUDA = R / 'out/handoff-0191/hip/strata', R / 'out/handoff-0190/cuda/strata'
NV, S32, S16 = R / 'out/handoff-0180/configs/nv-live.json', R / 'out/handoff-0179/configs/32-off.json', R / 'out/handoff-0179/configs/16-off.json'
SIZES = '64k,128k,192k,256k'
split = lambda name: name.rsplit('-', 1)
folder = lambda name: O / f'quick-{name}'
read = lambda p: p.read_text(errors='replace') if p.is_file() else ''
sys.path[:0] = [str(R / 'mixed_split/tools'), str(R / 'serve')]

def want(name):
    setup, cores = split(name)
    last = 15 if cores == 'c16' else 7
    return {(0, tuple(range(1, last + 1)))} | ({(16, tuple(range(17, 17 + last)))} if setup.startswith('11') else set())

def done(name):
    s = read(folder(name) / 'summary.md')
    return f'| {name} | 0 |' in s and '| normal |' in s

def engine_log(name):
    return next((t for t in (read(folder(name) / f'run-state/{name}/engine.log'), read(O / f'run-state/{name}/engine.log')) if t), '')

def placement(name):
    t = engine_log(name)
    hits = re.findall(r'pool workers on logical processors ([\d,]+), the host thread on (\d+)', t)
    return {(int(h), tuple(sorted(map(int, w.split(','))))) for w, h in hits}

def stop(text):
    print(text); sys.exit(3)

def configs():
    c88, c89, options = load('0188-configs'), load('0189-configs'), load('0175-configs').options
    for x in (HIP, CUDA, NV, S32, S16):
        if not x.is_file(): stop(f'missing: {x.name} ({x.parent.name})')
    pairs = {int(p.parts[-3][3:]): p.read_text().strip() for p in Path(os.environ.get('CPU_ROOT', '/sys/devices/system/cpu')).glob('cpu[0-9]*/topology/thread_siblings_list')}
    if pairs != {c: f'{c % 16},{c % 16 + 16}' for c in range(32)}: stop(f'not 16 cores with the threads n and n + 16: {pairs}')
    source = lambda p: json.loads(p.read_text())
    made = {'nv': c88.make('nv', source(NV)), 'r9700': c88.make('r9700', source(S32)), '11-16': source(S16), '11-32': source(S32)}
    made['11-32']['env']['STRATA_MIXED_PF_PLAN'] = '700'
    old = {'nv': 'engine-front'}
    for setup, c in made.items():
        o, e, mixed = options(c['args']), c['env'], setup.startswith('11')
        expected = {'--max-context': '262144', '--front-layers': '14' if mixed else None, 'front:--expert-cache': '7168' if mixed else None, '--kv-resident': None if mixed else '32768',
                    '--pool-cores': None, '--pool-workers': None, '--host-core': None, '--aux-cpus': None, 'front:--pool-cores': None, 'front:--host-core': None}
        if setup != 'nv': expected['--vram-reserve-mib'] = '16950' if setup == '11-16' else '700'
        bad = [f'{k}: {o.get(k)}, expected {v}' for k, v in expected.items() if o.get(k) != v]
        bad += [f'{k}: {e.get(k)}, expected {v}' for k, v in {'HSA_ENABLE_SDMA': '0', 'STRATA_MIXED_PF_PLAN': '700' if setup == '11-32' else None}.items() if e.get(k) != v]
        bad += [f'{k} is set' for k in ('STRATA_HOST_CORE', 'STRATA_POOL_CORES', 'STRATA_AUX_CPUS') if k in e or k in os.environ]
        bad += [f"drafting: {c.get('drafting')}"] if c.get('drafting') != 'mtp' else []
        if bad: stop(f'{setup} is not the expected configuration: ' + ', '.join(bad))
        dirs = c.get('lib_dirs') or []
        for a, b in ((old.get(setup, 'engine'), CUDA if setup == 'nv' else HIP), *([('engine-front', CUDA)] if mixed else [])):
            if c89.libraries(R / f'out/handoff-0176/clone/{a}/strata', dirs) != c89.libraries(b, dirs): stop(f"{setup}, {b.parent.name}: NOT the same library files as report 0176's engine")
        print(f"\n{setup}: options " + ', '.join(f'{k} {v}'.strip() for k, v in sorted(o.items()) if '/' not in v))
        print('  env: ' + ' '.join(f'{k}={v}' for k, v in sorted(e.items()) if '/' not in str(v)))
    (O / 'configs').mkdir(parents=True, exist_ok=True)
    for name in PLAN:
        setup, cores = split(name)
        c = copy.deepcopy(made[setup])
        a = c['args']
        c['exe'] = str(CUDA if setup == 'nv' else HIP)
        front = c89.host(a, '--front-exe')
        if front is not None: a[front + 1] = str(CUDA)
        for k in ('STRATA_MIXED_CKPT_AHEAD', 'STRATA_SPLIT_TIMING'): c['env'].pop(k, None)
        if cores == 'c8':
            i = len(a) if front is None else front
            a[i:i] = ['--pool-cores', '1-7']
        c['cwd'] = str(O / 'run-state' / name); c['log'] = str(O / 'run-state' / name / 'engine.log')
        (O / f'configs/{name}.json').write_text(json.dumps(c, indent=2) + '\n')
    print('\nplan: ' + ', '.join(PLAN))

def one(name, n):
    import cache_drop
    a = json.loads((O / f'configs/{name}.json').read_text())['args']
    cache_drop.drop(sorted({str(Path(a[i + 1]).parent if k != '--pack' else a[i + 1]) for i, k in enumerate(a[:-1]) if k in ('--native', '--ple-gguf', '--pack')}))
    os.environ.update(HANDOFF='handoff-0194', QUICK_ARGS=f'--runs {n} --long {SIZES}')
    os.environ.pop('PLAIN', None)
    sys.argv = [sys.argv[0], 'quick', name]
    runpy.run_path(str(here.with_name('0164-runner.py')), run_name='__main__')

def series(n):
    if any(not (O / f'configs/{x}.json').is_file() for x in PLAN): raise SystemExit('run `configs` first')
    for name in PLAN:
        if (O / 'stop').exists(): print('stop: found the file; nothing more is started', flush=True); return
        if done(name): print(f'{name}: done, skipped', flush=True); continue
        if folder(name).is_dir(): print(f'{name}: failed before; look at its summary.md', flush=True); sys.exit(1)
        t = time.time()
        rc = subprocess.run([sys.executable, str(here), 'run', name, str(n)], cwd=R).returncode
        ok, where = rc == 0 and done(name), placement(name)
        print(f"{time.strftime('%H:%M')} {name}: exit {rc}, {'done' if ok else 'NOT DONE'}, {(time.time() - t) / 60:.1f} min, placement "
              + ('as planned' if where == want(name) else 'not in the log' if not where else f'NOT AS PLANNED: {sorted(where)}'), flush=True)
        if not ok or where and where != want(name): sys.exit(1)
    print('all done', flush=True)

def tables():
    import system_probe as sp
    Q = {}
    for name in PLAN:
        f = sorted(folder(name).glob(f'results/{name}/*/results.json'))
        if done(name) and f: Q[name] = (json.loads(f[-1].read_text()), f[-1].stat().st_mtime)
    if not Q: raise SystemExit('no run is done')
    have = [s for s in SETUPS if any(split(n)[0] == s for n in Q)]
    res = lambda s, c: Q[f'{s}-{c}'][0]['results'] if f'{s}-{c}' in Q else None
    num = lambda v, p: '-' if v is None else f'{v:,.{p}f}'
    sizes = sorted({k for q, _ in Q.values() for k in q['results']['prompts']}, key=lambda k: int(re.sub(r'\D', '', k)))
    print('tests per run: ' + ', '.join(sorted({str(q['params']['runs']) for q, _ in Q.values()})) + (' (median)' if any(q['params']['runs'] > 1 for q, _ in Q.values()) else ''))
    def table(title, rows, get, p, judge=False):
        print(f'\n## {title}\n\n| | ' + ' | '.join(f'{SETUPS[s]}: 16 cores | 8 cores | difference' for s in have) + ' |\n|---|' + '---:|' * (3 * len(have)))
        for k in rows:
            line = [k]
            for s in have:
                a, b = (get(res(s, c), k) if res(s, c) else None for c in ('c16', 'c8'))
                d = 100 * (b / a - 1) if a and b else None
                line += [num(a, p), num(b, p), '-' if d is None else f'{d:+.1f}%' + (' (undecided)' if judge and abs(d) <= 5 else '')]
            print('| ' + ' | '.join(line) + ' |')
    med = lambda r, k, f: ((r['prompts'].get(k) or {}).get(f) or {}).get('median')
    table('Prompt speed, tok/s', sizes, lambda r, k: med(r, k, 'prompt_tps'), 0, True)
    table('Time to the first token, s', sizes, lambda r, k: med(r, k, 'ttft_s'), 2)
    table('Writing, tok/s (very short answers, thinking off: a side note)', ['chat', 'agent turns'],
          lambda r, k: (r['chat'].get('decode_tps') if k == 'chat' else (r.get('agent') or {}).get('turn_decode_tps') or {}).get('median'), 1)
    print('\n## The runs\n\n| run | tests, min | experts in VRAM (4070 / R9700, as the log names them) | CPU, % | CPU, W | cards, W | failed requests | driver pauses | non-finite, window, link | placement |\n|---|' + '---:|' * 9)
    for name, (q, end) in Q.items():
        f = next(iter(folder(name).glob('system-*.jsonl')), None)
        sel = [x for x in sp.load(f)[1] if end - q['elapsed_s'] <= x['t'] <= end] if f else []
        cards = []
        for g in sorted({g['name'] for x in sel for g in x['gpu']}):
            mine = [y for x in sel for y in x['gpu'] if y['name'] == g]
            if max(y.get('vram_mib') or 0 for y in mine) >= sp.IN_USE_MIB: cards.append(f"{g} {sp.avg(y.get('w') for y in mine) or 0:.0f}")
        t = engine_log(name)
        both = t + read(folder(name) / f'results/{name}-server.log')
        p = [int(x) for x in re.findall(r'paused the GPU for (\d+) ms', t)]
        where = placement(name)
        print(f"| {name} | {q['elapsed_s'] / 60:.1f} | " + (' / '.join(f'{int(x):,}' for x in re.findall(r'expert cache (\d+) slots, [\d.]+ GiB', t)) or '-')
              + f" | {num(sp.avg(x.get('cpu') for x in sel) if sel else None, 0)} | {num(sp.avg(x.get('cpu_w') for x in sel) if sel else None, 0)} | {', '.join(cards) or '-'} | {len(q['results'].get('failures') or [])}"
              + f" | {len(p)} / {sum(p) / 1000:.1f} s | {' / '.join(str(len(re.findall(x, both, re.I))) for x in ('non-finite logits', 'window never finished', 'link error'))}"
              + f" | {'as planned' if where == want(name) else 'not in the log' if not where else 'NOT AS PLANNED'} |")
    skipped = {n: q['results']['skipped'] for n, (q, _) in Q.items() if q['results'].get('skipped')}
    if skipped: print('\nskipped tests:', skipped)

if __name__ == '__main__':
    a = sys.argv[1:]
    if a == ['configs']: configs()
    elif a[:1] == ['series'] and len(a) <= 2 and (a[1:] or ['1'])[0] in ('1', '3'): series(int((a[1:] or ['1'])[0]))
    elif len(a) == 3 and a[0] == 'run' and a[1] in PLAN and a[2] in ('1', '3'): one(a[1], a[2])
    elif a == ['tables']: tables()
    else: raise SystemExit(__doc__)
