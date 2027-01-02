#!/usr/bin/env python3
"""Report 0203: Q2_0 on 1+2, the Human User's usual configuration with only the model changed. Does it still give output that is not finite (NaN), as it did in November?

    0203-runner.py prepare DIR [--hashed]   checks the two files in DIR, packs the small tensors into out/handoff-0203/pack, writes configs/. exit 3: not as expected
    0203-runner.py series                   the runs of PLAN in their order; what is done is skipped
    0203-runner.py run NAME                 one of them
    0203-runner.py tables                   the tables
    0203-runner.py daily [OWN.json]         after the report, for the Human User: strata-q2_0-1plus2.json with the port, keys and limits of his own configuration

  chat     a short chat, a long prompt, a picture, a prompt of more than 200,000 tokens; all experts and the KV cache in VRAM (0202-runner.py's rules)
  switch   two agents at the same time on one server with one slot, 180 turns each, as the Human User had it when the errors came: while one is answered the other one
           already waits, so the conversations are swapped the moment an answer ends. They hold about 90,000 and 50,000 tokens at the start and grow to 180,000 and
           120,000; then they start again from their first text. The turns of each agent, in this order, again and again:
             on       continues; asks for a code that stands in the text: the answer is checked, also against the other agent's text
             agent    continues; thinking on, the model card's sampling, up to 400 tokens: as a coding agent writes
             back     goes back behind the last answer (the engine needs an earlier checkpoint) and asks for a code: checked
           Each turn brings 3 to 74 new lines (about 60 to 1,500 tokens), every twentieth 600 (about 12,000).
  replay   session-0156b, 54 requests

An event is the engine's own line "non-finite logits (#879)". Nothing is stopped, repeated or added because of one.
To stop after the current run: touch out/handoff-0203/stop"""
import copy, hashlib, importlib.util, json, os, random, re, runpy, subprocess, sys, threading, time, urllib.request
from pathlib import Path
here = Path(__file__).resolve()
R = here.parents[2]
O, OLD = R / 'out/handoff-0203', R / 'out/handoff-0198'
def load(name):
    s = importlib.util.spec_from_file_location('m' + name.replace('-', '_'), here.with_name(name + '.py')); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
    return m
r = load('0202-runner')
b, m, q = r.b, r.m, r.q
r.O = b.O = m.O = O; b.S = O / 'sessions'
r.CANDIDATES = {'chat': (14, 32, None)}
r.good = lambda rules, but=(): True      # here the rules are noted for the tables; they decide nothing
PLAN = ('chat', 'switch', 'replay')
FILES = {'Qwen3.8-Flash-Next-GSQ-RCO-Q2_0-00001-of-00002.gguf': (37623740192, '69820c02ec7d0b45ef2ebb19d6620299db749fe2aded7f39f93c6b88b199b720'),      # setup.py, ISTA_FILES
         'Qwen3.8-Flash-Next-GSQ-RCO-Q2_0-00002-of-00002.gguf': (28800138432, '316b46f3a2dbd68c900f43136ab9449f9dcc3725dfd8c794847c204bc161e113')}
TOTAL_GIB = 31.64                       # 24,576 experts of 3 x 2560 x 640 weights at 2.25 bits
TURNS = int(os.environ.get('TURNS', 180))            # per agent
EVENT = re.compile(r'non-finite logits \(#879\) in a (.+?) window at position (\d+)')

