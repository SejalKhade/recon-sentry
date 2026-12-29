"""A same-day rebuild after a data change must replace today's snapshot rows only.

Run:  pytest integration_tests -q -s
"""

from __future__ import annotations

import csv
from datetime import date

import duckdb
import pytest

from dbt_project_copy import copy_project, dbt_build

COLUMNS = "break_key, break_type, entity_id, amount_at_risk, counted_amount_at_risk"


def query(db_path, sql, read_only=True):
    con = duckdb.connect(str(db_path), read_only=read_only)
    try:
        return con.execute(sql).fetchall()
    finally:
        con.close()


def current_breaks(db):
    return query(db, f"select {COLUMNS} from main.fct_recon_breaks order by break_key")


def todays_rows(db):
    return query(db, f"select {COLUMNS} from main.fct_daily_break_snapshot "
                     "where snapshot_date = current_date order by break_key")


def older_rows(db):
    return query(db, "select * from main.fct_daily_break_snapshot "
                     "where snapshot_date < current_date order by snapshot_date, break_key")


def read_seed(project, name):
    with (project / "seeds" / f"{name}.csv").open(newline="") as f:
        return list(csv.DictReader(f))


def write_seed(project, name, rows):
    with (project / "seeds" / f"{name}.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def fix_one_amount_break(project):
    sales = read_seed(project, "merchant_sales")
    for row in sales:
        if row["remittance_date"] and row["remittance_amount"] != row["premium_charged"]:
            row["remittance_amount"] = row["premium_charged"]
            break
    else:
        raise AssertionError("no amount break found to fix")
    write_seed(project, "merchant_sales", sales)


def remove_every_break(project):
    sales = read_seed(project, "merchant_sales")
    for row in sales:
        row["remittance_amount"] = row["premium_charged"]
        row["remittance_date"] = row["remittance_date"] or row["sale_date"]
    contracts = read_seed(project, "contracts")
    sale_ids = {s["sale_id"] for s in sales}
    contracts = [c for c in contracts if c["sale_id"] in sale_ids]
    limits = {c["contract_id"]: float(c["coverage_limit"]) for c in contracts}

    claims = read_seed(project, "claims")
    claim = next(c for c in claims
                 if c["contract_id"] in limits and float(c["claim_amount"]) <= limits[c["contract_id"]])
    payment = next(r for r in read_seed(project, "servicer_reimbursements")
                   if r["claim_id"] == claim["claim_id"])
    payment["paid_amount"] = claim["claim_amount"]

    write_seed(project, "merchant_sales", sales)
    write_seed(project, "contracts", contracts)
    write_seed(project, "claims", [claim])
    write_seed(project, "servicer_reimbursements", [payment])


def test_same_day_rebuild_replaces_today_and_keeps_history(tmp_path):
    project = copy_project(tmp_path / "project")
    db = project / "recon_sentry.duckdb"
    started = date.today()

    dbt_build(project)
    original = current_breaks(db)
    query(db, "insert into main.fct_daily_break_snapshot "
              "select * replace (snapshot_date - 1 as snapshot_date) "
              "from main.fct_daily_break_snapshot", read_only=False)
    history = older_rows(db)
    assert len(history) == len(original) > 0

    fix_one_amount_break(project)
    dbt_build(project)
    after_fix = current_breaks(db)
    snapshot_after_fix = todays_rows(db)

    remove_every_break(project)
    dbt_build(project)
    after_clean = current_breaks(db)
    snapshot_after_clean = todays_rows(db)

    if date.today() != started:
        pytest.skip("date changed during the test")

    print(f"\nbreaks / today's snapshot rows: first build {len(original)}, "
          f"after fixing one {len(after_fix)} / {len(snapshot_after_fix)}, "
          f"after removing all {len(after_clean)} / {len(snapshot_after_clean)}; "
          f"older rows kept {len(older_rows(db))} of {len(history)}")

    assert len(after_fix) == len(original) - 1
    assert snapshot_after_fix == after_fix
    assert after_clean == [] and snapshot_after_clean == []
    assert older_rows(db) == history


def test_build_upgrades_a_snapshot_table_without_the_new_column(tmp_path):
    """An existing database must survive the added column; a fresh build cannot show this."""
    project = copy_project(tmp_path / "project")
    db = project / "recon_sentry.duckdb"

    dbt_build(project)
    query(db, "alter table main.fct_daily_break_snapshot drop column counted_amount_at_risk",
          read_only=False)
    dbt_build(project)

    assert todays_rows(db) == current_breaks(db)
