#!/usr/bin/env python3
"""Report 0191: the pattern of report 0190's non-finite event, again and again on one server, three ways in turn.

    0191-probe.py --url URL --out DIR --ratio-file FILE --switch-file FILE [--rounds 400]      writes DIR/probe.json
    0191-probe.py show DIR/probe.json ENGINE_LOG                                                its tables

Each step is what the replay did there: an untimed request that puts a short question and its answer behind about 32K tokens (one token written), then the timed
one: the engine goes back to its checkpoint after that answer, reads about 1,580 new tokens, and the prompt's last 5 tokens through its prompt windows (one token
written).  Every text is new, so nothing but the state before it is reused.  The ways, their order moving on by one each round:
  today        one chunk
  cut          1,024 tokens and the rest (STRATA_MIXED_PF_PLAN 700)
  cut-batched  the same, and the last 5 tokens batched too (short_read=0, STRATA_PIPELINE_SWITCH)
An event: the engine read the whole prompt again (0 reused tokens), which it does here only after non-finite logits.  Nothing is stopped or added because of one."""
import argparse, json, random, re, statistics as S, sys, time, urllib.error, urllib.request
from pathlib import Path
WAYS = {'today': ('0', 'pw=2'), 'cut': ('700', 'pw=2'), 'cut-batched': ('700', 'pw=2 short_read=0')}
PLACES = 'harbour mill tower bridge garden station library quarry chapel market orchard lighthouse'.split()

def entries(seed, n, first):
    r = random.Random(seed)
    return '\n'.join(f'Entry {i}: the {r.choice(PLACES)} has the code {r.randint(10000, 99999)}.' for i in range(first, first + n))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--url', required=True); ap.add_argument('--out', type=Path, required=True); ap.add_argument('--rounds', type=int, default=400)
    ap.add_argument('--ratio-file', type=Path, required=True); ap.add_argument('--switch-file', type=Path, required=True)
    a = ap.parse_args()
    def way(name):
        ratio, switch = WAYS[name]
        a.ratio_file.write_text(ratio + '\n'); a.switch_file.write_text(switch + '\n')
    rows, failed = [], 0
    def ask(kind, name, rnd, messages, prefix=0):
        nonlocal failed
        body = {'model': 'strata', 'messages': messages, 'temperature': 0, 'max_tokens': 1, **({'strata_prefix': {'messages': prefix}} if prefix else {})}
        row = dict(kind=kind, way=name, round=rnd, t0=round(time.time(), 3))
        try:
            with urllib.request.urlopen(urllib.request.Request(a.url + '/v1/chat/completions', json.dumps(body).encode(), {'Content-Type': 'application/json'}), timeout=600) as r:
                j = json.loads(r.read())
            t, u = j['timings'], j.get('usage') or {}
            row.update(prompt=u.get('prompt_tokens'), cached=(u.get('prompt_tokens_details') or {}).get('cached_tokens') or 0, new=t['prompt_n'], ms=t['prompt_ms'])
        except (urllib.error.URLError, OSError) as e:      # (an HTTP error too: bad logits twice in a row, say)
            row['error'] = str(e)[:200]; failed += 1
        rows.append(row)
        return row
    a.out.mkdir(parents=True, exist_ok=True)
    keep = lambda: (a.out / 'probe.json').write_text(json.dumps(rows) + '\n')
    way('today')
    doc = [{'role': 'user', 'content': 'A register of entries.\n' + entries(1, 1625, 1) + '\n\nKeep it in mind. Answer with one word: ready.'}]
    r = ask('first', 'today', -1, doc)
    print('first request:', r, flush=True)
    names = list(WAYS)
    for rnd in range(a.rounds):
        for k in range(3):
            name = names[(rnd + k) % 3]
            seed = 10 * rnd + k + 100
            m = doc + [{'role': 'assistant', 'content': 'ready'}, {'role': 'user', 'content': f'Question {seed}: how many entries name the {PLACES[seed % 12]}?'},
                       {'role': 'assistant', 'content': 'Some more entries first, please.\n' + entries(seed, 3, 50001)}]
            way('today')
            ask('before', name, rnd, m + [{'role': 'user', 'content': '.'}], 4)
            way(name)
            ask('timed', name, rnd, m + [{'role': 'user', 'content': f'More entries, part {seed}.\n' + entries(seed + 7_000_000, 74, 10001) + '\n\nHow many are there now?'}], 4)
            if failed >= 3:
                keep(); print('three requests failed, stopped:', [x for x in rows if 'error' in x], flush=True); return 1
        if rnd % 20 == 19:
            keep(); print(f"round {rnd + 1}: events so far {[(x['round'], x['way'], x['kind']) for x in rows[1:] if x.get('cached') == 0]}", flush=True)
    way('today'); keep()
    off = [x for x in rows if x['kind'] == 'timed' and x.get('cached') and not (1546 <= x['new'] <= 1750 and x['cached'] > rows[0]['prompt'])]
    if off: print(f"{len(off)} timed requests read or reused another number of tokens than planned ({off[0]['new']} read, {off[0]['cached']} reused): the measurement is not valid", flush=True)
    return 4 if off else 0

