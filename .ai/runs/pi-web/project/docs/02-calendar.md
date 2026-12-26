# 02 — Dates and branch calendars

The branches have different weekly opening days; never infer weekdays from the English name of a branch. Closing exceptions take precedence over normal hours. Calendar navigation is independent from the application setting today. The hours string is for display only; all lending and fee calculations are date-based.

## Requirements

- **CAL-01**: A branch is open on a civil date if its ISO weekday is in open_weekdays and no closure row matches the branch and date.
- **CAL-02**: Both interval endpoints count. Duration = date difference + 1, including closed days. A same-day booking is one day.
- **CAL-03**: Next open day means strictly after the input date; skip weekly closures and exceptional closures. Count open days inclusively between endpoints. A reversed counting interval contains zero open days.
- **CAL-04**: All booking, payment, maintenance and offer logic uses civil dates without time-of-day or daylight-saving shifts. Reject malformed or impossible ISO dates.
- **CAL-05**: In all views, show closed dates distinctly from open dates. The selected branch determines its own closure reasons; an exception at one branch does not implicitly close another.

## Interpretation guide

For Central Workshop (BR01), Tuesday to Saturday are open under the normal calendar; Sunday and Monday are closed. For Riverside Depot (BR02), Monday to Friday are normally open. For Hilltop Library (BR03), Wednesday to Sunday are normally open. Consult the arrays instead of hard-coding these patterns.

An interval from Saturday to Tuesday spans four civil days. Central has two open days, Riverside two, Hilltop two. Although counts may coincide, the particular open days are different. A Central booking may begin Saturday and end Tuesday but cannot begin Sunday. A fee calculation counts both open endpoints.

A closure on Thursday blocks collection and return on that Thursday; it does not cut a booking into pieces. A reservation from Wednesday to Friday still lasts three calendar days and pays for two open days when Thursday is an exception. For an inspection after a Wednesday return, the next open day is Friday if Thursday is closed; the item is then eligible again on Saturday.

Month and week calendars must show all days, including those where nothing can be collected. Display the calendar date range in a heading and use the user's locale for labels, but keep canonical YYYY-MM-DD values when filtering and saving.

## Clock changes

Changing today updates overdue markers, balances, offer expiration and forecasts. A stored date never changes merely because the simulated clock is changed. Historical and future allocation checks always use their specified clock. The audit file always uses the snapshot date, even if the setting in the app differs. The current system date must not influence it.

