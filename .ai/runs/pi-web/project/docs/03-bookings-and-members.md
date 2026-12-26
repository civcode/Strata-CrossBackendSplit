# 03 — Reservations and membership

A booking is a request for one copy of one listing. All tiers can use all branches, subject to eligibility. The booking's member must be eligible throughout the requested dates; membership validity is historical, not inferred from the current status alone.

## Static booking validation

- **BKG-01**: to must be on or after from.
- **BKG-02**: booked_on must be on or before from and on or before the audit's today.
- **BKG-03**: from may be at most 90 calendar days after booked_on. Exactly 90 is valid.
- **BKG-04**: from and to must both be open days of the item's branch. Closed days inside the interval are allowed.
- **BKG-05**: Inclusive calendar duration may not exceed category.max_days.
- **BKG-06**: A new reservation starts no earlier than the selected today. The form defaults to today if open, otherwise the next open day. Its booked_on is today. Existing rows are evaluated under their recorded booked_on and are not invalid merely because collection was historical.

## Member validation

- **MEM-01**: booked_on must lie inside the membership validity interval; the entire requested from/to interval must lie inside it. Both endpoints are inclusive.
- **MEM-02**: If suspended_from is present, the requested end date must be strictly before it. The suspension applies globally, regardless of home branch.
- **MEM-03**: Ledger balance on booked_on must be at most 2000 cents. Exactly 2000 is allowed; negative credit is allowed.
- **MEM-04**: If the category requires a qualification, the member must have the corresponding key with expiration at least to. Expiration on the final day is allowed.
- **MEM-05**: A basic member may have 2 concurrent allocated bookings, plus 5, temporary 1. Count all branches together and include reservations, loans and returned historical allocations. Do not count inspections or cancelled rows. Late occupancy can extend the member's count.
- **MEM-06**: Eligibility is rechecked when offering a waiting-list reservation. Payment or expiration changes may alter eligibility without changing queue position.

## Validation sequence

The audit applies BKG-01 through BKG-05, MEM-01 through MEM-04, DAT-01/02, STA-01 through STA-04 and FEE-04 independently wherever their required fields exist. For example, an unknown member does not prevent validation of an existing item's branch dates or category. A reversed date interval is not a reason to crash or perform a daily allocation loop.

If at least one static error is found, the row is excluded from capacity and membership allocation, without adding secondary AVL/MEM-05 errors. The purpose of this convention is to keep the diagnosis reproducible and prevent an invalid reservation from making a later otherwise-correct reservation appear invalid. Once all static checks pass, capacity and member limit checks run together. See 04-availability.md.

Cancelled records have to pass static validation, but never allocate stock or count toward member limits. On a new booking the candidate is compared with all currently accepted rows (as if its ID were higher); do not let an invalid stored reservation block new stock.

## Worked descriptions

A temporary member with a loan ending Tuesday cannot reserve a different item on that Tuesday even if it is in another branch. They may reserve it on Wednesday if the branch is open and all other conditions pass. A plus member whose fifth loan requires inspection still has only five counted loans until the loan ends; the inspection day is stock-only.

A 90-day lead time is measured from the recorded booking creation day, not the current day or first open day after creation. Eligibility and balance at creation likewise use historical values: a payment received after booked_on cannot retroactively validate an originally ineligible reservation.

In the booking form, show each static or allocation problem in a separate useful sentence tied to its input; do not simply show a generic invalid message. Offer a deterministic next-date search using the same inclusive duration and member. Search dates chronologically through today+90; return at most the first five valid windows. If none exists, explain why and allow a wait entry for the original request when its static checks permit it.