def prepare(d, hashed):
    d = Path(d).expanduser().resolve()
    for n, (size, _) in FILES.items():
        have = (d / n).stat().st_size if (d / n).is_file() else None
        if have != size: m.stop(f'{n}: ' + ('missing' if have is None else f'{have:,} bytes, expected {size:,}'))
    clone, src = OLD / 'clone', OLD / 'setup/12.json'
    for x in (src, clone / 'tools/iq_pack.py', m.REC):
        if not x.is_file(): m.stop(f'missing: {x.name}')
    if not hashed:
        for n, (_, want) in FILES.items():
            h = hashlib.sha256()
            with open(d / n, 'rb') as f:
                while x := f.read(1 << 24): h.update(x)
            if h.hexdigest() != want: m.stop(f'{n}: wrong SHA-256')
            print(f'{n}: SHA-256 ok', flush=True)
    O.mkdir(parents=True, exist_ok=True)
    first, second = (str(d / n) for n in FILES)
    pack = O / 'pack'
    if not (pack / 'native_experts.txt').is_file():
        py = clone / '.venv/bin/python'
        rc = subprocess.run([str(py if py.exists() else sys.executable), str(clone / 'tools/iq_pack.py'), '--gguf', first, '--out', str(pack)], cwd=clone).returncode
        if rc or not (pack / 'native_experts.txt').is_file(): m.stop(f'packing failed (exit {rc})')
    size = r.layer_bytes(); gib = sum(size.values()) / 2 ** 30
    if sorted(size) != list(range(48)) or abs(gib / TOTAL_GIB - 1) > .01: m.stop(f'the pack has {len(size)} layers and {gib:.2f} GiB of experts, expected 48 and {TOTAL_GIB}')
    c = json.loads(src.read_text())
    a = c['args'] = [str(x) for x in c['args']]
    options = b.load('0175-configs').options
    o = options(a)
    want = {'--max-context': '262144', '--kv': 'int8', '--pipeline-windows': '2', '--front-layers': '14', '--spec': '5', '--mtp-max-t': '2', '--mmap-experts': '', 'front:--expert-cache': '7168'}
    bad = [f'{k}: {o.get(k)}, expected {v}' for k, v in want.items() if o.get(k) != v]
    if c['env'].get('HSA_ENABLE_SDMA') != '0' or c['env'].get('STRATA_MIXED_KEEP_GPU_AWAKE_EVERY_MS') != '1' or c.get('layer_split') != '32': bad.append('env or layer_split')
    bad += ['an engine of report 0198 is missing' for exe in (c['exe'], o.get('--front-exe', '')) if not Path(exe).is_file()]
    if bad: m.stop("report 0198's 1+2 configuration is not the expected one: " + '; '.join(bad))
    q.put(a, '--pack', str(pack)); q.put(a, '--native', first); q.put(a, '--ple-gguf', second)
    c['model_name'] = 'qwen3.8-flash-next-q2_0'
    (O / 'configs').mkdir(exist_ok=True)
    for name in PLAN:
        n = copy.deepcopy(c); n['cwd'], n['log'] = str(O / 'run-state' / name), str(O / 'run-state' / name / 'engine.log')
        if name == 'replay': n['env']['STRATA_DECODE_TIMING'] = '1'
        (O / f'configs/{name}.json').write_text(json.dumps(n, indent=2) + '\n')
    print(f'experts: {gib:.2f} GiB, layers 0-13 / 14-31 / 32-47')
    print('options: ' + ', '.join(f'{k} {v}'.strip() for k, v in sorted(options(a).items()) if '/' not in v))
    print('env: ' + ' '.join(f'{k}={v}' for k, v in sorted(c['env'].items()) if '/' not in str(v)))
    print(f"slots (parallel): {c.get('parallel', 'not set: 1')}")
    if c.get('parallel', 1) != 1: m.stop('the configuration has more than one slot')

def chat():
    b.S.mkdir(parents=True, exist_ok=True)
    rows = []
    v = r.session('chat', rows)
    (b.S / 'chat.json').write_text(json.dumps(rows[-1], indent=1) + '\n')
    if v == 'stop' and (rows[-1].get('after_run') != 'normal' or not rows[-1].get('stop')): return 3      # a wrong answer or a rule not kept is a result; the series goes on
    (b.S / 'chat.done').write_text(v + '\n')
    return 0

# ---- switch

