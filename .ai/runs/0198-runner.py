#!/usr/bin/env python3
"""Report 0198: a fresh installation from the public address, done the way the README says, on 1+2 and then on 1+1; and one replay on each to check its speed.

    0198-runner.py check         is the clone fresh, the same code as this checkout, and nothing else running?  exit 3: not as expected
    0198-runner.py series        the six runs of PLAN that are not done, in that order
    0198-runner.py run NAME      one run
    0198-runner.py tables        the tables and the verdict

  s12         `./setup.sh --setup` in a (pseudo) terminal, the questions answered by hand: the 4070 and both R9700s.  Setup starts the server by itself; then a short
              chat, a long prompt with a question about it, a second question, a picture, `mixed_info.py --hardware`, and Ctrl+C
  s12-again   `./setup.sh` starts it once more, with an old setting name in the environment: the terminal has to say that it is unknown; Ctrl+C in the middle of a
              long answer
  s11         as s12 in the same folder: setup again, now the 4070 and one R9700
  s11-again   the `run-<model>.sh` script that setup wrote
  r12, r11    a replay on the configuration setup wrote: 1+2 as in reports 0196 and 0197 (session-0156b, 54 requests), 1+1 as in report 0190 (live-1)

A question that is not in ANSWERS, a download of ROCm or of a model file, or a configuration without HSA_ENABLE_SDMA=0 stops setup before the server starts.
A check that fails is a result: it is noted and the series goes on.  The series stops when a server does not start or does not end, or after a symptom.
To stop after the current run: touch out/handoff-0198/stop"""
import getpass, importlib.util, json, os, pty, re, runpy, select, signal, socket, subprocess, sys, threading, time, urllib.request
from pathlib import Path
here = Path(__file__).resolve()
R = here.parents[2]
O = R / 'out/handoff-0198'
CLONE, S = O / 'clone', O / 'sessions'
def load(name):
    s = importlib.util.spec_from_file_location('m' + name.replace('-', '_'), here.with_name(name + '.py')); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
    return m
sys.path[:0] = [str(R / 'mixed_split/tools'), str(R / 'serve')]
m = load('0192-runner')
m.O = O
PORT = 8099
URL = f'http://127.0.0.1:{PORT}'
KNOWN = R / 'out/handoff-0174/configs/b-late-12.json'    # only for the folders of the model and of Strata-data
SESSIONS, REPLAYS = ('s12', 's12-again', 's11', 's11-again'), ('r12', 'r11')
PLAN = SESSIONS + REPLAYS
OLD_NAME = 'STRATA_MIXED_C3'
WAIT_SETUP, WAIT_START, WAIT_STOP = float(os.environ.get('WAIT_SETUP', 3600)), float(os.environ.get('WAIT_START', 1200)), float(os.environ.get('WAIT_STOP', 300))
#           the question                        the answer: text, or a pattern for the line of the menu (its number is the answer); '' is Enter
ANSWERS = [(r'Which cards\?', {'s12': '3', 's11': '4'}), (r'Layers on the NVIDIA card\?', ''), (r'Which model\?', re.compile(r'(\d+)\) Qwen3\.8-Flash-Next  ')),
           (r'Which size\?', re.compile(r'(\d+)\) IQ3_XXS\b')), (r'Context\?', re.compile(r'(\d+)\) 256K tokens')), (r'KV cache\?', ''), (r'Do you want images\?', ''),
           (r'experimental speed projection\?', ''), (r'Run a quick benchmark now\?', '')]
LAST = 'quick benchmark'                                 # the last question: the configuration is written, no server has started
WANT = {'12': ({'--max-context': '262144', '--front-layers': '14', 'front:--expert-cache': '7168', '--spec': '5', '--mtp-max-t': '2', '--mtp-window': '16384', '--pipeline-windows': '2', '--mmap-experts': '', '--kv-resident': None},
               {'HSA_ENABLE_SDMA': '0', 'STRATA_MTP_STAGE0': '0', 'STRATA_MIXED_FRONT_DRAFTER': '1', 'STRATA_MIXED_FRONT_OWN_STAGE': '1', 'STRATA_MIXED_DRAFT_GATE': '1', 'STRATA_MIXED_FRONT_WINDOW_PRIORITY': '1',
                'STRATA_MIXED_KEEP_GPU_AWAKE_EVERY_MS': '1', 'STRATA_MIXED_PREFILL_CHUNK_COST': '700'}, '32', 2),
        '11': ({'--max-context': '262144', '--front-layers': '14', 'front:--expert-cache': '7168', '--spec': '4', '--pipeline-windows': '0', '--prefill': 'auto:16384', '--mmap-experts': None, '--kv-resident': None},
               {'HSA_ENABLE_SDMA': '0', 'STRATA_MIXED_FRONT_DRAFTER': '1', 'STRATA_MIXED_PREFILL_CHUNK_COST': '700', 'STRATA_HIP_ADAPT_KERNEL_COPY': '1', 'STRATA_MIXED_RESIDENCY_PATCH': '1'}, None, 1)}
