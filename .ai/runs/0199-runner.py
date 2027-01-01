#!/usr/bin/env python3
"""Report 0199: does Unsloth's UD-Q4_K_XL (72 GiB of experts) run on 1+2 with the experts that do not fit VRAM in RAM, and how fast?

    0199-runner.py prepare DIR [--hashed]   checks the four files in DIR (sizes, SHA-256; --hashed: the sums were checked already), packs the small tensors into
                                            out/handoff-0199/pack (1.4 GB; the experts stay in the files), writes configs/.  exit 3: not as expected
    0199-runner.py series                   the runs of PLAN that are not done, in that order
    0199-runner.py run NAME                 one run
    0199-runner.py tables                   the tables

  chat      the overlapped configuration in a terminal: a short chat, a long prompt with a question, a second question, a picture, Ctrl+C.  The gate: if the model does not
            start, an answer is wrong, or less than 4 GiB of RAM stay free, nothing else runs
  overlap   session-0156b, 54 requests, 1+2's usual overlapped decode (--pipeline-windows 2)
  serial    the same with the cards taking turns (--pipeline-windows 0 --mtp-max-t 4, the guide's quiet mode)
The comparison is report 0198's r12: IQ3_XXS with the same engines, recording and settings.
To stop after the current run: touch out/handoff-0199/stop"""
import copy, hashlib, importlib.util, json, os, re, runpy, subprocess, sys, threading, time
from pathlib import Path
here = Path(__file__).resolve()
R = here.parents[2]
O = R / 'out/handoff-0199'
OLD = R / 'out/handoff-0198'
def load(name):
    s = importlib.util.spec_from_file_location('m' + name.replace('-', '_'), here.with_name(name + '.py')); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
    return m
b = load('0198-runner')
m = b.m
b.O, b.S, m.O = O, O / 'sessions', O
PLAN = ('chat', 'overlap', 'serial')
NAME = 'Qwen3.8-Flash-Next-UD-Q4_K_XL-0000{}-of-00004.gguf'
# the two published forms of the file, the same tensors cut differently (setup.py: UNSLOTH_SHARDS, UNSLOTH_Q4_V31_SHARDS); never mixed
SETS = {'38bb39ee (2026-09-30)': [(10946624, '4448186216b3af4cc558bbce2c3213f01608f8f8b2e5267a9767971dd3ec8082'), (49859583136, '3f342f1c1580473f1ee94ddd5b28206e8c07a70fa1a366f59d1d6c922919a6c9'),
                                   (49376141504, '56758f40269cad5cd9b0d3d6fbae0f40f6d5be6de49e4ab392dbe83157d9cbd3'), (12087983520, '753bda48b98ba4f1636134a90a967de1b2d3908a236c026e464777342e53510a')],
        'd9620119 (2026-11-04)': [(10946618, 'acc44040f74d0e55fb89c3967056cce5dbda1bcc52e909c3ba6fc72b5e9c0858'), (49720539552, '45792ae869072d8229384c51c7c73dd959e191505252b41dd71852d9746f5ce4'),
                                   (32803030176, '8c76e79d444b16a663d9c8db54e585ed3b1da13eebd2619c37b0c355da803c82'), (28800138432, '5de8b5dbf89409acc39468decafd4a4a95b13c29d88a14b0356107897829ec36')]}
FRONT, SPLIT, RAM_GIB = 6, '27', 30                      # layers 0-5 on the 4070 (all 3,072 experts), 6-26 and 27-47 on the R9700s, at most 30 GiB of experts in RAM
KEEP = re.compile(r'RAM budget|resident RAM mode|lend region|expert cache|ranked pairs|pipeline|VRAM free|layer split|WARNING|page-locked|MTP drafter|prefill|prompt chunk|file tier|front stage', re.I)

def host(a, k):
    i = 0
    while i < len(a):
        if a[i] == '--front-arg': i += 2; continue
        if a[i] == k: return i
        i += 1
    return None

def put(a, k, v):
    i = host(a, k)
    if i is None: a += [k, v]
    else: a[i + 1] = v

def cut(a, k, n):
    while (i := host(a, k)) is not None: del a[i:i + 1 + n]

