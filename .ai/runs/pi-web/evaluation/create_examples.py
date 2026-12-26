"""Writes project/examples/worked-scenarios.json, which the agent reads: a small library of its own, so it gives nothing away about the data."""
import json
from pathlib import Path

OUT=Path(__file__).resolve().parents[1]/"project/examples/worked-scenarios.json"
def member(mid,tier="basic",until="2029-01-01",suspended=None,q=None):
    return {"id":mid,"tier":tier,"valid_from":"2026-01-01","valid_until":until,
            "suspended_from":suspended,"qualifications":q or {},"name":mid,"home_branch":"X1"}
def item(i,cat="plain",branch="X1",copies=1,fee=125,value=1001):
    return {"id":i,"category":cat,"branch":branch,"copies":copies,"fee_cents":fee,"value_cents":value,
            "name_en":i,"name_de":i,"description_en":"","description_de":""}
def branch(i,days):
    return {"id":i,"open_weekdays":days,"name_en":i,"name_de":i,"hours":"09:00–18:00"}
def cat(i,max_days,check=False,q=None):
    return {"id":i,"max_days":max_days,"check_after_return":check,"qualification":q,"name_en":i,"name_de":i}
data={
    "branches":[branch("X1",[2,3,4,5,6]),branch("X2",[1,2,3,4,5]),branch("X3",[3,4,5,6,7])],
    "closures":[{"branch":"X1","date":"2028-05-25","reason_en":"Training","reason_de":"Schulung"}],
    "categories":[cat("plain",5),cat("inspect",7,True),cat("restricted",3,True,"training")],
    "items":[item("A"),item("B","inspect"),item("C","restricted"),item("D",copies=2),item("E",branch="X2",fee=80),item("F",branch="X3",fee=375)],
    "members":[member("basic"),member("plus","plus"),member("temp","temporary"),member("debt"),member("exact"),
               member("qualified",q={"training":"2028-06-07"}),member("expired",until="2028-06-06"),
               member("suspended",suspended="2028-06-07"),member("credit")],
    "maintenance":[{"id":"R1","item":"D","from":"2028-06-06","to":"2028-06-07","copies":1,"status":"scheduled","note":"Service"},
                   {"id":"R2","item":"E","from":"2028-06-06","to":"2028-06-07","copies":1,"status":"cancelled","note":"Cancelled"}],
    "payments":[{"id":"P1","member":"debt","date":"2028-05-01","amount_cents":2750,"kind":"charge"},
                {"id":"P2","member":"exact","date":"2028-05-01","amount_cents":2000,"kind":"charge"},
                {"id":"P3","member":"debt","date":"2028-05-16","amount_cents":-750,"kind":"payment"},
                {"id":"P4","member":"credit","date":"2028-05-01","amount_cents":-100,"kind":"payment"}],
    "bookings":[],"waiting-list":[]}
cases=[]
def case(i,op,args,expected,why):
    cases.append({"id":i,"op":op,"args":args,"expected":expected,"explanation":why})
def booking(id="Z01",member="basic",item="A",a="2028-06-06",z="2028-06-07",on=None,status="reserved",back=None,damage=0,note=""):
    return {"id":id,"member":member,"item":item,"from":a,"to":z,"booked_on":on or min(a,"2028-05-15"),"status":status,"returned_on":back,"damage_cents":damage,"damage_note":note}
for n,(b,d,v) in enumerate([("X1","2028-05-16",True),("X1","2028-05-21",False),("X1","2028-05-25",False),
                           ("X2","2028-05-25",True),("X2","2028-05-22",True),("X3","2028-05-21",True),
                           ("X3","2028-05-22",False),("X1","2028-05-20",True)],1):
    case(f"C{n:02}","open",[b,d],v,"Branch weekday and branch-specific exceptions determine opening.")
for n,(b,d,v) in enumerate([("X1","2028-05-20","2028-05-23"),("X1","2028-05-24","2028-05-26"),
                           ("X2","2028-05-19","2028-05-22"),("X3","2028-05-21","2028-05-24")],9):
    case(f"C{n:02}","next_open",[b,d],v,"Skip all closed dates strictly after the input.")