# tok/s of earlier runs: thinking, tool calls, prompts (average of all); the least that passes is 5% below the slowest of them, in every line
REF = {'r12': ('reports 0196 and 0197, nine runs with --spec 5', (101.7, 151.6, 2032)), 'r11': ('report 0190, `11-32-on`, one run', (97.7, 134.7, 1898))}
FLOOR = .95

def paths():
    a = json.loads(KNOWN.read_text())['args']
    v = lambda k: Path(a[a.index(k) + 1]).expanduser()
    return v('--pack').parent.parent, v('--native').parent       # Strata-data, the folder of the GGUF files

def files():
    """every file of the model folder (and the picture reader beside it) and of Strata-data: size and time"""
    data, gguf = paths()
    out = {}
    for tag, root, found in (('data', data, data.rglob('*')), ('models', gguf.parent, gguf.parent.rglob('*'))):
        for p in found:
            try:
                if p.is_file(): s = p.stat(); out[f'{tag}/{p.relative_to(root)}'] = (s.st_size, s.st_mtime_ns)
            except OSError: pass
    return out

def changed(a, b):
    return [f'{k}: ' + ('new' if k not in a else 'gone' if k not in b else 'changed') for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)]

model_file = lambda line: not re.search(r'(verified|settings|manifest)[^/]*\.json: |\.lock: ', line)
plain = lambda t: re.sub(r'\x1b\[[0-9;?]*[A-Za-z]|\r(?=\n)', '', t)
tidy = lambda t: t.replace(str(Path.home()), '~')
configs_of = lambda: [p for p in sorted(CLONE.glob('strata-*.json')) if not p.name.endswith('.shared-settings.json')]

def check():
    bad = []
    git = lambda d, *a: subprocess.run(['git', '-C', str(d), *a], capture_output=True, text=True)
    if not (CLONE / 'setup.sh').is_file(): m.stop('no clone in out/handoff-0198/clone')
    head = git(CLONE, 'rev-parse', 'HEAD').stdout.strip()
    if git(R, 'diff', '--quiet', head, 'HEAD', '--', 'src', 'include', 'mixed_split', 'serve', 'setup.py', 'strata_control', 'README.md', 'docs').returncode: bad.append('the clone is not the code of this checkout')
    bad += [f'{x} is in the clone already' for x in ('engine', 'engine-front', '.venv') if (CLONE / x).exists()] + [f'{p.name} is in the clone already' for p in configs_of()]
    import after_run
    bad += after_run.leftovers()
    with socket.socket() as s:
        if s.connect_ex(('127.0.0.1', PORT)) == 0: bad.append(f'port {PORT} is in use')
    data, gguf = paths()
    bad += [f'missing: {x}' for x in ((data / 'packs', 'Strata-data/packs'), (gguf, 'the GGUF folder'), (m.REC, 'the recording of 1+2')) if not x[0].exists() for x in (x[1],)]
    if live1() is None: bad.append('missing: one recording in out/handoff-0183/recordings/live-1')
    bad += [f'{k} is set in this shell' for k in os.environ if k.startswith(('STRATA_MIXED_', 'STRATA_MTP_', 'STRATA_PIPELINE_', 'STRATA_ENGINE_'))]
    if bad: m.stop('not as expected: ' + '; '.join(bad))
    print(f'fresh clone at {head[:9]}, the same code as here; {len(files())} files in the model folder and in Strata-data noted')
    print('plan: ' + ', '.join(PLAN))

