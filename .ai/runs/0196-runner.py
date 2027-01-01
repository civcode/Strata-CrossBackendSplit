#!/usr/bin/env python3
"""Report 0196: STRATA_MIXED_KEEP_AWAKE_MS (an empty kernel every ms for the second R9700 while it waits) off and on, and stopping a split engine twice.
Twelve runs, fixed in advance.

    0196-runner.py configs             checks the source configurations, the engines and the recording, writes configs/; exit 3: not as expected
    0196-runner.py series              an idle minute (no model loaded), then the runs of PLAN that are not done, in that order
    0196-runner.py run NAME            one run
    0196-runner.py tables              the tables and the verdicts

  ab-12, ab-2x         0196-ab.py on one server: 1+2 (c3df14-32), and the two R9700s without the 4070
  off-1 ... on-3       1+2, a replay each of session-0156b from its start, 54 requests, as in reports 0192 to 0195
  stop-SETUP-HOW       0196-stop.py: Ctrl+C twice, or the terminal closed, in the middle of an answer; 1+2 and 1+1 at 32 GB

A series stops at the first run that fails or whose after-run check is not normal; an ab run with an unusable text (exit 4) is noted and the series goes on.  To stop after the current run: touch out/handoff-0196/stop
The rule, fixed before the runs: turning the option on by default for 1+2 is recommended only if ab-12 says it helps, neither thinking nor tool calls of the replays are
more than 3% slower with it (means), J/tok is at most 2% higher, and there are no new errors."""
import copy, importlib.util, json, os, re, runpy, statistics as S, subprocess, sys, time
from pathlib import Path
here = Path(__file__).resolve()
R = here.parents[2]
O = R / 'out/handoff-0196'
def load(name):
    s = importlib.util.spec_from_file_location('m' + name.replace('-', '_'), here.with_name(name + '.py')); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
    return m
m = load('0192-runner')
m.O = O                                                  # its folders, checks and values, for this handoff's runs
SWITCH = O / 'switch'
HIP, CUDA = O / 'hip/strata', R / 'out/handoff-0190/cuda/strata'
SRC = {'12': R / 'out/handoff-0174/configs/b-late-12.json', '11': R / 'out/handoff-0179/configs/32-off.json', '2x': R / 'out/handoff-0172/configs/2x.json'}
AB, REPLAYS = ('ab-12', 'ab-2x'), ('off-1', 'on-1', 'on-2', 'off-2', 'off-3', 'on-3')
STOPS = ('stop-12-ctrlc', 'stop-12-close', 'stop-11-ctrlc', 'stop-11-close')
PLAN = ('ab-12', *REPLAYS, 'ab-2x', *STOPS)
KEY = 'STRATA_MIXED_KEEP_AWAKE_MS'
setup = lambda name: '12' if name in REPLAYS else name.split('-')[1]

def done(name):
    if name in STOPS: return (O / f'stops/{name}.done').is_file()
    return m.done(name)

def invalid(name):
    """an ab run that came to its end with at least one text that cannot be used, and nothing wrong with the cards"""
    s = m.read(m.folder(name) / 'summary.md') if name in AB else ''
    return f'| {name} | 4 |' in s and '| normal |' in s

