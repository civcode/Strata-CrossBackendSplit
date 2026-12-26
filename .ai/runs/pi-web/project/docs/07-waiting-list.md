# 07 — Queue and offer processing

Waiting list entries describe a single listing and a desired fixed from/to interval. The requested interval is not shifted when a member reaches the front. A member cannot enqueue a request with an impossible date range, unknown references or invalid category duration. The queue is stored unsorted.

## Requirements

- **WAIT-01**: Pending entries use status queued and are considered in ascending joined_at, then ascending ID for tied minutes. A queue is per listing, not per category or branch.
- **WAIT-02**: Consider only entries joined by the offer date whose from is not earlier than that date. Skip members who fail any booking validation at that date, including capacity and member limits. Preserve skipped queue positions.
- **WAIT-03**: Offers can be created on an open branch day only. The first eligible queued entry receives an offer. The offer is valid through the third open day, counting the offer date as day one.
- **WAIT-04**: At most one active offered entry per listing. An active offer holds one listing copy over its requested interval, including the category inspection tail, against new reservations. It does not count toward the member's concurrent limit before acceptance.
- **WAIT-05**: On acceptance, revalidate eligibility and capacity (exclude the offer's own hold), create a new reservation with booked_on=today and mark accepted. Decline sets declined. When today exceeds expiry, mark expired; neither terminal state remains queued.
- **WAIT-06**: Persist offered_on for offered/accepted/declined/expired entries. A queued entry has null offered_on. No queue row is deleted. Expire old offers before searching for another candidate; do not silently requeue an expired request.

The original snapshot contains only queued entries, unsorted. The audit file names the first eligible queued entry for each listing at the snapshot date, or null if there is none, without changing any state. Each listing is calculated on its own for this report: no offer for one listing influences another.

### Examples

On a Central Saturday offer, the third open day is Wednesday under the normal calendar: Saturday day one, Tuesday day two, Wednesday day three. On Wednesday 24 May 2028, with Thursday closed, the third open day is Saturday 27 May. An offer is still acceptable on its expiry date if revalidation succeeds.

A member at the front owing 2001 cents is passed over. The next member owing exactly 2000 cents may be offered the item if all their other rules are satisfied. If the first member pays the debt before the following offer, they regain their effective priority because their joined_at never changed.

The candidate's booked_on becomes the actual offer date and ultimately the acceptance date; a request beyond the 90-day window is skipped, not removed. A queue entry whose requested start has passed can remain as history; it is not eligible. The waiting list UI should make this distinction visible.

An offer hold affects live UI availability, but original snapshot audit ignores holds (all initial rows are queued). A later transaction can conflict with the offered interval; prevent this when making new reservations, then revalidate on acceptance because maintenance or member state may have changed.

