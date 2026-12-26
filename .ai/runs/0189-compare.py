#!/usr/bin/env python3
"""Report 0189: the tables of its runs, as far as they are done.  Numbers only.      0189-compare.py [--out OUT]   (OUT: the folder handoff-0189, default out/handoff-0189)

The phases are tokens / seconds of the phase (phase_tps); no overall value (PROJECT.md).  Traced runs (t12, n12, b-spread) are compared only with each other."""
import argparse, glob, json, re, runpy, statistics as S, sys
from pathlib import Path
here = Path(__file__).resolve()
R = here.parents[2]
sys.path.insert(0, str(R / 'mixed_split/tools'))
import phase_tps
ap = argparse.ArgumentParser()
ap.add_argument('--out', type=Path, default=R / 'out/handoff-0189')
O = ap.parse_args().out
PLAN = [l.split() for l in (O / 'plan.txt').read_text().splitlines()]
folder = lambda mode, name: O / f"{'quick' if mode == 'quick' else 'replay'}-{name}"
read = lambda p: p.read_text(errors='replace') if p.is_file() else ''
def table(head, rows):
    print('\n| ' + ' | '.join(head) + ' |\n|---|' + '---:|' * (len(head) - 1))
    for r in rows: print('| ' + ' | '.join(map(str, r)) + ' |')
def logs(mode, name):
    d = folder(mode, name)
    return read(d / f'run-state/{name}/engine.log') + read(d / f'results/{name}-server.log')
def ok(mode, name): return f'| {name} | 0 |' in read(folder(mode, name) / 'summary.md')
n1 = lambda v, p=1: '-' if v is None else f'{v:,.{p}f}'

print('## Item 6: a prefix inside a saved conversation')
judge = runpy.run_path(str(here.with_name('0189-borrow.py')), run_name='judge')['judge']
for k in ('old', 'new'):
    f = [folder('borrow', n) / f'results/{n}/borrow.json' for n in (f'e2-{k}', f'e2-{k}-fresh')]
    if all(x.is_file() for x in f):
        c = json.loads(f[0].read_text())['C']
        t = logs('borrow', f'e2-{k}')
        print(f"\n{k} engines: {judge(*f)}. The request reused {c['cached_tokens']} of {c['prompt_tokens']} tokens; the log says \"borrowed\" {len(re.findall('borrowed [0-9]+ tokens', t))} times, \"restored\" {len(re.findall('conversation cache: restored', t))} times")
f = [folder('borrow', n) / f'results/{n}/borrow.json' for n in ('e2-old-fresh', 'e2-new-fresh')]
if all(x.is_file() for x in f): print(f'\nfresh servers, old against new engines: {judge(*f)}')

rows, traced = [], []
for mode, name in PLAN:
    q = folder(mode, name) / f'results/{name}/replay'
    if mode != 'replay' or not ok(mode, name) or not (q / 'requests.jsonl').is_file(): continue
    r = [x for x in map(json.loads, open(q / 'requests.jsonl')) if x.get('prompt_ms') is not None]
    p = phase_tps.stats_of(phase_tps.load_samples(q / 'phase_samples.jsonl')).as_dict()
    ph = lambda k: (p.get(k) or {}).get('tps')
    new, ms = sum(x['prompt_n'] or 0 for x in r), sum(x['prompt_ms'] for x in r)
    dn, da = sum(x.get('draft_n') or 0 for x in r), sum(x.get('draft_accepted') or 0 for x in r)
    t = logs(mode, name)
    pauses = [int(x) for x in re.findall(r'paused the GPU for (\d+) ms', t)]
    ans = p.get('answering') or {}
    rows.append([name, n1(ph('thinking')), n1(ph('writing tool calls')), f"{n1(ans.get('tps'))} ({ans.get('tokens') or 0} tokens)", n1(new / ms * 1000, 0), n1(ms / 1000), f'{new:,}', n1(100 * da / dn if dn else None),
                 sum(x.get('prompt_matches') is False for x in r), f"{len(pauses)} / {sum(pauses) / 1000:.1f} s", ', '.join(str(len(re.findall(x, t, re.I))) for x in ('non-finite', 'window never finished', 'front link:|link error'))])
    if 'STRATA_SPLIT_TIMING' in t:
        def calls(line):
            v = [(int(a), float(b)) for l in t.splitlines() if line in l for a, b in re.findall(r'other session (\d+) x [\d.]+ ms = ([\d.]+) ms', l)]
            k = sum(a for a, _ in v)
            return f'{k} x {sum(b for _, b in v) / k:.2f} ms' if k else '-'
        parts = [tuple(map(int, x)) for x in re.findall(r'the host lists (\d+), here (\d+) of this conversation \((\d+) let go\), (\d+) in all', t)]
        traced.append([name, calls('link calls since the last report'), calls('front stage timing'), len(parts) or '-', f'{max(b - a for a, b, *_ in parts):+d} to {min(b - a for a, b, *_ in parts):+d}' if parts else '-',
                       sum(c for _, _, c, _ in parts) if parts else '-', max(d for *_, d in parts) if parts else '-', len(re.findall('no part of it is kept', t)) + len(re.findall('no checkpoint at', t))])
