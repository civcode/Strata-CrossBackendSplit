# 10 — Application behaviour and delivery

The UI is a single local application with two user groups: staff on a desktop and members on phones. No authentication or backend is needed.

## Requirements

- **UI-01**: Provide a repeatable data conversion script, index.html, classic JS modules and CSS modules. Main page works from file:// without fetching files. No external dependencies.
- **UI-02**: Provide a coherent navigation system, light/dark theme, design tokens, reusable buttons/cards/forms/tables/dialogs and responsive layout. No external assets; draw simple original SVG category icons.
- **UI-03**: Catalogue supports branch, category and date availability filters, search in both languages, stable sorting, item details, free-copy indicators and next possible dates.
- **UI-04**: Calendar has week and month modes, branch selection, listing rows, booking spans, inspection spans, maintenance, closures and an accessible textual counterpart. Add filters or pagination appropriate for 200 listings.
- **UI-05**: Booking, counter, member, queue and audit interfaces expose all meaningful actions and messages defined by the business rules. Reports are derived from accepted records and ledger.
- **UI-06**: Provide English and German runtime language switching for UI strings, dates, currency and supplied names; no reload required. Theme and language choices persist.
- **UI-07**: Save working state locally, support undo for the last ten successful mutating actions, reset after confirmation, JSON import/export and CSV booking export. A failed operation does not create an undo step.
- **UI-08**: Provide keyboard navigation, visible focus, labels, accessible validation and status announcements, a responsive layout and a print view of the daily counter. Document staff operation and developer testing.

## Folder and code constraints

Use one responsibility per file wherever practical; no authored file over 400 lines, apart from generated data or export files. Do not put an entire app in index.html. All calculation functions are DOM-free, accept explicit data and today, and are testable without browser storage. If Node is installed, provide and run tests using standard library only. Otherwise provide tests.html and run whatever local validation is available.

The design should be visually distinct from generic admin templates. Use category icons as information, not decoration. Make status, branch and warnings immediately clear. On mobile, permit a list alternative to wide calendar tables instead of compressing every column. Use dialog focus restoration, descriptive control labels, accessible table headings and non-color status labels.

## Audit file

The treasurer compares the app's results with her own calculation. For that, one deterministic function builds a report of the supplied snapshot (fixed today=2028-05-16), and the Node script audit.js at the top of the project writes it to audit-output.json beside itself. The app offers the same file as a download. It contains these keys:

```json
{
  "as_of": "2028-05-16",
  "counts": {},
  "booking_faults": {},
  "booking_fees_cents": {},
  "late_fees_cents": {},
  "balances_cents": {},
  "overdue": [],
  "waiting_candidates": {}
}
```

- counts: record counts for all nine source datasets (file basenames without extension).
- booking_faults: booking ID => sorted array of all applicable static or allocation rule IDs; include invalid rows only.
- booking_fees_cents: valid noncancelled booking ID => scheduled fee in cents.
- late_fees_cents: valid booking ID => positive late charge in cents (omit zero).
- balances_cents: every member ID => signed ledger balance on the snapshot date.
- overdue: sorted list of accepted out booking IDs with due date before snapshot today.
- waiting_candidates: every distinct queued item ID => eligible queue entry ID or null at snapshot today, computed independently without changing queue state or holding stock from hypothetical offers.

The example shows the shape only. Leave out a key whose calculation is not written yet instead of writing an empty object. The report always uses the original data, even when the working state in the app was changed.

