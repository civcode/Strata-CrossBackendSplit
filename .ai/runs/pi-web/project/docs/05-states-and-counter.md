# 05 — Booking lifecycle and the counter

## Requirements

- **STA-01**: Stored status must be reserved, out, returned or cancelled.
- **STA-02**: returned status requires returned_on between from and today inclusive. All other statuses require returned_on=null.
- **STA-03**: out cannot begin after today; reserved cannot begin before today. An out loan may be overdue; an uncollected reservation in the past is an audit error.
- **STA-04**: A provided returned_on must be an open day of the item's branch.
- **STA-05**: Allowed transitions are reserved→out, out→returned, reserved→cancelled only. Record returned_on when returning. Never delete or resurrect a booking. Handout/return must be on an open day at the booking's branch. Handout is allowed on from only; later pickups require a newly created reservation.
- **STA-06**: A booking is overdue if status=out and to<today. Show overdue loans, scheduled pickups, scheduled returns and actual returns separately. Invalid rows are visible with a warning, not actionable.

When staff return an item, the original scheduled from and to dates stay unchanged. Display the expected fee, late fee (actual return date) and damage amount separately. A damage note is required for positive damage. Record the actual returned_on and new status atomically. Re-run the audit because returning late may change subsequent capacity and member eligibility.

The daily counter lists reserved pickups whose from equals today, out loans due on today, overdue out loans and records actually returned today. Cross-branch counters may be filtered by branch, but the member detail view always includes loans in other branches.

A reserved row beginning today is actionable only if it passes the audit and the branch is open. An out row can be returned on any open day from its start onward. Staff may return an item earlier than planned; scheduled charges and capacity are not shortened, as the library keeps its committed time window. Cancellation preserves all original dates, metadata and record IDs but does not allocate stock or generate a loan fee.

No operation automatically deletes maintenance or payment history. Dashboard messages should distinguish overdue loans (normal operational attention) from data violations (integrity issues). If an action would break state or entry validation, retain the form values and explain the issue rather than applying a partial edit.

