#!/usr/bin/env python3
"""Report 0197: requests whose answer is mostly copied from the prompt, and one that copies nothing, on one server.

    0197-copy.py --url URL --out DIR --log ENGINE.LOG [--rounds 4]      writes DIR/copy.json; exit 4: a request was not decoded in overlapped windows
Python, C++ and JSON: print the file again with one small change.  `new code`: as in 0196-ab.py, nothing to copy.  One uncounted round, then `rounds`.  Greedy, thinking off,
presence_penalty 0 (with the model card's 1.5 the engine decodes in the serial loop)."""
import argparse, json, re, sys, time, urllib.request
from pathlib import Path
R = Path(__file__).resolve().parents[2]
part = lambda f, n: '\n'.join((R / f).read_text(encoding='utf-8').splitlines()[:n])

def texts():
    table = json.dumps([{'id': i, 'name': f'sensor-{i:03}', 'room': ['hall', 'cellar', 'attic', 'kitchen'][i % 4], 'limit': 20 + 7 * i % 31, 'active': i % 3 != 0} for i in range(1, 41)], indent=1)
    again = 'Print this file again, complete and unchanged except for one thing: {}. Only the file, no comment.\n\n```\n{}\n```'
    return {'Python': again.format('the function stop_cooperatively is now called stop_gently', part('mixed_split/tools/mixed_split_common.py', 130)),
            'C++': again.format('the class KeepAwake is now called WakeTimer', part('mixed_split/include/strata/mixed_split/keep_awake.hpp', 200)),
            'JSON': again.format('sensor-020 gets the limit 99', table),
            'new code': 'Write a complete C++20 header for an interval map on top of a red-black tree of your own: insert, erase, find, split, merge, iterators, a check of the '
                        "tree's rules, and a small test program. Only code, with short comments."}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--url', required=True); ap.add_argument('--out', type=Path, required=True); ap.add_argument('--log', type=Path, required=True); ap.add_argument('--rounds', type=int, default=4)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    rows, bad = [], []
    (a.out / 'copy.json').write_text('[]\n')
    for rnd in range(a.rounds + 1):
        for name, text in texts().items():
            body = {'model': 'strata', 'messages': [{'role': 'user', 'content': text}], 'temperature': 0, 'presence_penalty': 0, 'max_tokens': 1000 if name == 'new code' else 4000, 'chat_template_kwargs': {'enable_thinking': False}}
            start, t0 = a.log.stat().st_size if a.log.is_file() else 0, time.time()
            with urllib.request.urlopen(urllib.request.Request(a.url + '/v1/chat/completions', json.dumps(body).encode(), {'Content-Type': 'application/json'}), timeout=1200) as r: j = json.loads(r.read())
            t1, w = time.time(), []
            while not w and time.time() < t1 + 5:         # the engine writes its lines at the end of the request
                with open(a.log, 'rb') as f:
                    f.seek(start); w = re.findall(r'strata pipeline: (\d+) windows in (\d+) ms \(', f.read().decode(errors='replace'))
                if not w: time.sleep(.05)
            t = j['timings']
            if len(w) != 1: bad.append(f'{name} round {rnd}')
            rows.append(dict(text=name, round=rnd, t0=round(t0, 3), t1=round(t1, 3), n=t['predicted_n'], ms=t['predicted_ms'], t_write=round(t1 - t['predicted_ms'] / 1000, 3), windows=int(w[0][0]) if w else None,
                             pl_ms=int(w[0][1]) if w else None, answer=j['choices'][0]['message'].get('content') or '', end=j['choices'][0].get('finish_reason')))
            print(f"round {rnd} {name:8} {t['predicted_n']:5} tokens {1000 * t['predicted_n'] / t['predicted_ms']:.1f} tok/s, {t['predicted_n'] / int(w[0][0]) if w else 0:.2f} tokens a window", flush=True)
            (a.out / 'copy.json').write_text(json.dumps(rows) + '\n')
    if bad: print('not decoded in overlapped windows: ' + ', '.join(bad), flush=True)
    return 4 if bad else 0

if __name__ == '__main__': sys.exit(main())