def live1():
    f = list((R / 'out/handoff-0183/recordings/live-1').glob('session-*.jsonl'))
    return f[0] if len(f) == 1 else None

class Terminal:
    """one command in a terminal of its own; everything it prints is kept in sessions/NAME.txt"""
    def __init__(s, name, command, extra):
        import mixed_split_common as msc
        msc.reset_ignored_signals()
        s.buf, s.status, s.log = bytearray(), None, open(S / f'{name}.txt', 'wb', buffering=0)
        s.pid, s.tty = pty.fork()
        if s.pid == 0:
            msc.reset_ignored_signals(for_exec=True); signal.signal(signal.SIGHUP, signal.SIG_DFL)
            os.environ.update({'HSA_ENABLE_SDMA': '0', 'STRATA_SETTINGS_FILE': str(O / 'settings.json'), 'TERM': 'xterm', 'COLUMNS': '200', **extra})      # his own settings file is not read or written
            os.chdir(CLONE); os.execvp(command[0], command)
        threading.Thread(target=s.read, daemon=True).start()
    def read(s):
        while True:
            try:
                if not select.select([s.tty], [], [], .2)[0]: continue
                b = os.read(s.tty, 65536)
            except (OSError, ValueError): return
            if not b: return
            s.buf += b; s.log.write(b)
    text = property(lambda s: plain(bytes(s.buf).decode(errors='replace')))
    def send(s, text): os.write(s.tty, text.encode())
    def poll(s):
        if s.status is None:
            p, x = os.waitpid(s.pid, os.WNOHANG)
            if p: s.status = os.waitstatus_to_exitcode(x)
        return s.status

def engines():
    import after_run
    return [x for x in after_run.leftovers() if x.startswith('engine')]

def end(t, res):
    """Ctrl+C once, then only waiting.  A server that gives up on its engine kills it about 25 s after the stop, so an engine that ended before 20 s ended by itself."""
    t0, e, s = time.time(), None, None
    try: t.send('\x03')
    except OSError: pass
    while time.time() - t0 < WAIT_STOP and (e is None or s is None):
        if e is None and not engines(): e = time.time() - t0
        if s is None and t.poll() is not None: s = time.time() - t0      # the command in the terminal; an engine may still be there (the first try)
        time.sleep(.05)
    res['stop'] = {'engine_s': None if e is None else round(e, 2), 'server_s': None if s is None else round(s, 2), 'exit': t.poll()}
    return e is not None and s is not None

def config_facts(c, kind):
    """what setup wrote, and what is not as expected"""
    options = load('0175-configs').options
    o, e = options([str(x) for x in c['args']]), {k: str(v) for k, v in (c.get('env') or {}).items()}
    args, env, split, cards = WANT[kind]
    bad = [f'{k}: {o.get(k, "-")}, expected {v if v else "none" if v is None else "set"}' for k, v in args.items() if o.get(k) != v and not (k == '--kv-resident' and o.get(k) == '0')]
    ours = {k: v for k, v in e.items() if k in env or k.startswith(('STRATA_MIXED_', 'STRATA_MTP_')) or k == 'STRATA_HIP_ADAPT_KERNEL_COPY'}
    bad += [f'{k}: {ours.get(k, "-")}, expected {env.get(k, "-")}' for k in sorted(set(ours) | set(env)) if ours.get(k) != env.get(k)]
    gpu = c.get('gpu')
    if (len(gpu) if isinstance(gpu, list) else 1) != cards: bad.append(f'AMD cards: {gpu}, expected {cards}')
    if c.get('layer_split') != split: bad.append(f'layer_split: {c.get("layer_split")}, expected {split}')
    for k, v in (('exe', c['exe']), ('--front-exe', o.get('--front-exe', ''))):
        if not Path(v).resolve().is_relative_to(CLONE.resolve()): bad.append(f'{k} is not in the clone')
    if c.get('drafting') != 'mtp': bad.append(f'drafting: {c.get("drafting")}')
    line = ', '.join(f'{k} {v}'.strip() for k, v in sorted(o.items()) if '/' not in v)
    return bad, [f'options: {line}', 'env: ' + ' '.join(f'{k}={v}' for k, v in sorted(e.items()) if '/' not in v),
                 'other: ' + ', '.join(f'{k} {json.dumps(v)}' for k, v in sorted(c.items()) if k in ('gpu', 'layer_split', 'parallel', 'port', 'vision', 'model_name', 'drafting') and '/' not in json.dumps(v)),
                 'vision: ' + ('none' if not c.get('vision') else 'graphics card' if c['vision'].get('gpu') is not False else 'CPU')]

