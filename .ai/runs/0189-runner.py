#!/usr/bin/env python3
"""Report 0189: its runs in the order of plan.txt, each one process with its own checks (report 0164's runner).

    0189-runner.py series [FIRST]    every run that is not done, from FIRST on
    0189-runner.py run MODE NAME     one run: replay, quick, borrow (0189-borrow.py) or ask (one short question)

A series stops at the first run that fails or whose after-run check is not normal.  Only the last one, a-pw1, may end without a server: a refusal to start
is one of its two right results.  To stop after the current run: touch out/handoff-0189/stop

Before each start the model files' pages are dropped from the file cache (posix_fadvise, reads nothing and needs no rights), so that the old engines find memory
for 1+1's shared arena after a run of 1+2 (c11-old-1 did not).  Not before d11-skip: that start shows whether the new engines manage without it."""
import json, os, runpy, subprocess, sys, time
from pathlib import Path
here = Path(__file__).resolve()
R = here.parents[2]
O = R / 'out/handoff-0189'
REC = Path(os.environ.get('RECORDINGS', '~/workspace/strata-local-archive/recordings')).expanduser() / 'session-20261222T125524Z.jsonl'      # session-0156b
ASK = """import json, sys, urllib.request
b = {'model': 'strata', 'messages': [{'role': 'user', 'content': 'Write one sentence about rivers.'}], 'max_tokens': 200, 'temperature': 0, 'chat_template_kwargs': {'enable_thinking': False}}
r = json.loads(urllib.request.urlopen(urllib.request.Request(sys.argv[1] + '/v1/chat/completions', json.dumps(b).encode(), {'Content-Type': 'application/json'}), timeout=300).read())
print('answer:', r['choices'][0]['message']['content'])"""
folder = lambda mode, name: O / f"{'quick' if mode == 'quick' else 'replay'}-{name}"

def done(mode, name):
    d = folder(mode, name)
    s = (d / 'summary.md').read_text() if (d / 'summary.md').is_file() else ''
    return f'| {name} | 0 |' in s and '| normal |' in s

def drop_cache(name):
    sys.path.insert(0, str(R / 'serve'))
    import cache_drop
    a = json.loads((O / f'configs/{name}.json').read_text())['args']
    paths = {str(Path(a[i + 1]).parent if k != '--pack' else a[i + 1]) for i, k in enumerate(a[:-1]) if k in ('--native', '--ple-gguf', '--pack')}
    free = lambda: next(int(l.split()[1]) >> 10 for l in open('/proc/meminfo') if l.startswith('MemFree'))
    before = free()
    n = cache_drop.drop(sorted(paths))
    print(f'{name}: file cache of {n} model files dropped, free RAM {before:,} -> {free():,} MiB', flush=True)

def one(mode, name):
    sys.path.insert(0, str(R / 'mixed_split/tools'))
    import bench_set
    os.environ.update(HANDOFF='handoff-0189', QUICK_ARGS='--think --long 64k,128k --runs 1', RECORDING=str(REC),
                      REPLAY_ARGS='--start 110 --limit 73 --as-live --length own --sampling recorded')
    if name != 'd11-skip': drop_cache(name)
    client = {'borrow': [bench_set.python(), str(here.with_name('0189-borrow.py')), '--url', '{url}', *(['--fresh'] if name.endswith('-fresh') else [])],
              'ask': [bench_set.python(), '-c', ASK, '{url}']}.get(mode)
    if client:
        bench_set.replay = lambda n, cfg, args, res, sdma_on=False: bench_set.served(n, cfg, res, sdma_on, client + (['--out', str(res)] if mode == 'borrow' else []))
    sys.argv = [sys.argv[0], 'quick' if mode == 'quick' else 'replay', name]
    runpy.run_path(str(here.with_name('0164-runner.py')), run_name='__main__')

if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) == 3 and a[0] == 'run':
        one(*a[1:])
    elif a and a[0] == 'series' and len(a) < 3:
        if not REC.is_file(): raise SystemExit(f'no recording {REC.name}')
        todo = [l.split() for l in (O / 'plan.txt').read_text().splitlines()]
        if len(a) == 2: todo = todo[[n for _, n in todo].index(a[1]):]
        for mode, name in todo:
            if (O / 'stop').exists(): print('stop: found the file; nothing more is started', flush=True); break
            if done(mode, name): print(f'{name}: done, skipped', flush=True); continue
            if folder(mode, name).is_dir(): print(f'{name}: failed before; look at its summary.md', flush=True); sys.exit(1)
            t = time.time()
            rc = subprocess.run([sys.executable, str(here), 'run', mode, name], cwd=R).returncode
            ok = rc == 0 and done(mode, name)
            print(f"{time.strftime('%H:%M')} {name}: exit {rc}, {'done' if ok else 'NOT DONE'}, {(time.time() - t) / 60:.1f} min", flush=True)
            if not ok: sys.exit(1)
        else: print('all done', flush=True)
    else:
        raise SystemExit(__doc__)
