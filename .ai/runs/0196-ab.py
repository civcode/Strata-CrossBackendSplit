#!/usr/bin/env python3
"""Report 0196: the same request with the keep-awake option off and on in turn, on one running server.

    0196-ab.py --url URL --out DIR --switch-file FILE --log ENGINE.LOG [--rounds 10]      writes DIR/ab.json; exit 4: the switch did not work
    0196-ab.py show DIR/ab.json                                                          its table and the verdict

The engine reads FILE at every request (STRATA_PIPELINE_SWITCH, "awake=<ms>") and writes how long its decode windows took (STRATA_DECODE_TIMING).  Three texts, one
after the other: thinking, code, and a story behind a register of about 180,000 tokens.  Per text one uncounted request each way, then 10 rounds of one request each
way; which way comes first changes from round to round.  Greedy, 1,000 tokens at most, so both ways write the same text if the answers do not differ.
presence_penalty 0: without thinking the server else takes the model card's 1.5, and a request with a penalty is decoded in the serial loop (the first try, 2027-01-01).

The verdict, fixed before the run: the option helps if in all three texts the median over the rounds of (ms per window on / off) is at least 1% below 1."""
import argparse, json, random, re, statistics as S, sys, time, urllib.request
from pathlib import Path
WAYS = {'off': 'pw=2 awake=0', 'on': 'pw=2 awake=1'}
PLACES = 'harbour mill tower bridge garden station library quarry chapel market orchard lighthouse'.split()
LONG = 9280                                              # entries of about 19.4 tokens (report 0189)

def texts(long_entries):
    r = random.Random(196)
    register = 'A register of entries.\n' + '\n'.join(f'Entry {i}: the {r.choice(PLACES)} has the code {r.randint(10000, 99999)}.' for i in range(1, long_entries + 1))
    return {'thinking': (True, 'Five friends sit in a row at the cinema. Each has another drink, another snack and another favourite film. Invent eleven clues that lead to exactly one '
                               'arrangement, prove step by step that they do, and show for every clue what goes wrong without it.'),
            'code': (False, 'Write a complete C++20 header for an interval map on top of a red-black tree of your own: insert, erase, find, split, merge, iterators, a check of the '
                            "tree's rules, and a small test program. Only code, with short comments."),
            'long': (False, register + '\n\nWrite a story of at least 2,000 words that visits the places of this register one after the other. Begin at once.')}

def block(text):
    """what the engine wrote about one request, or None"""
    w = re.findall(r'strata pipeline: (\d+) windows in (\d+) ms \(([\d.]+) ms/window\): (\d+) speculative, (\d+) on the path, (\d+) rolled back', text)
    r = re.findall(r'the last card between two windows: rested (\d+) times, ([\d.]+) ms on average, (\d+) times for 2 ms or more, (\d+) for 5 ms or more; keep awake: (?:off|every ([\d.]+) ms, (\d+) empty kernels)', text)
    c = re.findall(r'strata pipeline classes: fresh (\d+) windows ([\d.]+) ms [\d.]+ tok \| speculative (\d+) windows ([\d.]+) ms', text)
    s = re.findall(r'strata pipeline switch: keep awake ([\d.]+) ms', text)
    if not (len(w) == len(r) == len(c) == len(s) == 1): return None
    w, r, c = w[0], r[0], c[0]
    return dict(switch=float(s[0]), windows=int(w[0]), pl_ms=int(w[1]), ms_window=int(w[1]) / max(1, int(w[0])), rests=int(r[0]), rest_ms=float(r[1]), over2=int(r[2]), over5=int(r[3]),
                every=float(r[4] or 0), kernels=int(r[5] or 0), fresh=int(c[0]), fresh_ms=float(c[1]), spec=int(c[2]), spec_ms=float(c[3]))

