#!/usr/bin/env python3
"""Report 0202: UD-IQ4_XS (Unsloth, 2026-11-04) on 1+2 with every expert in VRAM and the whole 256K KV cache in VRAM, checked while it runs; then its speed.

    0202-runner.py prepare DIR [--hashed]   checks the four files in DIR (sizes, SHA-256; --hashed: the sums were checked already), packs the small tensors into
                                            out/handoff-0202/pack, tries the check on two older logs (it has to pass one and fail the other), writes configs/.
                                            exit 3: not as expected
    0202-runner.py series                   `fit`, then `replay`; what is done is skipped
    0202-runner.py run fit|replay           one of them
    0202-runner.py tables                   the tables
    0202-runner.py daily [OWN.json]         after the report, for the Human User: strata-ud-iq4_xs.json with the port, keys and limits of his own configuration

  fit     starts the placements of CANDIDATES in their order until one keeps every rule below; on that one a short chat, a long prompt with a question, a second question,
          a picture and a prompt of more than 200,000 tokens, and the rules again after each part.  The KV cache is never made smaller and never leaves VRAM.
  replay  session-0156b, 54 requests, on the placement `fit` chose, and the rules again over its log

The rules (`placement`, `during`, `physical`):
  experts   every card has a slot for every expert of its layers and every slot is filled; the engine itself reports "100% VRAM resident" for every verifier
  KV        256K tokens, int8, reserved in VRAM at the start, nothing streamed from RAM
  room      no LOW line of the engine
  prompts   both R9700s keep prompt buffers of their own, so that no expert leaves VRAM while a prompt is read
  VRAM      the cards' own counters rose by at least the size of their experts
  running   the engine looks before every step whether all experts are in VRAM: it never reports one missing, and the CPU never looks for an expert
If no placement keeps the prompts rule, the first that keeps all others is used, with a copy of the lent experts in RAM; the report then says so first.
To stop after the current run: touch out/handoff-0202/stop"""
import base64, copy, hashlib, importlib.util, json, os, re, runpy, subprocess, sys, threading, time
from pathlib import Path
here = Path(__file__).resolve()
R = here.parents[2]
O, OLD, Q4 = R / 'out/handoff-0202', R / 'out/handoff-0198', R / 'out/handoff-0199'
def load(name):
    s = importlib.util.spec_from_file_location('m' + name.replace('-', '_'), here.with_name(name + '.py')); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
    return m
q = load('0199-runner')
b, m = q.b, q.m
b.O, b.S, m.O = O, O / 'sessions', O
PLAN = ('fit', 'replay')
NAME = 'Qwen3.8-Flash-Next-UD-IQ4_XS-0000{}-of-00004.gguf'
# setup.py, UNSLOTH_V31_SHARDS
FILES = [(10946618, '93ff23a08e5cd7501f24fa16f5b415d5807d0175e04edd3ed6a7a41b601a4eef'), (49604491008, '13d5dc8b93d039e4cfade5a9af7037f10c97f7ec4e53f75bd2e9ae34aae54aeb'),
         (15256783680, 'f6b9b5934908a2043732269dd740155d0f921d0763a1dcdd3452246311651f87'), (28800138432, '5de8b5dbf89409acc39468decafd4a4a95b13c29d88a14b0356107897829ec36')]
TOTAL_GIB, E, LAYERS, CONTEXT = 56.24, 512, 48, 262144
#            layers on the 4070, first layer of the second R9700, prompt chunk at most (None: as in report 0198)
CANDIDATES = {f"f{f}-s{s}{f'-{p // 1024}k' if p else ''}": (f, s, p) for f in (9, 8) for p in (None, 4096, 2048) for s in (28, 29)}
RAM_GIB = 30
KEEP = re.compile(r'expert cache|VRAM|verify: (window up|layers)|own prompt buffers|prompt chunk|KV streaming|K/V|resident|MTP drafter|expert tiers|WARNING|LOW|lend|borrow|pipeline-windows \d', re.I)
MINE = ('port', 'host', 'api_key', 'fit_max_tokens', 'reasoning_budget_tokens', 'anthropic_thinking', 'engine_silence_s')

