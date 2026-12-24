# Put this file in the kit folder and run: python access_review.py
import csv
from datetime import datetime, date, timedelta
from pathlib import Path

BASE = Path(__file__).parent
REVIEW = date(2026, 11, 30)

if not (BASE / "hr").is_dir() or not (BASE / "exports").is_dir():
    raise SystemExit("hr / exports folder illa. Zip-a Extract All panni, task-2 folder-ulla irundhu run pannunga.")


def load(path):
    with open(BASE / path, newline="", encoding="utf-8-sig") as f:
        return [{k: (v or "").strip() for k, v in r.items()} for r in csv.DictReader(f)]


def day(text):
    for fmt in ("%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            pass


def mail(e):
    return e.lower().replace("@ghatpathcoaches.", "@ghatpath.")


# current HR row = latest join_date (handles rehired people)
current = {}
for r in load("hr/hr_roster.csv"):
    k = r["employee_id"]
    if k not in current or day(r["join_date"]) > day(current[k]["join_date"]):
        current[k] = r

# person id -> (name, last allowed day)
gone = {k: (r["full_name"], day(r["exit_date"])) for k, r in current.items()
        if r["status"] == "Left" and day(r["exit_date"]) and day(r["exit_date"]) <= REVIEW}
contractors = load("hr/contractors.csv")
gone.update({c["contractor_id"]: (c["full_name"], day(c["access_end"]))
             for c in contractors if day(c["access_end"]) < REVIEW})

directory = load("exports/directory_accounts.csv")
work = {mail(c["work_email"]): c["contractor_id"] for c in contractors}
by_user, by_mail = {}, {}
for a in directory:
    pid = a["employee_id"] or work.get(mail(a["email"]), "")
    by_user[a["username"].lower()] = pid
    by_mail[mail(a["email"])] = pid


def ist(utc):
    return datetime.strptime(utc, "%Y-%m-%dT%H:%M:%SZ") + timedelta(hours=5, minutes=30)


rows, late = [], {}


def check(system, account, pid, enabled, times):
    if pid not in gone:
        return
    name, end = gone[pid]
    after = [t for t in times if t.date() > end]
    if after:
        late.setdefault(name, []).extend(f"{system} {t:%d %b %H:%M} IST" for t in after)
    if enabled:
        rows.append((name, system, account, end, bool(after)))


for a in directory:
    check("Directory", a["username"], by_user[a["username"].lower()], a["enabled"] == "TRUE",
          [ist(a["last_logon_utc"])] if a["last_logon_utc"] else [])

sessions = load("exports/vpn_sessions.csv")
for a in load("exports/vpn_accounts.csv"):
    u = a["username"].lower()
    check("VPN", a["username"], by_user.get(u, ""), a["enabled"] == "yes",
          [ist(s["start_utc"]) for s in sessions if s["username"].lower() == u])

for a in load("exports/booking_console_users.csv"):
    e = mail(a["login_email"])
    last = a["last_login_ist"]
    check("Booking Console", a["login_email"], by_mail.get(e) or work.get(e, ""),
          a["status"] in ("Active", "Locked"),
          [datetime.strptime(last, "%d/%m/%Y %H:%M")] if last else [])

for a in load("exports/finance_users.csv"):
    code = a["user_code"]
    last = a["last_login"].replace(" UTC", "")
    times = [datetime.strptime(last, "%Y-%m-%d %H:%M:%S") + timedelta(hours=5, minutes=30)] if last else []
    check("Finance", code, code[:3] + "-" + code[3:], a["active"] == "Y", times)

rows.sort(key=lambda r: (r[0] not in late, r[0], r[1]))

out = ["# Task 2: Quarterly User Access Review", "", f"Review date: {REVIEW:%d %B %Y}", "",
       "| Person | System (account) | Problem | What to do |", "|---|---|---|---|"]
for name, system, account, end, after in rows:
    problem = f"Access ended {end:%d %b %Y}, account still enabled"
    if name in late:
        action = "Today: disable all accounts, escalate to the security lead, keep logs, do not contact the person"
    else:
        action = "Disable within 1 working day"
        if name in {c["full_name"] for c in contractors}:
            action += " and tell the sponsor"
    out.append(f"| {name} | {system} ({account}) | {problem} | {action} |")

out += ["", "## Activity after access ended", ""]
out += [f"- {n}: {', '.join(t)}" for n, t in late.items()]
out += ["", "## Message to the IT team", "",
        "Hi team,", "",
        f"I finished the quarterly access review. {len({r[0] for r in rows})} people who have left, or whose contract has ended, still have {len(rows)} enabled accounts.", "",
        "The most urgent is Aarti Deshpande. Her last day was 14 November, but her VPN account was used after that, and her directory account shows a logon too. This could be a security incident, so please disable all her accounts today and keep the logs. Please do not contact her.", "",
        "Ashwini Ghorpade's Booking Console account was also used after her last day, so please treat it the same way.", "",
        "The other accounts should be disabled within 1 working day. Thank you for your help!"]

text = "\n".join(out) + "\n"
(BASE / "TASK-2.md").write_text(text, encoding="utf-8")
print(text)
