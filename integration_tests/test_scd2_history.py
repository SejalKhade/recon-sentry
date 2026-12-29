"""Change a merchant attribute between two builds and check that history is kept.

Run:  pytest integration_tests -q -s
"""

from __future__ import annotations

import csv

import duckdb

from dbt_project_copy import copy_project, dbt_build

MERCHANT = "M001"
NEW_CATEGORY = "bedding"


def history(db_path, merchant_id):
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        return con.execute(
            "select category, valid_from, valid_to, is_current from main.dim_merchant_history "
            "where merchant_id = ? order by valid_from",
            [merchant_id],
        ).fetchall()
    finally:
        con.close()


def total_rows(db_path):
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        return con.execute("select count(*) from main.dim_merchant_history").fetchone()[0]
    finally:
        con.close()


def set_category(seed_path, merchant_id, category):
    with seed_path.open(newline="") as f:
        rows = list(csv.DictReader(f))
    for row in rows:
        if row["merchant_id"] == merchant_id:
            row["category"] = category
    with seed_path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def test_attribute_change_keeps_old_version(tmp_path):
    project = copy_project(tmp_path / "project")
    db = project / "recon_sentry.duckdb"

    dbt_build(project)
    before = history(db, MERCHANT)
    merchants = total_rows(db)
    assert len(before) == 1 and before[0][3] is True
    old_category = before[0][0]
    assert old_category != NEW_CATEGORY

    set_category(project / "seeds" / "merchants.csv", MERCHANT, NEW_CATEGORY)
    dbt_build(project)
    after = history(db, MERCHANT)
    print(f"\nbefore change: {before}\nafter change:  {after}")

    assert len(after) == 2
    old, new = after
    assert (old[0], old[3]) == (old_category, False)
    assert (new[0], new[2], new[3]) == (NEW_CATEGORY, None, True)
    assert old[1] == before[0][1], "original valid_from must be preserved"
    assert old[2] == new[1], "old version must close exactly when the new one opens"
    assert total_rows(db) == merchants + 1, "other merchants must not gain versions"

    dbt_build(project)
    assert history(db, MERCHANT) == after, "an unchanged source must not add a version"