def setup_by_hand(name, t, res, before):
    """answers the questions; True when setup goes on to start the server"""
    asked, seen, t0, looked = res.setdefault('questions', []), 0, time.time(), 0
    def give_up(why):
        res['error'] = tidy(why)
        end(t, res)
        return False
    while time.time() - t0 < WAIT_SETUP:
        if t.poll() is not None: res['error'] = f'setup ended by itself (exit {t.status})'; return False
        text = t.text
        if 'Installing ROCm' in text: return give_up('setup did not find ROCm and wanted to download it')
        if time.time() - looked > 5:
            looked = time.time()
            if x := [d for d in changed(before, files()) if model_file(d) and d.endswith((': new', ': gone'))]: return give_up('a model file appeared or went away: ' + '; '.join(x[:5]))
        part = text[seen:]
        q = re.search(r'(?:^|\n)([^\n]*(?: \[[^\]\n]*\]|Folder with the model files): )$', part)
        if not q: time.sleep(.3); continue
        time.sleep(.5)                                   # setup drops what was typed before its question
        if t.text[seen:] != part: continue
        question = q[1].strip()
        answer = next((a for p, a in ANSWERS if re.search(p, question)), None)
        if isinstance(answer, dict): answer = answer[name]
        if isinstance(answer, re.Pattern):
            hits = answer.findall(part)
            answer = hits[-1] if hits else None
        if answer is None: asked.append([question, 'NO ANSWER PLANNED']); return give_up(f'a question without a planned answer: {question}')
        asked.append([question, answer or 'Enter'])
        if LAST in question:
            res['setup_s'] = round(time.time() - t0)
            found = configs_of()
            if len(found) != 1: return give_up(f'{len(found)} configurations in the clone, expected one')
            c, kind = json.loads(found[0].read_text()), name[1:]
            res['config_bad'], res['config'] = config_facts(c, kind)
            (O / 'setup').mkdir(exist_ok=True)
            (O / f'setup/{kind}.json').write_text(found[0].read_text())
            if (c.get('env') or {}).get('HSA_ENABLE_SDMA') != '0': return give_up('HSA_ENABLE_SDMA is not 0 in the configuration')
            t.send('\n'); return True
        seen = len(text)
        t.send(answer + '\n')
    return give_up('setup took too long')

def started(t, res):
    t0 = time.time()
    while time.time() - t0 < WAIT_START and t.poll() is None:
        try:
            with urllib.request.urlopen(URL + '/health', timeout=5) as r:
                if json.loads(r.read() or b'{}').get('loaded'): res['start_s'] = round(time.time() - t0); return True
        except Exception: pass
        time.sleep(1)
    res['error'] = 'the server did not become ready'
    return False

def ask(messages, thinking=False, n=60):
    body = {'model': 'strata', 'messages': messages, 'max_tokens': n, 'temperature': 0, 'chat_template_kwargs': {'enable_thinking': thinking}}
    t = time.time()
    with urllib.request.urlopen(urllib.request.Request(URL + '/v1/chat/completions', json.dumps(body).encode(), {'Content-Type': 'application/json'}), timeout=900) as r: d = json.loads(r.read())
    return (d['choices'][0]['message'].get('content') or '').strip(), d.get('usage') or {}, d.get('timings') or {}, round(time.time() - t, 1)

