#!/usr/bin/env python3
"""Report 0201: does our code make UD-Q4_K_XL worse?  The same texts through the split and through Strata's ordinary path, compared token by token.

    0201-runner.py configs      writes configs/; exit 3: not as expected
    0201-runner.py series       the four runs of PLAN that are not done, in that order
    0201-runner.py run NAME     one run
    0201-runner.py tables       the tables and the verdicts

  q4-split    the Human User's UD-Q4_K_XL: 1+2, seven layers on the 4070, a part of the experts in RAM, swaps on, overlapped decode
  q4-plain    the same files on the two R9700s alone, without the split: no RAM copy, no swaps, no overlap, no tail skip (STRATA_ROUTE_TAIL_SKIP=0)
  iq3-split, iq3-plain     the same pair for IQ3_XXS: the control, a path that has been used for weeks and has no experts in RAM

Each run is one engine (`strata --serve`, started with the server's own arguments and environment) and measures, always in this order:
  text        vanilla's yardstick (data/quant_quality/v1, 5 x 1,000 tokens) read through the decode windows: for every position the most likely tokens
  prompts     22 prompts through the batched path (20 of 1,128 to 2,000 tokens, 2 of 20,000): the scores after the last token
  written     5 greedy answers of 600 tokens, written the way the configuration writes (overlapped on the split), then read again as text: was every token the
              most likely one?
  the splits then work: 12 times a prompt of 20,000 tokens and 1,500 tokens written (slots lent and given back, experts swapped); then all three again ("after")
  the plain runs also read what the split wrote
To stop after the current run: touch out/handoff-0201/stop"""
import copy, importlib.util, json, math, os, queue, re, subprocess, sys, threading, time
from pathlib import Path
here = Path(__file__).resolve()
R = here.parents[2]
O = R / 'out/handoff-0201'
SRC = {'q4': R / 'out/handoff-0200/configs/7-ram-1.json', 'iq3': R / 'out/handoff-0198/setup/12.json'}
PLAN = ('q4-split', 'q4-plain', 'iq3-split', 'iq3-plain')
SEG, HEAD, WRITE, ROUNDS, WORK = 1000, 400, 600, 12, 1500
WAIT = float(os.environ.get('WAIT_ENGINE', 1800))         # the longest silence of an engine, seconds
# a value better than the first number is normal, worse than the second a sign of a fault, between them unclear.  94.5% and 0.038 are vanilla's own figures for the same
# file on two different cards (docs/QUANTS.md)
LIMITS = {'text: same top token, %': (93.5, 91.0), 'text: mean KL': (.05, .08), 'prompts: other top token, of 22': (2, 4), 'prompts: mean KL': (.15, .4),
          'written: clearly not the most likely, %': (1.0, 3.0), 'after the work: top token lost, points': (1.0, 2.5), 'after the work: KL, times': (1.5, 2.5)}
KNOWN = {'q4': 4.068, 'iq3': 4.119}                       # docs/QUANTS.md: perplexity on an R9700, with FP16 K/V and every expert on the CPU
KEEP = re.compile(r'TAIL_SKIP|RAM budget|resident RAM mode|expert cache|WARNING|non-finite|swap|exchange|MTP drafter|unknown setting|pipeline|link|paused the GPU', re.I)
def load(path, name):
    s = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
    return m
def stop(why): print('NOT AS EXPECTED: ' + why, flush=True); sys.exit(3)