for n,(b,a,z,v) in enumerate([("X1","2028-05-20","2028-05-23",2),("X1","2028-05-24","2028-05-26",2),
                             ("X2","2028-05-24","2028-05-26",3),("X3","2028-05-20","2028-05-23",2),
                             ("X1","2028-05-16","2028-05-16",1),("X1","2028-05-17","2028-05-16",0)],13):
    case(f"C{n:02}","open_count",[b,a,z],v,"Count inclusive open civil days; reversed interval yields zero.")
for n,(m,d,v) in enumerate([("debt","2028-05-15",2750),("debt","2028-05-16",2000),("exact","2028-05-16",2000),
                           ("credit","2028-05-16",-100),("basic","2028-05-16",0)],1):
    case(f"P{n:02}","balance",[m,d],v,"Sum signed ledger entries at or before cutoff.")
for n,(b,v,why) in enumerate([
    (booking(z="2028-06-06"),130,"125 rounds half up to 130."),
    (booking(),250,"Two open days at 125."),
    (booking(member="plus",z="2028-06-06"),100,"125 × 80% = 100."),
    (booking(member="plus",item="E",z="2028-06-06"),60,"80 × 80% = 64, nearest ten is 60."),
    (booking(item="F",a="2028-06-07",z="2028-06-07"),380,"375 rounds half up to 380."),
    (booking(a="2028-05-24",z="2028-05-26"),250,"Exception closure reduces three civil days to two charged days."),
    (booking(a="2028-05-20",z="2028-05-23"),250,"Sunday and Monday are not charged."),
],1): case(f"F{n:02}","fee",[b],v,why)
for n,(b,v,why) in enumerate([
    (booking(a="2028-05-09",z="2028-05-10",status="returned",back="2028-05-10"),0,"On time."),
    (booking(a="2028-05-09",z="2028-05-10",status="returned",back="2028-05-11"),125,"One open late day."),
    (booking(member="plus",a="2028-05-09",z="2028-05-10",status="returned",back="2028-05-13"),375,"No discount on three late days."),
    (booking(a="2028-05-02",z="2028-05-03",status="returned",back="2028-05-16"),500,"Cap floor(1001/2)."),
    (booking(a="2028-05-09",z="2028-05-13",status="out"),125,"Only Tuesday is a late open day."),
    (booking(),0,"Reservation has no late charge."),
],8): case(f"F{n:02}","late_fee",[b],v,why)
# Each audit case is independent: replace bookings with these small arrays.
def audit(n,rows,expected,why):
    case(f"A{n:02}","audit",[rows],expected,why)
