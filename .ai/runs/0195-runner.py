#!/usr/bin/env python3
"""Report 0195: the C++ agent session on the 4070 alone, one R9700 and 1+1 at 16 GB (simulated), each with 8 CPU cores.  Three replays, fixed in advance.

    0195-runner.py configs             takes report 0194's configurations nv-c8, r9700-c8 and 11-16-c8, checks them and the recording, writes configs/; exit 3: not as expected
    0195-runner.py series              an idle minute (no model loaded), then the runs of PLAN that are not done, in that order
    0195-runner.py run NAME            one run (report 0164's runner, with its checks)
    0195-runner.py tables              the three runs, and beside them the runs with 16 cores on the same session that exist already (reports 0192 and 0193: 11-16 only)

The work: session-0156b (C++) from its start, 54 requests, as in reports 0192 and 0193.  8 cores: the main thread on CPU 0 and 7 workers (--pool-cores 1-7).
A series stops at the first run that fails, whose after-run check is not normal, or whose engines name another placement than planned.
To stop after the current run: touch out/handoff-0195/stop"""
import importlib.util, json, os, runpy, statistics as S, subprocess, sys, time
from pathlib import Path
here = Path(__file__).resolve()
R = here.parents[2]
O = R / 'out/handoff-0195'
def load(name):
    s = importlib.util.spec_from_file_location('m' + name.replace('-', ''), here.with_name(name + '.py')); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
    return m
m, q = load('0192-runner'), load('0194-runner')           # the replay's values; the configurations and placements
m.O = O
PLAN = ('nv-c8', 'r9700-c8', '11-16-c8')
OLD = [(R / 'out/handoff-0192', '256k-1'), (R / 'out/handoff-0192', '256k-2'), (R / 'out/handoff-0193', '11-16-same-1'), (R / 'out/handoff-0193', '11-16-same-2')]

def placement(name):
    import re
    t = next((t for t in (m.read(x) for x in (m.folder(name) / f'run-state/{name}/engine.log', O / f'run-state/{name}/engine.log')) if t), '')
    return {(int(h), tuple(sorted(map(int, w.split(','))))) for w, h in re.findall(r'pool workers on logical processors ([\d,]+), the host thread on (\d+)', t)}

def configs():
    options = load('0175-configs').options
    import replay_session
    if not m.REC.is_file(): m.stop('missing: the recording of session-0156b')
    if len(replay_session.load(m.REC)[:m.LIMIT]) != m.LIMIT: m.stop('the recording has fewer requests than expected')
    (O / 'configs').mkdir(parents=True, exist_ok=True)
    for name in PLAN:
        src = q.O / f'configs/{name}.json'
        if not src.is_file(): m.stop(f"missing: report 0194's configuration {name}; `0194-runner.py configs` writes it")
        c = json.loads(src.read_text())
        o, front = options(c['args']), name.startswith('11')
        bad = [f'{k}: {o.get(k)}, expected {v}' for k, v in {'--pool-cores': '1-7', '--max-context': '262144', '--front-layers': '14' if front else None}.items() if o.get(k) != v]
        if front and o.get('--vram-reserve-mib') != '16950': bad.append(f"--vram-reserve-mib: {o.get('--vram-reserve-mib')}")
        if c['env'].get('HSA_ENABLE_SDMA') != '0' or c.get('drafting') != 'mtp' or 'STRATA_MIXED_PF_PLAN' in c['env']: bad.append('environment or drafter')
        if Path(c['exe']).resolve() != (m.CUDA if name.startswith('nv') else m.HIP).resolve(): bad.append('another engine')
        if bad: m.stop(f'{name} is not the expected configuration: ' + ', '.join(bad))
        c['cwd'] = str(O / 'run-state' / name); c['log'] = str(O / 'run-state' / name / 'engine.log')
        (O / f'configs/{name}.json').write_text(json.dumps(c, indent=2) + '\n')
        print(f'{name}: ' + ', '.join(f'{k} {v}'.strip() for k, v in sorted(o.items()) if '/' not in v))
    print('runs with 16 cores found: ' + (', '.join(n for d, n in OLD if (d / f'replay-{n}/summary.md').is_file()) or 'none'))