# ---- configurations
def configs():
    q = load(here.with_name('0199-runner.py'), 'm0199')
    opt = q.b.load('0175-configs').options
    want = {'q4': {'--front-layers': '7', 'front:--expert-cache': '3584', '--resident-budget-gib': '30', '--pipeline-windows': '2', '--max-context': '262144'},
            'iq3': {'--front-layers': '14', 'front:--expert-cache': '7168', '--mmap-experts': '', '--pipeline-windows': '2', '--max-context': '262144'}}
    (O / 'configs').mkdir(parents=True, exist_ok=True)
    for name in PLAN:
        kind, way = name.split('-')
        if not SRC[kind].is_file(): stop(f'missing: {SRC[kind].name} of an earlier handoff')
        c = json.loads(SRC[kind].read_text())
        a = c['args'] = [str(x) for x in c['args']]
        o = opt(a)
        bad = [f'{k}: {o.get(k)}, expected {v or "set"}' for k, v in want[kind].items() if (o.get(k) != v if v else k not in o)]
        if c['env'].get('HSA_ENABLE_SDMA') != '0': bad.append('HSA_ENABLE_SDMA is not 0')
        if c.get('layer_split') != {'q4': '27', 'iq3': '32'}[kind]: bad.append('layer_split')
        bad += [f'missing: {Path(p).name}' for p in (c['exe'], o['--front-exe'], o['--native'], o['--pack']) if not Path(p).exists()]
        if bad: stop(f'{name}: ' + '; '.join(bad))
        # The serve engine enables its default EOS IDs even when the flag is absent.
        # An out-of-vocabulary ID keeps all requested generation tokens.
        q.put(a, '--eos-ids', '2147483647'); q.put(a, '--short-read', str(SEG + 64)); q.put(a, '--prompt-cache', '0')
        if way == 'plain':
            i = 0
            while i < len(a):
                if a[i] in ('--front-arg', '--front-exe', '--front-layers', '--resident-budget-gib'): del a[i:i + 2]
                else: i += 1
            if '--mmap-experts' not in a: a.append('--mmap-experts')
            q.put(a, '--pipeline-windows', '0'); q.put(a, '--adapt-every', '100000'); q.put(a, '--pcie-frac', '0')
            c['env'] = {k: v for k, v in c['env'].items() if not k.startswith(('STRATA_MIXED_', 'STRATA_MTP_STAGE0'))}
            c['env']['STRATA_ROUTE_TAIL_SKIP'] = '0'
            c['layer_split'] = '24'
        c['env'].pop('STRATA_DECODE_TIMING', None)
        (O / f'configs/{name}.json').write_text(json.dumps(c, indent=2) + '\n')
        o = opt(a)
        print(f'{name}: ' + ', '.join(f'{k} {v}'.strip() for k, v in sorted(o.items()) if '/' not in v) + f', layer_split {c["layer_split"]}')
        print('    env: ' + ' '.join(f'{k}={v}' for k, v in sorted(c['env'].items()) if '/' not in str(v)))

# ---- one engine
class Engine:
    def __init__(s, name):
        sys.path[:0] = [str(R / 'serve'), str(R)]
        import server
        c = json.loads((O / f'configs/{name}.json').read_text())
        d = O / 'runs' / name; (d / 'logits').mkdir(parents=True)
        s.dir, s.rows = d, d / 'rows.tsv'
        c['cwd'] = str(d)
        env = server.child_env(c)
        if env.get('HSA_ENABLE_SDMA') != '0': stop('HSA_ENABLE_SDMA')
        env.update(STRATA_LOGPOS=str(s.rows), STRATA_LOGPOS_TOPK='64', STRATA_DUMP_FIRST_LOGITS=str(d / 'logits/first'))
        args = [c['exe'], *(['--serve'] if '--serve' not in c['args'] else []), *server.engine_args(c)]
        s.log = open(d / 'engine.log', 'w')
        s.p = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=s.log, text=True, cwd=d, env=env, bufsize=1, start_new_session=True)
        s.q = queue.Queue()
        threading.Thread(target=lambda: ([s.q.put(x) for x in s.p.stdout], s.q.put(None)), daemon=True).start()
        while True:
            x = s.line()
            if x.startswith('READY'): break
    def line(s):
        """the next line; an engine that says nothing for too long is asked to stop and never killed"""
        try: x = s.q.get(timeout=WAIT)
        except queue.Empty: s.end(); raise RuntimeError(f'no line from the engine for {WAIT:.0f} s')
        if x is None: raise RuntimeError(f'the engine ended (exit {s.p.wait()})')
        return x
    def gen(s, n, ids, keys=''):
        s.p.stdin.write(f'GEN {n} {keys}' + ','.join(map(str, ids)) + '\n'); s.p.stdin.flush()
        out = []
        while True:
            x = s.line()
            if x.startswith('T '): out.append(int(x.split()[1]))
            elif x.startswith('ERR') or (x.startswith('DONE') and 'nonfinite' in x): raise RuntimeError(f'the engine answered {x.strip()[:200]}')
            elif x.startswith('DONE'): return out
    def lines(s): return sum(1 for _ in open(s.rows)) if s.rows.exists() else 0
    def read(s, what, texts):
        """texts ({name: ids}) through the decode windows; where their rows are in rows.tsv"""
        segs = []
        for name, ids in texts.items():
            a = s.lines(); s.gen(1, ids); b = s.lines()
            if b - a < len(ids) // 2: raise RuntimeError(f'{what}, {name}: only {b - a} positions of {len(ids)} were scored')
            segs.append({'name': name, 'first_line': a, 'end_line': b})
        return segs
    def scores(s, prompts):
        """the files with the scores after each prompt"""
        have, files = set((s.dir / 'logits').iterdir()), []
        for ids in prompts:
            s.gen(1, ids, 'penalty_last_n=64 penalty_present=0.000001 ')      # a penalty that changes nothing: the serial loop, which writes the scores
            new = set((s.dir / 'logits').iterdir()) - have; have |= new
            files.append(sorted(x.name for x in new)[-1] if new else None)
        return files
    def end(s):
        t = time.time()
        try: s.p.stdin.write('QUIT\n'); s.p.stdin.flush()
        except OSError: pass
        try: s.p.wait(timeout=600)
        except subprocess.TimeoutExpired: print('the engine did not end within 10 minutes after QUIT; nothing is killed', flush=True)
        return None if s.p.poll() is None else round(time.time() - t, 1)