def show(path):
    rows = [r for r in json.loads(Path(path).read_text()) if r['round'] > 0]
    names = list(dict.fromkeys(r['text'] for r in rows))
    out, means, full = {}, [], 0
    for t in list(names):
        v = {w: {r['round']: r for r in rows if r['text'] == t and r['way'] == w} for w in WAYS}
        both = sorted(set(v['off']) & set(v['on']))
        if not both: names.remove(t); continue
        full += len(both) >= 10
        ratio = [100 * (v['on'][k]['ms_window'] / v['off'][k]['ms_window'] - 1) for k in both]
        med = lambda w, f: S.median(v[w][k][f] for k in both)
        tok = lambda w: S.median(1000 * v[w][k]['n'] / v[w][k]['ms'] for k in both)
        answers = {w: {v[w][k]['answer'] for k in both} for w in WAYS}
        means.append(S.median(ratio))
        out[t] = {'ms per window, off': f"{med('off', 'ms_window'):.2f}", 'ms per window, on': f"{med('on', 'ms_window'):.2f}",
                  '**on against off, median (range)**': f'**{S.median(ratio):+.1f}%** ({min(ratio):+.1f} to {max(ratio):+.1f})', 'rounds in which on was shorter': f'{sum(x < 0 for x in ratio)} of {len(ratio)}',
                  'fresh windows, ms, off / on': f"{med('off', 'fresh_ms'):.2f} / {med('on', 'fresh_ms'):.2f}", 'windows started early, ms, off / on': f"{med('off', 'spec_ms'):.2f} / {med('on', 'spec_ms'):.2f}",
                  'writing, tok/s, off / on': f"{tok('off'):.1f} / {tok('on'):.1f}",
                  'rest of the second R9700 before a window, ms, off / on': f"{med('off', 'rest_ms'):.2f} / {med('on', 'rest_ms'):.2f}",
                  'rests of 2 ms and more, off': f"{100 * sum(v['off'][k]['over2'] for k in both) / max(1, sum(v['off'][k]['rests'] for k in both)):.0f}%",
                  'rests of 5 ms and more, off': f"{100 * sum(v['off'][k]['over5'] for k in both) / max(1, sum(v['off'][k]['rests'] for k in both)):.0f}%",
                  'empty kernels per window, on': f"{sum(v['on'][k]['kernels'] for k in both) / max(1, sum(v['on'][k]['windows'] for k in both)):.1f}",
                  'different answers among 10, off / on': f"{len(answers['off'])} / {len(answers['on'])}", 'answers that came with both': len(answers['off'] & answers['on']),
                  'prompt tokens, tokens written': f"{v['off'][both[0]]['prompt']:,}, {S.median(v['off'][k]['n'] for k in both):,.0f}"}
    if not names: print('no counted pair'); return
    print('| | ' + ' | '.join(names) + ' |\n|---|' + '---:|' * len(names))
    for k in out[names[0]]: print(f'| {k} | ' + ' | '.join(str(out[t][k]) for t in names) + ' |')
    print('\nVerdict by the fixed rule: ' + ('none, not all three texts have their 10 rounds' if full < 3 else 'the option helps (at least 1% shorter in all three texts)' if all(m <= -1 for m in means) else 'the option does not help enough (not at least 1% shorter in all three texts)'))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--url', required=True); ap.add_argument('--out', type=Path, required=True); ap.add_argument('--switch-file', type=Path, required=True); ap.add_argument('--log', type=Path, required=True)
    ap.add_argument('--rounds', type=int, default=10); ap.add_argument('--long-entries', type=int, default=LONG)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    rows, invalid = [], []
    (a.out / 'ab.json').write_text('[]\n')
    for name, (think, text) in texts(a.long_entries).items():
        bad = []                                         # an invalid text ends here; the next one is measured all the same
        body = {'model': 'strata', 'messages': [{'role': 'user', 'content': text}], 'temperature': 0, 'presence_penalty': 0, 'max_tokens': 1000, 'chat_template_kwargs': {'enable_thinking': think}}
        for rnd in range(a.rounds + 1):
            for way in ('off', 'on') if rnd % 2 else ('on', 'off'):
                a.switch_file.write_text(WAYS[way] + '\n')
                start, t0 = a.log.stat().st_size if a.log.is_file() else 0, time.time()
                with urllib.request.urlopen(urllib.request.Request(a.url + '/v1/chat/completions', json.dumps(body).encode(), {'Content-Type': 'application/json'}), timeout=1200) as r: j = json.loads(r.read())
                t1, b = time.time(), None
                while b is None and time.time() < t1 + 5:     # the engine writes its lines at the end of the request
                    with open(a.log, 'rb') as f:
                        f.seek(start); b = block(f.read().decode(errors='replace'))
                    if b is None: time.sleep(.05)
                t, m = j['timings'], j['choices'][0]['message']
                if b is None: bad.append(f'{name} {rnd} {way}: not one block of lines in the log'); break
                if b['switch'] != (way == 'on') or (b['kernels'] > 0) != (way == 'on') or b['every'] != (way == 'on'): bad.append(f"{name} {rnd} {way}: switch {b['switch']}, {b['kernels']} empty kernels")
                rows.append(dict(text=name, round=rnd, way=way, t0=round(t0, 3), t1=round(t1, 3), n=t['predicted_n'], ms=t['predicted_ms'], prompt=(j.get('usage') or {}).get('prompt_tokens') or 0,
                                 answer=(m.get('reasoning_content') or '') + '\n--\n' + (m.get('content') or ''), t_write=round(t1 - t['predicted_ms'] / 1000, 3), **b))
                print(f"{name:8} round {rnd:2} {way:3} {t['predicted_n']:5} tokens, {b['windows']} windows, {b['ms_window']:.2f} ms each, rest {b['rest_ms']:.2f} ms, {b['kernels']} empty kernels", flush=True)
                (a.out / 'ab.json').write_text(json.dumps(rows) + '\n')
            if bad: break
        invalid += bad
    a.switch_file.write_text(WAYS['off'] + '\n')
    if invalid: print('the measurement is not valid: ' + '; '.join(invalid), flush=True)
    return 4 if invalid else 0

if __name__ == '__main__':
    if sys.argv[1:2] == ['show']: show(sys.argv[2])
    else: sys.exit(main())