# ---- the rules

def placement(text, front, split):
    """from the log of one start: {rule: (kept, what the log says)}"""
    want = [front * E, (split - front) * E, (LAYERS - split) * E]
    first = [int(x) for x in re.findall(r'expert cache (\d+) slots, [\d.]+ GiB of VRAM', text)]
    last = [tuple(map(int, x)) for x in re.findall(r'CUDA1 runs layers \d+-\d+, expert cache (\d+) slots \([\d.]+ GiB\), (\d+) of its (\d+) profiled pairs', text)]
    tags = re.findall(r'strata verify: window up to .*', text)
    full = [x for x in tags if '100% VRAM resident' in x]
    free = re.findall(r'(\d+) MiB of VRAM free with everything loaded', text)
    low = re.findall(r'VRAM free with everything loaded - ', text)
    own = {c: (need, have) for c, need, have in re.findall(r'CUDA(\d) keeps its own prompt buffers \(([\d.]+) GiB of ([\d.]+) GiB free\): no loan', text)}
    chunk = re.findall(r'prompt chunk auto: (\d+) tokens', text)
    return {'experts: a filled slot for each': (sorted(first) == sorted(want[:2]) and last == [(want[2],) * 3], f"4070 and first R9700 {' / '.join(f'{x:,}' for x in first) or '-'}, second R9700 {' / '.join(f'{x[1]:,} of {x[2]:,}' for x in last) or '-'}; wanted {' / '.join(f'{x:,}' for x in want)}"),
            'experts: the engine says 100% in VRAM': (len(full) >= 3 and len(full) == len(tags), f'{len(full)} of {len(tags)} verifiers'),
            'KV: whole in VRAM': ('KV streaming:' not in text and bool(first), 'streamed from RAM' if 'KV streaming:' in text else 'nothing streamed'),
            'room: no LOW line': (bool(free) and not low, ' / '.join(free) + ' MiB free after loading' if free else 'no line'),
            'prompts: no expert lent': (set(own) == {'0', '1'}, '; '.join(f'R9700 {int(c) + 1}: own buffers {n} of {h} GiB free' for c, (n, h) in sorted(own.items())) + (f"{'; ' if own else ''}chunk {chunk[-1]}" if chunk else '') or 'no line')}

def during(text):
    """from everything logged up to now"""
    out = re.findall(r'strata verify: layers \[\d+, \d+\) have experts out of VRAM', text)
    look = [(int(x), int(y)) for x, y in re.findall(r'decode expert cache hit rate: [\d.]+% \((\d+) hits / (\d+) lookups\)', text)]
    missed = sum(y - x for x, y in look)
    bad = len(re.findall('(?i)non-finite logits|window never finished|link error', text))
    return {'running: before every step all experts in VRAM': (not out, f'{len(out)} times one was missing'),
            'running: no expert computed by the CPU': (not missed, f'{missed:,} missing of {sum(y for _, y in look):,} looked up by the CPU' if look else 'the CPU never looked for one'),
            'no non-finite, window or link errors': (not bad, f'{bad}')}

def layer_bytes():
    """{layer: bytes of its experts}, from the pack"""
    out = {}
    for line in (O / 'pack/native_experts.txt').read_text().splitlines():
        f = line.split()
        if f and f[0].isdigit(): out[int(f[0])] = int(f[4]) * E
    return out

