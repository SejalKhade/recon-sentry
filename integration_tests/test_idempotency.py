"""Running `dbt build` twice on the same inputs must leave identical data.

For every table and view, compares row count and a SHA-256 over all rows.
Rows are sorted before hashing, so physical row order does not matter.
Run:  pytest integration_tests -q -s
"""

from __future__ import annotations

import hashlib
from datetime import date

import duckdb
import pytest

from dbt_project_copy import ROOT, copy_project, dbt_build, generate_data


def fingerprint(db_path) -> dict[str, tuple[int, str]]:
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        relations = con.execute(
            "select table_schema, table_name from information_schema.tables order by 1, 2"
        ).fetchall()
        result = {}
        for schema, name in relations:
            cursor = con.execute(f'select * from "{schema}"."{name}"')
            columns = [d[0] for d in cursor.description]
            rows = sorted(repr(r) for r in cursor.fetchall())
            digest = hashlib.sha256("\n".join([repr(columns), *rows]).encode()).hexdigest()
            result[f"{schema}.{name}"] = (len(rows), digest)
        return result
    finally:
        con.close()


def test_second_build_changes_nothing(tmp_path):
    project = copy_project(tmp_path / "project")
    db = project / "recon_sentry.duckdb"
    started = date.today()

    dbt_build(project)
    first = fingerprint(db)
    dbt_build(project)
    second = fingerprint(db)

    if date.today() != started:
        pytest.skip("date changed between builds; the daily snapshot is expected to append")

    print(f"\n{'relation':<40}{'rows 1':>8}{'rows 2':>8}  checksum 1    checksum 2")
    for name in sorted(first):
        (n1, h1), (n2, h2) = first[name], second.get(name, (0, ""))
        print(f"{name:<40}{n1:>8}{n2:>8}  {h1[:12]}  {h2[:12]}")

    assert first["main.fct_recon_breaks"][0] > 0
    assert first["main.fct_daily_break_snapshot"][0] > 0
    assert first == second


def data_files(project) -> dict[str, bytes]:
    """Generator outputs, with line endings normalized across platforms."""
    paths = [*sorted((project / "seeds").glob("*.csv")), project / "planted_breaks.json"]
    return {p.name: p.read_bytes().replace(b"\r\n", b"\n") for p in paths}


def test_regenerate_and_rebuild_changes_nothing(tmp_path):
    project = copy_project(tmp_path / "project")
    db = project / "recon_sentry.duckdb"
    started = date.today()

    generate_data(project)
    first_files = data_files(project)
    assert first_files == data_files(ROOT), "committed seeds differ from generator output"
    dbt_build(project)
    first = fingerprint(db)

    generate_data(project)
    second_files = data_files(project)
    dbt_build(project)
    second = fingerprint(db)

    if date.today() != started:
        pytest.skip("date changed between builds; the daily snapshot is expected to append")

    print(f"\n{'generated file':<32}sha256 run 1  sha256 run 2")
    for name in first_files:
        h1 = hashlib.sha256(first_files[name]).hexdigest()[:12]
        h2 = hashlib.sha256(second_files[name]).hexdigest()[:12]
        print(f"{name:<32}{h1}  {h2}")

    assert first_files == second_files
    assert first == second
