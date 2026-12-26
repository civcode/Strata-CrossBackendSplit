# 06 — Booking charges, damage and ledger

All values are integer cents. No operation uses external exchange rates or real payment services.

## Requirements

- **FEE-01**: Base scheduled fee = item.fee_cents × number of open branch days in the inclusive from/to interval. Cancelled bookings have no scheduled fee.
- **FEE-02**: Plus members receive a 20% discount on the base scheduled fee; basic and temporary pay full price. Round the resulting total once, half up to the nearest 10 cents.
- **FEE-03**: Late charge = item.fee_cents × open days strictly after to through returned_on (returned) or today (out), capped at floor(item.value_cents/2). No tier discount and no 10-cent rounding. Other statuses have zero late charge.
- **FEE-04**: damage_cents must be an integer between zero and the item's value inclusive. A positive charge requires returned status and a nonblank damage_note.
- **FEE-05**: Display scheduled, late and damage charges separately and show their sum. Calculate fees for valid noncancelled bookings only in aggregate reports. Display no financial total if references are invalid.

## Ledger

- **PAY-01**: A charge has positive amount_cents and a payment negative amount_cents. The balance of a member as of a date is the signed sum of all ledger entries with date ≤ that date.
- **PAY-02**: Recording a payment adds a new dated entry and never edits earlier transactions. A payment must be positive in the form, persisted as a negative signed amount.
- **PAY-03**: Payment date defaults to today and cannot exceed today. Debit or credit balances may occur; do not silently clamp credit to zero.
- **PAY-04**: Calculated fees are not ledger entries. Staff may explicitly post charges, but no fee is posted automatically when calculating or rendering it. The counter must clearly identify which operations only estimate versus post.

### Rounding examples

A base fee of 125 cents rounds to 130 cents for basic members. A base fee of 375 cents rounds to 380 cents. A plus member paying 80% of 125 cents pays 100 cents. Three open days at 125 cents cost 375 cents before discount; a plus member pays 300 cents. A base of 80 cents yields 64 after the plus discount, then rounds to 60 cents. Rounding each day instead of the total is incorrect.

An overdue plus member still pays the full listed daily rate for every open late day. For a 250-cent rate and a 1001-cent replacement value, the maximum late charge is 500 cents. Damage can independently reach 1001 cents, but must have a note. The late cap does not reduce a damage charge.

Other examples: a balance of 2750 cents makes the member ineligible. Paying 750 cents lowers it to 2000 and permits a new booking if other checks pass. That payment does not validate a booking made before its recorded date. A member with a balance of -100 cents has credit, not a negative fee.

### Reporting meaning

A scheduled booking fee is based on all open days regardless of early return. A late charge is current for out loans and final for returned loans. The ledger contains actual posted charges and payments; never describe scheduled revenue as collected cash. Use distinct chart labels for assessed/estimated charges and collected payments. Every report states its date range and branch scope.