def cards():
    """MiB used per card, by the drivers' own counters: [4070], [R9700s in PCI order], and the R9700s' system memory (GTT)"""
    import system_probe as sp
    nv = subprocess.run(['nvidia-smi', '--query-gpu=memory.used', '--format=csv,noheader,nounits'], capture_output=True, text=True).stdout.split()
    amd = sorted((n.rsplit(':', 2)[-2:], sp.read_int(d / 'mem_info_vram_used', 1 / 2 ** 20), sp.read_int(d / 'mem_info_gtt_used', 1 / 2 ** 20)) for n, d, _ in sp.amd_cards() if (sp.read_int(d / 'mem_info_vram_total', 1 / 2 ** 30) or 0) > 20)
    return [float(x) for x in nv[:1]] + [x[1] for x in amd], [x[2] for x in amd]

def physical(before, now, front, split):
    size = layer_bytes()
    need = [sum(size[l] for l in range(x, y)) / 2 ** 20 for x, y in ((0, front), (front, split), (split, LAYERS))]
    rise = [y - x for x, y in zip(before[0], now[0])]
    ok = len(rise) == 3 and rise[0] >= need[0] and all(x >= y for x, y in zip(sorted(rise[1:]), sorted(need[1:])))      # which R9700 is the first is not in the counters
    return {'VRAM: the counters rose by more than the experts': (ok, 'rose ' + ' / '.join(f'{x / 1024:.1f}' for x in rise) + ' GiB, experts ' + ' / '.join(f'{x / 1024:.1f}' for x in need)
                                                               + ' GiB; R9700 memory in RAM +' + ' / '.join(f'{(y - x) / 1024:.1f}' for x, y in zip(before[1], now[1])) + ' GiB')}

good = lambda rules, but=(): all(ok for k, (ok, _) in rules.items() if k not in but)
LENT = 'prompts: no expert lent'

# ---- prepare

def log_of(root, name):
    return next((t for x in (root / f'replay-{name}/run-state/{name}/engine.log', root / f'run-state/{name}/engine.log') if (t := m.read(x))), '')

def control():
    """the rules on two older logs: IQ3_XXS had every expert in VRAM, UD-Q4_K_XL had not"""
    fine = True
    for what, root, name, front, split, want in (('IQ3_XXS, report 0198 (all in VRAM)', OLD, 'r12', 14, 32, True), ('UD-Q4_K_XL, report 0199 (16% in RAM)', Q4, 'overlap', 6, 27, False)):
        t = log_of(root, name)
        r = {**placement(t, front, split), **during(t)}
        mine = [v[0] for k, v in r.items() if k.startswith('experts') or 'by the CPU' in k]      # each of the three alone has to tell them apart
        got = all(mine) if want else any(mine)
        fine &= bool(t) and got == want
        print(f"check on {what}: {'as expected' if t and got == want else 'NOT AS EXPECTED' if t else 'no log'}")
        for k, (ok, say) in r.items(): print(f"    {k}: {'yes' if ok else 'no'}: {say}")
    return fine

