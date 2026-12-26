# 09 — Statistics and operational reports

## Requirements

- **REP-01**: Use only accepted noncancelled bookings for borrowing counts and estimated scheduled fees. Distinguish invalid and cancelled counts in the integrity summary.
- **REP-02**: Rank most borrowed listings by booking count, ties by ID. Report bookings by category and by pickup month (from date), with branch and date filtering.
- **REP-03**: Utilization is allocated copy-days divided by maintenance-adjusted available copy-days in the chosen period. Count only open branch days in numerator and denominator; inspection blocks count in utilization. Exclude maintenance from denominator by using adjusted capacity; do not count invalid or cancelled allocations. If denominator is zero, show not applicable.
- **REP-04**: Show scheduled fees, late charges and damage totals separately from posted charges, payments received and outstanding member balances. Ledger rows have no item or branch, so ledger totals are global (label as such).
- **REP-05**: Late-return rate = valid returned bookings with returned_on>to divided by valid returned bookings, using a count of bookings not of days. Overdue out loans are a separate count. If denominator is zero, show not applicable.

Reports may cover dates with zero bookings. Display those periods as zero on a chart rather than removing them. Use a consistent chronological month order and stable ID ordering for ties. Draw your own SVG charts with readable labels, meaningful tooltips and accompanying text summary or accessible table.

For utilization, intersect each accepted stock allocation (including any inspection tail) with the report interval. For each open day, sum allocated copies in the numerator and maintenance-adjusted copies in the denominator across the selected listings. A closure contributes nothing to either. Aggregate fractions as sum of numerators divided by sum of denominators, not an unweighted mean of per-item percentages.

A loan that begins before the selected period but occupies stock during the period contributes to utilization. It does not count as a new pickup in that period. A payment recorded on the cutoff date contributes to balance and cash flow, while later entries do not.

The report title or controls should specify date range and branch filter. Keep calculations deterministic when changing language or theme; neither setting changes the underlying numeric data.

