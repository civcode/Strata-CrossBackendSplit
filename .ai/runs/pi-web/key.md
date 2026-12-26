# Key: what is in the tool library's data

Today is Tuesday, 16 May 2028. 1,000 bookings; `make_data.py --check` lists the 23 that break a rule. They have to be refused in the order of their numbers, and a refused booking takes no copy.

- **All results for today** are in `evaluation/key.json`: faulty bookings with their rules, fees, late fees, balances, overdue bookings, and who gets the next offer. `evaluation/evaluate.py FOLDER/audit-output.json` compares the file an agent's `audit.js` writes; `--details` names the differences.
- **For the counter:** 9 items to hand out, 7 due today, 8 returned today (4 on time, 2 early, 2 late), 8 overdue. One of them since February: its late fee stops at half of the item's value.
- **Not a mistake, although it looks like one:** late returns and overdue items; M138, who owes exactly 20 euros; two bookings made exactly 90 days ahead; 94 loans of exactly the longest time allowed.
- **The waiting list:** 50 entries for 14 items; 4 of the items have nobody who could get them today. For T195 the first in line, M137, owes too much; M138 and M139 came in the same minute, so the lower number gets it.
