#!/usr/bin/env python3
"""Report 0189: the configurations of its runs, from report 0174's c3df14-32 (`12`) and 1+1 at 32 GB (`11-32`), on report 0176's engines (old) and the new
ones.  Writes configs/, plan.txt (MODE NAME, in order) and prints what each run changes; exit 3 where a source is not the tested configuration.

    0189-configs.py HIP CUDA         the two new strata binaries (out/handoff-0189/...)"""
import copy, json, os, re, subprocess, sys
from pathlib import Path
R = Path(__file__).resolve().parents[2]
O = R / 'out/handoff-0189'
SRC = {'12': R / 'out/handoff-0174/configs/b-late-12.json', '11-32': R / 'out/handoff-0174/configs/b-late-11-32.json'}
OLD = R / 'out/handoff-0176/clone'
T, ALL, SPREAD = {'STRATA_SPLIT_TIMING': '1'}, {'STRATA_MIXED_DRAFT_ROWS_ALL': '1'}, ('--prompt-cache-spread',)
#        mode      name             setup    engines  environment   options
# the first eight ran on 2026-12-26 and are done (the four e runs shared too little to borrow: replaced by e2); the 20 others are the second part
PLAN = [('borrow', 'e-old',         '11-32', 'old',   {},           ()),
        ('borrow', 'e-old-fresh',   '11-32', 'old',   {},           ()),
        ('borrow', 'e-new',         '11-32', 'new',   {},           ()),
        ('borrow', 'e-new-fresh',   '11-32', 'new',   {},           ()),
        ('replay', 'b-spread',      '12',    'new',   T,            SPREAD),
        ('replay', 'c12-old-1',     '12',    'old',   {},           ()),
        ('replay', 'c12-new',       '12',    'new',   {},           ()),
        ('replay', 'c12-old-2',     '12',    'old',   {},           ()),
        ('borrow', 'e2-old',        '11-32', 'old',   {},           ()),
        ('borrow', 'e2-old-fresh',  '11-32', 'old',   {},           ()),
        ('borrow', 'e2-new',        '11-32', 'new',   {},           ()),
        ('borrow', 'e2-new-fresh',  '11-32', 'new',   {},           ()),
        ('replay', 'c11-old-a',     '11-32', 'old',   {},           ()),           # (c11-old-1 did not start: no memory for the arena)
        ('replay', 'c11-new',       '11-32', 'new',   {},           ()),
        ('replay', 'c11-old-b',     '11-32', 'old',   {},           ()),
        ('replay', 't12-old',       '12',    'old',   T,            ()),
        ('replay', 't12-new',       '12',    'new',   T,            ())]
PLAN += [('quick', f'd12-{k}-{n}',  '12',    'new',   e,            ()) for n in (1, 2, 3) for k, e in (('skip', {}), ('all', ALL))]
PLAN += [('quick', 'd11-skip',      '11-32', 'new',   {},           ()),
         ('quick', 'd11-all',       '11-32', 'new',   ALL,          ()),
         ('quick', 'n12-skip',      '12',    'new',   T,            ()),           # the two counters: calls not sent, and calls for which no cell was built
         ('quick', 'n12-all',       '12',    'new',   {**T, **ALL}, ()),
         ('ask',   'a-pw1',         '11-32', 'new',   {},           ('--pipeline-windows', '1'))]      # last: it may refuse to start

def host(a, key):
    """index of the host's own option (not one passed on with --front-arg), or None"""
    hits = [i for i, x in enumerate(a) if x == key and (i == 0 or a[i - 1] != '--front-arg')]
    assert len(hits) < 2, (key, hits)
    return hits[0] if hits else None

