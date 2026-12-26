# 01 — Domain and data contract

The tool library is a membership-based lending service. Its three branches share members, but stock belongs to exactly one branch. Staff work at a counter; members browse on phones. The application opens directly from disk and uses an in-memory copy of the supplied records, optionally persisted in browser storage. Nothing is sent to a server.

The snapshot date is **2028-05-16 (Tuesday)**. All date-only fields denote local civil dates, not UTC instants. The setting called today is initialized to this value. Examples use the snapshot unless stated otherwise. Identifiers are opaque strings.

## Requirements

- **DOM-01**: Load every dataset. Resolve foreign keys by ID, never by array index or translated name. Preserve the original records and IDs.
- **DOM-02**: Branches have independent stock and calendars. Members may use any branch; their home branch is a preference, not an eligibility restriction.
- **DOM-03**: A listing is a pool of interchangeable copies of one item at one branch. Two listings with similar names are not interchangeable. There is no serial number and no transfer between branches.
- **DOM-04**: All monetary calculations use integer euro cents; format currency only at the UI boundary. All interval comparisons use civil dates.
- **DOM-05**: The data has errors in it. Unknown member/item references must be displayed as IDs with a meaningful error, never crash the app. Do not repair or silently omit original rows.

## File schema

Every file in data/ is a JSON array, one object per line. All keys listed here are required; nullable fields explicitly allow null. The tables here are the canonical schema, not examples of foreign keys to insert.

| File | Fields and types |
|---|---|
| branches.json | id string, name_en string, name_de string, open_weekdays integer array (ISO 1 Monday to 7 Sunday), hours string |
| closures.json | branch branch ID, date ISO date, reason_en string, reason_de string |
| categories.json | id string, name_en string, name_de string, max_days positive integer, check_after_return boolean, qualification string or null |
| items.json | id string, category category ID, branch branch ID, name_en string, name_de string, copies positive integer, fee_cents nonnegative integer, value_cents positive integer, description_en string, description_de string |
| members.json | id string, name string, tier basic/plus/temporary, home_branch branch ID, valid_from date, valid_until date, suspended_from date or null, qualifications object mapping qualification name to expiration date |
| bookings.json | id string, member member ID, item item ID, from date, to date, booked_on date, status reserved/out/returned/cancelled, returned_on date or null, damage_cents nonnegative integer, damage_note string |
| maintenance.json | id string, item item ID, from date, to date, copies positive integer, status scheduled/active/completed/cancelled, note string |
| payments.json | id string, member member ID, date date, amount_cents signed nonzero integer, kind charge/payment |
| waiting-list.json | id string, member member ID, item item ID, joined_at local ISO minute timestamp, from date, to date, status queued/offered/accepted/declined/expired, offered_on date or null |

IDs are unique within each file except closures, whose composite key is branch/date. Booking IDs sort lexicographically in chronological acceptance precedence; the initial supplied IDs have fixed-width numeric suffixes. New booking IDs must continue that format. Money currency is EUR everywhere. The item's branch calendar is authoritative even for members who live elsewhere.

## Scope of the snapshot

Membership records describe one fixed tier over their validity window; the library keeps no history of tier changes. Qualification entries expire at the end of the given date. A suspension blocks service from its effective date onward.

Payment rows form a separate ledger; booked fees are estimates until staff record a charge. A charge and a payment are distinct entries, not updates to a balance field. There are no refunds (staff may create a correcting payment). Never derive balance by adding calculated loan fees to recorded charges.

The data includes valid historical bookings, cancelled bookings, current loans, future reservations, faulty rows and late returns that are not by themselves invalid bookings. Maintenance rows describe reduced pool capacity for a closed civil interval, not a complete branch closure. Category inspection time occupies a copy but does not occupy a member's borrowing allowance.

## Data access and import

Create a repeatable conversion script that bundles all JSON files in a classic JavaScript file. A file:// page must not use fetch, module script imports, service workers, CDNs, or any build dependency. Classic scripts loaded in dependency order are allowed. Namespaces or IIFEs avoid global name collisions. User-provided edits go into in-memory data/state; original JSON stays unchanged.

An import replaces the entire application snapshot only after schema validation and explicit confirmation. Business-rule violations are allowed in initial and imported data so the audit can expose them, but malformed types, duplicate IDs, invalid dates and missing top-level datasets are rejected. Export should include all nine datasets, not settings-only state. See 10-application.md for the audit file.

