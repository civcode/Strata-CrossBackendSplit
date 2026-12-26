#!/usr/bin/env python3
"""Makes the tool library's data in project/data and the answer key, always the same for the same seed.  The agent never gets this file.

    make_data.py            writes both
    make_data.py --check    recalculates the data that is there, lists the bookings that break a rule, and compares with the key

Every booking goes through evaluation/reference.py while it is made: an ordinary one has to follow every rule, a prepared one has to break exactly the rules named here."""
import argparse, json, random, sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from catalogue import CATEGORIES, PRODUCTS
from evaluation.reference import DAY, TODAY, D, Rules, load, result

ROOT = Path(__file__).resolve().parent
SEED = 20280516
GIVEN = 'Ada Bela Carla Dario Edda Farid Greta Henrik Ivana Jonas Kira Leon Mina Nils Olga'.split()
FAMILY = 'Brenner Kovari Winter Fenn Lohse Nasser Holm Aust Petric Theis'.split()
FEES = (80, 125, 150, 225, 250, 375, 450, 650, 800, 1100)
SERVICE = ('Routine service', 'Safety inspection', 'New blade fitted', 'Cable replaced', 'Waiting for a spare part', 'Seal leaks', 'Battery does not hold its charge', 'Case broken, new one ordered',
           'Calibration', 'Bearing makes a noise')
DAMAGE = ('Scratches on the housing', 'Returned dirty, cleaned by us', 'One part of the set is missing', 'Carrying bag torn', 'Handle cracked', 'Cable cut and repaired')