def configs():
    c89, options = load('0189-configs'), load('0175-configs').options
    for x in (HIP, CUDA, *SRC.values(), m.REC):
        if not x.is_file(): m.stop(f'missing: {x.name} ({x.parent.name})')
    if b'keep awake: every' not in HIP.read_bytes(): m.stop('this HIP engine does not have the option')
    old, made = R / 'out/handoff-0191/hip/strata', {}
    for name, src in SRC.items():
        c = json.loads(src.read_text())
        a = c['args'] = [str(x) for x in c['args']]
        o, e = options(a), c['env']
        bad = [f'{k}: {o.get(k)}, expected {v}' for k, v in {'--max-context': '262144', '--front-layers': None if name == '2x' else '14', 'front:--expert-cache': None if name == '2x' else '7168'}.items() if o.get(k) != v]
        bad += c89.wrong('12', c) if name == '12' else []
        if name == '11' and (o.get('--pipeline-windows') != '0' or o.get('--vram-reserve-mib') not in (None, '700')): bad.append(f"--pipeline-windows {o.get('--pipeline-windows')}, --vram-reserve-mib {o.get('--vram-reserve-mib')}")
        if name == '2x' and ('--front-exe' in o or not c.get('layer_split') or o.get('--pipeline-windows') not in (None, '2')): bad.append(f"front stage, layer_split {c.get('layer_split')} or --pipeline-windows {o.get('--pipeline-windows')}")
        bad += [f'{k} is set' for k in (KEY, 'STRATA_PIPELINE_DEBUG', 'STRATA_ENGINE_NICE') if k in e or k in os.environ]
        if e.get('HSA_ENABLE_SDMA') != '0' or c.get('drafting') != 'mtp' or (c.get('parallel') or 1) != 1: bad.append('SDMA, drafter or parallel')
        if bad: m.stop(f'{name} is not the expected configuration: ' + ', '.join(bad))
        dirs = c.get('lib_dirs') or []
        if c89.libraries(old, dirs) != c89.libraries(HIP, dirs): m.stop(f"{name}: NOT the same library files as report 0191's HIP engine")
        for k in ('STRATA_MIXED_CKPT_AHEAD', 'STRATA_SPLIT_TIMING', 'STRATA_MIXED_PF_PLAN'): e.pop(k, None)
        c['exe'] = str(HIP)
        if name != '2x':
            a[c89.host(a, '--front-exe') + 1] = str(CUDA)
            e['STRATA_MIXED_PF_PLAN'] = '700'            # as setup writes it
        made[name] = c
        print(f"\n{name}: options " + ', '.join(f'{k} {v}'.strip() for k, v in sorted(options(a).items()) if '/' not in v))
        print('  env: ' + ' '.join(f'{k}={v}' for k, v in sorted(e.items()) if '/' not in str(v)), '| layer_split', c.get('layer_split'), '| gpu', c.get('gpu'))
    (O / 'configs').mkdir(parents=True, exist_ok=True)
    SWITCH.write_text('pw=2 awake=0\n')
    for name in PLAN:
        c = copy.deepcopy(made[setup(name)])
        if name not in STOPS: c['env']['STRATA_DECODE_TIMING'] = '1'      # a few lines per request, in every run alike
        if name in AB: c['env'].update(STRATA_PIPELINE_DEBUG='1', STRATA_PIPELINE_SWITCH=str(SWITCH))
        if name.startswith('on-'): c['env'][KEY] = '1'
        if name in STOPS: c['engine_silence_s'] = 0
        c['cwd'] = str(O / 'run-state' / name); c['log'] = str(O / 'run-state' / name / 'engine.log')
        (O / f'configs/{name}.json').write_text(json.dumps(c, indent=2) + '\n')
    print('\nplan: ' + ', '.join(PLAN))

def drop_cache(name):
    import cache_drop
    a = json.loads((O / f'configs/{name}.json').read_text())['args']
    cache_drop.drop(sorted({str(Path(a[i + 1]).parent if k != '--pack' else a[i + 1]) for i, k in enumerate(a[:-1]) if k in ('--native', '--ple-gguf', '--pack')}))

def one(name):
    if name in STOPS: return stop_test(name)
    import bench_set
    drop_cache(name)
    os.environ.update(HANDOFF='handoff-0196', RECORDING=str(m.REC), REPLAY_ARGS=f'--start 0 --limit {m.LIMIT} --as-live --length own --sampling recorded')
    if name in AB:
        client = [bench_set.python(), str(here.with_name('0196-ab.py')), '--url', '{url}', '--switch-file', str(SWITCH)]
        bench_set.replay = lambda n, cfg, args, res, sdma_on=False: bench_set.served(n, cfg, res, sdma_on, client + ['--log', json.loads(Path(cfg).read_text())['log'], '--out', str(res)])
    sys.argv = [sys.argv[0], 'replay', name]
    runpy.run_path(str(here.with_name('0164-runner.py')), run_name='__main__')

def stop_test(name):
    import after_run
    drop_cache(name)
    d = O / 'stops'
    d.mkdir(parents=True, exist_ok=True)
    c = json.loads((O / f'configs/{name}.json').read_text())
    Path(c['cwd']).mkdir(parents=True, exist_ok=True)
    cfg = d / f'{name}.config.json'
    cfg.write_text(json.dumps(c, indent=1) + '\n')       # (a copy: the shared memory's name is written into it)
    state = after_run.begin()
    (d / f'{name}.state.json').write_text(json.dumps(state))
    rc = subprocess.run([sys.executable, str(here.with_name('0196-stop.py')), 'run', str(cfg), str(d / f'{name}.json'), name.rsplit('-', 1)[1]], cwd=R).returncode
    try: found = after_run.end(state)[0]
    except after_run.CheckError: time.sleep(5); found = after_run.end(state)[0]
    r = json.loads((d / f'{name}.json').read_text()) if (d / f'{name}.json').is_file() else {}
    (d / f'{name}.json').write_text(json.dumps({**r, 'exit': rc, 'after_run': '; '.join(found) or 'normal'}, indent=1) + '\n')
    print(f'{name}: exit {rc}, after-run check: ' + ('; '.join(found) or 'normal'), flush=True)
    if rc not in (0, 1) or 'kill_calls' not in r or found: sys.exit(1)      # still running, no test, or a symptom: nothing more is started
    (d / f'{name}.done').write_text(f'{rc}\n')           # exit 1 is a result, not a failed run

