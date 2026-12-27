#!/usr/bin/env python3
"""Report 0193: the two processes' main threads on one physical core (as today) against two.  Eight replays, fixed in advance; only the placement of threads changes.

    0193-runner.py configs             checks the CPU, the two configurations, the engines and the recording, writes configs/; exit 3: not as expected
    0193-runner.py series              an idle minute (no model loaded), then the runs of PLAN that are not done, in that order
    0193-runner.py run NAME            one run (report 0164's runner, with its checks)
    0193-runner.py tables              the tables and the verdicts

  same    as today:  R9700 process: main thread on CPU 0, workers on 1-15;  4070 process: main thread on 16 (the core of CPU 0), workers on 17-31
  apart   R9700 process: main thread on CPU 0, workers on 1-14 (--pool-cores 1-14);  4070 process: main thread on 15 (--front-arg --host-core last), workers on 17-30,
          which the engine derives from the first list
The work: session-0156b from its start, 54 requests, as in report 0192.  A series stops at the first run that fails, whose after-run check is not normal, or whose engines
name another placement than planned.  To stop after the current run: touch out/handoff-0193/stop
The verdict, fixed before the runs: a value differs if the means of the two pairs are more than 3% apart and both runs of one placement are above both of the other."""
import copy, importlib.util, json, re, os, runpy, statistics as S, subprocess, sys, time
from pathlib import Path
here = Path(__file__).resolve()
R = here.parents[2]
O = R / 'out/handoff-0193'
s = importlib.util.spec_from_file_location('m0192', here.with_name('0192-runner.py')); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
m.O = O                                                  # its folders, checks and values, for this handoff's runs
SRC = {'12': R / 'out/handoff-0174/configs/b-late-12.json', '11-16': m.SRC}
PLAN = [f'{x}-{k}' for x in SRC for k in ('same-1', 'apart-1', 'apart-2', 'same-2')]
APART = ['--pool-cores', '1-14', '--front-arg', '--host-core', '--front-arg', 'last']
WANT = {'same': {(0, tuple(range(1, 16))), (16, tuple(range(17, 32)))}, 'apart': {(0, tuple(range(1, 15))), (15, tuple(range(17, 31)))}}
kind = lambda name: name.rsplit('-', 2)[1]
setup = lambda name: name.rsplit('-', 2)[0]

def logs(name):
    return next((t for t in (m.read(x) for x in (m.folder(name) / f'run-state/{name}/engine.log', O / f'run-state/{name}/engine.log')) if t), '')

def placement(name):
    """{(main thread's CPU, the workers' CPUs)} as the engines' start-up lines name them"""
    return {(int(h), tuple(sorted(map(int, w.split(','))))) for w, h in re.findall(r'pool workers on logical processors ([\d,]+), the host thread on (\d+)', logs(name))}

def configs():
    old, opt = (runpy.run_path(str(here.with_name(f'{n}-configs.py')), run_name='configs') for n in ('0189', '0175'))
    for x in (m.HIP, m.CUDA, *SRC.values(), m.REC):
        if not x.is_file(): m.stop(f'missing: {x.name} ({x.parent.name})')
    pairs = {int(p.parts[-3][3:]): p.read_text().strip() for p in Path(os.environ.get('CPU_ROOT', '/sys/devices/system/cpu')).glob('cpu[0-9]*/topology/thread_siblings_list')}
    if pairs != {c: f'{c % 16},{c % 16 + 16}' for c in range(32)}: m.stop(f'not 16 cores with the threads n and n + 16: {pairs}')
    print('CPU: 16 physical cores, threads n and n + 16 on each')
    made = {}
    for name, src in SRC.items():
        c = json.loads(src.read_text())
        o, e = opt['options'](c['args']), c['env']
        want = {'--max-context': '262144', '--front-layers': '14', '--pipeline-windows': '2' if name == '12' else '0', '--host-core': None, '--pool-cores': None, '--pool-workers': None, '--aux-cpus': None,
                'front:--expert-cache': '7168', 'front:--host-core': None, 'front:--pool-cores': None, **({'--vram-reserve-mib': '16950', '--kv-resident': None} if name == '11-16' else {})}
        bad = [f'{k}: {o.get(k)}, expected {v}' for k, v in want.items() if o.get(k) != v]
        bad += [f'{k} is set' for k in ('STRATA_HOST_CORE', 'STRATA_POOL_CORES', 'STRATA_AUX_CPUS', 'STRATA_ENGINE_NICE') if k in e or k in os.environ]
        bad += old['wrong']('12', c) if name == '12' else [] if e.get('HSA_ENABLE_SDMA') == '0' and c.get('drafting') == 'mtp' and 'STRATA_MIXED_PF_PLAN' not in e else ['environment or drafter']
        if bad: m.stop(f'{name} is not the expected configuration: ' + ', '.join(bad))
        made[name] = c
    dirs = made['12'].get('lib_dirs') or []
    for card, a, b in (('HIP', 'engine', m.HIP), ('CUDA', 'engine-front', m.CUDA)):
        if old['libraries'](R / f'out/handoff-0176/clone/{a}/strata', dirs) != old['libraries'](b, dirs): m.stop(f"{card} engine: NOT the same library files as report 0176's")
        print(f"{card} engine: {b.parent.parent.name}, the same library files as report 0176's")
    (O / 'configs').mkdir(parents=True, exist_ok=True)
    for name in PLAN:
        c = copy.deepcopy(made[setup(name)])
        a, e = c['args'], c['env']
        c['exe'] = str(m.HIP); a[old['host'](a, '--front-exe') + 1] = str(m.CUDA)
        for k in ('STRATA_MIXED_CKPT_AHEAD', 'STRATA_SPLIT_TIMING'): e.pop(k, None)
        if setup(name) == '12': e['STRATA_MIXED_PF_PLAN'] = '700'                       # c3df14-32 as it is since 2026-12-26
        if kind(name) == 'apart': a[old['host'](a, '--front-exe'):old['host'](a, '--front-exe')] = APART
        c['cwd'] = str(O / 'run-state' / name); c['log'] = str(O / 'run-state' / name / 'engine.log')
        (O / f'configs/{name}.json').write_text(json.dumps(c, indent=2) + '\n')
        print(f'{name}:', ' '.join(APART) if kind(name) == 'apart' else 'no placement options')

