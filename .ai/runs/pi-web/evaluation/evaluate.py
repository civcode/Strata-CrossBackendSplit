#!/usr/bin/env python3
"""Compares the audit-output.json of an agent with key.json.  Runs nothing of the agent's code; an unfinished file is fine."""
import argparse
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent

def compare(actual, expected):
    sections = {}
    for key, target in expected.items():
        if key not in actual:
            sections[key] = {"status": "missing", "expected_entries": len(target) if isinstance(target, (dict,list)) else 1}
            continue
        value = actual[key]
        if isinstance(target, dict) and isinstance(value, dict):
            correct = sum(k in value and value[k] == v for k,v in target.items())
            sections[key] = {"status": "pass" if value == target else "partial",
                             "correct": correct, "expected_entries": len(target),
                             "missing": sorted(set(target)-set(value)),
                             "unexpected": sorted(set(value)-set(target)),
                             "different": sorted(k for k in set(value)&set(target) if value[k]!=target[k])}
        elif isinstance(target,list) and isinstance(value,list) and all(isinstance(v,str) for v in value):
            correct = len(set(target)&set(value))
            sections[key] = {"status":"pass" if value==target else "partial",
                             "correct": correct, "expected_entries":len(target),
                             "missing":sorted(set(target)-set(value)), "unexpected":sorted(set(value)-set(target))}
            if value != sorted(set(value)): sections[key]["ordering_or_duplicate_error"]=True
        else:
            sections[key] = {"status":"pass" if value==target else "fail", "expected_entries":1}
    return sections

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audit",type=Path)
    parser.add_argument("--key",type=Path,default=HERE/"key.json")
    parser.add_argument("--details",action="store_true")
    args=parser.parse_args()
    actual=json.loads(args.audit.read_text())
    expected=json.loads(args.key.read_text())
    if not isinstance(actual,dict): parser.error("Audit must be a JSON object")
    sections=compare(actual,expected)
    for k,v in sections.items():
        n=v.get("correct")
        print(f"{k:24} {v['status']:8}"+(f" {n}/{v['expected_entries']}" if n is not None else ""))
    if args.details: print(json.dumps(sections,indent=2,sort_keys=True))
    return 0 if all(v["status"]=="pass" for v in sections.values()) else 1

if __name__=="__main__": raise SystemExit(main())