def use(name, res, full):
    """what a person would try first"""
    rows = res.setdefault('checks', [])
    def note(what, f):
        try: ok, say = f()
        except Exception as e: ok, say = False, f'{type(e).__name__}: {e}'
        rows.append([what, bool(ok), tidy(str(say))[:400]]); print(f"{name}: {what}: {'ok' if ok else 'NOT AS EXPECTED'}: {rows[-1][2]}", flush=True)
    def chat():
        text, _, _, s = ask([{'role': 'user', 'content': 'What is 17 times 23? Give only the number.'}], thinking=True, n=3000)
        return '391' in text, f'{text[:40]!r}, {s} s'
    note('short chat, with thinking', chat)
    if not full: return
    lines = [f'Shelf {i:04d} holds {i * 37 % 91 + 3} boxes of part {chr(65 + i % 26)}{i * 7919 % 9000 + 1000}.' for i in range(1200)]
    lines[480] = 'The access code of the store room is 731946.'
    talk = [{'role': 'user', 'content': 'A list of shelves:\n' + '\n'.join(lines) + '\n\nWhat is the access code of the store room? Only the number.'}]
    def long():
        text, u, x, s = ask(talk)
        talk.append({'role': 'assistant', 'content': text})
        n = u.get('prompt_tokens') or 0
        return '731946' in text and n >= 16000, f'{text[:40]!r}, {n:,} prompt tokens, {s} s'
    note('long prompt, a question about it', long)
    def second():
        if len(talk) < 2: return False, 'no first answer'
        talk.append({'role': 'user', 'content': 'How many boxes does shelf 0007 hold? Only the number.'})
        text, _, x, s = ask(talk)
        return str(7 * 37 % 91 + 3) in text and 0 < (x.get('prompt_n') or 0) < 4000, f'{text[:40]!r}, {x.get("prompt_n")} tokens read, {s} s'
    note('second question, the list is not read again', second)
    def picture():
        import base64
        p = load('0179-picture')
        url = 'data:image/png;base64,' + base64.b64encode(p.png(p.COLOURS['red'])).decode()
        text, _, _, s = ask([{'role': 'user', 'content': [{'type': 'text', 'text': 'Which colour is the square in this picture? One word.'}, {'type': 'image_url', 'image_url': {'url': url}}]}])
        return 'red' in text.lower(), f'{text[:40]!r}, {s} s'
    note('picture', picture)
    def hardware():
        r = subprocess.run(['python3', 'mixed_split/tools/mixed_info.py', '--hardware'], cwd=CLONE, capture_output=True, text=True, timeout=120)
        (S / f'{name}-hardware.txt').write_text(r.stdout + r.stderr)
        private = [what for what, x in (('home folder', str(Path.home())), ('computer name', socket.gethostname()), ('user name', getpass.getuser())) if len(x) > 2 and re.search(rf'(?<!\w){re.escape(x)}(?!\w)', r.stdout)]
        missing = [x for x in ('Qwen3.8-Flash-Next', 'RTX 4070', 'R9700') if x not in r.stdout]
        return r.returncode == 0 and not private and not missing, f'exit {r.returncode}' + (', names: ' + ', '.join(private) if private else '') + (', missing: ' + ', '.join(missing) if missing else '')
    note('mixed_info.py --hardware', hardware)

def answering(res):
    """a long answer, left running: returns 3 seconds after its fifth token"""
    seen = []
    def go():
        body = {'model': 'strata', 'messages': [{'role': 'user', 'content': 'Write a story of at least 6,000 words about a lighthouse.'}], 'max_tokens': 8000, 'temperature': 0, 'presence_penalty': 0, 'stream': True,
                'chat_template_kwargs': {'enable_thinking': False}}
        try:
            with urllib.request.urlopen(urllib.request.Request(URL + '/v1/chat/completions', json.dumps(body).encode(), {'Content-Type': 'application/json'}), timeout=600) as r:
                for line in r:
                    if line.startswith(b'data: {') and b'"content"' in line: seen.append(1)
        except Exception: pass                           # the server goes away: that is the test
    threading.Thread(target=go, daemon=True).start()
    t = time.time()
    while len(seen) < 5 and time.time() - t < 120: time.sleep(.05)
    time.sleep(3)
    res['tokens_before_stop'] = len(seen)

