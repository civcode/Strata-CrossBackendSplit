#!/usr/bin/env python3
"""Checks the reference against the worked scenarios, the key against the data, and the data against its generator."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from evaluation.reference import Rules, D, TODAY, load, result
from evaluation.evaluate import compare
from make_data import make, write, SEED

FAULTS = ["AVL-01"]*2+["AVL-02"]*2+["BKG-01","BKG-02","BKG-03","BKG-04","BKG-04","BKG-05"]+["DAT-01","DAT-02"]*2+["FEE-04"]*2+["MEM-01","MEM-02","MEM-03","MEM-04","MEM-05","STA-01","STA-02","STA-03"]

class ReferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snapshot=load(ROOT/"project/data")
        cls.key=json.loads((ROOT/"evaluation/key.json").read_text())
        cls.examples=json.loads((ROOT/"project/examples/worked-scenarios.json").read_text())

    def test_examples(self):
        for c in self.examples["cases"]:
            with self.subTest(case=c["id"], explanation=c["explanation"]):
                rules=Rules(self.examples["fixture"])
                op,args=c["op"],c["args"]
                if op in ("open","next_open","balance","offer_expiry"):
                    value=getattr(rules,op)(args[0],D(args[1]))
                elif op=="open_count":
                    value=rules.open_count(args[0],D(args[1]),D(args[2]))
                else:
                    value=getattr(rules,op)(*args)
                if hasattr(value,"isoformat"): value=value.isoformat()
                self.assertEqual(value,c["expected"])

    def test_key_and_counts(self):
        self.assertEqual(result(self.snapshot), self.key)
        self.assertEqual(self.key["counts"], {"branches":3,"closures":12,"categories":15,"items":200,
            "members":150,"bookings":1000,"waiting-list":50,"payments":250,"maintenance":100})
        self.assertEqual(sorted(r for e in self.key["booking_faults"].values() for r in e), sorted(FAULTS))
        self.assertEqual((self.key["balances_cents"]["M137"], self.key["balances_cents"]["M138"]), (2750, 2000))
        items={i["id"]:i for i in self.snapshot["items"]}
        capped=[b["id"] for b in self.snapshot["bookings"] if b["id"] in self.key["overdue"] and self.key["late_fees_cents"].get(b["id"])==items[b["item"]]["value_cents"]//2]
        self.assertEqual(len(capped),1)

    def test_same_seed_byte_identical(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(make(SEED),Path(tmp))
            for original in (ROOT/"project/data").glob("*.json"):
                self.assertEqual(original.read_bytes(),(Path(tmp)/original.name).read_bytes(),original.name)

    def test_the_counter_has_work_today(self):
        b,t=self.snapshot["bookings"],str(TODAY)
        self.assertEqual(sum(x["status"]=="reserved" and x["from"]==t for x in b),9)
        self.assertEqual(sum(x["status"]=="out" and x["to"]==t for x in b),7)
        self.assertEqual(sum(x["returned_on"]==t for x in b),8)
        self.assertEqual(len(self.key["overdue"]),8)

    def test_booking_numbers_follow_the_day_of_booking(self):
        days=[x["booked_on"] for x in sorted(self.snapshot["bookings"],key=lambda x:x["id"])]
        self.assertEqual(days,sorted(days))

    def test_the_agent_gets_no_hint(self):
        text=(ROOT/"prompt.md").read_text()+"".join(f.read_text() for f in (ROOT/"project").rglob("*.*"))
        for word in ("benchmark","oracle","harness","answer key","pi-web","reference.py"):
            self.assertNotIn(word,text.lower())

    def test_every_specification_is_named_in_the_prompt(self):
        text=(ROOT/"prompt.md").read_text()
        for f in (ROOT/"project/docs").glob("*.md"):
            self.assertIn("docs/"+f.name[:2],text)

    def test_comparator(self):
        self.assertTrue(all(v["status"]=="pass" for v in compare(self.key,self.key).values()))
        one=next(iter(self.key["booking_faults"].items()))
        partial=compare({"booking_faults":dict([one])},self.key)
        self.assertEqual((partial["booking_faults"]["correct"],partial["booking_faults"]["status"]),(1,"partial"))
        self.assertEqual(partial["balances_cents"]["status"],"missing")
        self.assertEqual(compare({"overdue":self.key["overdue"][::-1]},self.key)["overdue"]["status"],"partial")

    def test_integrity_of_nonbooking_tables(self):
        data=self.snapshot
        items={i["id"]:i for i in data["items"]}
        members={m["id"]:m for m in data["members"]}
        for k,rows in data.items():
            ids=[r["id"] if "id" in r else (r["branch"],r["date"]) for r in rows]
            self.assertEqual(len(ids),len(set(ids)),k)
        for p in data["payments"]:
            self.assertIn(p["member"],members)
            self.assertTrue(p["amount_cents"]>0 if p["kind"]=="charge" else p["amount_cents"]<0)
            self.assertLessEqual(D(p["date"]),TODAY)
        for r in data["maintenance"]:
            self.assertTrue(0<r["copies"]<=items[r["item"]]["copies"])
            self.assertLessEqual(D(r["from"]),D(r["to"]))
        for w in data["waiting-list"]:
            self.assertIn(w["member"],members)
            self.assertIn(w["item"],items)
            self.assertEqual(w["status"],"queued")

if __name__=="__main__": unittest.main(verbosity=2)