def texts(): return {s['name']: s['ids'][:SEG] for s in json.loads((R / 'data/quant_quality/v1/set.ids.json').read_text())['segments']}

def prompts():
    t = list(texts().values()); n = len(t)
    short = [t[i] + t[(i + k + 1) % n][:x] for i in range(n) for k, x in enumerate((128, 384, 640, 1000))]
    return short + [long(0), long(3)]

def long(r):
    """20,000 tokens: the five texts four times, in an order of its own for every r"""
    t = list(texts().values()); n = len(t)
    return [x for j in range(4) for i in range(n) for x in t[(i * (1 + (r + j) % 4) + r + j) % n]]

def measure(e, tag, res):
    t0 = time.time()
    res[f'text{tag}'] = e.read('text', texts())
    res[f'prompts{tag}'] = e.scores(prompts())
    wrote = {name: ids[:HEAD] + e.gen(WRITE, ids[:HEAD]) for name, ids in texts().items()}
    res[f'wrote{tag}'] = wrote
    res[f'written{tag}'] = e.read('written', wrote)       # after all five, so that none is still the engine's current text
    res[f'seconds{tag}'] = round(time.time() - t0)
    print(f"{res['name']}: text, prompts and written{tag.replace('_', ' ')}: {res[f'seconds{tag}']} s", flush=True)

def run(name):
    sys.path.insert(0, str(R / 'mixed_split/tools'))
    import after_run
    kind, way = name.split('-')
    other = O / f'runs/{kind}-split/result.json'
    if way == 'plain' and not other.is_file(): stop(f'{kind}-split has to run first')
    left = after_run.leftovers()
    if left: stop('; '.join(left))
    state, res, e, t0 = after_run.begin(), {'name': name}, None, time.time()
    try:
        e = Engine(name)
        res['ready_s'] = round(time.time() - t0); print(f"{name}: ready after {res['ready_s']} s", flush=True)
        measure(e, '', res)
        if way == 'split':
            t = time.time()
            n = sum(len(e.gen(WORK, long(r))) for r in range(ROUNDS))
            res['work'] = {'written': n, 'read': 20000 * ROUNDS, 'seconds': round(time.time() - t)}
            print(f"{name}: work: {res['work']}", flush=True)
            measure(e, '_after', res)
        else:
            theirs = json.loads(other.read_text())
            for tag in ('', '_after'): res[f'theirs{tag}'] = e.read('the split wrote', theirs[f'wrote{tag}'])
    except RuntimeError as x: res['error'] = str(x)
    if e is not None:
        res['stop_s'] = e.end(); e.log.close()
        (e.dir / 'lines.txt').write_text('\n'.join(x for x in (e.dir / 'engine.log').read_text(errors='replace').splitlines() if KEEP.search(x)).replace(str(Path.home()), '~') + '\n')
    try: found = after_run.end(state)[0]
    except after_run.CheckError: time.sleep(5); found = after_run.end(state)[0]
    res['after_run'] = '; '.join(found) or 'normal'
    res['minutes'] = round((time.time() - t0) / 60, 1)
    d = O / 'runs' / name; d.mkdir(parents=True, exist_ok=True)
    (d / ('failed.json' if 'error' in res else 'result.json')).write_text(json.dumps(res) + '\n')
    print(f"{name}: {res.get('error', 'done')}, {res['minutes']} min; after-run check: {res['after_run']}", flush=True)
    return 3 if 'error' in res or found or res.get('stop_s') is None else 0

def series():
    if any(not (O / f'configs/{n}.json').is_file() for n in PLAN): raise SystemExit('run `configs` first')
    for name in PLAN:
        if (O / 'stop').exists(): print('stop: found the file; nothing more is started', flush=True); return
        if (O / f'runs/{name}/result.json').is_file(): print(f'{name}: done, skipped', flush=True); continue
        if (O / f'runs/{name}').is_dir(): print(f'{name}: failed before; look at its files', flush=True); sys.exit(1)
        if subprocess.run([sys.executable, str(here), 'run', name], cwd=R).returncode: sys.exit(1)
    print('all done', flush=True)