def session(name):
    import after_run
    S.mkdir(parents=True, exist_ok=True)
    res, before, state = {'name': name}, files(), after_run.begin()
    data, gguf = paths()
    extra = {}
    if name in ('s12', 's11'): command = ['./setup.sh', '--setup', '--data-dir', str(data), '--gguf-dir', str(gguf), '--port', str(PORT), '--no-browser']
    elif name == 's12-again': command, extra = ['./setup.sh'], {OLD_NAME: '1'}
    else:
        runs = sorted(CLONE.glob('run-*.sh'))
        if len(runs) != 1: print(f'{len(runs)} run-*.sh in the clone, expected one'); return 3
        command = ['./' + runs[0].name]
    log_at, kind = {p: p.stat().st_size for p in CLONE.glob('*.log')}, name[1:3]
    t = Terminal(name, command, extra)
    ready = (setup_by_hand(name, t, res, before) if command[1:2] == ['--setup'] else True) and started(t, res)
    if ready:
        use(name, res, full=name in ('s12', 's11'))
        log = ''
        for p in CLONE.glob('*.log'):
            with open(p, 'rb') as f: f.seek(log_at.get(p, 0)); log += f.read().decode(errors='replace')
        said = t.text + log
        res['checks'] += [['the drafter is on the 4070', "the MTP drafter is on the front stage's card" in said, ''],
                          [f'an old setting name ({OLD_NAME}) is called unknown in the terminal' if extra else 'no unknown settings', (f'unknown setting {OLD_NAME}' in t.text) if extra else 'unknown setting STRATA_MIXED_' not in said, ''],
                          ['no non-finite, window or link errors', not re.search('(?i)non-finite logits|window never finished|link error', said), '']]
        if extra: answering(res)
    over = 'stop' in res or t.poll() is not None
    clean = end(t, res) if not over else not engines() and t.poll() is not None
    if ready:
        x = res['stop']
        res['checks'].append(['Ctrl+C' + (' in the middle of an answer' if 'tokens_before_stop' in res else '') + ': both engines ended by themselves, then the server', clean and x['engine_s'] < 20 and x['engine_s'] <= x['server_s'] + .1 and res.get('tokens_before_stop', 9) >= 5,
                              f"engines after {x['engine_s']} s, server after {x['server_s']} s" + (f", {res['tokens_before_stop']} tokens before" if 'tokens_before_stop' in res else '')])
    res['file_changes'] = changed(before, files())
    bad_files = [x for x in res['file_changes'] if model_file(x)]
    if ready: res['checks'].append(['no model, pack or drafter file touched', not bad_files, '; '.join(res['file_changes']) or 'nothing changed'])
    try: found = after_run.end(state)[0]
    except after_run.CheckError: time.sleep(5); found = after_run.end(state)[0]
    res['after_run'] = '; '.join(found) or 'normal'
    (S / f'{name}.json').write_text(json.dumps(res, indent=1) + '\n')
    bad = [c[0] for c in res.get('checks', []) if not c[1]] + [f'configuration: {x}' for x in res.get('config_bad', [])]
    print(f"{name}: " + (res.get('error') or ('all checks ok' if not bad else 'NOT AS EXPECTED: ' + '; '.join(bad))) + f"; after-run check: {res['after_run']}", flush=True)
    if not ready or not clean or found or bad_files: return 3
    (S / f'{name}.done').write_text('ok\n' if not bad else '\n'.join(bad) + '\n')
    return 0

def replay(name):
    import cache_drop
    c = json.loads((O / f'setup/{name[1:]}.json').read_text())
    if c['env']['HSA_ENABLE_SDMA'] != '0': m.stop('SDMA')
    c['cwd'], c['log'] = str(O / 'run-state' / name), str(O / 'run-state' / name / 'engine.log')
    (O / 'configs').mkdir(exist_ok=True)
    (O / f'configs/{name}.json').write_text(json.dumps(c, indent=2) + '\n')
    a = c['args']
    cache_drop.drop(sorted({str(Path(a[i + 1]).parent if k != '--pack' else a[i + 1]) for i, k in enumerate(a[:-1]) if k in ('--native', '--ple-gguf', '--pack')}))
    rec, part = (m.REC, f'--start 0 --limit {m.LIMIT} ') if name == 'r12' else (live1(), '')
    os.environ.update(HANDOFF='handoff-0198', RECORDING=str(rec), REPLAY_ARGS=part + '--as-live --length own --sampling recorded')
    sys.argv = [sys.argv[0], 'replay', name]
    runpy.run_path(str(here.with_name('0164-runner.py')), run_name='__main__')

done = lambda name: (S / f'{name}.done').is_file() if name in SESSIONS else m.done(name)

