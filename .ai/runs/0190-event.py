#!/usr/bin/env python3
"""Report 0190: the non-finite event of 12-on.  Reads files only; prints numbers and engine log lines, no text of the session.

    0190-event.py          run in the repository's folder"""
import json, re
from pathlib import Path
O = Path(__file__).resolve().parents[2] / 'out/handoff-0190'
def rows(name):
    return [json.loads(l) for l in open(O / f'replay-{name}/results/{name}/replay/requests.jsonl') if l.strip()]
off, on = rows('12-off'), rows('12-on')
print(f'{"request":>7} {"prompt":>8} | {"new, off":>8} {"ms":>7} | {"new, on":>8} {"ms":>7}   (1,000 new tokens and more, or different)')
a = b = 0.0; other = []
for i, (x, y) in enumerate(zip(off, on), 1):
    same = x.get('prompt_n') == y.get('prompt_n')
    if same: a += x['prompt_ms'] or 0; b += y['prompt_ms'] or 0
    else: other.append(i)
    if not same or (x.get('prompt_n') or 0) >= 1000:
        print(f"{i:>7} {x.get('prompt_tokens') or 0:>8} | {x.get('prompt_n') or 0:>8} {x.get('prompt_ms') or 0:>7.0f} | {y.get('prompt_n') or 0:>8} {y.get('prompt_ms') or 0:>7.0f}{'' if same else '   <- different'}")
print(f'\nreading, the {min(len(off), len(on)) - len(other)} requests with the same new tokens in both: off {a / 1000:.1f} s, on {b / 1000:.1f} s; the others: {other}\n')
log = (O / 'replay-12-on/run-state/12-on/engine.log').read_text(errors='replace').replace(str(Path.home()), '~').splitlines()
at = next((i for i, l in enumerate(log) if 'non-finite' in l), None)
if at is None: raise SystemExit('no non-finite line in the engine log')
key = re.compile(r'restor|checkpoint|mixed split:|strata serve: prompt \d|paused the GPU|dropped|parked|unpark', re.I)
before = [i for i in range(at - 60) if key.search(log[i])][-60:]
print(f'engine log, line {at + 1} of {len(log)}; first the lines about reads, checkpoints and restores before, then everything around it\n')
for i in before + list(range(max(0, at - 60), min(len(log), at + 25))): print(f'{i + 1}: {log[i][:400]}')