def wrong(setup, c):
    a, e, bad = c['args'], c['env'], []
    value = lambda k: None if host(a, k) is None else a[host(a, k) + 1]
    want = {'HSA_ENABLE_SDMA': '0'}
    # the drafter on the 4070: with one AMD card STRATA_MTP_STAGE0=1 says the same (front_drafter_wanted in generate.cpp); report 0174's 1+1 has it, setup writes the other (report 0175)
    if e.get('STRATA_MIXED_FRONT_DRAFTER') != '1' and not (setup == '11-32' and 'STRATA_MIXED_FRONT_DRAFTER' not in e and e.get('STRATA_MTP_STAGE0') == '1'):
        bad.append(f"the drafter is not on the 4070: STRATA_MIXED_FRONT_DRAFTER={e.get('STRATA_MIXED_FRONT_DRAFTER')}, STRATA_MTP_STAGE0={e.get('STRATA_MTP_STAGE0')}")
    want |= {'STRATA_MIXED_C3': '1', 'STRATA_MIXED_CHAIN_GATE': '1', 'STRATA_MIXED_FRONT_PRIO': '1'} if setup == '12' else {'STRATA_MIXED_RES_PATCH': '1', 'STRATA_HIP_ADAPT_KERNEL_COPY': '1'}
    bad += [f'{k}={e.get(k)}' for k, v in want.items() if e.get(k) != v]
    bad += [f'{k} {value(k)}' for k, v in {'--max-context': '262144', '--pipeline-windows': '2' if setup == '12' else '0'}.items() if value(k) != v]
    if setup == '12': bad += [f'{k} {value(k)}' for k, v in {'--front-layers': '14', '--mtp-window': '16384'}.items() if value(k) != v]
    if setup == '12' and str(c.get('layer_split')) != '32': bad.append(f"layer_split {c.get('layer_split')}")
    if host(a, '--prompt-cache-spread') is not None: bad.append('--prompt-cache-spread is there already')
    if c['drafting'] != 'mtp': bad.append(f"drafting {c['drafting']}")
    return bad

def libraries(exe, dirs):
    """{library: file} as the loader finds them for this engine with the configuration's lib_dirs (as serve/server.py sets them), without the engine's own"""
    env = {**os.environ, 'LD_LIBRARY_PATH': ':'.join([d for d in dirs if Path(d).is_dir()] + ([os.environ['LD_LIBRARY_PATH']] if os.environ.get('LD_LIBRARY_PATH') else []))}
    text = subprocess.run(['ldd', str(exe)], env=env, capture_output=True, text=True).stdout
    found = {n: f for n, f in re.findall(r'^\s*(\S+) => (not found|\S+)', text, re.M)}
    return {n: f if f == 'not found' else os.path.realpath(f) for n, f in found.items() if not f.startswith(str(exe.parent))}

if __name__ == '__main__':
    if len(sys.argv) != 3: raise SystemExit(__doc__)
    new = [Path(x).resolve() for x in sys.argv[1:]]
    exe = {'old': [OLD / 'engine/strata', OLD / 'engine-front/strata'], 'new': new}
    for x in exe['old'] + new:
        if not x.is_file(): raise SystemExit(f'no engine {x}')
    (O / 'configs').mkdir(parents=True, exist_ok=True)
    for setup, src in SRC.items():
        c = json.loads(src.read_text())
        if bad := wrong(setup, c):
            print(f'{setup} is not the tested configuration:', ', '.join(bad)); sys.exit(3)
        print(f'{setup}: from {src.relative_to(R)}, --prefill', c['args'][host(c['args'], '--prefill') + 1], '--mtp-window', c['args'][host(c['args'], '--mtp-window') + 1] if host(c['args'], '--mtp-window') is not None else 'not given')
    # old and new engines have to run on the same GPU libraries (the new HIP build has a search path of its own)
    dirs = json.loads(SRC['12'].read_text()).get('lib_dirs') or []
    for i, card in enumerate(('HIP', 'CUDA')):
        a, b = (libraries(exe[k][i], dirs) for k in ('old', 'new'))
        diff = {n: (a.get(n), b.get(n)) for n in sorted(set(a) | set(b)) if a.get(n) != b.get(n) or a.get(n) == 'not found'}
        print(f'{card} engines: {len(b)} libraries,', 'the same files' if not diff else 'NOT THE SAME: ' + '; '.join(f'{n}: old {x}, new {y}' for n, (x, y) in diff.items()))
        if diff: sys.exit(3)
    for mode, name, setup, which, env, opts in PLAN:
        c = copy.deepcopy(json.loads(SRC[setup].read_text()))
        a, e = c['args'], c['env']
        c['exe'] = str(exe[which][0]); a[host(a, '--front-exe') + 1] = str(exe[which][1])
        e.pop('STRATA_MIXED_CKPT_AHEAD', None)           # on by default in both
        e.pop('STRATA_SPLIT_TIMING', None)
        e.update(env)
        if opts and host(a, opts[0]) is not None: a[host(a, opts[0]) + 1] = opts[1]
        elif opts: a[host(a, '--front-exe'):host(a, '--front-exe')] = list(opts)
        c['cwd'] = str(O / 'run-state' / name); c['log'] = str(O / 'run-state' / name / 'engine.log')
        (O / 'configs' / f'{name}.json').write_text(json.dumps(c, indent=2) + '\n')
        print(f'{mode:6} {name:12} {setup:5} {which} engines', ' '.join(f'{k}={v}' for k, v in env.items()), ' '.join(opts))
    (O / 'plan.txt').write_text(''.join(f'{m} {n}\n' for m, n, *_ in PLAN))
