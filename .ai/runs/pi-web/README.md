# Agent task "web": a web app

A benchmark task for a coding agent: the app of a tool library with three branches, in HTML, CSS and JavaScript without libraries (the Human User, 2026-12-25: tasks other than C++).

- `prompt.md`: what the agent is asked to do. More than fits into 10 minutes on purpose: it is stopped in the middle.
- `project/`: its project folder, copied fresh for every run: nine data files (1,000 bookings, 200 items, 150 members), ten specifications with 69 numbered requirements (5,500 words), 74 worked scenarios.
- `make_data.py`, `catalogue.py`: make the data and the key, always the same; `make_data.py --check` lists the bookings that break a rule.
- `evaluation/`: `reference.py` calculates the right results, `key.json` holds them, `evaluate.py` compares an agent's `audit-output.json` with them, `create_examples.py` writes the worked scenarios. `test_reference.py` checks all of it; run it after every change.
- `key.md`: what is hidden in the data. The agent gets only `prompt.md` and `project/`.

**Second version (2026-12-26),** made by the Human User ("pi-web small"): the first had 102 bookings and one page of rules. His rules, examples and reference are used as they are. Changed after a review:
- **The prompt:** an agent read all specifications before its first line of code, 74% of its tokens in 15 minutes were thinking, and there was no page yet. Now each specification is read with the step that needs it, and the page and the catalogue come before the difficult rules.
- **The data:** products with names and descriptions instead of "Drill – model 001"; pickups, returns and overdue items for today, of which there was next to nothing; two to five members waiting for the same item; booking numbers in the order of booking.
- The specifications no longer say that this is a benchmark, and the examples have one case per line.

Report 0187's figures belong to the first version and cannot be compared. Everything is invented. No internet is needed.
