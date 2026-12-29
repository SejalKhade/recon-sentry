"""Run the change scenarios against a real Snowflake account.

Covers an SCD Type 2 attribute change, a same-day rebuild after a data change,
adding a column to an existing snapshot table, and the zero-breaks case. Works
on a temporary copy of the project in the schema RECON_TEST, which it creates
and drops; it stops if that schema already exists. Needs SNOWFLAKE_ACCOUNT,
SNOWFLAKE_USER, SNOWFLAKE_PASSWORD and an existing RECON_SENTRY database
(scripts/check_snowflake.py creates it).

Run:  python scripts/check_snowflake_scenarios.py
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

import snowflake.connector

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "integration_tests"))
from dbt_project_copy import copy_project
from test_daily_snapshot import COLUMNS, fix_one_amount_break, remove_every_break
from test_scd2_history import set_category

os.environ["SNOWFLAKE_DATABASE"] = "RECON_SENTRY"
os.environ["SNOWFLAKE_SCHEMA"] = "RECON_TEST"
project = copy_project(Path(tempfile.mkdtemp()) / "project")
failures = []

con = snowflake.connector.connect(account=os.environ["SNOWFLAKE_ACCOUNT"], user=os.environ["SNOWFLAKE_USER"],
    password=os.environ["SNOWFLAKE_PASSWORD"], database="RECON_SENTRY", warehouse="COMPUTE_WH")
q = lambda s: con.cursor().execute(s).fetchall()
assert not q("show schemas like 'RECON_TEST' in database RECON_SENTRY"), "RECON_TEST already exists"

def build(label):
    p = subprocess.run(["dbt", "build", "--profiles-dir", ".", "--target", "snowflake", "--no-use-colors"],
                       cwd=project, capture_output=True, text=True)
    done = [l for l in p.stdout.splitlines() if "Done." in l]
    print(f"[{label}] {done[-1].split('  ', 1)[-1] if done else p.stdout[-1500:]}", flush=True)
    assert p.returncode == 0, p.stdout[-2000:]

S = "RECON_SENTRY.RECON_TEST"
breaks = lambda: q(f"select {COLUMNS} from {S}.fct_recon_breaks order by break_key")
today = lambda: q(f"select {COLUMNS} from {S}.fct_daily_break_snapshot where snapshot_date = current_date order by break_key")
older = lambda: q(f"select * from {S}.fct_daily_break_snapshot where snapshot_date < current_date order by snapshot_date, break_key")
hist = lambda: q(f"select category, valid_from, valid_to, is_current from {S}.dim_merchant_history where merchant_id = 'M001' order by valid_from")

def check(name, ok):
    if not ok:
        failures.append(name)
    print(f"  {'PASS' if ok else 'FAIL'}: {name}", flush=True)

build("baseline")
original, before = breaks(), hist()
q(f"insert into {S}.fct_daily_break_snapshot select * replace (dateadd(day, -1, snapshot_date) as snapshot_date) from {S}.fct_daily_break_snapshot")
history = older()

set_category(project / "seeds" / "merchants.csv", "M001", "bedding")
build("merchant category changed")
after = hist()
print("  M001 versions:", [(r[0], "current" if r[3] else "closed") for r in after])
check("attribute change keeps the old version", len(before) == 1 and len(after) == 2 and after[0][3] is False
      and after[0][1] == before[0][1] and after[0][2] == after[1][1] and after[1][0] == "bedding" and after[1][3] is True)

fix_one_amount_break(project)
build("one break fixed, same day")
print(f"  breaks {len(original)} -> {len(breaks())}, today's snapshot rows {len(today())}, older rows {len(older())}")
check("today replaced, older rows kept", len(breaks()) == len(original) - 1 and today() == breaks() and older() == history)

q(f"alter table {S}.fct_daily_break_snapshot drop column counted_amount_at_risk")
history = older()
build("column missing from existing snapshot table")
check("upgrade adds the column and keeps rows", today() == breaks() and len(older()) == len(history))

history = older()
remove_every_break(project)
build("all breaks removed")
print(f"  breaks {len(breaks())}, today's snapshot rows {len(today())}, older rows {len(older())}")
check("zero breaks clears today only", breaks() == [] and today() == [] and older() == history)

q("drop schema RECON_SENTRY.RECON_TEST")
print("dropped RECON_TEST;", "FAILED: " + ", ".join(failures) if failures else "all scenarios passed")
sys.exit(1 if failures else 0)
