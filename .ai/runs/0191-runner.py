#!/usr/bin/env python3
"""Report 0191: one run on 1+2 (c3df14-32), 0191-probe.py on one server.

    0191-runner.py configs HIP      checks report 0174's configuration and the new HIP engine, writes configs/stress-12.json; exit 3: not as expected
    0191-runner.py run              the run (report 0164's runner, with its checks); done already: nothing is started
    0191-runner.py tables           the tables

The front stage's engine is report 0190's: nothing in it changed."""
import json, os, re, runpy, sys
from pathlib import Path
here = Path(__file__).resolve()
R = here.parents[2]
O, NAME = R / 'out/handoff-0191', 'stress-12'
CUDA = R / 'out/handoff-0190/cuda/strata'
SRC = R / 'out/handoff-0174/configs/b-late-12.json'
RATIO, SWITCH, CFG = O / 'ratio', O / 'switch', O / f'configs/{NAME}.json'
FOLDER = O / f'replay-{NAME}'
sys.path[:0] = [str(R / 'mixed_split/tools'), str(R / 'serve')]
old = runpy.run_path(str(here.with_name('0189-configs.py')), run_name='configs')

def done():
    p = FOLDER / 'summary.md'
    s = p.read_text() if p.is_file() else ''
    return f'| {NAME} | 0 |' in s and '| normal |' in s

def configs(hip):
    hip = Path(hip).resolve()
    for x in (hip, CUDA):
        if not x.is_file(): raise SystemExit(f'no engine {x}')
    c = json.loads(SRC.read_text())
    dirs = c.get('lib_dirs') or []
    if old['libraries'](R / 'out/handoff-0190/hip/strata', dirs) != old['libraries'](hip, dirs):
        print("NOT the same library files as report 0190's HIP engine"); sys.exit(3)
    if bad := old['wrong']('12', c):
        print('not the tested configuration:', ', '.join(bad)); sys.exit(3)
    if b'finite check (%s)' not in hip.read_bytes():
        print('this HIP engine does not have the check'); sys.exit(3)
    a, e = c['args'], c['env']
    c['exe'] = str(hip); a[old['host'](a, '--front-exe') + 1] = str(CUDA)
    for k in ('STRATA_MIXED_CKPT_AHEAD', 'STRATA_SPLIT_TIMING'): e.pop(k, None)
    e.update(STRATA_MIXED_PF_PLAN=f'@{RATIO}', STRATA_PIPELINE_DEBUG='1', STRATA_PIPELINE_SWITCH=str(SWITCH), STRATA_MIXED_NF_CHECK='3')
    i = old['host'](a, '--conversation-cache-mib')             # nothing is parked between the texts
    if i is not None: a[i + 1] = '0'
    else: a[old['host'](a, '--front-exe'):old['host'](a, '--front-exe')] = ['--conversation-cache-mib', '0']
    c['cwd'] = str(O / 'run-state' / NAME); c['log'] = str(O / 'run-state' / NAME / 'engine.log')
    CFG.parent.mkdir(parents=True, exist_ok=True)
    RATIO.write_text('0\n'); SWITCH.write_text('pw=2\n')
    CFG.write_text(json.dumps(c, indent=2) + '\n')
    print('written:', CFG.relative_to(R))

def run():
    if done(): print('done already'); return
    if FOLDER.is_dir(): raise SystemExit('it failed before; look at its summary.md')
    import bench_set, cache_drop
    a = json.loads(CFG.read_text())['args']
    cache_drop.drop(sorted({str(Path(a[i + 1]).parent if k != '--pack' else a[i + 1]) for i, k in enumerate(a[:-1]) if k in ('--native', '--ple-gguf', '--pack')}))
    (rec,) = (R / 'out/handoff-0183/recordings/live-1').glob('session-*.jsonl')      # (the runner asks for one; nothing is replayed)
    os.environ.update(HANDOFF='handoff-0191', RECORDING=str(rec), REPLAY_ARGS='')
    client = [bench_set.python(), str(here.with_name('0191-probe.py')), '--url', '{url}', '--ratio-file', str(RATIO), '--switch-file', str(SWITCH)]
    bench_set.replay = lambda n, cfg, args, res, sdma_on=False: bench_set.served(n, cfg, res, sdma_on, client + ['--out', str(res)])
    sys.argv = [sys.argv[0], 'replay', NAME]
    runpy.run_path(str(here.with_name('0164-runner.py')), run_name='__main__')

def tables():
    probe = runpy.run_path(str(here.with_name('0191-probe.py')), run_name='probe')
    logs = [p for p in (FOLDER / f'run-state/{NAME}/engine.log', O / f'run-state/{NAME}/engine.log') if p.is_file()]
    probe['show'](FOLDER / f'results/{NAME}/probe.json', logs[0])
    t = logs[0].read_text(errors='replace')
    pause = [int(x) for x in re.findall(r'paused the GPU for (\d+) ms', t)]
    print(f"\ndriver pauses {len(pause)}, {sum(pause) / 1000:.1f} s; window or link errors: {len(re.findall('(?i)window never finished|link error', t))}; prefix marks ignored: {t.count('pin=')}")

if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) == 2 and a[0] == 'configs': configs(a[1])
    elif a == ['run']: run()
    elif a == ['tables']: tables()
    else: raise SystemExit(__doc__)