def prepare(d, hashed):
    d = Path(d).expanduser().resolve()
    names = [NAME.format(i) for i in range(1, 5)]
    for n, (size, _) in zip(names, FILES):
        have = (d / n).stat().st_size if (d / n).is_file() else None
        if have != size: m.stop(f'{n}: ' + ('missing' if have is None else f'{have:,} bytes, expected {size:,}'))
    clone, src = OLD / 'clone', OLD / 'setup/12.json'
    for x in (src, clone / 'tools/iq_pack.py', m.REC):
        if not x.is_file(): m.stop(f'missing: {x.name}')
    if not control(): m.stop('the check does not tell the two older logs apart: nothing was started')
    if not hashed:
        for n, (_, want) in zip(names, FILES):
            h = hashlib.sha256()
            with open(d / n, 'rb') as f:
                while x := f.read(1 << 24): h.update(x)
            if h.hexdigest() != want: m.stop(f'{n}: wrong SHA-256')
            print(f'{n}: SHA-256 ok', flush=True)
    O.mkdir(parents=True, exist_ok=True)
    pack = O / 'pack'
    if not (pack / 'native_experts.txt').is_file():
        py = clone / '.venv/bin/python'
        rc = subprocess.run([str(py if py.exists() else sys.executable), str(clone / 'tools/iq_pack.py'), '--gguf', str(d / names[0]), '--out', str(pack), '--compat-bf16'], cwd=clone).returncode
        if rc or not (pack / 'native_experts.txt').is_file(): m.stop(f'packing failed (exit {rc})')
    size = layer_bytes()
    gib = sum(size.values()) / 2 ** 30
    if sorted(size) != list(range(LAYERS)) or abs(gib / TOTAL_GIB - 1) > .01: m.stop(f'the pack has {len(size)} layers and {gib:.2f} GiB of experts, expected {LAYERS} and {TOTAL_GIB}')
    c = json.loads(src.read_text())
    a = c['args'] = [str(x) for x in c['args']]
    want = {'--max-context': str(CONTEXT), '--kv': 'int8', '--kv-resident': None, '--pipeline-windows': '2', '--front-layers': '14', '--spec': '5', '--mtp-max-t': '2', '--mmap-experts': '', 'front:--expert-cache': '7168'}
    options = b.load('0175-configs').options
    o = options(a)
    bad = [f'{k}: {o.get(k)}, expected {v}' for k, v in want.items() if o.get(k) != v and not (k == '--kv-resident' and o.get(k) == '0')]
    if c['env'].get('HSA_ENABLE_SDMA') != '0' or c['env'].get('STRATA_MIXED_KEEP_GPU_AWAKE_EVERY_MS') != '1' or c.get('layer_split') != '32': bad.append('env or layer_split')
    bad += ['an engine of report 0198 is missing' for exe in (c['exe'], o.get('--front-exe', '')) if not Path(exe).is_file()]
    if bad: m.stop("report 0198's 1+2 configuration is not the expected one: " + '; '.join(bad))
    q.put(a, '--pack', str(pack)); q.put(a, '--native', str(d / names[0])); q.cut(a, '--ple-gguf', 1)      # the engine finds the n-gram table's file from the first one
    c['model_name'] = 'qwen3.8-flash-next-unsloth-ud-iq4_xs'
    (O / 'configs').mkdir(exist_ok=True)
    for name, (front, split, chunk) in CANDIDATES.items():
        for ram in (False, True):
            n = copy.deepcopy(c); x = n['args']; full = name + ('-ram' if ram else '')
            q.put(x, '--front-layers', str(front)); n['layer_split'] = str(split)
            for i, v in enumerate(x):
                if v == '7168' and x[i - 1] == '--front-arg' and x[i - 2] == '--expert-cache': x[i] = str(front * E)
            # auto:N floors values below 8192 to 8192; explicit N selects the planned smaller chunk.
            if chunk: q.put(x, '--prefill', str(chunk))
            if ram: q.cut(x, '--mmap-experts', 0); q.put(x, '--resident-budget-gib', str(RAM_GIB))
            n['cwd'], n['log'] = str(O / 'run-state' / full), str(O / 'run-state' / full / 'engine.log')
            (O / f'configs/{full}.json').write_text(json.dumps(n, indent=2) + '\n')
            o = options(x)
            if o.get('front:--expert-cache') != str(front * E) or o.get('--max-context') != str(CONTEXT) or o.get('--kv') != 'int8' or ('--mmap-experts' in o) == ram: m.stop(f'{full}: the configuration was not written as planned')
    gibs = lambda x, y: sum(size[l] for l in range(x, y)) / 2 ** 30
    print(f'experts: {gib:.2f} GiB. The placements, in the order they are tried:')
    for name, (front, split, chunk) in CANDIDATES.items():
        print(f'    {name}: layers 0-{front - 1} / {front}-{split - 1} / {split}-47, experts {gibs(0, front):.2f} / {gibs(front, split):.2f} / {gibs(split, LAYERS):.2f} GiB, prompt chunk ' + (f'at most {chunk}' if chunk else 'as before'))
    print('options: ' + ', '.join(f'{k} {v}'.strip() for k, v in sorted(options(c['args']).items()) if '/' not in v and k not in ('--front-layers', 'front:--expert-cache')))
    print('env: ' + ' '.join(f'{k}={v}' for k, v in sorted(c['env'].items()) if '/' not in str(v)))

