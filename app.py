"""
Recon Sentry - Streamlit audit dashboard.

Supports two backends:
  - DuckDB  (local): reads from recon_sentry.duckdb produced by `dbt run`
  - Snowflake (live): reads from RECON_SENTRY.RECON via env vars
        SNOWFLAKE_ACCOUNT, SNOWFLAKE_USER, SNOWFLAKE_PASSWORD

Run: streamlit run app.py
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import duckdb
import pandas as pd
import streamlit as st

ROOT = Path(__file__).parent
DB = ROOT / "recon_sentry.duckdb"
PLANTED = ROOT / "planted_breaks.json"


# ------------------------------------------------------------------
# Page config
# ------------------------------------------------------------------

st.set_page_config(
    page_title="Recon Sentry",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    :root {
        --ink: #14161a;
        --ink-soft: #4a4f57;
        --line: #d9dbe0;
        --bg-panel: #f7f8fa;
        --accent: #1f3a68;
    }
    html, body, [class*="css"] {
        font-family: "Inter", "Helvetica Neue", Arial, sans-serif;
        color: var(--ink);
    }
    h1 { font-weight: 600; font-size: 1.9rem; letter-spacing: -0.01em; }
    h2 { font-weight: 600; font-size: 1.25rem; margin-top: 1.2rem; }
    h3 { font-weight: 600; font-size: 1.05rem; color: var(--ink-soft); }
    .metric-card {
        border: 1px solid var(--line);
        border-radius: 6px;
        padding: 14px 16px;
        background: var(--bg-panel);
    }
    .metric-label { font-size: 0.78rem; color: var(--ink-soft); text-transform: uppercase; letter-spacing: 0.06em; }
    .metric-value { font-size: 1.4rem; font-weight: 600; color: var(--ink); margin-top: 4px; }
    .source-badge {
        display: inline-block;
        font-size: 0.72rem;
        font-weight: 600;
        letter-spacing: 0.05em;
        padding: 2px 8px;
        border-radius: 4px;
        margin-left: 8px;
        vertical-align: middle;
    }
    .badge-snowflake { background: #29b5e8; color: #fff; }
    .badge-duckdb    { background: #f5c842; color: #14161a; }
    </style>
    """,
    unsafe_allow_html=True,
)


# ------------------------------------------------------------------
# Sidebar — data source selector
# ------------------------------------------------------------------

with st.sidebar:
    st.markdown("### Data source")
    backend = st.radio(
        "Connect to",
        ["DuckDB (local)", "Snowflake (live)"],
        index=0,
    )
    use_snowflake = backend == "Snowflake (live)"

    if use_snowflake:
        st.markdown("**Credentials** — read from env vars:")
        st.code(
            "SNOWFLAKE_ACCOUNT\nSNOWFLAKE_USER\nSNOWFLAKE_PASSWORD",
            language="bash",
        )
        sf_account  = os.environ.get("SNOWFLAKE_ACCOUNT", "")
        sf_user     = os.environ.get("SNOWFLAKE_USER", "")
        sf_password = os.environ.get("SNOWFLAKE_PASSWORD", "")
        if not all([sf_account, sf_user, sf_password]):
            st.warning("Set the three env vars above, then restart the app.")


# ------------------------------------------------------------------
# Connection helpers
# ------------------------------------------------------------------

@st.cache_resource
def get_duckdb_conn():
    if not DB.exists():
        st.error(
            "recon_sentry.duckdb not found. Run these first:\n\n"
            "  python data_generator.py\n"
            "  dbt build --profiles-dir .\n"
        )
        st.stop()
    return duckdb.connect(str(DB), read_only=True)


@st.cache_resource
def get_snowflake_conn():
    import snowflake.connector
    return snowflake.connector.connect(
        account=os.environ["SNOWFLAKE_ACCOUNT"],
        user=os.environ["SNOWFLAKE_USER"],
        password=os.environ["SNOWFLAKE_PASSWORD"],
        database="RECON_SENTRY",
        schema="RECON",
        warehouse="COMPUTE_WH",
    )


def q(sql: str) -> pd.DataFrame:
    if use_snowflake:
        cur = get_snowflake_conn().cursor()
        cur.execute(sql)
        cols = [d[0].lower() for d in cur.description]
        return pd.DataFrame(cur.fetchall(), columns=cols)
    else:
        return get_duckdb_conn().execute(sql).df()


def tbl(name: str) -> str:
    """Return fully-qualified table name for the active backend."""
    if use_snowflake:
        return f"RECON_SENTRY.RECON.{name}"
    # DuckDB: dbt writes marts/analytics models into those schemas
    if name in ("fct_recon_breaks", "fct_daily_break_snapshot"):
        return f"marts.{name}"
    return f"analytics.{name}"


# ------------------------------------------------------------------
# Header
# ------------------------------------------------------------------

badge_cls  = "badge-snowflake" if use_snowflake else "badge-duckdb"
badge_text = "Snowflake" if use_snowflake else "DuckDB"

st.markdown(
    f"# Recon Sentry"
    f"<span class='source-badge {badge_cls}'>{badge_text}</span>",
    unsafe_allow_html=True,
)
st.markdown(
    "Reconciliation audit dashboard for the platform's claim reimbursement and "
    "contract sales flows. Every metric is derived from a SQL query shown alongside it."
)