def prepare(d, hashed):
    d = Path(d).expanduser().resolve()
    names = [NAME.format(i) for i in range(1, 5)]
    sizes = [(d / n).stat().st_size if (d / n).is_file() else None for n in names]
    which = next((k for k, v in SETS.items() if [x for x, _ in v] == sizes), None)
    if which is None: m.stop('not a complete copy of either published version: ' + '; '.join(f'file {i + 1}: ' + ('missing' if x is None else f'{x:,} bytes') for i, x in enumerate(sizes)))
    FILES = dict(zip(names, SETS[which]))
    print(f'the files of version {which}')
    src = OLD / 'setup/12.json'
    clone = OLD / 'clone'
    for x in (src, clone / 'tools/iq_pack.py', m.REC):
        if not x.is_file(): m.stop(f'missing: {x.name}')
    m.O = OLD; known = m.done('r12'); m.O = O
    if not known: m.stop("report 0198's r12 is missing: nothing to compare with")
    if not hashed:
        for n, (_, want) in FILES.items():
            h = hashlib.sha256()
            with open(d / n, 'rb') as f:
                while x := f.read(1 << 24): h.update(x)
            if h.hexdigest() != want: m.stop(f'{n}: wrong SHA-256')
            print(f'{n}: SHA-256 ok', flush=True)
    O.mkdir(parents=True, exist_ok=True)
    pack = O / 'pack'
    if not (pack / 'native_experts.txt').is_file():
        py = clone / '.venv/bin/python'
        rc = subprocess.run([str(py if py.exists() else sys.executable), str(clone / 'tools/iq_pack.py'), '--gguf', str(d / next(iter(FILES))), '--out', str(pack), '--compat-bf16'], cwd=clone).returncode
        if rc or not (pack / 'native_experts.txt').is_file(): m.stop(f'packing failed (exit {rc})')
    c = json.loads(src.read_text())
    a = c['args'] = [str(x) for x in c['args']]
    want = {'--max-context': '262144', '--pipeline-windows': '2', '--front-layers': '14', '--spec': '5', '--mtp-max-t': '2', 'front:--expert-cache': '7168'}
    o = b.load('0175-configs').options(a)
    bad = [f'{k}: {o.get(k)}, expected {v}' for k, v in want.items() if o.get(k) != v]
    if c['env'].get('HSA_ENABLE_SDMA') != '0' or c['env'].get('STRATA_MIXED_KEEP_GPU_AWAKE_EVERY_MS') != '1' or c.get('layer_split') != '32': bad.append('env or layer_split')
    for exe in (c['exe'], o.get('--front-exe', '')):
        if not Path(exe).is_file(): bad.append('an engine of report 0198 is missing')
    if bad: m.stop("report 0198's 1+2 configuration is not the expected one: " + '; '.join(bad))
    put(a, '--pack', str(pack)); put(a, '--native', str(d / next(iter(FILES))))
    cut(a, '--ple-gguf', 1); cut(a, '--mmap-experts', 0); cut(a, '--kv-resident', 1)     # the engine finds the n-gram table's file from the first one; the whole K/V stays in VRAM, as now
    put(a, '--resident-budget-gib', str(RAM_GIB)); put(a, '--front-layers', str(FRONT))
    for i, x in enumerate(a):
        if x == '7168' and a[i - 1] == '--front-arg' and a[i - 2] == '--expert-cache': a[i] = str(FRONT * 512)
    c['layer_split'], c['model_name'] = SPLIT, 'qwen3.8-flash-next-unsloth-ud-q4_k_xl'
    (O / 'configs').mkdir(exist_ok=True)
    for name in PLAN:
        n = copy.deepcopy(c)
        if name == 'serial': put(n['args'], '--pipeline-windows', '0'); put(n['args'], '--mtp-max-t', '4')
        n['env']['STRATA_DECODE_TIMING'] = '1'
        n['cwd'] = str(O / 'run-state' / name); n['log'] = str(O / 'run-state' / name / 'engine.log')
        Path(n['cwd']).mkdir(parents=True, exist_ok=True)
        (O / f'configs/{name}.json').write_text(json.dumps(n, indent=2) + '\n')
        o = b.load('0175-configs').options(n['args'])
        if o.get('front:--expert-cache') != str(FRONT * 512) or '--mmap-experts' in o: m.stop(f'{name}: the configuration was not written as planned')
        print(f'{name}: ' + ', '.join(f'{k} {v}'.strip() for k, v in sorted(o.items()) if '/' not in v) + f', layer_split {SPLIT}')
    print('env: ' + ' '.join(f'{k}={v}' for k, v in sorted(n['env'].items()) if '/' not in str(v)))