# ---- fit

def session(name, rows, continue_on_check_failure=False):
    """one start.  'next': this placement does not hold; 'lent': only the prompts rule fails; 'good'; 'stop': the series must not go on"""
    import after_run
    cand = name.removesuffix('-ram')
    front, split, _ = CANDIDATES[cand]
    but = (LENT,) if name.endswith('-ram') else ()
    cfg, res, state, low, over = O / f'configs/{name}.json', {'name': name, 'parts': {}}, after_run.begin(), [1e9], threading.Event()
    rows.append(res)
    log = lambda: m.read(O / 'run-state' / name / 'engine.log')
    for p in (O / 'run-state' / name / 'engine.log', b.S / f'{name}.txt'):
        if p.exists(): print(f'{name}: {p.name} of an earlier try is still there', flush=True); return 'stop'
    (O / 'run-state' / name).mkdir(parents=True, exist_ok=True)
    before = cards()
    def watch():
        while not over.wait(1): low[0] = min(low[0], q.free_gib())
    threading.Thread(target=watch, daemon=True).start()
    t = b.Terminal(name, [sys.executable, str(R / 'serve/server.py'), '--engine', 'strata', '--config', str(cfg), '--port', str(b.PORT)], {})
    def rules(part, more=None):
        r = res['parts'][part] = {**placement(log(), front, split), **(more or {}), **during(log())}
        for k, (ok, say) in r.items():
            if not ok or part == 'start': print(f"{name}, {part}: {k}: {'yes' if ok else 'NO'}: {say}", flush=True)
        return r
    checks = res['checks'] = []
    def note(what, f):
        try: ok, say = f()
        except Exception as e: ok, say = False, f'{type(e).__name__}: {e}'
        checks.append([what, bool(ok), b.tidy(str(say))[:400]]); print(f"{name}: {what}: {'ok' if ok else 'NOT AS EXPECTED'}: {checks[-1][2]}", flush=True)
        return bool(ok)
    talk, verdict = [], 'next'
    def shelves(n, code, where, extra):
        lines = [f'Shelf {i:04d} holds {i * 37 % 91 + 3} boxes of part {chr(65 + i % 26)}{i * 7919 % 9000 + 1000}.' for i in range(n)]
        lines[where] = f'The access code of the store room is {code}.'
        return {'role': 'user', 'content': f'{extra}\n' + '\n'.join(lines) + '\n\nWhat is the access code of the store room? Only the number.'}
    def short():
        text, _, _, s = b.ask([{'role': 'user', 'content': 'What is 17 times 23? Give only the number.'}], thinking=True, n=3000)
        return '391' in text, f'{text[:40]!r}, {s} s'
    def long():
        talk.append(shelves(1200, 731946, 480, 'A list of shelves:'))
        text, u, _, s = b.ask(talk)
        talk.append({'role': 'assistant', 'content': text})
        return '731946' in text and (u.get('prompt_tokens') or 0) >= 16000, f'{text[:40]!r}, {u.get("prompt_tokens")} prompt tokens, {s} s'
    def second():
        talk.append({'role': 'user', 'content': 'How many boxes does shelf 0007 hold? Only the number.'})
        text, _, x, s = b.ask(talk)
        return str(7 * 37 % 91 + 3) in text and 0 < (x.get('prompt_n') or 0) < 4000, f'{text[:40]!r}, {x.get("prompt_n")} tokens read, {s} s'
    def picture():
        p = b.load('0179-picture')
        url = 'data:image/png;base64,' + base64.b64encode(p.png(p.COLOURS['red'])).decode()
        text, _, _, s = b.ask([{'role': 'user', 'content': [{'type': 'text', 'text': 'Which colour is the square in this picture? One word.'}, {'type': 'image_url', 'image_url': {'url': url}}]}])
        return 'red' in text.lower(), f'{text[:40]!r}, {s} s'
    def whole():
        text, u, _, s = b.ask([shelves(10800, 582013, 4100, 'The list of the large store:')])
        res['long_tokens'] = u.get('prompt_tokens') or 0
        return '582013' in text and res['long_tokens'] >= 200000, f'{text[:40]!r}, {res["long_tokens"]:,} prompt tokens, {s} s'
    ready = b.started(t, res)
    if ready:
        now = cards()
        r = rules('start', physical(before, now, front, split))
        if good(r, but):
            verdict = 'good'
            for what, f in (('short chat, with thinking', short), ('long prompt, a question about it', long), ('second question, the list is not read again', second), ('picture', picture)):
                if not note(what, f): verdict = 'stop'
            if not good(rules('after the chat and the picture'), but): verdict = 'next'
            if verdict == 'good' or continue_on_check_failure:
                note('a prompt of more than 200,000 tokens, a question about it', whole)      # a wrong answer is noted; only a missing expert changes the placement
                if not good(rules('after the prompt of more than 200,000 tokens'), but): verdict = 'next'
            note('the drafter is on the 4070', lambda: ("the MTP drafter is on the front stage's card" in t.text + log(), ''))
            note('4 GiB of RAM or more stayed free', lambda: (low[0] >= 4, f'{low[0]:.1f} GiB'))
        elif good(r, (LENT,)): verdict = 'lent'
    else: print(f"{name}: {res.get('error')}", flush=True)
    res['cards_mib'] = {'before': before, 'loaded': now if ready else None, 'end': cards()}
    over.set()
    res['ram_lowest'] = round(low[0], 1) if low[0] < 1e9 else None
    clean = b.end(t, res)
    (b.S / f'{name}-lines.txt').write_text(b.tidy('\n'.join(x for x in log().splitlines() if KEEP.search(x)) + '\n'))
    try: found = after_run.end(state)[0]
    except after_run.CheckError: time.sleep(5); found = after_run.end(state)[0]
    res['after_run'] = '; '.join(found) or 'normal'
    if ready and verdict == 'good': note('Ctrl+C: both engines ended by themselves', lambda: (clean and res['stop']['engine_s'] < 20, f"after {res['stop']['engine_s']} s"))
    if not clean or found: verdict = 'stop'
    res['verdict'] = verdict
    print(f"{name}: {verdict}; after-run check: {res['after_run']}", flush=True)
    return verdict