with st.expander("About this project"):
    st.markdown(
        "- **Warehouse:** DuckDB locally · Snowflake in production (toggle in sidebar)\n"
        "- **Transformation:** dbt medallion pipeline — staging → intermediate → marts → analytics\n"
        "- **Data quality:** 48 dbt tests including a singular business-invariant test\n"
        "- **Orchestration:** Prefect flow with retries\n"
        "- Synthetic dataset with 32 planted break patterns used for ground-truth validation"
    )


# ------------------------------------------------------------------
# 1. Reconciliation health
# ------------------------------------------------------------------

st.markdown("## 1. Reconciliation health")

kpi_sql = f"""
select
    count(*)                                                    as total_breaks,
    count(case when severity = 'high' then 1 end)               as high_severity,
    round(sum(amount_at_risk), 2)                               as total_amount_at_risk,
    round(avg(days_open), 1)                                    as avg_days_open
from {tbl('fct_recon_breaks')}
"""
kpi = q(kpi_sql).iloc[0]

cols = st.columns(4)
for col, label, value in zip(
    cols,
    ["Total breaks", "High severity", "Amount at risk (USD)", "Average days open"],
    [int(kpi.total_breaks), int(kpi.high_severity), f"${float(kpi.total_amount_at_risk):,.2f}", kpi.avg_days_open],
):
    col.markdown(
        f"<div class='metric-card'><div class='metric-label'>{label}</div>"
        f"<div class='metric-value'>{value}</div></div>",
        unsafe_allow_html=True,
    )

with st.expander("View SQL"):
    st.code(kpi_sql, language="sql")


# ------------------------------------------------------------------
# 2. Break aging
# ------------------------------------------------------------------

st.markdown("## 2. Break aging by category")
st.caption("How stale is each type of break. Rows at the top are the ones the operations lead would triage first.")

aging_sql = f"select * from {tbl('break_aging')} order by severity, break_type, aging_bucket"
aging_df = q(aging_sql)
st.dataframe(aging_df, use_container_width=True, hide_index=True)

with st.expander("View SQL"):
    st.code(aging_sql, language="sql")


# ------------------------------------------------------------------
# 3. Merchant scorecard
# ------------------------------------------------------------------

st.markdown("## 3. Merchant scorecard")
st.caption("Which merchants are generating the most reconciliation friction, and how much money is exposed.")

scorecard_sql = f"select * from {tbl('merchant_scorecard')}"
scorecard_df = q(scorecard_sql)
st.dataframe(scorecard_df, use_container_width=True, hide_index=True)

with st.expander("View SQL"):
    st.code(scorecard_sql, language="sql")


# ------------------------------------------------------------------
# 4. Break drilldown
# ------------------------------------------------------------------

st.markdown("## 4. Break drilldown")
st.caption("The full list of open breaks. Filter by type or severity to triage.")

break_types = q(f"select distinct break_type from {tbl('fct_recon_breaks')} order by 1").break_type.tolist()
sev         = q(f"select distinct severity from {tbl('fct_recon_breaks')} order by 1").severity.tolist()

c1, c2 = st.columns(2)
selected_types = c1.multiselect("Break type", break_types, default=break_types)
selected_sev   = c2.multiselect("Severity", sev, default=sev)

if selected_types and selected_sev:
    where_types = "'" + "','".join(selected_types) + "'"
    where_sev   = "'" + "','".join(selected_sev) + "'"
    drill_sql = f"""
select
    break_type,
    severity,
    entity_type,
    entity_id,
    coalesce(merchant_id, servicer_id) as counterparty,
    opened_at,
    days_open,
    amount_at_risk,
    description
from {tbl('fct_recon_breaks')}
where break_type in ({where_types})
  and severity in ({where_sev})
order by severity, days_open desc
"""
    st.dataframe(q(drill_sql), use_container_width=True, hide_index=True)
    with st.expander("View SQL"):
        st.code(drill_sql, language="sql")


# ------------------------------------------------------------------
# 5. Ground-truth validation
# ------------------------------------------------------------------

st.markdown("## 5. Ground-truth validation")
st.caption(
    "Compares planted break patterns (known ground truth) against what the dbt pipeline detected."
)

if PLANTED.exists():
    planted = json.loads(PLANTED.read_text())
    planted_df     = pd.DataFrame(planted)
    planted_counts = planted_df.groupby("break_type").size().reset_index(name="planted")

    detected_sql = f"select break_type, count(*) as detected from {tbl('fct_recon_breaks')} group by 1"
    detected_df  = q(detected_sql)

    comparison = planted_counts.merge(detected_df, on="break_type", how="outer").fillna(0)
    comparison["planted"]    = comparison["planted"].astype(int)
    comparison["detected"]   = comparison["detected"].astype(int)
    comparison["catch_rate"] = comparison.apply(
        lambda r: f"{(r.detected / r.planted * 100):.0f}%" if r.planted else "N/A",
        axis=1,
    )
    st.dataframe(comparison, use_container_width=True, hide_index=True)
    st.caption(
        "Detected > planted is normal for timing_break — the pipeline flags natural cases "
        "beyond the intentional plants. Detected < planted is the signal to investigate."
    )
else:
    st.info("planted_breaks.json not found — run `python data_generator.py` first.")


st.markdown("---")
st.caption(
    "Recon Sentry · dbt + Snowflake + DuckDB + Prefect · "
    "Switch backends in the sidebar · Every SQL query is auditable."
)