PLACES = 'harbour mill tower bridge garden station library quarry chapel market orchard lighthouse'.split()
class Agent:
    def __init__(self, name, entries, limit):
        self.name, self.limit, self.rnd, self.next, self.prompt = name, limit, random.Random(name), 1, 0
        text, self.first_codes = self.text(entries)
        self.first = [{'role': 'user', 'content': f'Register {name}.\n{text}\n\nKeep it in mind. Answer with one word: ready.'}]
        self.restart()
    def restart(self): self.head, self.codes, self.tail, self.tail_codes = list(self.first), dict(self.first_codes), [], {}
    def text(self, n):
        codes = {i: self.rnd.randint(10000, 99999) for i in range(self.next, self.next + n)}; self.next += n
        return '\n'.join(f'Entry {i}: the {self.rnd.choice(PLACES)} has the code {c}.' for i, c in codes.items()), codes
    def turn(self, i):
        """(kind, the messages, how many of them stay as they were, the entry asked for)"""
        kind = ('on', 'agent', 'back')[i % 3]
        if self.prompt > self.limit: self.restart()
        if kind != 'back': self.head += self.tail; self.codes.update(self.tail_codes)          # the last question and answer stay; otherwise they are dropped
        more, codes = self.text(600 if i % 20 == 19 else self.rnd.choice((3, 10, 30, 74)))
        entry = self.rnd.choice(sorted(self.codes))
        question = ('Which places have the most entries in this part, and is there anything odd in the codes? Think about it, then answer in a few sentences.' if kind == 'agent'
                    else f'Write the code of entry {entry} first, only the number, then the codes of the last three entries, one per line.')
        new = {'role': 'user', 'content': f'More entries.\n{more}\n\n{question}'}
        self.new, self.new_codes = new, codes
        return kind, self.head + [new], len(self.head), entry
    def answered(self, text): self.tail, self.tail_codes = [self.new, {'role': 'assistant', 'content': text or 'One moment.'}], self.new_codes

def send(messages, n, as_agent):
    body = {'model': 'strata', 'messages': messages, 'max_tokens': n, 'chat_template_kwargs': {'enable_thinking': as_agent}}
    if not as_agent: body['temperature'] = 0
    t = time.time()
    with urllib.request.urlopen(urllib.request.Request(b.URL + '/v1/chat/completions', json.dumps(body).encode(), {'Content-Type': 'application/json'}), timeout=900) as x: d = json.loads(x.read())
    u, g = d.get('usage') or {}, d.get('timings') or {}
    return (d['choices'][0]['message'].get('content') or '').strip(), {'prompt': u.get('prompt_tokens') or 0, 'cached': (u.get('prompt_tokens_details') or {}).get('cached_tokens') or 0, 'new': g.get('prompt_n') or 0,
                                                                       'written': u.get('completion_tokens') or 0, 's': round(time.time() - t, 2)}

