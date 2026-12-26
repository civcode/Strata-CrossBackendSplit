#!/usr/bin/env python3
"""Report 0190: how long new prompt tokens take behind a conversation of about 50K tokens, with and without the front prompt plan, on one server.

    0190-probe.py --url URL --out DIR --ratio-file FILE [--large]      writes DIR/probe.json   (--large: also 12,000 new tokens, for 1+1's 16K chunk)
    0190-probe.py show DIR/probe.json                                   its table and the choice

The engine reads FILE at every request (STRATA_MIXED_PF_PLAN=@FILE).  Five rounds; the first is a warm-up and not counted.  In a round every ratio gets the same
new texts, each text after other ones, so nothing but the 50K tokens is reused; the ratios' order moves on by one each round.  Greedy, thinking off, 80 tokens.
Every question asks for four codes from the new text and two from the old one: right codes show that the smaller chunks read the same prompt.

The choice, fixed before the runs: T = 4 x (1,000 tokens) + 4 x (2,000) + 2 x (4,000) + 2 x (7,500), medians in seconds, roughly the longer reads of a 10-minute session
(report 0187).  The ratio with the smallest T, if it is at least 3% below ratio 0 and none of its codes is wrong that ratio 0 has right; else 0."""
import argparse, json, random, re, statistics as S, sys, time, urllib.error, urllib.request
from pathlib import Path
RATIOS, SIZES, WEIGHT = (0, 300, 700, 2000), (1000, 2000, 4000, 7500), {1000: 4, 2000: 4, 4000: 2, 7500: 2}
PLACES = 'harbour mill tower bridge garden station library quarry chapel market orchard lighthouse'.split()
PER = 19.4                                               # tokens an entry (report 0189)

def entries(seed, n, first):
    r = random.Random(seed)
    return [(i, r.choice(PLACES), r.randint(10000, 99999)) for i in range(first, first + n)]
doc = lambda title, es: title + '\n' + '\n'.join(f'Entry {i}: the {p} has the code {c}.' for i, p, c in es)

def choose(rows):
    counted = [r for r in rows if r['round'] > 0]
    med = {(q, s): S.median([r['prompt_ms'] for r in counted if r['ratio'] == q and r['size'] == s]) / 1000 for q in RATIOS for s in sorted({r['size'] for r in rows})}
    total = {q: sum(w * med[q, s] for s, w in WEIGHT.items()) for q in RATIOS}
    right = {q: {(r['round'], r['size']): r['right'] for r in counted if r['ratio'] == q} for q in RATIOS}
    worse = {q: sum(right[q][k] < right[0][k] for k in right[0]) for q in RATIOS}
    ok = [q for q in RATIOS[1:] if not worse[q] and total[q] <= .97 * total[0]]
    return min(ok, key=total.get) if ok else 0, med, total, worse

