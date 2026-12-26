#!/usr/bin/env python3
"""The Human User's daily configuration on the engines of reports 0190 and 0191 (his word, 2026-12-27): prompts read in smaller pieces (STRATA_MIXED_PF_PLAN=700),
the check after non-finite logits, and report 0189's cheaper checkpoints.  Reads strata-iq3_xxs-c3df14-32.json in this checkout and writes
strata-iq3_xxs-c3df14-32-new.json beside it, with a log of its own; the first file is not changed, so it stays the way back.

    daily-new-engines.py             writes the new file, prints every difference and the command to start it
    daily-new-engines.py --replace   writes it again"""
import copy, json, runpy, sys
from pathlib import Path
here = Path(__file__).resolve()
R = here.parents[2]
HIP, CUDA = R / 'out/handoff-0191/hip/strata', R / 'out/handoff-0190/cuda/strata'
old_path, new_path = R / 'strata-iq3_xxs-c3df14-32.json', R / 'strata-iq3_xxs-c3df14-32-new.json'
if sys.argv[1:] not in ([], ['--replace']): sys.exit(__doc__)
if not old_path.is_file(): sys.exit(f'{old_path.name} is not in this folder')
if new_path.exists() and '--replace' not in sys.argv: sys.exit(f'{new_path.name} exists already; --replace writes it again')
for x, mark in ((HIP, b'finite check (%s)'), (CUDA, b'STRATA_MIXED_PF_PLAN')):
    if not x.is_file(): sys.exit(f'the engine {x.relative_to(R)} is missing')
    if mark not in x.read_bytes(): sys.exit(f'{x.relative_to(R)} is not the engine of these reports')
old = json.loads(old_path.read_text(encoding='utf-8-sig'))
c = copy.deepcopy(old)
c['args'] = a = [str(x) for x in c['args']]
e = c.setdefault('env', {})
value = lambda k: a[a.index(k) + 1] if k in a else None
wrong = [f'{k} {value(k)}, expected {v}' for k, v in (('--front-layers', '14'), ('--pipeline-windows', '2')) if value(k) != v]
wrong += [f'{k}={e.get(k)}, expected {v}' for k, v in {'HSA_ENABLE_SDMA': '0', 'STRATA_MIXED_FRONT_DRAFTER': '1', 'STRATA_MIXED_C3': '1'}.items() if e.get(k) != v]
if '--front-exe' not in a: wrong.append('no --front-exe')
if wrong: sys.exit(f'{old_path.name} is not c3df14-32: ' + ', '.join(wrong))
front = Path(value('--front-exe'))
libraries, dirs = runpy.run_path(str(here.with_name('0189-configs.py')), run_name='x')['libraries'], c.get('lib_dirs') or []
for card, before, after in (('AMD', Path(c['exe']), HIP), ('NVIDIA', front, CUDA)):
    x, y = libraries(before.resolve(), dirs), libraries(after, dirs)
    if 'not found' in y.values(): sys.exit(f'{card} engine: a library is not found: ' + ', '.join(k for k, v in y.items() if v == 'not found'))
    print(f'{card} engine:', 'the same library files as the old one' if x == y else 'OTHER library files: ' + ', '.join(sorted(k for k in set(x) | set(y) if x.get(k) != y.get(k))))
c['exe'] = str(HIP); a[a.index('--front-exe') + 1] = str(CUDA)
e['STRATA_MIXED_PF_PLAN'] = '700'
c['log'] = str(R / f'{new_path.stem}.log')
short = lambda v: str(v).replace(str(R) + '/', '')
print('\nchanged:')
for k in sorted(set(old) | set(c)):
    if k == 'args':
        for x, y in zip([str(v) for v in old['args']], a):
            if x != y: print(f'  args: {short(x)} -> {short(y)}')
    elif k == 'env':
        for v in sorted(set(old.get('env') or {}) | set(e)):
            if (old.get('env') or {}).get(v) != e.get(v): print(f"  env: {v}: {(old.get('env') or {}).get(v, '-')} -> {e.get(v, '-')}")
    elif old.get(k) != c.get(k): print(f'  {k}: {short(old.get(k))} -> {short(c.get(k))}')
new_path.write_text(json.dumps(c, indent=2) + '\n', encoding='utf-8')
print(f"\nwritten: {new_path.name}; {old_path.name} is unchanged\n\nstart it in this folder (Ctrl-C stops it):\n\n  .venv/bin/python serve/server.py --engine strata --config {new_path.name} --port {c.get('port') or 8081}")
