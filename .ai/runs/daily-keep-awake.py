#!/usr/bin/env python3
"""The Human User's daily configuration with the second R9700 kept awake (his word, 2027-01-01; report 0196): that report's AMD engine, which has the option, and
STRATA_MIXED_KEEP_AWAKE_MS=1.  Nothing else changes.  Reads a 1+2 configuration in this checkout and writes strata-iq3_xxs-c3df14-32-awake.json beside it, with a log
of its own; the file it reads is not changed, so it stays the way back.

    daily-keep-awake.py [CONFIG.json] [--replace]      default: strata-iq3_xxs-c3df14-32-new.json"""
import copy, json, runpy, sys
from pathlib import Path
here = Path(__file__).resolve()
R = here.parents[2]
HIP, KEY = R / 'out/handoff-0196/hip/strata', 'STRATA_MIXED_KEEP_AWAKE_MS'
names = [x for x in sys.argv[1:] if x != '--replace']
if len(names) > 1 or any(x.startswith('-') for x in names): sys.exit(__doc__)
old_path, new_path = R / (names[0] if names else 'strata-iq3_xxs-c3df14-32-new.json'), R / 'strata-iq3_xxs-c3df14-32-awake.json'
if old_path.resolve() == new_path: sys.exit('name the configuration to start from, not the one this script writes')
if not old_path.is_file(): sys.exit(f'{old_path.name} is not in this folder. Name your configuration: daily-keep-awake.py FILE.json')
if new_path.exists() and '--replace' not in sys.argv: sys.exit(f'{new_path.name} exists already; --replace writes it again')
if not HIP.is_file() or b'keep awake: every' not in HIP.read_bytes(): sys.exit(f"{HIP.relative_to(R)}: missing, or not report 0196's engine")
old = json.loads(old_path.read_text(encoding='utf-8-sig'))
c = copy.deepcopy(old)
a, e = [str(x) for x in c.get('args') or []], c.setdefault('env', {})
value = lambda k: a[a.index(k) + 1] if k in a else None
wrong = [] if '--front-exe' in a else ['no --front-exe']
if value('--pipeline-windows') != '2': wrong.append(f"--pipeline-windows {value('--pipeline-windows')}, expected 2")
if not isinstance(c.get('gpu'), list) or len(c['gpu']) < 2: wrong.append(f"AMD cards {c.get('gpu')}, expected two")
if e.get('HSA_ENABLE_SDMA') != '0': wrong.append('HSA_ENABLE_SDMA is not 0')
if wrong: sys.exit(f'{old_path.name} is not a 1+2 configuration with overlapped windows: ' + ', '.join(wrong))
libraries, dirs = runpy.run_path(str(here.with_name('0189-configs.py')), run_name='x')['libraries'], c.get('lib_dirs') or []
x, y = libraries(Path(c['exe']).expanduser().resolve(), dirs), libraries(HIP, dirs)
if missing := [k for k, v in y.items() if v == 'not found']: sys.exit('a library is not found: ' + ', '.join(missing))
print('AMD engine:', 'the same library files as the old one' if x == y else 'OTHER library files: ' + ', '.join(sorted(k for k in set(x) | set(y) if x.get(k) != y.get(k))))
short = lambda v: str(v).replace(str(R) + '/', '')
print(f"changed:\n  AMD engine: {short(c['exe'])} -> {short(HIP)}\n  {KEY}: {e.get(KEY, '-')} -> 1")
c['exe'], e[KEY], c['log'] = str(HIP), '1', str(R / f'{new_path.stem}.log')
new_path.write_text(json.dumps(c, indent=2) + '\n', encoding='utf-8')
print(f"\nwritten: {new_path.name}; {old_path.name} is unchanged\n\nstart it in this folder (Ctrl-C stops it):\n\n  .venv/bin/python serve/server.py --engine strata --config {new_path.name} --port {c.get('port') or 8081}")