# ---- the comparison
def rows(name, segs):
    """{text: {position: (next token, its log-probability, the most likely token, its log-probability, [(token, log-probability)])}}"""
    lines, out = (O / f'runs/{name}/rows.tsv').read_text().splitlines(), {}
    for s in segs:
        d = out[s['name']] = {}
        for x in lines[s['first_line']:s['end_line']]:
            f = x.split('\t')
            if len(f) >= 72: d[int(f[0])] = (int(f[1]), float(f[2]), int(f[3]), float(f[4]), [(int(a), float(b)) for a, b in (z.split(':') for z in f[8:72])])
    return out

def compared(ref, got):
    """as tools/quant_quality.py compare: {text or all: (positions, same top token %, mean KL, KL p99, perplexity of got, of ref)}"""
    out, every = {}, []
    for name in ref:
        one = []
        for p in sorted(set(ref[name]) & set(got[name])):
            a, b = ref[name][p], got[name][p]
            if a[0] != b[0]: raise SystemExit(f'{name}, position {p}: not the same text')
            db, floor = dict(b[4]), min(y for _, y in b[4])
            pr, pg = [math.exp(y) for _, y in a[4]], [math.exp(db.get(i, floor)) for i, _ in a[4]]
            sr, sg = sum(pr), sum(pg)
            one.append((a[2] == b[2], sum(x / sr * math.log((x / sr) / (y / sg)) for x, y in zip(pr, pg) if x > 0), -b[1], -a[1]))
        every += one
        out[name] = one
    out['all'] = every
    def sums(v):
        n = len(v); k = sorted(x[1] for x in v)
        return n, 100 * sum(x[0] for x in v) / n, sum(k) / n, k[int(.99 * (n - 1))], math.exp(sum(x[2] for x in v) / n), math.exp(sum(x[3] for x in v) / n)
    return {k: sums(v) for k, v in out.items()}

def after_prompts(ref, a, got, b):
    import numpy as np
    def logp(name, f):
        x = np.fromfile(O / f'runs/{name}/logits/{f}', dtype=np.float32).astype(np.float64); x -= x.max()
        return x - np.log(np.exp(x).sum())
    n, other, kl = 0, 0, []
    for x, y in zip(a, b):
        if not x or not y: continue
        p, q = logp(ref, x), logp(got, y)
        n += 1; other += int(p.argmax() != q.argmax()); kl.append(float((np.exp(p) * (p - q)).sum()))
    return (n, other, sum(kl) / n, max(kl)) if n else (0, None, None, None)

def chosen(got):
    """of the written tokens: how many are not the most likely one when read, in %, and how many by more than a factor e (1 nat)"""
    v = [r[3] - r[1] if r[2] != r[0] else 0. for d in got.values() for p, r in d.items() if p >= HEAD - 1]
    return len(v), 100 * sum(x > 0 for x in v) / len(v), 100 * sum(x > 1 for x in v) / len(v)

def word(key, x):
    if x is None: return 'not measured'
    good, bad = LIMITS[key]
    up = good > bad                                       # larger is better
    return 'normal' if (x >= good if up else x <= good) else 'FAULT?' if (x < bad if up else x > bad) else 'unclear'