def switch():
    import after_run
    name, res, state = 'switch', {'turns': []}, after_run.begin()
    b.S.mkdir(parents=True, exist_ok=True); (O / 'run-state' / name).mkdir(parents=True, exist_ok=True)
    log = lambda: m.read(O / 'run-state' / name / 'engine.log')
    if log(): print('switch: the log of an earlier try is still there', flush=True); return 3
    save = lambda: (b.S / 'switch.json').write_text(json.dumps(res) + '\n')
    t = b.Terminal(name, [sys.executable, str(R / 'serve/server.py'), '--engine', 'strata', '--config', str(O / f'configs/{name}.json'), '--port', str(b.PORT)], {})
    if b.started(t, res):
        agents = [Agent('north', 4600, 180000), Agent('south', 2550, 120000)]
        lock, failed, waiting = threading.Lock(), [0], [0]
        def work(x, other):
            def one(row, messages, n, as_agent):
                with lock: waiting[0] += 1; row['other_waits'] = waiting[0] > 1
                try: text, got = send(messages, n, as_agent); row.update(got); x.prompt = got['prompt']
                except Exception as e: text = ''; row['error'] = f'{type(e).__name__}: {e}'[:200]; print(f"switch: {row}", flush=True)
                with lock:
                    waiting[0] -= 1; failed[0] += 'error' in row; row['end'] = round(time.time(), 2); res['turns'].append(row)
                    k = len(res['turns'])
                    if k % 40 == 0: save(); print(f"switch: {k} turns, {len(EVENT.findall(log()))} events, {failed[0]} failed, longest prompt {max(y.get('prompt', 0) for y in res['turns']):,}", flush=True)
                return text
            x.first.append({'role': 'assistant', 'content': one({'agent': x.name, 'kind': 'first'}, x.first, 8, False) or 'ready'}); x.restart()
            for i in range(TURNS):
                if failed[0] >= 3: return
                kind, messages, _, entry = x.turn(i)
                row = {'agent': x.name, 'kind': kind, 'n': i}
                text = one(row, messages, 400 if kind == 'agent' else 60, kind == 'agent')
                if kind != 'agent' and 'error' not in row:
                    row['right'] = str(x.codes[entry]) in text[:60]
                    if not row['right']: row.update(answer=text[:80], entry=entry, mixed_up=str(other.codes.get(entry)) in text[:60])
                x.answered(text)
        ts = [threading.Thread(target=work, args=(x, y)) for x, y in (agents, agents[::-1])]
        for x in ts: x.start()
        for x in ts: x.join()
        if failed[0] >= 3: res['error'] = 'three requests failed'; print('switch: three requests failed, stopped', flush=True)
    else: print(f"switch: {res.get('error')}", flush=True)
    clean = b.end(t, res)
    try: found = after_run.end(state)[0]
    except after_run.CheckError: time.sleep(5); found = after_run.end(state)[0]
    res['after_run'] = '; '.join(found) or 'normal'; save()
    print(f"switch: after-run check: {res['after_run']}", flush=True)
    if not clean or found or len(res['turns']) < 4: return 3
    (b.S / 'switch.done').write_text('done\n')
    return 0

def replay():
    import cache_drop
    a = json.loads((O / 'configs/replay.json').read_text())['args']
    cache_drop.drop(sorted({str(Path(a[i + 1]).parent if k != '--pack' else a[i + 1]) for i, k in enumerate(a[:-1]) if k in ('--native', '--pack')}))
    os.environ.update(HANDOFF='handoff-0203', RECORDING=str(m.REC), REPLAY_ARGS=f'--start 0 --limit {m.LIMIT} --as-live --length own --sampling recorded')
    sys.argv = [sys.argv[0], 'replay', 'replay']
    runpy.run_path(str(here.with_name('0164-runner.py')), run_name='__main__')

done = lambda name: m.done(name) if name == 'replay' else (b.S / f'{name}.done').is_file()

def series():
    if any(not (O / f'configs/{n}.json').is_file() for n in PLAN): raise SystemExit('run `prepare` first')
    for name in PLAN:
        if (O / 'stop').exists(): print('stop: found the file; nothing more is started', flush=True); return
        if done(name): print(f'{name}: done, skipped', flush=True); continue
        if m.folder(name).is_dir() if name == 'replay' else (b.S / f'{name}.txt').exists(): print(f'{name}: failed before; look at its results', flush=True); sys.exit(1)
        t = time.time()
        rc = subprocess.run([sys.executable, str(here), 'run', name], cwd=R).returncode
        ok = rc == 0 and done(name)
        print(f"{time.strftime('%H:%M')} {name}: exit {rc}, {'done' if ok else 'NOT DONE'}, {(time.time() - t) / 60:.1f} min", flush=True)
        if not ok: sys.exit(1)
    print('all done', flush=True)

# ---- tables