def fit():
    b.S.mkdir(parents=True, exist_ok=True)
    rows, lent, skip = [], None, None
    save = lambda **x: (b.S / 'fit.json').write_text(json.dumps({'starts': rows, **x}, indent=1) + '\n')
    def chosen(name):
        save(chosen=name); (b.S / 'fit.done').write_text(name + '\n')
        print(f'fit: {name}', flush=True); return 0
    for name, (front, _, _) in CANDIDATES.items():
        if front == skip: continue
        if lent and front != CANDIDATES[lent][0]: break                 # eight layers on the 4070 only if nine do not hold; they leave less room on the R9700s
        v = session(name, rows); save()
        if v == 'good': return chosen(name)
        if v == 'stop': print('fit: stopped', flush=True); return 3
        if v == 'lent' and lent is None: lent = name
        text = m.read(O / 'run-state' / name / 'engine.log')
        if v == 'next' and 'expert cache' in text and f'expert cache {front * E} slots, ' not in text: skip = front      # the 4070 is too small for so many layers, whatever the rest is
    if lent:
        v = session(lent + '-ram', rows); save()
        if v == 'good': return chosen(lent + '-ram')
    print('fit: no placement keeps the rules', flush=True)
    return 3

# ---- replay

def replay():
    import cache_drop
    cfg = json.loads((O / f"configs/{(b.S / 'fit.done').read_text().strip()}.json").read_text())
    cfg['cwd'], cfg['log'] = str(O / 'run-state/replay'), str(O / 'run-state/replay/engine.log')
    cfg['env']['STRATA_DECODE_TIMING'] = '1'
    (O / 'configs/replay.json').write_text(json.dumps(cfg, indent=2) + '\n')
    a = cfg['args']
    cache_drop.drop(sorted({str(Path(a[i + 1]).parent if k != '--pack' else a[i + 1]) for i, k in enumerate(a[:-1]) if k in ('--native', '--pack')}))
    os.environ.update(HANDOFF='handoff-0202', RECORDING=str(m.REC), REPLAY_ARGS=f'--start 0 --limit {m.LIMIT} --as-live --length own --sampling recorded')
    sys.argv = [sys.argv[0], 'replay', 'replay']
    runpy.run_path(str(here.with_name('0164-runner.py')), run_name='__main__')

