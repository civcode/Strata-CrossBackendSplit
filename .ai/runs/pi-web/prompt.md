Your task is to create a web app for a community tool library with three branches: a club that lends tools, ladders, tents and other things to its members. The staff use it at the counter on a computer, and members look at the catalogue on their phones. It runs offline, directly from the disk.

The folder data/ holds nine JSON files: branches, closures, categories, items, members, bookings, maintenance, payments and the waiting list. The folder docs/ holds ten short specifications; every requirement in them has an ID such as BKG-04. examples/worked-scenarios.json holds a small library of its own with results worked out by hand. Some bookings in the data break the rules, and the rows are not sorted.

Begin with docs/01-domain-and-data.md and docs/10-application.md, and look at every data file: number of records, a few rows, the types. The files are large, so use a short script instead of printing them whole. Then work through the steps below in their order. Read the specification named with a step completely before you write that step, and finish one step before you begin the next.

1. Structure: index.html, a css/ and a js/ folder with small modules, and a script that converts the data into a JavaScript file and can be run again. The app has to work when index.html is opened from the disk. (docs/01)
2. Design: a small design system with CSS custom properties for colors, spacing and type, light and dark theme, navigation for phone and computer, and the components the app needs: buttons, cards, forms, tables, tabs, dialogs, messages. It has to look like one carefully designed product, not like a template. (docs/10)
3. Calendar rules as pure functions: opening days, closures, durations, next open day. Test them with the worked scenarios. (docs/02)
4. Catalogue: items as cards with a simple drawn SVG icon per category, search in both languages, filters for branch and category, sorting, and a detail view.
5. Members and money as pure functions: membership, qualifications, balance on a day, fees, discount, rounding, late fee, damage. Test them with the worked scenarios. (docs/03, docs/06)
6. Availability and the check of all bookings: allocation by day, days for the check after return, maintenance, limits per member, states. Test them, write audit.js and look at every booking it reports. Then show free copies and the next free days in the catalogue. (docs/04, docs/05, docs/08)
7. Calendar page: week and month, filters for branch and item, bars for bookings, days for the check, maintenance and closed days, faulty bookings marked, and a list as an alternative on phones.
8. Booking: a form with member, item and days that explains every broken rule in a clear sentence, shows the fee and suggests the next possible days.
9. Counter: what is handed out, due and returned today, overdue items, return with late fee and damage note, cancellation.
10. Members: list and detail view with current items, history, qualifications, balance and a form for payments.
11. Maintenance: list with search, and what it takes away from the number of copies.
12. Waiting list: who is next and why others are passed over, offers, their expiry, accept and decline. Add the candidates to the audit file. (docs/07)
13. Data check: a page that lists every faulty booking with its rule IDs, the reason and a way to correct it, with undo and reset.
14. Statistics: most borrowed items, bookings per month and category, utilization, estimated fees beside the ledger, share of late returns, as SVG charts drawn by your own code, each with a table. (docs/09)
15. English and German, switched without a reload, including dates and amounts.
16. Saving in the browser, undo for the last ten actions, export and import of all data as JSON with a check of the imported file, export of the bookings as CSV.
17. Phone layout, complete use by keyboard, correct labels and announcements for screen readers, a print view for the list of the day.
18. README.md for the staff and a second one for developers.

Then review the whole app: compare every requirement ID with the code and the tests, look for mistakes at the boundaries (closed days, last copy, day of the check, exactly 20 euros, day 90), check colors for contrast, remove repetitions in HTML, CSS and JavaScript, and improve texts and names. Do not stop to summarize; continue with the next step until you are stopped.

Rules:
- HTML, CSS and JavaScript only. No frameworks, no libraries, no fonts or pictures from elsewhere, no build step.
- Do not use the internet and do not install anything.
- If node is installed, run the tests with it, using its standard library only. Otherwise write a page tests.html that runs them in the browser. Python's standard library may be used to look at and convert the data.
- "Today" is 2028-05-16, not the date of this computer.
- Do not change the files in data/, docs/ and examples/. Do not modify any files outside of the folder you were started in.
- No file longer than 400 lines, except the converted data.
- Write code and comments in English.