def events(name):
    lines, last, out = (r.log_of(O, name) or m.read(O / 'run-state' / name / 'engine.log')).splitlines(), '-', []
    for l in lines:
        if x := re.search(r'conversation cache: restored (\d+) tokens \(([^)]*)\)', l): last = f'{x[2]}, {int(x[1]):,}'
        if x := EVENT.search(l): out.append((x[1], int(x[2]), last))
    return out, [x for l in lines for x in re.findall(r'conversation cache: restored \d+ tokens \(([^)]*)\)', l)]

def tables():
    print('## Output that is not finite\n\n| Run | Events (#879) | Requests | Restores in the log | Longest prompt | Wrong answers | Failed requests |\n|---|---:|---:|---|---:|---|---:|')
    found = {}
    for name in PLAN:
        if not done(name): print(f'| {name} | not done | | | | | |'); continue
        found[name], back = events(name)
        kinds = ', '.join(f'{k} {back.count(k)}' for k in dict.fromkeys(back)) or 'none'
        if name == 'switch':
            t = json.loads((b.S / 'switch.json').read_text())['turns']; asked = [x for x in t if 'right' in x]
            say = (f'{len(t)}', kinds, f"{max(x.get('prompt', 0) for x in t):,}", f"{sum(not x['right'] for x in asked)} of {len(asked)}", f"{sum('error' in x for x in t)}")
        elif name == 'chat':
            c = json.loads((b.S / 'chat.json').read_text())
            say = ('5', kinds, f"{c.get('long_tokens', 0):,}", f"{sum(not ok for _, ok, _ in c['checks'])} of {len(c['checks'])} checks", '-')
        else: v = m.values('replay')[0]; say = ('54', kinds, '-', '-', str(v.get('failed requests', '-')))
        print(f'| {name} | **{len(found[name])}** | ' + ' | '.join(say) + ' |')
    for name, ev in found.items():
        for w, pos, last in ev: print(f'\n- {name}: in a {w} window at position {pos:,}; the last restore before it: {last}')
        bad = [l.split('): ', 1)[-1] for l in (r.log_of(O, name) or '').splitlines() if 'finite check (event)' in l and not re.search(r': 0 of ', l)]
        if bad: print(f'\n{name}: what was not finite, by the engine\'s own check:\n\n' + '\n'.join(f'- {l}' for l in bad[:40]))
    if (p := b.S / 'switch.json').is_file():
        t = json.loads(p.read_text())['turns']
        print('\n## The turns of `switch`\n\n| Kind | Turns | The other agent already waited, or came meanwhile | Right answers | With the other agent\'s code | New tokens, median | Written, median | Seconds with waiting, median | Nothing reused |\n|---|---:|---:|---:|---:|---:|---:|---:|---:|')
        mid = lambda xs: f'{sorted(xs)[len(xs) // 2]:,}' if xs else '-'
        for k in ('on', 'agent', 'back'):
            z = [x for x in t if x['kind'] == k]; g = [x for x in z if 'error' not in x]; a = [x for x in z if 'right' in x]
            print(f"| {k} | {len(z)} | {sum(x['other_waits'] for x in z)} | " + (f"{sum(x['right'] for x in a)} of {len(a)} | {sum(x.get('mixed_up', False) for x in a)}" if a else 'not checked | -') + f" | {mid([x['new'] for x in g])} | {mid([x['written'] for x in g])} | {mid([x['s'] for x in g])} | {sum(not x['cached'] for x in g)} |")
        for x in [x for x in t if x.get('right') is False][:12]: print(f"\n- wrong: {x['agent']}, turn {x['n']}, {x['kind']}, prompt {x['prompt']:,}: {x['answer']!r}")
    if (p := b.S / 'chat.json').is_file():
        c = json.loads(p.read_text()); end = list(c['parts'])[-1] if c['parts'] else None
        print(f"\n## The chat\n\nReady after {c.get('start_s')} s, lowest free RAM {c.get('ram_lowest')} GiB, after-run check: {c['after_run']}.\n\n| Check | | |\n|---|---|---|")
        print('\n'.join(f"| {w} | {'ok' if ok else '**NO**'} | {s} |" for w, ok, s in c['checks']))
        if end: print(f'\n| {end} | | |\n|---|---|---|\n' + '\n'.join(f"| {k} | {'yes' if ok else '**NO**'} | {s} |" for k, (ok, s) in {**c['parts']['start'], **c['parts'][end]}.items()))
    if not done('replay'): return
    def old(root, n):
        m.O = root
        try: return m.values(n)[0] if m.done(n) else None
        finally: m.O = O
    V = {'Q2_0': m.values('replay')[0], 'IQ3_XXS (report 0198)': old(OLD, 'r12'), 'UD-IQ4_XS (report 0202)': old(R / 'out/handoff-0202', 'replay')}
    V = {k: v for k, v in V.items() if v}; new = V['Q2_0']
    cell = lambda x: '-' if x is None else x if isinstance(x, str) else f'{x:,}' if isinstance(x, int) else f'{x:,.1f}'
    print('\n## Speed, one replay each\n\n| | ' + ' | '.join(V) + ' |\n|---|' + '---:|' * len(V))
    for k in ('thinking, tok/s', 'tool calls, tok/s', 'Prompts, average of all, tok/s'):
        print(f'| {k} | ' + ' | '.join(cell(v[k]) + ('' if v is new else f' (Q2_0 {100 * new[k] / v[k] - 100:+.0f}%)') for v in V.values()) + ' |')
    print('\n## The runs\n\n| | ' + ' | '.join(V) + ' |\n|---|' + '---:|' * len(V))
    for k in dict.fromkeys(k for v in V.values() for k in v): print(f'| {k} | ' + ' | '.join(cell(v.get(k)) for v in V.values()) + ' |')
    print('\nThe models differ, so the answers and the number of tokens do too: compare tok/s, not total times. Within about 3%: undecided.')