def series():
    for name in PLAN:
        if (O / 'stop').exists(): print('stop: found the file; nothing more is started', flush=True); return
        if done(name): print(f'{name}: done, skipped', flush=True); continue
        if (S / f'{name}.json').is_file() or (S / f'{name}.txt').is_file() or m.folder(name).is_dir(): print(f'{name}: failed before; look at its results', flush=True); sys.exit(1)
        t = time.time()
        rc = subprocess.run([sys.executable, str(here), 'run', name], cwd=R).returncode
        ok = rc == 0 and done(name)
        print(f"{time.strftime('%H:%M')} {name}: exit {rc}, {'done' if ok else 'NOT DONE'}, {(time.time() - t) / 60:.1f} min", flush=True)
        if not ok: sys.exit(1)
    print('all done', flush=True)

def tables():
    fail = []
    for name in SESSIONS:
        f = S / f'{name}.json'
        if not f.is_file(): fail.append(f'{name}: not done'); continue
        r = json.loads(f.read_text())
        print(f"\n## {name}\n")
        if 'error' in r: print(f"**{r['error']}**\n"); fail.append(f"{name}: {r['error']}")
        if 'setup_s' in r: print(f"Setup until its last question: {r['setup_s'] // 60} min {r['setup_s'] % 60} s.", end=' ')
        if 'start_s' in r: print(f"Ready {r['start_s']} s after that." if 'setup_s' in r else f"Ready after {r['start_s']} s.", end=' ')
        print(f"After-run check: {r['after_run']}.\n")
        if r['after_run'] != 'normal': fail.append(f"{name}: after-run check")
        if r.get('questions'): print('| Question | Answer |\n|---|---|\n' + '\n'.join(f'| {q} | {a} |' for q, a in r['questions']) + '\n')
        if 'config' in r:
            print('\n'.join(f'- {x}' for x in r['config']) + '\n- **as expected: ' + ('yes' if not r['config_bad'] else 'NO: ' + '; '.join(r['config_bad'])) + '**\n')
            fail += [f'{name}: configuration: {x}' for x in r['config_bad']]
        if r.get('checks'):
            print('| Check | | |\n|---|---|---|\n' + '\n'.join(f"| {w} | {'ok' if ok else '**NO**'} | {s} |" for w, ok, s in r['checks']))
            fail += [f'{name}: {w}' for w, ok, _ in r['checks'] if not ok]
    got = [n for n in REPLAYS if done(n)]
    fail += [f'{n}: not done' for n in REPLAYS if n not in got]
    if got:
        V = {n: m.values(n)[0] for n in got}
        print('\n## Speed: one replay each\n\n| | tok/s | earlier | at least | |\n|---|---:|---:|---:|---|')
        for n in got:
            for k, ref in zip(('thinking, tok/s', 'tool calls, tok/s', 'Prompts, average of all, tok/s'), REF[n][1]):
                ok = (V[n][k] or 0) >= FLOOR * ref
                print(f"| {n}: {k[:-7]} | {V[n][k]:,.1f} | {ref:,} | {FLOOR * ref:,.0f} | {'ok' if ok else '**NO**'} |")
                if not ok: fail.append(f'{n}: {k[:-7]} below {FLOOR * ref:,.0f} tok/s')
            for k in ('prompt mismatches', 'non-finite, window or link errors'):
                if V[n][k]: fail.append(f'{n}: {k} {V[n][k]}')
        print('\nEarlier: ' + '; '.join(f'{n}: the slowest of {REF[n][0]}' for n in got))
        cell = lambda x: '-' if x is None else x if isinstance(x, str) else f'{x:,}' if isinstance(x, int) else f'{x:,.1f}'
        print('\n| | ' + ' | '.join(got) + ' |\n|---|' + '---:|' * len(got))
        for k in dict.fromkeys(k for n in got for k in V[n]): print(f'| {k} | ' + ' | '.join(cell(V[n].get(k)) for n in got) + ' |')
    print('\n**Verdict: ' + ('PASSED, every point**' if not fail else 'NOT PASSED**\n\n' + '\n'.join(f'- {x}' for x in fail)))

if __name__ == '__main__':
    a = sys.argv[1:]
    if a == ['check']: check()
    elif a == ['series']: series()
    elif len(a) == 2 and a[0] == 'run' and a[1] in SESSIONS: sys.exit(session(a[1]))
    elif len(a) == 2 and a[0] == 'run' and a[1] in REPLAYS: replay(a[1])
    elif a == ['tables']: tables()
    else: raise SystemExit(__doc__)