audit(1,[booking()],{},"Simple eligible reservation.")
audit(2,[booking(item="missing",member="unknown")],{"Z01":["DAT-01","DAT-02"]},"Both reference issues are reported.")
audit(3,[booking(a="2028-06-07",z="2028-06-06")],{"Z01":["BKG-01"]},"Reversed interval does not undergo allocation.")
audit(4,[booking(a="2028-06-04",z="2028-06-06")],{"Z01":["BKG-04"]},"Central is closed Sunday.")
audit(5,[booking(a="2028-06-06",z="2028-06-13")],{"Z01":["BKG-05"]},"More than maximum civil days.")
audit(6,[booking(a="2028-08-15",z="2028-08-15",on="2028-05-17")],{"Z01":["BKG-02"]},"Creation after today, although exactly 90 days ahead.")
audit(7,[booking(a="2028-08-15",z="2028-08-15",on="2028-05-16")],{"Z01":["BKG-03"]},"Lead time is 91 days.")
audit(8,[booking(member="debt")],{"Z01":["MEM-03"]},"Balance at creation is 2750.")
audit(9,[booking(member="debt",on="2028-05-16")],{},"Balance at creation falls to exactly 2000.")
audit(10,[booking(member="exact")],{},"Exactly 20 euros is allowed.")
audit(11,[booking(member="expired")],{"Z01":["MEM-01"]},"Membership ends before loan.")
audit(12,[booking(member="suspended")],{"Z01":["MEM-02"]},"Suspension effective on last requested day.")
audit(13,[booking(item="C")],{"Z01":["MEM-04"]},"Missing qualification.")
audit(14,[booking(member="qualified",item="C")],{},"Qualification expiration on final day is allowed.")
audit(15,[booking(member="qualified",item="C",z="2028-06-08")],{"Z01":["MEM-04"]},"Qualification expires one day before end.")
audit(16,[booking(status="out")],{"Z01":["STA-03"]},"Future out record.")
audit(17,[booking(back="2028-06-07")],{"Z01":["STA-02"]},"Nonreturned booking has a returned date.")
audit(18,[booking(a="2028-05-09",z="2028-05-10",status="returned",back="2028-05-14")],{"Z01":["STA-04"]},"Actual return on Sunday.")
audit(19,[booking(a="2028-05-09",z="2028-05-10",status="returned",back="2028-05-10",damage=1001,note="Damage")],{},"Exact replacement value allowed.")
audit(20,[booking(a="2028-05-09",z="2028-05-10",status="returned",back="2028-05-10",damage=1002,note="Damage")],{"Z01":["FEE-04"]},"Above replacement cap.")
audit(21,[booking(a="2028-05-09",z="2028-05-10",status="returned",back="2028-05-10",damage=100)],{"Z01":["FEE-04"]},"Positive damage missing note.")
audit(22,[booking("Z02",member="plus"),booking("Z01")],{"Z02":["AVL-01"]},"ID priority beats array order.")
audit(23,[booking("Z01",status="cancelled"),booking("Z02",member="plus")],{},"Cancelled row consumes no stock.")
audit(24,[booking("Z01",item="B"),booking("Z02",item="B",member="plus",a="2028-06-08",z="2028-06-08")],{"Z02":["AVL-01"]},"Inspection holds next open day.")
audit(25,[booking("Z01",item="B"),booking("Z02",item="B",member="plus",a="2028-06-09",z="2028-06-09")],{},"Free after inspection.")
audit(26,[booking("Z01",item="D"),booking("Z02",item="D",member="plus")],{"Z02":["AVL-02"]},"One of two copies unavailable for maintenance.")
audit(27,[booking("Z01",item="E")],{},"Cancelled maintenance does not occupy stock.")
audit(28,[booking("Z01",member="temp"),booking("Z02",member="temp",item="E")],{"Z02":["MEM-05"]},"Temporary membership limit across branches.")
audit(29,[booking("Z01",member="debt"),booking("Z02",member="plus")],{"Z01":["MEM-03"]},"Invalid lower ID does not occupy stock.")
audit(30,[booking("Z01",a="2028-05-09",z="2028-05-13",status="out"),booking("Z02",member="plus",a="2028-05-16",z="2028-05-16")],{"Z02":["AVL-01"]},"Overdue loan blocks through today.")
audit(31,[booking(status="lost")],{"Z01":["STA-01"]},"Unknown string status is audited.")
audit(32,[booking(a="2028-08-12",z="2028-08-12",on="2028-05-14")],{},"Exactly 90 calendar days is allowed.")
audit(33,[booking("Z01",item="D",a="2028-06-08",z="2028-06-09"),booking("Z02",member="plus",item="D",a="2028-06-08",z="2028-06-09")],{},"Two copies are usable after maintenance.")
audit(34,[booking("Z01",item="A",a="2028-06-06",z="2028-06-06"),booking("Z02",member="plus",item="A",a="2028-06-07",z="2028-06-07")],{},"No inspection required for plain categories.")
audit(35,[booking("Z01",item="A",status="cancelled"),booking("Z02",item="A")],{},"Cancelled row does not consume member or item limits.")
case("W01","offer_expiry",["A","2028-05-20"],"2028-05-24","Offer Saturday; Tuesday and Wednesday are days two and three.")
case("W02","offer_expiry",["A","2028-05-24"],"2028-05-27","Exceptional Thursday closure is skipped.")
case("W03","offer_expiry",["E","2028-05-19"],"2028-05-23","Different branch calendar.")
compact = lambda x: json.dumps(x, ensure_ascii=False)
lines = ['{', ' "as_of": "2028-05-16",',
         ' "description": "A small library of its own, with results worked out by hand. Every case starts with the fixture below; args are the arguments of the operation in their order. The bookings of an audit case are the only ones.",', ' "fixture": {']
lines.append(',\n'.join(f'  {compact(name)}: [' + (',\n'.join('\n   ' * (n == 0) + '   ' * (n > 0) + compact(r) for n, r in enumerate(rows)) + '\n  ' if rows else '') + ']' for name, rows in data.items()))
lines += [' },', ' "cases": [', ',\n'.join('  ' + compact(c) for c in cases), ' ]', '}']
OUT.write_text('\n'.join(lines) + '\n')
assert json.loads(OUT.read_text())["cases"] == json.loads(json.dumps(cases))
print(f"{len(cases)} worked scenarios written")