def series():
    if any(not (O / f'configs/{n}.json').is_file() for n in PLAN): raise SystemExit('run `configs` first')
    idle = O / 'system-idle.jsonl'
    if not idle.is_file():                               # the CPU's base draw, for J/tok
        p = subprocess.Popen([sys.executable, str(R / 'mixed_split/tools/system_probe.py'), 'sample', '--out', str(idle), '--root', str(os.getpid())])
        time.sleep(float(os.environ.get('IDLE_S', 62)))
        p.terminate(); p.wait()                          # not a GPU process
    for name in PLAN:
        if (O / 'stop').exists(): print('stop: found the file; nothing more is started', flush=True); return
        if done(name): print(f'{name}: done, skipped', flush=True); continue
        if invalid(name): print(f'{name}: ran, measurement not valid, skipped', flush=True); continue
        if m.folder(name).is_dir() or (O / f'stops/{name}.json').is_file(): print(f'{name}: failed before; look at its results', flush=True); sys.exit(1)
        t = time.time()
        rc = subprocess.run([sys.executable, str(here), 'run', name], cwd=R).returncode
        ok = rc == 0 and done(name)
        if not ok and invalid(name): print(f'{name}: measurement not valid (exit 4), after-run check normal; the series goes on', flush=True); continue
        print(f"{time.strftime('%H:%M')} {name}: exit {rc}, {'done' if ok else 'NOT DONE'}, {(time.time() - t) / 60:.1f} min", flush=True)
        if not ok: sys.exit(1)
    print('all done', flush=True)

def engine_log(name):
    return next((t for t in (m.read(x) for x in (m.folder(name) / f'run-state/{name}/engine.log', O / f'run-state/{name}/engine.log')) if t), '')

def values(name):
    import system_probe as sp
    v, _ = m.values(name)
    for k in ('context the engine reports', 'K/V streaming', 'answers shortened to the context', 'expert hits in decode, %'): v.pop(k)
    t = engine_log(name)
    w = [(int(a), int(b)) for a, b in re.findall(r'strata pipeline: (\d+) windows in (\d+) ms \(', t)]
    r = [(int(n), float(x), int(a), int(b)) for n, x, a, b in re.findall(r'rested (\d+) times, ([\d.]+) ms on average, (\d+) times for 2 ms or more, (\d+) for 5 ms or more', t)]
    k = [int(x) for x in re.findall(r'keep awake: every [\d.]+ ms, (\d+) empty kernels', t)]
    n = sum(x[0] for x in r)
    v['ms per window'] = sum(b for _, b in w) / sum(a for a, _ in w) if w else None
    v['rest of the second R9700 before a window, ms'] = sum(x[0] * x[1] for x in r) / n if n else None
    v['rests of 2 ms / 5 ms and more'] = f'{100 * sum(x[2] for x in r) / n:.0f}% / {100 * sum(x[3] for x in r) / n:.0f}%' if n else None
    v['empty kernels'] = f'{sum(k):,}' if k else 'off'
    f = next(iter(m.folder(name).glob('system-*.jsonl')), None)
    if f:
        test = sp.test_of(f)
        sel = [x for x in sp.load(f)[1] if test and test['t0'] <= x['t'] <= test['t1'] and not any(a <= x['t'] <= b for a, b in test['skip'])]
        for g in sorted({g['name'] for x in sel for g in x['gpu']}):
            mine = [y for x in sel for y in x['gpu'] if y['name'] == g]
            pct, rpm = sp.avg(y.get('fan_pct') for y in mine), sp.avg(y.get('fan_rpm') for y in mine)
            v[f'{g}: fan'] = ', '.join(x for x in (f'{pct:.0f}%' if pct is not None else '', f'{rpm:,.0f} RPM' if rpm is not None else '') if x) or '-'
    return v

