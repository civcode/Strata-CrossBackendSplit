# 08 — Integrity audit and import

## Requirements

- **DAT-01**: A booking whose item ID does not exist is invalid.
- **DAT-02**: A booking whose member ID does not exist is invalid.
- **DAT-03**: Validate all required fields and types on import, ISO date validity, unique IDs, valid category/branch references on items, valid home branch on members, payment kind/sign, maintenance quantity and chronological intervals, and queue state/offer fields.
- **DAT-04**: The booking integrity report uses the stable rule IDs defined in chapters 03–06 and 08, with sorted unique IDs for each invalid booking. Include every invalid booking, including ones with multiple static faults.
- **DAT-05**: Never overwrite the source files. A repair action may correct a record in the application's working state with undo history; the original snapshot remains available for reset.
- **DAT-06**: Import must be atomic, reject structural corruption, and permit structurally valid but business-invalid booking rows (including unknown booking references) so they remain diagnosable. Display errors before confirming replacement.

In the supplied snapshot every JSON record has the right basic types and format. Faults are business-rule violations, not broken JSON syntax. An import of an arbitrary user file can of course be structurally malformed; reject it before running the allocation audit.

Do not reject an entire booking array merely because it contains an unknown booking member or item, reversed dates, invalid status combinations, or damage amounts above value. Such rows must reach the audit where the user can see and fix them. An unknown reference in a non-booking dataset is structural corruption under this contract, because the snapshot defines all those relationships.

### Audit precedence

Sort by booking ID, identify static issues, skip allocation checks when static issues exist, and validate remaining bookings against accepted lower IDs only. Use separate indexes for item and member occupancy. A cancellation is validated statically but never allocated. A valid late return remains valid unless it causes an allocation conflict or another explicit rule violation.

An unknown item prevents branch, capacity, duration and item-related money checks but not the member or generic date/state checks. An unknown member prevents membership checks but not item-dependent checks. If enough information exists to report multiple independent static errors, report them all. For example, when both references are unknown, report both DAT-01 and DAT-02.

There is no requirement to produce an optimal repair schedule. Offer actionable suggestions such as fix dates, choose a valid member, choose another listing, cancel a reservation, or retry after debt payment. Do not automatically choose replacement IDs or change source data. A structurally valid correction should trigger audit and view updates.