def show(path):
    rows = json.loads(Path(path).read_text())
    best, med, total, worse = choose(rows)
    counted = [r for r in rows if r['round'] > 0]
    print('| new tokens | ' + ' | '.join('as today' if q == 0 else f'ratio {q}' for q in RATIOS) + ' |\n|---|' + '---:|' * len(RATIOS))
    for s in sorted({r['size'] for r in rows}):
        n = S.median([r['prompt_n'] for r in counted if r['size'] == s])
        cells = []
        for q in RATIOS:
            v = [r['prompt_ms'] / 1000 for r in counted if r['ratio'] == q and r['size'] == s]
            cells.append(f"{med[q, s]:.2f} s ({min(v):.2f}-{max(v):.2f})" + ('' if q == 0 else f", {100 * (med[q, s] / med[0, s] - 1):+.0f}%"))
        print(f'| {n:,.0f} | ' + ' | '.join(cells) + ' |')
    print('| together, as often as in a session (4, 4, 2, 2 times) | ' + ' | '.join(f'{total[q]:.1f} s' + ('' if q == 0 else f' ({100 * (total[q] / total[0] - 1):+.1f}%)') for q in RATIOS) + ' |')
    same = {q: sum(a['text'] == b['text'] for a in counted for b in counted if a['ratio'] == q and b['ratio'] == 0 and (a['round'], a['size']) == (b['round'], b['size'])) for q in RATIOS}
    print('| codes right | ' + ' | '.join(f"{sum(r['right'] for r in counted if r['ratio'] == q)} of {sum(r['of'] for r in counted if r['ratio'] == q)}" for q in RATIOS) + ' |')
    print('| same answer as today | ' + ' | '.join(f"{same[q]} of {sum(r['ratio'] == q for r in counted)}" for q in RATIOS) + ' |')
    print(f"\nreused tokens: {min(r['cached'] for r in rows):,} to {max(r['cached'] for r in rows):,}. Choice: " + (f'ratio {best}' if best else 'as today') + (f'; worse codes than today: {worse}' if any(worse.values()) else ''))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--url', required=True); ap.add_argument('--out', type=Path, required=True); ap.add_argument('--ratio-file', type=Path, required=True); ap.add_argument('--large', action='store_true')
    a = ap.parse_args()
    sizes = SIZES + ((12000,) if a.large else ())
    old = entries(1, 2580, 1)
    def ask(messages, n):
        body = {'model': 'strata', 'messages': messages, 'temperature': 0, 'max_tokens': n, 'chat_template_kwargs': {'enable_thinking': False}}
        with urllib.request.urlopen(urllib.request.Request(a.url + '/v1/chat/completions', json.dumps(body).encode(), {'Content-Type': 'application/json'}), timeout=600) as r:
            return json.loads(r.read())
    first = [{'role': 'user', 'content': doc('A register of entries.', old) + '\n\nKeep it in mind. Answer with one word: ready.'}]
    a.ratio_file.write_text('0\n')
    print('first request:', ask(first, 8)['choices'][0]['message']['content'], flush=True)
    rows = []
    for rnd in range(5):
        texts = {s: entries(100 * rnd + s, round((s - 90) / PER), 10001) for s in sizes}
        for q in RATIOS[rnd % 4:] + RATIOS[:rnd % 4]:
            a.ratio_file.write_text(f'{q}\n')
            for s in sizes:
                es = texts[s]
                want = [es[int((k + .5) * len(es) / 4)] for k in range(4)] + [old[(701 * rnd + s) % len(old)], old[(1409 * rnd + 3 * s) % len(old)]]
                m = first + [{'role': 'assistant', 'content': 'ready'}, {'role': 'user', 'content': doc('More entries.', es) +
                             '\n\nGive the codes of these entries, one per line as "Entry N: code", nothing else: ' + ', '.join(str(i) for i, *_ in want) + '.'}]
                t0 = time.time()
                j = ask(m, 80)
                t1 = time.time()
                t, u, text = j['timings'], j.get('usage') or {}, j['choices'][0]['message'].get('content') or ''
                got = {int(i): int(v) for i, v in re.findall(r'Entry\s+(\d+)\D+?(\d{5})', text)}
                rows.append(dict(round=rnd, ratio=q, size=s, t0=round(t0, 3), t1=round(t1, 3), prompt_ms=t['prompt_ms'], prompt_n=t['prompt_n'], cached=(u.get('prompt_tokens_details') or {}).get('cached_tokens') or 0,
                                 right=sum(got.get(i) == v for i, _, v in want), of=len(want), text=text))
                r = rows[-1]
                print(f"round {rnd} ratio {q:4} {r['prompt_n']:6} new tokens {r['prompt_ms']:8.0f} ms, reused {r['cached']}, codes {r['right']} of {r['of']}", flush=True)
    a.ratio_file.write_text('0\n')
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / 'probe.json').write_text(json.dumps(rows) + '\n')
    off = [r for r in rows if not .8 * r['size'] < r['prompt_n'] < 1.2 * r['size']]
    if off: print(f'{len(off)} requests read another number of new tokens than planned: the measurement is not valid', flush=True)
    return 4 if off else 0

if __name__ == '__main__':
    if sys.argv[1:2] == ['show']: show(sys.argv[2])
    else: sys.exit(main())