def tables():
    res = {n: json.loads(f.read_text()) for n in PLAN if (f := O / f'runs/{n}/result.json').is_file()}
    print('| Run | Ready, s | Minutes | After-run check | |\n|---|---:|---:|---|---|')
    for n in PLAN:
        r = res.get(n) or (json.loads(f.read_text()) if (f := O / f'runs/{n}/failed.json').is_file() else None)
        print(f'| {n} | ' + (f"{r.get('ready_s', '-')} | {r['minutes']} | {r['after_run']} | {r.get('error', 'done')} |" if r else '- | - | - | not done |'))
    num = lambda x, d=1: '-' if x is None else f'{x:.{d}f}' if isinstance(x, float) else str(x)
    facts, detail = {}, []
    for kind in ('q4', 'iq3'):
        s, p = res.get(f'{kind}-split'), res.get(f'{kind}-plain')
        if not s or not p: continue
        S, P, f = f'{kind}-split', f'{kind}-plain', {}
        ref = rows(P, p['text'])
        c = {t: compared(ref, rows(S, s[f'text{t}'])) for t in ('', '_after')}
        pr = {t: after_prompts(P, p['prompts'], S, s[f'prompts{t}']) for t in ('', '_after')}
        own = {t: chosen(rows(S, s[f'written{t}'])) for t in ('', '_after')}
        cross = {t: chosen(rows(P, p[f'theirs{t}'])) for t in ('', '_after')}
        floor = chosen(rows(P, p['written']))
        for t, tag in (('', ''), ('_after', ' after the work')):
            f['text: same top token, %', tag], f['text: mean KL', tag] = c[t]['all'][1], c[t]['all'][2]
            f['prompts: other top token, of 22', tag], f['prompts: mean KL', tag] = pr[t][1], pr[t][2]
            f['written: clearly not the most likely, %', tag] = own[t][2]
        f['after the work: top token lost, points', ''] = c['']['all'][1] - c['_after']['all'][1]
        f['after the work: KL, times', ''] = c['_after']['all'][2] / max(c['']['all'][2], 1e-9)
        facts[kind] = f
        detail.append((kind, c, pr, own, cross, floor, s))
    if not facts: return
    kinds = list(facts); title = {'q4': 'UD-Q4_K_XL', 'iq3': 'IQ3_XXS (control)'}
    print('\n## The verdicts\n\nThe split against the ordinary path, the same file.\n\n| | normal | fault? | ' + ' | '.join(f'{title[k]} | ' for k in kinds) + ' |\n|---|---:|---:|' + '---:|---|' * len(kinds))
    words = {k: [] for k in kinds}
    for key in facts[kinds[0]]:
        g, b = LIMITS[key[0]]; sign = '>=' if g > b else '<='
        line = []
        for k in kinds:
            x = facts[k][key]; w = word(key[0], x)
            if w == 'FAULT?' and 'top token, %' in key[0] and word('text: mean KL', facts[k]['text: mean KL', key[1]]) == 'normal': w = 'unclear'      # near-ties: another top token, the same scores
            words[k].append(w); line.append(f"{num(x, 3 if 'KL' in key[0] and 'times' not in key[0] else 1)} | {w}")
        print(f"| {key[0]}{key[1]} | {sign} {g} | {'<' if g > b else '>'} {b} | " + ' | '.join(line) + ' |')
    for k in kinds:
        w = words[k]
        print(f"\n**{title[k]}: " + ('SIGNS OF A FAULT' if 'FAULT?' in w else 'UNCLEAR' if 'unclear' in w else 'NO FAULT FOUND') + (', some points not measured' if 'not measured' in w else '') + '**')
    print('\nA fault in both columns speaks for the split as a whole or for the measurement; in UD-Q4_K_XL alone, for the experts in RAM and the swaps.')
    for kind, c, pr, own, cross, floor, s in detail:
        print(f'\n## {title[kind]}\n\n| Text | positions | same top token, % | mean KL | KL p99 | perplexity, split | perplexity, ordinary |\n|---|---:|---:|---:|---:|---:|---:|')
        for t, tag in (('', ''), ('_after', ', after the work')):
            for name, v in c[t].items(): print(f'| {name}{tag} | {v[0]} | {v[1]:.2f} | {v[2]:.4f} | {v[3]:.3f} | {v[4]:.3f} | {v[5]:.3f} |')
        print(f"\nPerplexity in docs/QUANTS.md: {KNOWN[kind]}. Work: {s['work']['read']:,} tokens read, {s['work']['written']:,} written, {s['work']['seconds']} s.\n")
        print('| Written tokens | tokens | not the most likely, % | clearly not (1 nat), % |\n|---|---:|---:|---:|')
        for what, v in (('split, read by itself', own['']), ('split, read by the ordinary path', cross['']), ('the same after the work, by itself', own['_after']), ('after the work, by the ordinary path', cross['_after']), ('ordinary path, read by itself (the floor)', floor)):
            print(f'| {what} | {v[0]} | {v[1]:.2f} | {v[2]:.2f} |')
        print('\n| After a prompt | prompts | other top token | mean KL | largest KL |\n|---|---:|---:|---:|---:|')
        for t, tag in (('', 'fresh'), ('_after', 'after the work')): print(f'| {tag} | {pr[t][0]} | {num(pr[t][1])} | {num(pr[t][2], 4)} | {num(pr[t][3], 3)} |')

if __name__ == '__main__':
    venv = R / '.venv/bin/python'                        # the server's modules need this Python
    if sys.prefix == sys.base_prefix and venv.is_file(): os.execv(str(venv), [str(venv), str(here), *sys.argv[1:]])
    a = sys.argv[1:]
    if a == ['configs']: configs()
    elif a == ['series']: series()
    elif len(a) == 2 and a[0] == 'run' and a[1] in PLAN: sys.exit(run(a[1]))
    elif a == ['tables']: tables()
    else: raise SystemExit(__doc__)