def show(path, log):
    rows = json.loads(Path(path).read_text())
    text = Path(log).read_text(errors='replace').splitlines()
    print('| way | timed reads | **events in the timed read** | events in the request before it | new tokens, median | reading, median (10% to 90%), s | failed requests |\n|---|---:|---:|---:|---:|---:|---:|')
    for w in WAYS:
        t = [x for x in rows if x['way'] == w and x['kind'] == 'timed']; b = [x for x in rows if x['way'] == w and x['kind'] == 'before']
        ok = sorted(x['ms'] / 1000 for x in t if x.get('cached'))
        v = f'{S.median(ok):.3f} ({ok[len(ok) // 10]:.3f} to {ok[len(ok) * 9 // 10]:.3f})' if ok else '-'
        n = f"{S.median([x['new'] for x in t if x.get('cached')]):,.0f}" if ok else '-'
        print(f"| {w} | {len(t)} | **{sum(x.get('cached') == 0 for x in t)}** | {sum(x.get('cached') == 0 for x in b)} | {n} | {v} | {sum('error' in x for x in t + b)} |")
    cut = {}
    for l in text:
        if m := re.search(r'mixed split: (\d+) prompt tokens in (\d+)-token chunks', l): cut[m[2]] = cut.get(m[2], 0) + 1
    print('\ncut reads in the log by chunk:', cut or 'none', '; reads with the last tokens batched:', sum('short_read=0' in l for l in text))
    guard = [i for i, l in enumerate(text) if 'non-finite logits (#879) in a' in l]
    test = [l for l in text if 'finite check (test, no event)' in l]
    print(f"the check on a healthy state: {len(test)} parts, {sum(not re.search(r': 0 of ', l) for l in test)} of them with values that are not finite")
    print(f'guard lines in the log: {len(guard)}')
    for l in test:
        if not re.search(r': 0 of ', l): print('  healthy state:', l.split('): ', 1)[1])
    for i in guard:
        print('\n' + text[i].split('strata serve: ', 1)[-1][:110])
        block = [l.split('): ', 1)[1] for l in text[i + 1:i + 120] if 'finite check (event)' in l]
        end = next((k for k, l in enumerate(text[i + 1:i + 120]) if 'strata serve: prompt ' in l), 119)
        block = [l.split('): ', 1)[1] for l in text[i + 1:i + 1 + end] if 'finite check (event)' in l]
        bad = [l for l in block if not re.search(r': 0 of ', l)]
        print(f'  {len(block)} parts looked at, not finite:' + (''.join('\n  - ' + l for l in bad) if bad else ' none'))

if __name__ == '__main__':
    if sys.argv[1:2] == ['show']: show(*sys.argv[2:4])
    else: sys.exit(main())
