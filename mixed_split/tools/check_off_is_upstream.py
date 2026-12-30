#!/usr/bin/env python3
"""Is ncx without STRATA_MIXED_SPLIT still the base?  check_off_is_upstream.py [BASE]

BASE (default: a branch with one commit on upstream's release) is upstream 0.2.47 plus the carried pinned copies. Every file of the
base under engine/ must read exactly the same once the STRATA_MIXED_SPLIT blocks are taken out. No compiler needed."""
import re
import subprocess
import sys

BASE = sys.argv[1] if len(sys.argv) > 1 else "origin/mistral/m9-pinned-0.2.47"
MARK = "\n# ---- the mixed split ("


def git(*a: str) -> str:
    return subprocess.run(["git", *a], check=True, capture_output=True, text=True).stdout


def without_split(text: str) -> str:
    """The text a compiler sees with STRATA_MIXED_SPLIT undefined, other conditions left as they are."""
    out, stack = [], []  # stack: "other", or [ours: keep these lines?]
    for line in text.splitlines(keepends=True):
        m = re.match(r"\s*#\s*(if|ifdef|ifndef|elif|else|endif)\b(.*)", line)
        kind = m.group(1) if m else ""
        if kind in ("if", "ifdef", "ifndef"):
            ours = kind == "if" and m.group(2).split("//")[0].strip() == "defined(STRATA_MIXED_SPLIT)"
            stack.append([False] if ours else "other")
            if ours:
                continue
        elif kind == "else" and isinstance(stack[-1], list):
            stack[-1][0] = True
            continue
        elif kind == "endif":
            if isinstance(stack.pop(), list):
                continue
        if all(s == "other" or s[0] for s in stack):
            out.append(line)
    return "".join(out)


root = git("rev-parse", "--show-toplevel").strip()
bad = 0
for row in git("diff", "--name-status", BASE, "--", "engine").splitlines():
    status, path = row.split("\t")[0], row.split("\t")[-1]
    if status == "A":
        print(f"new      {path}")
        continue
    now = open(f"{root}/{path}", encoding="utf-8", newline="").read()
    then = git("show", f"{BASE}:{path}")
    if path.endswith("CMakeLists.txt"):  # one block at the end, behind an option that is off
        now, block = now.split(MARK)[0], now.split(MARK)[-1]
        ok = now.rstrip("\n") == then.rstrip("\n") and re.search(r"option\(STRATA_MIXED_SPLIT .* OFF\)", block) is not None
    else:
        ok = without_split(now) == then
    bad += not ok
    print(("same     " if ok else "DIFFERS  ") + path)
print("off is the base" if not bad else f"{bad} file(s) differ with the option off")
sys.exit(1 if bad else 0)