done = lambda name: (b.S / 'fit.done').is_file() if name == 'fit' else m.done(name)

def series():
    if any(not (O / f'configs/{n}.json').is_file() for n in CANDIDATES): raise SystemExit('run `prepare` first')
    for name in PLAN:
        if (O / 'stop').exists(): print('stop: found the file; nothing more is started', flush=True); return
        if done(name): print(f'{name}: done, skipped', flush=True); continue
        if (b.S / 'fit.json').is_file() if name == 'fit' else m.folder(name).is_dir(): print(f'{name}: failed before; look at its results', flush=True); sys.exit(1)
        t = time.time()
        rc = subprocess.run([sys.executable, str(here), 'run', name], cwd=R).returncode
        ok = rc == 0 and done(name)
        print(f"{time.strftime('%H:%M')} {name}: exit {rc}, {'done' if ok else 'NOT DONE'}, {(time.time() - t) / 60:.1f} min", flush=True)
        if not ok: sys.exit(1)
    print('all done', flush=True)

# ---- tables

def tables():
    f = b.S / 'fit.json'
    if not f.is_file(): raise SystemExit('nothing is done')
    d = json.loads(f.read_text()); name = d.get('chosen')
    print('## The starts\n\n| Placement | Layers 4070 / R9700 1 / R9700 2 | Result | Rules not kept |\n|---|---|---|---|')
    for r in d['starts']:
        front, split, chunk = CANDIDATES[r['name'].removesuffix('-ram')]
        no = dict.fromkeys(f'{k}: {say}' for p in r['parts'].values() for k, (ok, say) in p.items() if not ok)
        print(f"| {r['name']} | {front} / {split - front} / {LAYERS - split} | {r.get('verdict', '-')} | {'; '.join(no) or r.get('error') or 'none'} |")
    if not name: print('\n**No placement was chosen.**'); return
    r = d['starts'][-1]; front, split, _ = CANDIDATES[name.removesuffix('-ram')]
    parts = dict(r['parts'])
    if done('replay'): t = log_of(O, 'replay'); parts['after the replay'] = {**placement(t, front, split), **during(t)}
    print(f'\n## Are all experts and the KV cache in VRAM? Placement {name}\n\n| | ' + ' | '.join(parts) + ' |\n|---|' + '---|' * len(parts))
    for k in dict.fromkeys(k for p in parts.values() for k in p): print(f'| {k} | ' + ' | '.join((('yes' if p[k][0] else '**NO**') + f': {p[k][1]}') if k in p else '-' for p in parts.values()) + ' |')
    print(f"\n## The chat\n\nReady after {r.get('start_s')} s, lowest free RAM {r.get('ram_lowest')} GiB, after-run check: {r['after_run']}.\n\n| Check | | |\n|---|---|---|\n" + '\n'.join(f"| {w} | {'ok' if ok else '**NO**'} | {s} |" for w, ok, s in r['checks']))
    if not done('replay'): return
    def old(root, n):
        m.O = root
        try: return m.values(n)[0] if m.done(n) else None
        finally: m.O = O
    V = {'UD-IQ4_XS': m.values('replay')[0], 'IQ3_XXS (report 0198)': old(OLD, 'r12'), 'UD-Q4_K_XL, 7 layers (report 0200)': old(R / 'out/handoff-0200', '7-ram-1')}
    V = {k: v for k, v in V.items() if v}; new = V['UD-IQ4_XS']
    cell = lambda x: '-' if x is None else x if isinstance(x, str) else f'{x:,}' if isinstance(x, int) else f'{x:,.1f}'
    print('\n## Speed, one replay each\n\n| | ' + ' | '.join(V) + ' |\n|---|' + '---:|' * len(V))
    for k in ('thinking, tok/s', 'tool calls, tok/s', 'Prompts, average of all, tok/s'):
        print(f'| {k} | ' + ' | '.join(cell(v[k]) + ('' if v is new else f' (UD-IQ4_XS {100 * new[k] / v[k] - 100:+.0f}%)') for v in V.values()) + ' |')
    print('\n## The runs\n\n| | ' + ' | '.join(V) + ' |\n|---|' + '---:|' * len(V))
    for k in dict.fromkeys(k for v in V.values() for k in v): print(f'| {k} | ' + ' | '.join(cell(v.get(k)) for v in V.values()) + ' |')
    print('\nThe models differ, so the answers and the number of tokens do too: compare tok/s, not total times. Within about 3%: undecided.')