def one(name):
    import cache_drop
    a = json.loads((O / f'configs/{name}.json').read_text())['args']
    cache_drop.drop(sorted({str(Path(a[i + 1]).parent if k != '--pack' else a[i + 1]) for i, k in enumerate(a[:-1]) if k in ('--native', '--ple-gguf', '--pack')}))
    os.environ.update(HANDOFF='handoff-0193', RECORDING=str(m.REC), REPLAY_ARGS=f'--start 0 --limit {m.LIMIT} --as-live --length own --sampling recorded')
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
        if m.done(name): print(f'{name}: done, skipped', flush=True); continue
        if m.folder(name).is_dir(): print(f'{name}: failed before; look at its summary.md', flush=True); sys.exit(1)
        t = time.time()
        rc = subprocess.run([sys.executable, str(here), 'run', name], cwd=R).returncode
        ok, where = rc == 0 and m.done(name), placement(name)
        print(f"{time.strftime('%H:%M')} {name}: exit {rc}, {'done' if ok else 'NOT DONE'}, {(time.time() - t) / 60:.1f} min, placement "
              + ('as planned' if where == WANT[kind(name)] else 'not in the log' if not where else f'NOT AS PLANNED: {sorted(where)}'), flush=True)
        if not ok or where and where != WANT[kind(name)]: sys.exit(1)
    print('all done', flush=True)

def values(name):
    import system_probe as sp
    v, r = m.values(name)
    for k in ('context the engine reports', 'K/V streaming', 'answers shortened to the context'): v.pop(k)
    steps = sum((x.get('predicted_n') or 0) - (x.get('draft_accepted') or 0) for x in r)
    v['writing: ms per step'] = sum(x.get('predicted_ms') or 0 for x in r) / steps if steps else None
    where = placement(name)
    v['placement in the log'] = 'as planned' if where == WANT[kind(name)] else 'not in the log' if not where else 'NOT AS PLANNED'
    f = next(iter(m.folder(name).glob('system-*.jsonl')), None)
    if f:
        test = sp.test_of(f)
        sel = [x['cores'] for x in sp.load(f)[1] if test and test['t0'] <= x['t'] <= test['t1'] and not any(a <= x['t'] <= b for a, b in test['skip']) and len(x.get('cores') or []) == 32]
        load = lambda cpus: f"{S.mean(S.mean(c[i] or 0 for i in cpus) for c in sel):.0f}%" if sel else '-'
        v['load of CPU 0 / 16 (one core)'] = f'{load([0])} / {load([16])}'
        v['load of CPU 15 / 31 (one core)'] = f'{load([15])} / {load([31])}'
        v['load of CPUs 1-14 / 17-30, mean'] = f'{load(range(1, 15))} / {load(range(17, 31))}'
    return v, r

def verdict(a, b, lower):
    d = 100 * (S.mean(a) / S.mean(b) - 1)
    clear = abs(d) > 3 and (min(a) > max(b) or max(a) < min(b))
    return f'{d:+.1f}%', 'undecided' if not clear else 'apart better' if (d > 0) != lower else 'same better'

def tables():
    import system_probe as sp
    if not any(m.done(n) for n in PLAN): raise SystemExit('no run is done')
    cell = lambda x: '-' if x is None else x if isinstance(x, str) else f'{x:,}' if isinstance(x, int) else f'{x:,.{0 if x >= 500 else 1 if x >= 20 else 2}f}'
    for x, title in (('12', '1+2 (`c3df14-32`)'), ('11-16', '1+1 at 16 GB, simulated (`11-16`)')):
        names = sorted((n for n in PLAN if setup(n) == x and m.done(n)), key=lambda n: (kind(n) != 'same', n))
        if not names: continue
        V = {n: values(n)[0] for n in names}
        print(f'\n## {title}\n')
        if len(names) == 4:
            print('| | same core, both runs | apart, both runs | apart against same | |\n|---|---:|---:|---:|---|')
            for k, lower in (('thinking, tok/s', False), ('tool calls, tok/s', False), ('Prompts, average of all, tok/s', False), ('reading, s', True)):
                a, b = ([V[n][k] for n in names if kind(n) == w] for w in ('apart', 'same'))
                print(f"| {k} | {' / '.join(map(cell, b))} | {' / '.join(map(cell, a))} | " + ' | '.join(verdict(a, b, lower)) + ' |')
        else: print('not all four runs are done: no verdict')
        print('\n| | ' + ' | '.join(names) + ' |\n|---|' + '---:|' * len(names))
        for k in dict.fromkeys(k for n in names for k in V[n]): print(f'| {k} | ' + ' | '.join(cell(V[n].get(k)) for n in names) + ' |')
    idle = O / 'system-idle.jsonl'
    if idle.is_file() and sp.idle_cpu_w(idle): print('\n' + sp.jtok_note(sp.idle_cpu_w(idle)) + ' The 16 GB are simulated.')

if __name__ == '__main__':
    a = sys.argv[1:]
    if a == ['configs']: configs()
    elif a == ['series']: series()
    elif len(a) == 2 and a[0] == 'run' and a[1] in PLAN: one(a[1])
    elif a == ['tables']: tables()
    else: raise SystemExit(__doc__)
