"""Every planted break must be detected for the specific record it was planted on.

The dashboard compares counts per type; this compares IDs.
Run:  pytest integration_tests -q -s
"""

from __future__ import annotations

import json
from collections import Counter

import duckdb

from dbt_project_copy import copy_project, dbt_build


def test_every_planted_break_is_detected_by_id(tmp_path):
    project = copy_project(tmp_path / "project")
    dbt_build(project)
    con = duckdb.connect(str(project / "recon_sentry.duckdb"), read_only=True)
    try:
        detected = set(con.execute("select break_type, entity_id from main.fct_recon_breaks").fetchall())
        contract_for_sale = dict(con.execute("select sale_id, contract_id from main.stg_contracts").fetchall())
    finally:
        con.close()

    planted = json.loads((project / "planted_breaks.json").read_text())
    expected = {
        (p["break_type"],
         p.get("contract_id") or p.get("claim_id") or p.get("reimbursement_id")
         or contract_for_sale[p["sale_id"]])
        for p in planted
    }
    found, extra = Counter(t for t, _ in expected & detected), Counter(t for t, _ in detected - expected)
    print(f"\nplanted {len(planted)}, found {len(expected & detected)}, "
          f"detected {len(detected)}")
    for break_type in sorted(found | extra):
        print(f"  {break_type:<20} planted found {found[break_type]:>2}   extra {extra[break_type]:>2}")

    assert len(expected) == len(planted)
    assert expected <= detected