def ab_power(name):
    """W while the counted requests wrote, off against on"""
    w = load('0190-runner'); w.O = O
    rows = [r for r in json.loads((m.folder(name) / f'results/{name}/ab.json').read_text()) if r['round'] > 0]
    if not rows: return
    print('\n| W while writing, all counted requests | ' + 'cards in use and CPU | J per 1,000 tokens written | by card (busy %) |\n|---|---:|---:|---|')
    for way in ('off', 'on'):
        mine = [r for r in rows if r['way'] == way]
        v = [x for x in w.watts(name, [(r['t_write'], r['t1']) for r in mine]) if x[0]]
        s = sum(x[0] for x in v)
        if not s: print(f'| {way} | - | - | - |'); continue
        cards = '; '.join(f'{c} {sum(x[2].get(c, 0) for x in v) / s:.0f}' + (f' ({sum(x[3].get(c, 0) for x in v) / s:.0f}%)' if c != 'CPU' else '') for c in sorted(v[0][2]))
        print(f"| {way} | {sum(x[1] for x in v) / s:.0f} | {1000 * sum(x[1] for x in v) / sum(r['n'] for r in mine):,.0f} | {cards} |")

def tables():
    import system_probe as sp
    if not any(done(n) for n in PLAN): raise SystemExit('no run is done')
    cell = lambda x: '-' if x is None else x if isinstance(x, str) else f'{x:,}' if isinstance(x, int) else f'{x:,.{0 if x >= 500 else 1 if x >= 20 else 2}f}'
    ab = load("0196-ab")
    def ab_table(name, title):
        if not done(name) and not invalid(name): return
        if invalid(name): title += ': NOT VALID for every text'
        print(f'\n## {title}\n', flush=True); ab.show(m.folder(name) / f'results/{name}/ab.json'); ab_power(name)
    ab_table('ab-12', '1+2 (`c3df14-32`), the same request off and on in turn')
    names = sorted((n for n in REPLAYS if done(n)), key=lambda n: (not n.startswith('off'), n))
    if names:
        V = {n: values(n) for n in names}
        print('\n## 1+2, replays of the C++ session\n')
        if len(names) == len(REPLAYS):
            side = lambda k, w: [V[n][k] for n in names if n.startswith(w + '-')]
            print('| | off, three runs | on, three runs | on against off | more than 3% and all runs apart |\n|---|---:|---:|---:|---|')
            for k in ('thinking, tok/s', 'tool calls, tok/s', 'Prompts, average of all, tok/s', 'reading, s', 'ms per window', 'W, cards in use and CPU', 'J/tok*'):
                a, b = side(k, 'on'), side(k, 'off')
                if None in a + b: print(f'| {k} | - | - | - | |'); continue
                d = 100 * (S.mean(a) / S.mean(b) - 1)
                print(f"| {k} | {' / '.join(map(cell, b))} | {' / '.join(map(cell, a))} | {d:+.1f}% | " + ('yes' if abs(d) > 3 and (min(a) > max(b) or max(a) < min(b)) else 'no') + ' |')
        else: print('not all six replays are done: no comparison')
        print('\n| | ' + ' | '.join(names) + ' |\n|---|' + '---:|' * len(names))
        for k in dict.fromkeys(k for n in names for k in V[n]): print(f'| {k} | ' + ' | '.join(cell(V[n].get(k)) for n in names) + ' |')
        idle = O / 'system-idle.jsonl'
        if idle.is_file() and sp.idle_cpu_w(idle): print('\n' + sp.jtok_note(sp.idle_cpu_w(idle)))
    ab_table('ab-2x', 'Two R9700s without the 4070, the same request off and on in turn')
    got = [n for n in STOPS if done(n)]
    if got:
        print('\n## Stopping in the middle of an answer\n\n| | engine ended after, s | server ended after, s | force-kill wanted | engine ended by itself | tokens before the stop | after-run check |\n|---|---:|---:|---|---|---:|---|')
        for n in got:
            r = json.loads((O / f'stops/{n}.json').read_text())
            print(f"| {n[5:]} | {cell(r.get('engine_ended_after_s'))} | {cell(r.get('server_ended_after_s'))} | {len(r['kill_calls']) or 'no'} | {'yes' if r['exit'] == 0 else 'NO'} | {cell(r.get('tokens_before_the_stop'))} | {r['after_run']} |")

if __name__ == '__main__':
    a = sys.argv[1:]
    if a == ['configs']: configs()
    elif a == ['series']: series()
    elif len(a) == 2 and a[0] == 'run' and a[1] in PLAN: one(a[1])
    elif a == ['tables']: tables()
    else: raise SystemExit(__doc__)