def daily(names):
    if not done('replay'): sys.exit('the replay is not done')
    c = json.loads((O / 'configs/replay.json').read_text())
    own = R / names[0] if names else next((p for s in ('-awake', '-new', '') if (p := R / f'strata-iq3_xxs-c3df14-32{s}.json').is_file()), None)
    out = R / 'strata-ud-iq4_xs.json'
    if own is not None and not own.is_file(): sys.exit(f'{own.name} is not there')
    if out.exists(): sys.exit(f'{out.name} exists already')
    if c['env'].get('HSA_ENABLE_SDMA') != '0': sys.exit('HSA_ENABLE_SDMA is not 0')
    mine = json.loads(own.read_text(encoding='utf-8-sig')) if own else {}
    c.update({k: mine[k] for k in MINE if k in mine}); c['env'].pop('STRATA_DECODE_TIMING', None)
    c['cwd'], c['log'] = str(R), str(R / f'{out.stem}.log')
    out.write_text(json.dumps(c, indent=2) + '\n')
    print(f"written: {out.name}\n\nstart it in this folder (Ctrl-C stops it):\n\n  .venv/bin/python serve/server.py --engine strata --config {out.name} --port {c.get('port') or 8081}")

if __name__ == '__main__':
    venv = R / '.venv/bin/python'                        # as in 0199-runner.py: the server and the replay inherit this Python
    if sys.argv[1:2] in (['series'], ['run']) and sys.prefix == sys.base_prefix and venv.is_file(): os.execv(str(venv), [str(venv), str(here), *sys.argv[1:]])
    a = sys.argv[1:]
    if a[:1] == ['prepare'] and len(a) in (2, 3) and a[2:] in ([], ['--hashed']): prepare(a[1], len(a) == 3)
    elif a == ['series']: series()
    elif a == ['run', 'fit']: sys.exit(fit())
    elif a == ['run', 'replay']: replay()
    elif a == ['tables']: tables()
    elif a[:1] == ['daily'] and len(a) < 3: daily(a[1:])
    else: raise SystemExit(__doc__)