free_gib = lambda: int(re.search(r'MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text())[1]) / 2 ** 20

def chat():
    import after_run
    b.S.mkdir(parents=True, exist_ok=True)
    cfg = O / 'configs/chat.json'
    res, state, low, over = {'name': 'chat', 'ram_before': round(free_gib(), 1)}, after_run.begin(), [1e9], threading.Event()
    def watch():
        while not over.wait(1): low[0] = min(low[0], free_gib())
    threading.Thread(target=watch, daemon=True).start()
    t = b.Terminal('chat', [sys.executable, str(R / 'serve/server.py'), '--engine', 'strata', '--config', str(cfg), '--port', str(b.PORT)], {})
    rows = res['checks'] = []
    def note(what, f):
        try: ok, say = f()
        except Exception as e: ok, say = False, f'{type(e).__name__}: {e}'
        rows.append([what, bool(ok), b.tidy(str(say))[:400]]); print(f"{what}: {'ok' if ok else 'NOT AS EXPECTED'}: {rows[-1][2]}", flush=True)
    ready = b.started(t, res)
    if ready:
        res['ram_loaded'] = round(free_gib(), 1)
        lines = [f'Shelf {i:04d} holds {i * 37 % 91 + 3} boxes of part {chr(65 + i % 26)}{i * 7919 % 9000 + 1000}.' for i in range(1200)]
        lines[480] = 'The access code of the store room is 731946.'
        talk = [{'role': 'user', 'content': 'A list of shelves:\n' + '\n'.join(lines) + '\n\nWhat is the access code of the store room? Only the number.'}]
        def short():
            text, _, _, s = b.ask([{'role': 'user', 'content': 'What is 17 times 23? Give only the number.'}], thinking=True, n=3000)
            return '391' in text, f'{text[:40]!r}, {s} s'
        def long():
            text, u, _, s = b.ask(talk)
            talk.append({'role': 'assistant', 'content': text})
            return '731946' in text and (u.get('prompt_tokens') or 0) >= 16000, f'{text[:40]!r}, {u.get("prompt_tokens")} prompt tokens, {s} s'
        def second():
            talk.append({'role': 'user', 'content': 'How many boxes does shelf 0007 hold? Only the number.'})
            text, _, x, s = b.ask(talk)
            return str(7 * 37 % 91 + 3) in text and 0 < (x.get('prompt_n') or 0) < 4000, f'{text[:40]!r}, {x.get("prompt_n")} tokens read, {s} s'
        def picture():
            import base64
            p = load('0179-picture')
            url = 'data:image/png;base64,' + base64.b64encode(p.png(p.COLOURS['red'])).decode()
            text, _, _, s = b.ask([{'role': 'user', 'content': [{'type': 'text', 'text': 'Which colour is the square in this picture? One word.'}, {'type': 'image_url', 'image_url': {'url': url}}]}])
            return 'red' in text.lower(), f'{text[:40]!r}, {s} s'
        for what, f in (('short chat, with thinking', short), ('long prompt, a question about it', long), ('second question, the list is not read again', second), ('picture', picture)): note(what, f)
        said = t.text + m.read(O / 'run-state/chat/engine.log')
        rows += [["the drafter is on the 4070", "the MTP drafter is on the front stage's card" in said, ''],
                 ['no non-finite, window or link errors', not re.search('(?i)non-finite logits|window never finished|link error', said), '']]
    over.set()
    res['ram_lowest'] = round(low[0], 1) if low[0] < 1e9 else None
    if ready: rows.append(['4 GiB of RAM or more stayed free', low[0] >= 4, f'{low[0]:.1f} GiB'])
    clean = b.end(t, res)
    if ready: rows.append(['Ctrl+C: both engines ended by themselves', clean and res['stop']['engine_s'] < 20, f"after {res['stop']['engine_s']} s"])
    (b.S / 'chat-lines.txt').write_text(b.tidy('\n'.join(x for x in m.read(O / 'run-state/chat/engine.log').splitlines() if KEEP.search(x)) + '\n'))
    found = []
    try: found = after_run.end(state)[0]
    except after_run.CheckError: time.sleep(5); found = after_run.end(state)[0]
    res['after_run'] = '; '.join(found) or 'normal'
    (b.S / 'chat.json').write_text(json.dumps(res, indent=1) + '\n')
    bad = [x[0] for x in rows if not x[1]]
    print('chat: ' + (res.get('error') or ('all checks ok' if not bad else 'NOT AS EXPECTED: ' + '; '.join(bad))) + f"; after-run check: {res['after_run']}", flush=True)
    if not ready or not clean or found or bad: return 3
    (b.S / 'chat.done').write_text('ok\n')
    return 0

def replay(name):
    import cache_drop
    a = json.loads((O / f'configs/{name}.json').read_text())['args']
    cache_drop.drop(sorted({str(Path(a[i + 1]).parent if k != '--pack' else a[i + 1]) for i, k in enumerate(a[:-1]) if k in ('--native', '--pack')}))
    os.environ.update(HANDOFF='handoff-0199', RECORDING=str(m.REC), REPLAY_ARGS=f'--start 0 --limit {m.LIMIT} --as-live --length own --sampling recorded')
    sys.argv = [sys.argv[0], 'replay', name]
    runpy.run_path(str(here.with_name('0164-runner.py')), run_name='__main__')

done = lambda name: (b.S / 'chat.done').is_file() if name == 'chat' else m.done(name)

def series():
    if any(not (O / f'configs/{n}.json').is_file() for n in PLAN): raise SystemExit('run `prepare` first')
    for name in PLAN:
        if (O / 'stop').exists(): print('stop: found the file; nothing more is started', flush=True); return
        if done(name): print(f'{name}: done, skipped', flush=True); continue
        if (b.S / f'{name}.json').is_file() or (b.S / f'{name}.txt').is_file() or m.folder(name).is_dir(): print(f'{name}: failed before; look at its results', flush=True); sys.exit(1)
        t = time.time()
        rc = subprocess.run([sys.executable, str(here), 'run', name], cwd=R).returncode
        ok = rc == 0 and done(name)
        print(f"{time.strftime('%H:%M')} {name}: exit {rc}, {'done' if ok else 'NOT DONE'}, {(time.time() - t) / 60:.1f} min", flush=True)
        if not ok: sys.exit(1)
    print('all done', flush=True)

def tables():
    f = b.S / 'chat.json'
    if f.is_file():
        r = json.loads(f.read_text())
        print('## chat\n')
        if 'error' in r: print(f"**{r['error']}**\n")
        print(f"Ready after {r.get('start_s')} s. RAM free: {r['ram_before']} GiB before, {r.get('ram_loaded')} GiB loaded, {r.get('ram_lowest')} GiB at the lowest. After-run check: {r['after_run']}.\n")
        print('| Check | | |\n|---|---|---|\n' + '\n'.join(f"| {w} | {'ok' if ok else '**NO**'} | {s} |" for w, ok, s in r['checks']))
    V = {n: m.values(n)[0] for n in PLAN[1:] if done(n)}
    if not V: return
    m.O = OLD
    V = {'IQ3_XXS (report 0198)': m.values('r12')[0], **V}
    m.O = O
    names, ref = list(V), V['IQ3_XXS (report 0198)']
    cell = lambda x: '-' if x is None else x if isinstance(x, str) else f'{x:,}' if isinstance(x, int) else f'{x:,.1f}'
    print('\n## Speed against IQ3_XXS, one replay each\n\n| | ' + ' | '.join(names) + ' |\n|---|' + '---:|' * len(names))
    for k in ('thinking, tok/s', 'tool calls, tok/s', 'Prompts, average of all, tok/s'):
        print(f'| {k} | {cell(ref[k])} | ' + ' | '.join(f'{cell(V[n][k])} ({100 * V[n][k] / ref[k]:.0f}%)' for n in names[1:]) + ' |')
    print('\n## The runs\n\n| | ' + ' | '.join(names) + ' |\n|---|' + '---:|' * len(names))
    for k in dict.fromkeys(k for n in names for k in V[n]): print(f'| {k} | ' + ' | '.join(cell(V[n].get(k)) for n in names) + ' |')
    print('\nThe models differ, so the answers and the number of tokens do too: compare tok/s and J/tok, not total times.')

if __name__ == '__main__':
    # The server and replay inherit sys.executable; the system Python need not
    # have the checkout's dependencies even when the runner itself starts.
    venv = R / '.venv/bin/python'
    if sys.argv[1:2] in (['series'], ['run']) and sys.prefix == sys.base_prefix and venv.is_file():
        os.execv(str(venv), [str(venv), str(here), *sys.argv[1:]])
    a = sys.argv[1:]
    if a[:1] == ['prepare'] and len(a) in (2, 3) and a[2:] in ([], ['--hashed']): prepare(a[1], len(a) == 3)
    elif a == ['series']: series()
    elif a == ['run', 'chat']: sys.exit(chat())
    elif len(a) == 2 and a[0] == 'run' and a[1] in PLAN: replay(a[1])
    elif a == ['tables']: tables()
    else: raise SystemExit(__doc__)
