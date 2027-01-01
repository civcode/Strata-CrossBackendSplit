#!/usr/bin/env python3
"""UD-Q4_K_XL on 1+2 for the Human User's own work (his word, 2027-01-01: "i definitely want to try it out").  Takes the configuration report 0199 tested, and the
port, address, keys and limits of his own configuration, which is only read.  Writes strata-ud-q4_k_xl.json into this checkout and prints the command to start it.

    daily-ud-q4.py [OWN.json] [--layers 7] [--from TEST.json] [--replace]
        --layers 7  seven layers on the 4070 instead of six (report 0200), into a file of its own: strata-ud-q4_k_xl-7-layers.json
        OWN.json    default: the first of strata-iq3_xxs-c3df14-32-awake.json, -new.json, .json that is in this folder; none is fine too
        TEST.json   default: out/handoff-0199/configs/overlap.json

It uses the engines in out/handoff-0198/clone and the pack in out/handoff-0199/pack: keep both folders."""
import json, sys
from pathlib import Path
R = Path(__file__).resolve().parents[2]
MINE = ('port', 'host', 'api_key', 'fit_max_tokens', 'reasoning_budget_tokens', 'anthropic_thinking', 'engine_silence_s')
a, src = sys.argv[1:], R / 'out/handoff-0199/configs/overlap.json'
seven = '--layers' in a
if seven:
    i = a.index('--layers')
    if a[i + 1:i + 2] not in (['6'], ['7']): sys.exit('--layers takes 6 or 7: the two that were tested')
    seven = a[i + 1] == '7'; del a[i:i + 2]
    if seven: src = R / 'out/handoff-0200/configs/7-ram-1.json'
if '--from' in a:
    i = a.index('--from')
    if i + 1 >= len(a): sys.exit(__doc__)
    src = R / a[i + 1]; del a[i:i + 2]
names = [x for x in a if x != '--replace']
if len(names) > 1 or any(x.startswith('-') for x in names): sys.exit(__doc__)
out = R / f"strata-ud-q4_k_xl{'-7-layers' if seven else ''}.json"
own = R / names[0] if names else next((p for s in ('-awake', '-new', '') if (p := R / f'strata-iq3_xxs-c3df14-32{s}.json').is_file()), None)
if own is not None and not own.is_file(): sys.exit(f'{own.name} is not there')
if own is not None and own.resolve() == out: sys.exit('name your IQ3_XXS configuration, not the one this script writes')
if not src.is_file(): sys.exit(f'missing: {src}')
if out.exists() and '--replace' not in a: sys.exit(f'{out.name} exists already; --replace writes it again')
c = json.loads(src.read_text())
if c['env'].get('HSA_ENABLE_SDMA') != '0': sys.exit('HSA_ENABLE_SDMA is not 0')
args = c['args']
for p in (c['exe'], args[args.index('--front-exe') + 1], args[args.index('--native') + 1], args[args.index('--pack') + 1]):
    if not Path(p).exists(): sys.exit(f'missing: {p}')
if seven and args[args.index('--front-layers') + 1] != '7': sys.exit(f'{src.name} does not have seven layers on the 4070')
mine = json.loads(own.read_text(encoding='utf-8-sig')) if own else {}
for k in MINE:
    if k in mine: c[k] = mine[k]
c['env'].pop('STRATA_DECODE_TIMING', None)
c['cwd'], c['log'] = str(R), str(R / f'{out.stem}.log')
out.write_text(json.dumps(c, indent=2) + '\n')
print(f"written: {out.name}, from {src.relative_to(R) if src.is_relative_to(R) else src.name}" + (f", with the {', '.join(k for k in MINE if k in mine) or 'defaults'} of {own.name}" if own else ', no own configuration found: defaults'))
print(f"\nstart it in this folder (Ctrl-C stops it):\n\n  .venv/bin/python serve/server.py --engine strata --config {out.name} --port {c.get('port') or 8081}")