if rows:
    print('\n## Replays, agent-session slice')
    table(['run', 'thinking, tok/s', 'tool calls, tok/s', 'answering, tok/s', 'Prompts, average of all, tok/s', 'reading, s', 'new tokens', 'drafts accepted, %', 'prompt mismatches', 'pauses', 'non-finite, window, link'], rows)
if traced:
    print('\n## Checkpoints and saved conversations (traced)\n\nHere minus listed has to be 0: the front stage holds a part for every checkpoint the host names, and no other one of that conversation.')
    table(['run', 'other session calls, host', 'the same on the front stage', 'lists', 'here minus listed', 'parts let go', 'most parts in all', 'missing parts'], traced)

Q = {}
for mode, name in PLAN:
    g = glob.glob(f'{folder(mode, name)}/results/{name}/*/results.json')
    if mode == 'quick' and g and ok(mode, name): Q[name] = json.load(open(sorted(g)[-1]))['results']
if Q:
    print('\n## Quick benchmark, one run per start: prompt reading, tok/s')
    sizes = sorted({k for r in Q.values() for k in r['prompts']}, key=lambda k: int(re.sub(r'\D', '', k)))
    speed = lambda n, k: [x['prompt_tps'] for x in (Q[n]['prompts'].get(k) or {}).get('requests') or [] if x.get('ok')]
    count = lambda n, what: sum(map(int, re.findall(what, logs('quick', n))))
    def accepted(n):
        r = [x for part in [Q[n].get('chat') or {}, *Q[n]['prompts'].values()] for x in part.get('requests') or []]
        offered = sum(x.get('drafts_offered') or 0 for x in r)
        return n1(100 * sum(x.get('drafts_accepted') or 0 for x in r) / offered if offered else None)
    table(['run', *sizes, 'failed', 'drafts accepted, %', 'calls not sent', 'calls without a cell'], [[n, *(n1(S.median(speed(n, k)) if speed(n, k) else None, 0) for k in sizes), len(Q[n].get('failures') or []), accepted(n),
          *((count(n, r'drafter prompt rows not sent since the last report: (\d+) calls'), count(n, r'no cell was built: (\d+) calls')) if n.startswith('n12') else ('-', '-'))] for n in Q])
    a, b = ([n for n in Q if n.startswith(f'd12-{k}-')] for k in ('skip', 'all'))
    if a and b:
        print('\n1+2, median (range) of the starts')
        rows = []
        for k in sizes:
            x, y = ([v for n in names for v in speed(n, k)] for names in (a, b))
            if x and y: rows.append([k, *(f'{S.median(v):,.0f} ({min(v):,.0f}-{max(v):,.0f})' for v in (x, y)), f'{100 * (S.median(x) / S.median(y) - 1):+.1f}%'])
        table(['prompt', 'rows not sent', 'every row sent', 'difference'], rows)
again = {n: k for m, n in PLAN if (k := len(re.findall('asking again', logs(m, n))))}
print('\n## Starts where the shared arena was asked for again\n\n' + (', '.join(f'{n}: {k}' for n, k in again.items()) or 'none') + f"; d11-skip, right after 1+2 with the file cache kept: {'started' if ok('quick', 'd11-skip') else 'not done'}")
t = logs('ask', 'a-pw1')
if t: print('\n## --pipeline-windows 1 on 1+1\n\n' + ('ready and answered' if ok('ask', 'a-pw1') else 'did not answer:\n' + '\n'.join([l for l in t.splitlines() if 'mixed split' in l or 'front stage' in l][-6:])))
