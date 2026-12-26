# 04 — Availability, stock allocation and maintenance

Pool-based stock avoids assigning a physical serial number. Availability is evaluated as a calendar-day occupancy count, including inspection and maintenance blocks. A booking uses one copy, never an arbitrary quantity.

## Requirements

- **AVL-01**: At every calendar day of an allocation, occupied copies plus the new copy must not exceed the listing's nominal copies.
- **AVL-02**: At every such day, occupied copies plus the new copy must not exceed the maintenance-adjusted capacity. Report AVL-02 only when capacity is lower than nominal stock and the adjusted limit is exceeded. Both AVL-01 and AVL-02 may apply.
- **AVL-03**: Allocation starts at from. Its effective end is to for reservations, max(to, returned_on) for returned bookings, and max(to, today) for out bookings. An early return does not release the planned capacity early.
- **AVL-04**: For a category requiring inspection, the allocated copy remains blocked through the first open day strictly after effective end, inclusive. For other categories, the allocation ends on effective end. The same allocation occupies the copy on closed days in between.
- **AVL-05**: Maintenance consumes maintenance.copies on every civil day from through to, except cancelled maintenance which consumes zero. Capacity = max(0, item.copies - sum of active interval burdens). Status scheduled, active or completed does not change the interval's effect; historical availability needs completed repairs.
- **AVL-06**: Validate booking IDs in ascending lexical order. A conflicting later booking is wrong. Only a row passing all static and allocation rules is retained in the accepted set. Cancelled or invalid rows contribute no allocations. Use this same accepted set for catalogue, calendar and recommendations.
- **AVL-07**: Member concurrent counts use the effective end without the inspection tail. Evaluate both the capacity and member-limit checks over every day in their respective intervals. Aggregate the unique error IDs, not one message per offending date.

## Algorithm contract

Build lookup maps by ID and sort bookings once before validation. For each booking with valid references and static fields, compute effective end, stock blocking end and member blocking end. For each day in its stock interval, count accepted lower-ID allocations of that listing covering the day. Count the maintenance quantity on the same day. Never sum the entire number of booking records that merely overlap; the limit is a daily peak, not the number of intervals intersecting the request.

Separately, count all accepted allocations for its member over the member interval, irrespective of branch or item. If either allocation check fails, keep the record visible in the audit but do not append it to the accepted indexes. This priority convention is deterministic and is not an optimization problem.

### Example: two copies

Suppose nominal stock is two. A booking from Tuesday to Wednesday and another from Thursday to Friday both overlap a new booking from Tuesday to Friday. With no inspection, the daily occupied count is one on each day, so the new booking can fit. Summing the two overlapping records would incorrectly reject it.

If the category needs inspection, the Tuesday-Wednesday booking blocks Thursday as well, and the Thursday-Friday booking starts on Thursday. Their peak on Thursday is two, so the new booking fails.

If an unrelated maintenance record consumes one copy on Wednesday only, nominal stock stays two but adjusted capacity on Wednesday is one. When occupied is one, another booking on that Wednesday yields AVL-02, not AVL-01.

### Example: overdue and repair

A loan due Saturday and still out on Tuesday holds stock through Tuesday. If inspections are required, Wednesday is blocked too, unless Wednesday is closed, in which case the next open date is the inspection day. This is a conservative forecast through the simulated today, not a guarantee of actual future return. Explain this in the calendar.

A late return is not automatically an invalid booking. It affects effective allocations and therefore can make a later accepted-ID reservation conflict. Record the late fee separately. A maintenance row overlapping a booking can invalidate that booking even if the maintenance status is completed: the audit considers historical capacity as well as future capacity.

## Availability views

The catalogue's single-day availability shows free copies after accepted allocations and maintenance; on closed days show closed, even if stock remains physically free. For a requested multi-day loan, use full validation including inspection tail rather than the single-day display count. Calendar bars must distinguish reserved, out, returned, cancelled and invalid records; invalid records appear with a warning and do not consume the available-copy count.