def daily(names):
    if not done('replay'): sys.exit('the replay is not done')
    c = json.loads((O / 'configs/switch.json').read_text())
    own = R / names[0] if names else next((p for s in ('-awake', '-new', '') if (p := R / f'strata-iq3_xxs-c3df14-32{s}.json').is_file()), None)
    out = R / 'strata-q2_0-1plus2.json'
    if own is not None and not own.is_file(): sys.exit(f'{own.name} is not there')
    if out.exists(): sys.exit(f'{out.name} exists already')
    if c['env'].get('HSA_ENABLE_SDMA') != '0': sys.exit('HSA_ENABLE_SDMA is not 0')
    mine = json.loads(own.read_text(encoding='utf-8-sig')) if own else {}
    c.update({k: mine[k] for k in r.MINE if k in mine})
    c['cwd'], c['log'] = str(R), str(R / f'{out.stem}.log')
    out.write_text(json.dumps(c, indent=2) + '\n')
    print(f"written: {out.name}\n\nstart it in this folder (Ctrl-C stops it):\n\n  .venv/bin/python serve/server.py --engine strata --config {out.name} --port {c.get('port') or 8081}")

if __name__ == '__main__':
    venv = R / '.venv/bin/python'                        # as in 0199-runner.py: the server and the replay inherit this Python
    if sys.argv[1:2] in (['series'], ['run']) and sys.prefix == sys.base_prefix and venv.is_file(): os.execv(str(venv), [str(venv), str(here), *sys.argv[1:]])
    a = sys.argv[1:]
    if a[:1] == ['prepare'] and len(a) in (2, 3) and a[2:] in ([], ['--hashed']): prepare(a[1], len(a) == 3)
    elif a == ['series']: series()
    elif a == ['run', 'chat']: sys.exit(chat())
    elif a == ['run', 'switch']: sys.exit(switch())
    elif a == ['run', 'replay']: replay()
    elif a == ['tables']: tables()
    elif a[:1] == ['daily'] and len(a) < 3: daily(a[1:])
    else: raise SystemExit(__doc__)