def base(rng):
    """branches, closures, categories, items, members, payments and repairs"""
    branches = [{'id': i, 'name_en': en, 'name_de': de, 'open_weekdays': days, 'hours': hours} for i, en, de, days, hours in (
        ('BR01', 'Central Workshop', 'Zentralwerkstatt', [2, 3, 4, 5, 6], '09:00–18:00'), ('BR02', 'Riverside Depot', 'Flussdepot', [1, 2, 3, 4, 5], '10:00–19:00'),
        ('BR03', 'Hilltop Library', 'Bergbibliothek', [3, 4, 5, 6, 7], '09:00–16:00'))]
    closures = [{'branch': b['id'], 'date': d, 'reason_en': en, 'reason_de': de} for b in branches for d, en, de in (
        ('2027-12-25', 'Winter holiday', 'Winterfeiertag'), ('2028-01-01', 'New year', 'Neujahr'), ('2028-05-25', 'Staff training', 'Schulung'), ('2028-06-15', 'Inventory count', 'Inventur'))]
    categories = [{'id': c, 'name_en': en, 'name_de': de, 'max_days': days, 'check_after_return': check, 'qualification': q} for c, en, de, days, check, q, _, _ in CATEGORIES]
    items = []
    def item(c, branch, k, **fixed):
        low, high = next(x[6:] for x in CATEGORIES if x[0] == c)
        en, de, about_en, about_de = PRODUCTS[c][k]
        value = rng.randrange(low * 100, high * 100 + 1, 500)
        near = min(range(len(FEES)), key=lambda i: abs(FEES[i] - value * .018))         # about 2% of the value a day
        items.append({'id': f'T{len(items) + 1:03}', 'category': c, 'branch': branch, 'name_en': en, 'name_de': de, 'copies': rng.randint(1, 4),
                      'fee_cents': FEES[max(0, min(len(FEES) - 1, near + rng.randint(-1, 1)))], 'value_cents': value, 'description_en': about_en, 'description_de': about_de} | fixed)
    for n in range(180):                                # four products of every category in each branch, some of them in two or three branches
        item(CATEGORIES[n % 15][0], branches[n // 15 % 3]['id'], n // 45 + n // 15 % 3)
    for n in range(180, 200):                           # T181 to T200 are for the prepared bookings: one copy, 2.50 euros a day, 100 euros
        c, k = ('power', 5) if n == 181 else ('heavy', 5) if n == 185 else (('ladders', 'events', 'transport')[n % 3], 6 + (n - 180) // 3 if n < 198 else 5)
        item(c, 'BR01', k, copies=2 if n == 189 else 1, fee_cents=250, value_cents=10000)
    names = [f'{g} {f}' for f in FAMILY for g in GIVEN]
    rng.shuffle(names)
    members = []
    for n, name in enumerate(names, 1):
        m = {'id': f'M{n:03}', 'name': name, 'tier': rng.choices(('basic', 'plus', 'temporary'), (45, 40, 15))[0], 'home_branch': rng.choice(branches)['id'],
             'valid_from': str(date(2025, 3, 1) + rng.randrange(640) * DAY), 'valid_until': str(date(2028, 9, 1) + rng.randrange(500) * DAY), 'suspended_from': None, 'qualifications': {}}
        for q, share in (('water', .28), ('heavy', .22)):
            if rng.random() < share:
                m['qualifications'][q] = str(date(2028, 2, 1) + rng.randrange(600) * DAY)
        if rng.random() < .1: m['valid_until'] = str(date(2027, 10, 1) + rng.randrange(270) * DAY)
        if rng.random() < .07: m['suspended_from'] = str(date(2028, 2, 1) + rng.randrange(120) * DAY)
        if n > 130:                                     # M131 to M150 are for the prepared bookings
            m.update(tier='basic', valid_from='2026-01-01', valid_until='2029-01-01', suspended_from=None, qualifications={})
        members.append(m)
    members[131]['tier'], members[132]['tier'] = 'plus', 'temporary'
    members[133]['valid_until'], members[134]['suspended_from'], members[135]['qualifications'] = '2028-05-31', '2028-05-20', {'heavy': '2028-05-31'}
    ledger = [('M137', '2028-05-01', 2750, 'charge'), ('M138', '2028-05-01', 2000, 'charge')]                   # above 20 euros and exactly 20 euros
    for _ in range(124):
        m, amount, day = f'M{rng.randint(1, 130):03}', rng.choice((250, 500, 750, 1000, 1250, 2000, 2750, 3500)), date(2027, 1, 1) + rng.randrange(490) * DAY
        ledger += [(m, str(day), amount, 'charge'), (m, str(day + rng.randint(0, 11) * DAY), -rng.choice((amount // 2, amount, amount)), 'payment')]
    payments = [{'id': f'P{n:04}', 'member': m, 'date': d, 'amount_cents': a, 'kind': k} for n, (m, d, a, k) in enumerate(sorted(ledger, key=lambda x: x[1]), 1)]
    repairs = [('T184', '2028-05-25', '2028-06-03', 'scheduled', 'Replace damaged component'), ('T190', '2028-06-01', '2028-06-07', 'scheduled', 'Partial stock service')]
    taken = set()
    while len(repairs) < 100:
        i, a = rng.choice(items[:180]), date(2027, 1, 1) + rng.randrange(560) * DAY
        z = a + rng.randint(1, 10) * DAY
        if i['id'] in taken: continue
        taken.add(i['id'])
        repairs.append((i['id'], str(a), str(z), 'cancelled' if rng.random() < .08 else 'completed' if z < TODAY else 'active' if a <= TODAY else 'scheduled', rng.choice(SERVICE)))
    maintenance = [{'id': f'R{n:03}', 'item': i, 'from': a, 'to': z, 'copies': 1, 'status': s, 'note': note} for n, (i, a, z, s, note) in enumerate(sorted(repairs, key=lambda x: x[1]), 1)]
    return {'branches': branches, 'closures': closures, 'categories': categories, 'items': items, 'members': members, 'payments': payments, 'maintenance': maintenance, 'bookings': [], 'waiting-list': []}

def make(seed=SEED):
    rng = random.Random(seed)
    data = base(rng)
    rules, items, members = Rules(data), data['items'], data['members']
    rows, by_item, by_member = [], defaultdict(list), defaultdict(list)
    def booking(m, i, a, z, on, status='reserved', back=None, damage=0, note=''):
        return {'id': '', 'member': m, 'item': i, 'from': str(a), 'to': str(z), 'booked_on': str(on), 'status': status, 'returned_on': str(back) if back else None, 'damage_cents': damage, 'damage_note': note}
    def add(b, expected=()):
        """The order in which valid bookings are accepted does not matter: no day is ever over the limits when all of them are in."""
        errors = rules.check(b, by_item[b['item']], by_member[b['member']])
        if errors != sorted(expected): return False
        rows.append((b, errors))
        if not errors and b['status'] != 'cancelled':
            by_item[b['item']].append(b); by_member[b['member']].append(b)
        return True
    def ordinary(days, wanted=None):
        """One valid booking that begins on one of these days; wanted(branch, first day, longest loan) gives (last day, status, returned on)."""
        for _ in range(100000):
            i, m, a = rng.choice(items[:180]), rng.choice(members[:130]), rng.choice(days)
            longest = rules.categories[i['category']]['max_days']
            lead = max(0, (a - TODAY).days)
            on = a - rng.randint(lead, min(90, lead + rng.choice((3, 14, 45)))) * DAY
            damage, note = 0, ''
            if wanted:
                z, status, back = wanted(i['branch'], a, longest)
            else:
                z = a + rng.randrange(longest) * DAY
                status = 'cancelled' if rng.random() < .06 else 'returned' if z < TODAY else 'out' if a <= TODAY else 'reserved'
                back = z if status == 'returned' else None
                if back and rng.random() < .1:
                    for _ in range(rng.randint(1, 5)): back = rules.next_open(i['branch'], back)
                elif back and rng.random() < .12:
                    back = a + rng.randint(0, (z - a).days) * DAY
                if back and rng.random() < .06: damage, note = rng.choice((200, 450, 800, 1500)), rng.choice(DAMAGE)
            if z >= a and add(booking(m['id'], i['id'], a, z, on, status, back, damage, note)): return
        raise RuntimeError('no valid booking found')
    # what the counter has to do today comes first: the ordinary bookings then fill the space around it
    back = lambda least, most: [TODAY - n * DAY for n in range(least, most + 1)]
    for _ in range(9): ordinary([TODAY], lambda b, a, n: (a + rng.randrange(n) * DAY, 'reserved', None))                    # handed out today
    for _ in range(6): ordinary(back(1, 9), lambda b, a, n: (TODAY, 'out', None))                                          # due today
    for _ in range(4): ordinary(back(1, 9), lambda b, a, n: (TODAY, 'returned', TODAY))                                    # returned today, on time
    for _ in range(2): ordinary(back(1, 9), lambda b, a, n: (TODAY + rng.randint(1, 3) * DAY, 'returned', TODAY))          # returned today, early
    for _ in range(2): ordinary(back(6, 14), lambda b, a, n: (TODAY - rng.randint(3, 5) * DAY, 'returned', TODAY))         # returned today, late
    for _ in range(6): ordinary(back(6, 20), lambda b, a, n: (TODAY - rng.randint(1, 6) * DAY, 'out', None))               # overdue
    for _ in range(1): ordinary(back(75, 90), lambda b, a, n: (a + 2 * DAY, 'out', None))                                  # overdue for so long that the late fee reaches its limit
    span = [date(2027, 1, 1) + n * DAY for n in range(585)]
    while len(rows) < 970: ordinary(span)
    # thirty prepared bookings: the rules they break, and valid ones right at a limit
    def s(m, i, a, z, on, expected=(), **more):
        b = booking(f'M{m:03}', f'T{i:03}', a, z, on, **more)
        assert add(b, expected), (b, expected, rules.check(b, by_item[b['item']], by_member[b['member']]))
    s(131, 181, '2028-06-06', '2028-06-08', '2028-04-21')
    s(132, 181, '2028-06-08', '2028-06-09', '2028-04-28', ['AVL-01'])
    s(132, 182, '2028-06-06', '2028-06-09', '2028-05-03')
    s(139, 182, '2028-06-10', '2028-06-10', '2028-05-10', ['AVL-01'])                                                      # the day of the check
    s(139, 183, '2028-06-04', '2028-06-06', '2028-04-12', ['BKG-04'])
    s(139, 183, '2028-06-06', '2028-06-13', '2028-05-04', ['BKG-05'])
    s(139, 184, '2028-06-01', '2028-06-02', '2028-05-12', ['AVL-02'])
    s(139, 183, '2028-06-08', '2028-06-06', '2028-05-15', ['BKG-01'])
    s(139, 183, '2028-08-22', '2028-08-23', '2028-05-11', ['BKG-03'])
    s(139, 999, '2028-06-06', '2028-06-07', '2028-04-25', ['DAT-01'])
    s(999, 183, '2028-06-06', '2028-06-07', '2028-05-09', ['DAT-02'])
    s(999, 999, '2028-06-06', '2028-06-07', '2028-05-13', ['DAT-01', 'DAT-02'])
    s(137, 183, '2028-06-06', '2028-06-07', '2028-05-05', ['MEM-03'])
    s(138, 183, '2028-06-06', '2028-06-07', '2028-05-06')                                                                  # owes exactly 20 euros
    s(134, 185, '2028-06-06', '2028-06-07', '2028-04-18', ['MEM-01'])
    s(135, 185, '2028-06-06', '2028-06-07', '2028-05-02', ['MEM-02'])
    s(136, 186, '2028-06-06', '2028-06-07', '2028-05-10', ['MEM-04'])
    s(139, 185, '2028-06-06', '2028-06-07', '2028-05-14', ['STA-01'], status='lost')
    s(139, 187, '2028-06-06', '2028-06-07', '2028-04-27', ['STA-03'], status='out')
    s(139, 187, '2028-06-06', '2028-06-07', '2028-05-01', ['STA-02'], back='2028-06-07')
    s(139, 187, '2028-06-06', '2028-06-07', '2028-05-08', ['FEE-04'], damage=500)
    s(139, 187, '2028-06-06', '2028-06-07', '2028-05-12', ['FEE-04'], damage=15000, note='Frame bent, cannot be repaired')
    s(133, 188, '2028-06-06', '2028-06-08', '2028-04-20')
    s(133, 189, '2028-06-07', '2028-06-08', '2028-05-07', ['MEM-05'])
    s(140, 190, '2028-06-06', '2028-06-07', '2028-04-11')
    s(141, 190, '2028-06-06', '2028-06-07', '2028-05-13', ['AVL-02'])
    s(139, 191, '2028-06-06', '2028-06-07', '2028-06-07', ['BKG-02'])
    s(139, 192, '2028-05-25', '2028-05-26', '2028-05-04', ['BKG-04'])                                                      # closed for the staff training
    s(142, 193, '2028-05-10', '2028-05-13', '2028-05-01', status='out')
    s(143, 194, '2028-05-02', '2028-05-03', '2028-04-25', status='returned', back='2028-05-09', damage=500, note='Scratched')
    # booking numbers follow the day of booking, as the library gives them out; the prepared ones lie between the others
    rows.sort(key=lambda r: r[0]['booked_on'])
    intended = {}
    for n, (b, errors) in enumerate(rows, 1):
        b['id'] = f'B{n:04}'
        if errors: intended[b['id']] = errors
    data['bookings'] = [b for b, _ in rows]
    assert len(rows) == 1000 and rules.audit() == intended and sorted(intended) == list(intended)
    # the waiting list: 13 items with two to five members each, half of the wishes for days that are taken, and T195
    wishes = [('M137', 'T195', '2028-05-11T09:00', '2028-06-06', '2028-06-07'), ('M138', 'T195', '2028-05-12T10:00', '2028-06-06', '2028-06-07'), ('M139', 'T195', '2028-05-12T10:00', '2028-06-06', '2028-06-07')]
    ahead = defaultdict(list)
    for b, errors in rows:
        if not errors and b['status'] == 'reserved' and D(b['from']) > TODAY + 3 * DAY and int(b['item'][1:]) <= 180: ahead[b['item']].append(b)
    busy = sorted(ahead, key=lambda i: (rules.items[i]['copies'], i))[:40]                                                  # items with few copies are the ones people wait for
    queue, sizes = rng.sample(busy, 13), [5, 5, 4, 4, 4, 4, 4, 3, 3, 3, 3, 3, 2]
    for i, size in zip(queue, sizes):
        branch, longest = rules.items[i]['branch'], rules.categories[rules.items[i]['category']]['max_days']
        for m in rng.sample(members[:130], size):
            while True:
                a = D(rng.choice(ahead[i])['from']) + rng.randint(-1, 1) * DAY if rng.random() < .5 else TODAY + rng.randint(4, 60) * DAY
                if rng.random() < .06: a = TODAY - rng.randint(1, 5) * DAY                                                  # the wish is over, the entry stays
                z = a + rng.randrange(min(longest, 6)) * DAY
                if rules.open(branch, a) and rules.open(branch, z): break
            joined = date(2028, 5, 1) + rng.randrange(14) * DAY
            wishes.append((m['id'], i, f'{joined}T{rng.randint(9, 17):02}:{rng.randrange(0, 60, 5):02}', str(a), str(z)))
    data['waiting-list'] = [{'id': f'W{n:03}', 'member': m, 'item': i, 'joined_at': at, 'from': a, 'to': z, 'status': 'queued', 'offered_on': None}
                            for n, (m, i, at, a, z) in enumerate(sorted(wishes, key=lambda w: w[2]), 1)]
    rng.shuffle(data['waiting-list'])
    rng.shuffle(data['bookings'])
    first = rules.offer_candidate('T195', TODAY)
    assert next(w['member'] for w in data['waiting-list'] if w['id'] == first) == 'M138'                                     # M137 owes too much, M139 came in the same minute
    return data

def write(data, folder):
    folder.mkdir(parents=True, exist_ok=True)
    for name, rows in data.items():
        (folder / (name + '.json')).write_text('[\n' + ',\n'.join('  ' + json.dumps(r, ensure_ascii=False) for r in rows) + '\n]\n', encoding='utf-8')

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--check', action='store_true')
    key_file = ROOT / 'evaluation/key.json'
    if not ap.parse_args().check:
        data = make()
        write(data, ROOT / 'project/data')
        key_file.write_text(json.dumps(result(data), separators=(',', ':'), sort_keys=True).replace('},"', '},\n"') + '\n')
    data = load(ROOT / 'project/data')
    key, rules = result(data), Rules(data)
    by_id = {b['id']: b for b in data['bookings']}
    for i, errors in key['booking_faults'].items():
        b = by_id[i]
        print(f"{i}  {', '.join(errors):16} {b['member']} {b['item']} {b['from']} to {b['to']}, booked {b['booked_on']}, {b['status']}")
    print(f"{len(data['bookings'])} bookings, {len(key['booking_faults'])} break a rule; {len(key['late_fees_cents'])} late fees; overdue: {' '.join(key['overdue'])}")
    print('status:', dict(Counter(b['status'] for b in data['bookings'])), '| queues with a candidate:', sum(v is not None for v in key['waiting_candidates'].values()), 'of', len(key['waiting_candidates']))
    if key != json.loads(key_file.read_text()):
        print('evaluation/key.json does not fit the data'); sys.exit(1)

if __name__ == '__main__':
    main()
