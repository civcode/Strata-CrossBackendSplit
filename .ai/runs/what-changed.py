#!/usr/bin/env python3
"""Why does an agent's next request not go on where the last one ended?  Compares each recorded request (mixed_split/tools/record_proxy.py) with the one before it in
the same conversation and says which message changed first, by number, role, field and length.  Never prints text: of a changed piece only its shape, letters as "a",
digits as "9" (a time looks like 99:99).  Reads the recording, writes nothing.

    what-changed.py [RECORDING.jsonl]      default: the newest in ~/workspace/strata-local-archive/recordings"""
import json, re, statistics as S, sys
from collections import Counter
from pathlib import Path

def text(v):
    if v is None: return ''
    if isinstance(v, str): return v
    if isinstance(v, list) and all(isinstance(x, dict) and x.get('type') == 'text' for x in v): return '\n'.join(x.get('text') or '' for x in v)
    return json.dumps(v, ensure_ascii=False, sort_keys=True)
def shape(s):
    s = re.sub(r'\d', '9', re.sub(r'[^\W\d_]', 'a', s)).replace('\n', '|')
    s = re.sub(r'a{4,}', 'aaa~', s)
    return (s[:60] + '...') if len(s) > 60 else s
def fields(m):
    return {k: text(v) for k, v in m.items() if text(v) != ''}
def size(m):
    return sum(len(v) for k, v in fields(m).items() if k not in ('role', 'tool_call_id', 'id'))
def equal(a, b):
    a, b = fields(a), fields(b)
    for x in (a, b): x.pop('tool_call_id', None)          # (not in the text the model sees)
    return a == b
def load(p):
    out = []
    for l in open(p, encoding='utf-8', errors='replace'):
        try: r = json.loads(l)
        except ValueError: continue
        if r.get('header') or r.get('method') != 'POST' or not str(r.get('path', '')).rstrip('/').endswith('/chat/completions') or not r.get('request'): continue
        try: r['body'] = json.loads(r['request'])
        except ValueError: continue
        out.append(r)
    return out

if len(sys.argv) > 1: path = Path(sys.argv[1]).expanduser()
else:
    f = sorted(Path('~/workspace/strata-local-archive/recordings').expanduser().glob('session-*.jsonl'), key=lambda p: p.stat().st_mtime)
    if not f: sys.exit('no recording found; name one')
    path = f[-1]
R = load(path)
print(f'{path.name}: {len(R)} chat requests\n')
print('  no.  prompt  reused  read again | what changed first, compared with the request before in this conversation')
why, again_all, replies = Counter(), [], Counter()
for i, r in enumerate(R):
    u = r.get('usage') or {}
    prompt, cached = u.get('prompt_tokens') or 0, (u.get('prompt_tokens_details') or {}).get('cached_tokens') or 0
    new = r['body'].get('messages') or []
    best, same = None, 0
    for q in R[max(0, i - 6):i][::-1]:
        old = q['body'].get('messages') or []
        k = 0
        while k < min(len(old), len(new)) and equal(old[k], new[k]): k += 1
        if k > same: best, same = q, k
    if best is None:
        note, key = 'a new conversation', 'a new conversation'; again = 0
    else:
        old = best['body']['messages']
        before = (best.get('usage') or {}).get('prompt_tokens') or 0
        again = max(0, before - cached)
        settings = sorted(k for k in set(best['body']) | set(r['body']) if k not in ('messages', 'max_tokens', 'max_completion_tokens', 'stream', 'stream_options', 'seed')
                          and json.dumps(best['body'].get(k), sort_keys=True) != json.dumps(r['body'].get(k), sort_keys=True))
        extra = f"; settings changed: {', '.join(settings)}" if settings else ''
        if same == len(old):
            key = 'nothing: only new messages at the end' + (' (settings: ' + ', '.join(settings) + ')' if settings else '')
            note = key if settings else 'nothing, only new messages at the end'
            a = new[same] if same < len(new) else {}
            if a.get('role') == 'assistant':              # the answer as it was sent, and as it comes back
                t = best.get('text') or {}
                think, back = (t.get('reasoning') or '').strip(), text(a.get('reasoning_content') or a.get('reasoning')).strip()
                state = 'no thinking' if not think else 'thinking comes back unchanged' if think == back else 'THINKING LEFT OUT' if not back else 'THINKING CHANGED'
                said, said_back = (t.get('content') or '').strip(), text(a.get('content')).strip()
                replies[state + ('' if said == said_back else ', TEXT CHANGED')] += 1
        else:
            a = old[same]; b = new[same] if same < len(new) else None
            after = sum(size(m) for m in old[same:])
            place = f'message {same + 1} of {len(old)} ({len(old) - same - 1} after it), role {a.get("role")}'
            if b is None: note, key = f'{place}: gone', f'{a.get("role")}: gone'
            else:
                fa, fb = fields(a), fields(b)
                if fa.get('role') != fb.get('role'):
                    note = f'{place}: another message there now, role {fb.get("role")} ({size(a):,} -> {size(b):,} characters)'; key = f'{a.get("role")}: another message there (now {b.get("role")})'
                else:
                    d = [k for k in sorted(set(fa) | set(fb)) if fa.get(k) != fb.get(k) and k != 'tool_call_id']
                    parts = []
                    for k in d:
                        x, y = fa.get(k, ''), fb.get(k, '')
                        p = 0
                        while p < min(len(x), len(y)) and x[p] == y[p]: p += 1
                        s = 0
                        while s < min(len(x), len(y)) - p and x[-1 - s] == y[-1 - s]: s += 1
                        mx, my = x[p:len(x) - s], y[p:len(y) - s]
                        parts.append(f'{k} {len(x):,} -> {len(y):,} characters, first at {p:,}: "{shape(mx)}" -> "{shape(my)}"')
                    note = f'{place}: ' + '; '.join(parts); key = f'{a.get("role")}: ' + ', '.join(d)
            note += f'; {after:,} characters from there on' + extra
    if best is not None: again_all.append(again)
    why[key] += 1
    print(f'{i + 1:5} {prompt:8,} {cached:7,} {again:11,} | {note}')
print('\nhow often:')
for k, n in why.most_common(): print(f'{n:5}  {k}')
if again_all: print(f'\nread again, median: {S.median(again_all):,.0f} tokens')
if replies:
    print('\nthe answers when they come back in the next request:')
    for k, n in replies.most_common(): print(f'{n:5}  {k}')
