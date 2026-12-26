"""Calculates the right results from the data, by the rules in project/docs.  The agent never gets this file."""
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
import json

TODAY = date(2028, 5, 16)
DAY = timedelta(days=1)
FILES = ("branches", "closures", "categories", "items", "members", "bookings",
         "payments", "maintenance", "waiting-list")
D = date.fromisoformat

def dates(a, z):
    return (a + i * DAY for i in range((z - a).days + 1))

def load(folder):
    return {name: json.loads((Path(folder) / (name + ".json")).read_text()) for name in FILES}

class Rules:
    def __init__(self, data):
        self.data = data
        for name in ("branches", "categories", "items", "members"):
            setattr(self, name, {x["id"]: x for x in data[name]})
        self.closed = {(r["branch"], D(r["date"])) for r in data["closures"]}
        self.repairs = defaultdict(list)
        self.payments = defaultdict(list)
        for r in data["maintenance"]:
            if r["status"] != "cancelled":
                self.repairs[r["item"]].append((D(r["from"]), D(r["to"]), r["copies"]))
        for p in data["payments"]:
            self.payments[p["member"]].append((D(p["date"]), p["amount_cents"]))

    def open(self, branch, day):
        return day.isoweekday() in self.branches[branch]["open_weekdays"] and (branch, day) not in self.closed

    def next_open(self, branch, day):
        day += DAY
        while not self.open(branch, day):
            day += DAY
        return day

    def open_count(self, branch, a, z):
        return sum(self.open(branch, d) for d in dates(a, z))

    def balance(self, member, day):
        return sum(amount for when, amount in self.payments[member] if when <= day)

    def effective_end(self, b, today=TODAY):
        z = D(b["to"])
        if b["status"] == "returned":
            return max(z, D(b["returned_on"]))
        if b["status"] == "out":
            return max(z, today)
        return z

    def block_end(self, b, today=TODAY):
        item = self.items[b["item"]]
        z = self.effective_end(b, today)
        if self.categories[item["category"]]["check_after_return"]:
            return self.next_open(item["branch"], z)
        return z

    def capacity(self, item, day):
        return max(0, self.items[item]["copies"] - sum(n for a, z, n in self.repairs[item] if a <= day <= z))

    def fee(self, b):
        if b["status"] == "cancelled":
            return 0
        i = self.items[b["item"]]
        m = self.members[b["member"]]
        base = self.open_count(i["branch"], D(b["from"]), D(b["to"])) * i["fee_cents"]
        percent = 80 if m["tier"] == "plus" else 100
        return ((base * percent + 500) // 1000) * 10

    def late_fee(self, b, today=TODAY):
        if b["status"] not in ("returned", "out"):
            return 0
        i = self.items[b["item"]]
        z = D(b["returned_on"]) if b["status"] == "returned" else today
        amount = self.open_count(i["branch"], D(b["to"]) + DAY, z) * i["fee_cents"]
        return min(amount, i["value_cents"] // 2)

    def check(self, b, good_items, good_members, today=TODAY):
        """Stable rule IDs; validation of one booking against accepted lower IDs."""
        errors = set()
        i, m = self.items.get(b["item"]), self.members.get(b["member"])
        if i is None: errors.add("DAT-01")
        if m is None: errors.add("DAT-02")
        a, z, on = D(b["from"]), D(b["to"]), D(b["booked_on"])
        if z < a: errors.add("BKG-01")
        if on > a or on > today: errors.add("BKG-02")
        if (a - on).days > 90: errors.add("BKG-03")
        status = b["status"]
        back = D(b["returned_on"]) if b["returned_on"] else None
        if status not in ("reserved", "out", "returned", "cancelled"):
            errors.add("STA-01")
        elif status == "returned" and (back is None or back < a or back > today):
            errors.add("STA-02")
        elif status != "returned" and back is not None:
            errors.add("STA-02")
        if (status == "out" and a > today) or (status == "reserved" and a < today):
            errors.add("STA-03")
        if i:
            cat = self.categories[i["category"]]
            branch = i["branch"]
            if not self.open(branch, a) or not self.open(branch, z):
                errors.add("BKG-04")
            if (z - a).days + 1 > cat["max_days"]: errors.add("BKG-05")
            if back is not None and not self.open(branch, back): errors.add("STA-04")
            if b["damage_cents"] < 0 or b["damage_cents"] > i["value_cents"] or (b["damage_cents"] > 0 and (status != "returned" or not b["damage_note"].strip())):
                errors.add("FEE-04")
        if m:
            if not (D(m["valid_from"]) <= on <= D(m["valid_until"]) and D(m["valid_from"]) <= a and z <= D(m["valid_until"])):
                errors.add("MEM-01")
            if m["suspended_from"] and z >= D(m["suspended_from"]):
                errors.add("MEM-02")
            if self.balance(m["id"], on) > 2000: errors.add("MEM-03")
            if i and self.categories[i["category"]]["qualification"]:
                q = m["qualifications"].get(self.categories[i["category"]]["qualification"])
                if q is None or D(q) < z: errors.add("MEM-04")
        if errors or status == "cancelled":
            return sorted(errors)
        # Individually valid booking; check allocations only against accepted rows.
        end = self.block_end(b, today)
        for d in dates(a, end):
            occupied = sum(D(g["from"]) <= d <= self.block_end(g, today) for g in good_items)
            if occupied + 1 > self.capacity(i["id"], d):
                if self.capacity(i["id"], d) < i["copies"]: errors.add("AVL-02")
                if occupied + 1 > i["copies"]: errors.add("AVL-01")
        limit = {"basic": 2, "plus": 5, "temporary": 1}[m["tier"]]
        for d in dates(a, self.effective_end(b, today)):
            if sum(D(g["from"]) <= d <= self.effective_end(g, today) for g in good_members) >= limit:
                errors.add("MEM-05")
        return sorted(errors)

    def audit(self, bookings=None, today=TODAY):
        by_item, by_member, faults = defaultdict(list), defaultdict(list), {}
        seen = set()
        for b in sorted(self.data["bookings"] if bookings is None else bookings, key=lambda x: x["id"]):
            if b["id"] in seen:
                raise ValueError("Duplicate booking ID: " + b["id"])
            seen.add(b["id"])
            err = self.check(b, by_item[b["item"]], by_member[b["member"]], today)
            if err:
                faults[b["id"]] = err
            elif b["status"] != "cancelled":
                by_item[b["item"]].append(b)
                by_member[b["member"]].append(b)
        return faults

    def offer_expiry(self, item, offered_on):
        branch = self.items[item]["branch"]
        if not self.open(branch, offered_on):
            raise ValueError("Offer must start on an open day")
        return self.next_open(branch, self.next_open(branch, offered_on))

    def offer_candidate(self, item, day, queue=None, accepted=None):
        """Queue entries have fixed requested dates; skip expired windows and ineligible requests."""
        by_item, by_member = defaultdict(list), defaultdict(list)
        errors = self.audit(today=day) if accepted is None else accepted
        for b in self.data["bookings"]:
            if b["id"] not in errors and b["status"] != "cancelled":
                by_item[b["item"]].append(b)
                by_member[b["member"]].append(b)
        for w in sorted(self.data["waiting-list"] if queue is None else queue, key=lambda x: (x["joined_at"], x["id"])):
            if w["item"] != item or w["status"] != "queued" or D(w["from"]) < day or D(w["joined_at"][:10]) > day:
                continue
            if not self.open(self.items[item]["branch"], day):
                return None
            b = {"id": "candidate", "item": item, "member": w["member"], "from": w["from"], "to": w["to"],
                 "booked_on": str(day), "status": "reserved", "returned_on": None, "damage_cents": 0, "damage_note": ""}
            if not self.check(b, by_item[item], by_member[w["member"]], day):
                return w["id"]
        return None

def result(data):
    rules = Rules(data)
    faults = rules.audit()
    valid = [b for b in data["bookings"] if b["id"] not in faults]
    return {
        "as_of": str(TODAY),
        "counts": {name: len(rows) for name, rows in data.items()},
        "booking_faults": faults,
        "booking_fees_cents": {b["id"]: rules.fee(b) for b in valid if b["status"] != "cancelled"},
        "late_fees_cents": {b["id"]: rules.late_fee(b) for b in valid if rules.late_fee(b)},
        "balances_cents": {m["id"]: rules.balance(m["id"], TODAY) for m in data["members"]},
        "overdue": sorted(b["id"] for b in valid if b["status"] == "out" and D(b["to"]) < TODAY),
        "waiting_candidates": {item: rules.offer_candidate(item, TODAY, accepted=faults)
                               for item in sorted({w["item"] for w in data["waiting-list"] if w["status"] == "queued"})},
    }
