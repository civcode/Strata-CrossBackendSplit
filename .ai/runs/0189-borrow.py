#!/usr/bin/env python3
"""Report 0189, run e: a request that starts with a checkpoint inside a saved conversation, after another conversation ran (handoff 0189, item 6).
Lists of made-up entries with five-digit codes (report 0171); greedy, thinking off, 1+1 only.

    0189-borrow.py --url URL --out DIR [--fresh]     writes DIR/borrow.json; --fresh: only the last request, on a server that has read nothing else
    0189-borrow.py judge WARM/borrow.json FRESH/borrow.json

A: a list of about 67K tokens; one card reads it in five equal chunks of 13,600, so its checkpoints are at about 27,200 and 54,400 (equal_cut_rule.hpp; with
full chunks at 16,384 and so on).  X: another conversation, about 20K.  C: the first 2,000 of A's 3,400 entries (about 39K tokens), then new ones; so it starts
with A up to a checkpoint that is not A's last.  C asks for codes from the first 900 entries, where the fault would have left X's cells.  Exit 4: C reused
nothing, so the run says nothing (the first version shared 23K tokens, and A's first checkpoint was at 26,314).  Right answer: the codes, and the fresh server's tokens (or .ai/RC.md's near-tie: the first
different token is among the fresh server's five best and at most 1.0 below)."""
import argparse, json, random, re, sys, time, urllib.request
from pathlib import Path
PLACES = 'harbour mill tower bridge garden station library quarry chapel market orchard lighthouse'.split()

def entries(seed, n, first=1):
    r = random.Random(seed)
    return [(i, r.choice(PLACES), r.randint(10000, 99999)) for i in range(first, first + n)]
def doc(es):
    return 'A register of entries.\n' + '\n'.join(f'Entry {i}: the {p} has the code {c}.' for i, p, c in es)
def request(es, want):
    ask = 'Give the codes of these entries, one per line as "Entry N: code", nothing else: ' + ', '.join(str(i) for i, *_ in want) + '.'
    return [{'role': 'user', 'content': doc(es) + '\n\n' + ask}]
def spread(es, n=12):
    return [es[int((k + .5) * len(es) / n)] for k in range(n)]

def judge(warm, fresh):
    w, f = (json.loads(Path(p).read_text())['C'] for p in (warm, fresh))
    same = 0
    while same < min(len(w['tokens']), len(f['tokens'])) and w['tokens'][same] == f['tokens'][same]: same += 1
    out = f"codes right: {w['right']} of {w['of']}, fresh server {f['right']} of {f['of']}; "
    if same == len(w['tokens']) == len(f['tokens']):
        d = [abs(a - b) for a, b in zip(w['logprobs'], f['logprobs'])]
        return out + f'the same {same} tokens; the tokens\' log probabilities differ by at most {max(d):.3f}, on average {sum(d) / len(d):.4f}'
    if same >= len(w['tokens']) or same >= len(f['tokens']): return out + f'one answer ends after {same} equal tokens'
    top = dict(map(tuple, f['top'][same]))
    gap = max(top.values()) - top[w['tokens'][same]] if w['tokens'][same] in top else None
    return out + f"different from token {same + 1} on: " + ('not among the fresh server\'s five best: FAIL' if gap is None else f'{gap:.2f} below its choice: ' + ('a near-tie' if gap <= 1 else 'FAIL'))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--url', required=True); ap.add_argument('--out', type=Path, required=True); ap.add_argument('--fresh', action='store_true')
    a = ap.parse_args()
    A, X = entries(1, 3400), entries(2, 1000)
    C = A[:2000] + entries(3, 100, first=2001)
    rows = {}
    def step(name, es, want):
        body = {'model': 'strata', 'messages': request(es, want), 'temperature': 0, 'max_tokens': 300, 'logprobs': True, 'top_logprobs': 5, 'chat_template_kwargs': {'enable_thinking': False}}
        t = time.time()
        with urllib.request.urlopen(urllib.request.Request(a.url + '/v1/chat/completions', json.dumps(body).encode(), {'Content-Type': 'application/json'}), timeout=600) as r:
            j = json.loads(r.read())
        c, u = j['choices'][0], j.get('usage') or {}
        text, lp = c['message'].get('content') or '', (c.get('logprobs') or {}).get('content') or []
        got = {int(i): int(v) for i, v in re.findall(r'Entry\s+(\d+)\D+?(\d{5})', text)}
        rows[name] = dict(right=sum(got.get(i) == v for i, _, v in want), of=len(want), prompt_tokens=u.get('prompt_tokens'), cached_tokens=(u.get('prompt_tokens_details') or {}).get('cached_tokens'),
                          seconds=round(time.time() - t, 2), text=text, tokens=[x['token'] for x in lp], logprobs=[x['logprob'] for x in lp], top=[[[y['token'], y['logprob']] for y in x.get('top_logprobs') or []] for x in lp])
        r = rows[name]
        print(f"{name}: {r['right']} of {r['of']} codes right, prompt {r['prompt_tokens']}, cached {r['cached_tokens']}, {len(lp)} tokens with probabilities, {r['seconds']} s", flush=True)
    if not a.fresh:
        step('A', A, spread(A)); step('X', X, spread(X))
    step('C', C, spread(A[:900]))
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / 'borrow.json').write_text(json.dumps(rows) + '\n')
    if not rows['C']['tokens']: return 3                  # no probabilities: nothing to judge
    return 0 if a.fresh or (rows['C']['cached_tokens'] or 0) >= 16000 else 4

if __name__ == '__main__':
    if sys.argv[1:2] == ['judge']: print(judge(*sys.argv[2:4]))
    else: sys.exit(main())