def one(name):
    import cache_drop
    a = json.loads((O / f'configs/{name}.json').read_text())['args']
    cache_drop.drop(sorted({str(Path(a[i + 1]).parent if k != '--pack' else a[i + 1]) for i, k in enumerate(a[:-1]) if k in ('--native', '--ple-gguf', '--pack')}))
    os.environ.update(HANDOFF='handoff-0195', RECORDING=str(m.REC), REPLAY_ARGS=f'--start 0 --limit {m.LIMIT} --as-live --length own --sampling recorded')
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
              + ('as planned' if where == q.want(name) else 'not in the log' if not where else f'NOT AS PLANNED: {sorted(where)}'), flush=True)
        if not ok or where and where != q.want(name): sys.exit(1)
    print('all done', flush=True)

def tables():
    import system_probe as sp
    names = [n for n in PLAN if m.done(n)]
    if not names: raise SystemExit('no run is done')
    cell = lambda x: '-' if x is None else x if isinstance(x, str) else f'{x:,}' if isinstance(x, int) else f'{x:,.{0 if x >= 500 else 1 if x >= 20 else 2}f}'
    def values(name):
        v, r = m.values(name)
        for k in ('context the engine reports', 'answers shortened to the context'): v.pop(k)
        steps = sum((x.get('predicted_n') or 0) - (x.get('draft_accepted') or 0) for x in r)
        v['writing: ms per step'] = sum(x.get('predicted_ms') or 0 for x in r) / steps if steps else None
        return v
    title = {'nv-c8': '4070 alone', 'r9700-c8': 'one R9700', '11-16-c8': '1+1, 16 GB (simulated)'}
    V = {n: values(n) for n in names}
    print('## The C++ session with 8 cores\n\n| | ' + ' | '.join(title[n] for n in names) + ' |\n|---|' + '---:|' * len(names))
    for k in dict.fromkeys(k for n in names for k in V[n]): print(f'| {k} | ' + ' | '.join(cell(V[n].get(k)) for n in names) + ' |')
    idle = O / 'system-idle.jsonl'
    if idle.is_file() and sp.idle_cpu_w(idle): print('\n' + sp.jtok_note(sp.idle_cpu_w(idle)) + ' The 16 GB are simulated.')
    W = []
    for d, n in OLD:
        m.O = d
        if m.done(n): W.append((f'{d.name[-4:]} {n}', values(n)))
    m.O = O
    if W and '11-16-c8' in V:
        print('\n## 1+1 at 16 GB: 8 cores against the runs with 16 cores, same session and engines, another day\n\n| | 8 cores | ' + ' | '.join(n for n, _ in W) + ' | 16 cores, mean (range) | difference |\n|---|---:|' + '---:|' * (len(W) + 2))
        for k in ('thinking, tok/s', 'tool calls, tok/s', 'Prompts, average of all, tok/s', 'reading, s', 'writing: ms per step', 'drafts accepted, %', 'expert hits in decode, %', 'W, cards in use and CPU', 'J/tok*'):
            a, b = V['11-16-c8'].get(k), [v.get(k) for _, v in W]
            x = [y for y in b if y]
            out = '' if not a or not x else ' (outside the range)' if a < min(x) or a > max(x) else ' (inside the range)'
            print(f'| {k} | {cell(a)} | ' + ' | '.join(map(cell, b)) + f" | {cell(S.mean(x)) if x else '-'}{f' ({cell(min(x))}-{cell(max(x))})' if x else ''} | " + (f'{100 * (a / S.mean(x) - 1):+.1f}%{out}' if a and x else '-') + ' |')
        print('| CPU: W (busy %) | ' + cell(V['11-16-c8'].get('CPU: W (busy %)')) + ' | ' + ' | '.join(cell(v.get('CPU: W (busy %)')) for _, v in W) + ' | - | - |')

if __name__ == '__main__':
    a = sys.argv[1:]
    if a == ['configs']: configs()
    elif a == ['series']: series()
    elif len(a) == 2 and a[0] == 'run' and a[1] in PLAN: one(a[1])
    elif a == ['tables']: tables()
    else: raise SystemExit(__doc__)
