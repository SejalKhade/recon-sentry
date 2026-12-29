# Snowflake run, 2026-12-29

Run from a temporary copy of the project, before this record was committed, with `python scripts/check_snowflake.py`. Database `RECON_SENTRY`,
schema `RECON`, warehouse `COMPUTE_WH`, dbt 1.12.5, dbt-snowflake 1.12.1.

## Results

| Check | Result |
|---|---|
| First `dbt build` | PASS=77 WARN=0 ERROR=0 SKIP=0 (59 data tests) |
| Second `dbt build` | PASS=77 WARN=0 ERROR=0 SKIP=0 |
| Row count and `HASH_AGG(*)` for 18 tables and views | identical between builds |
| Planted breaks found, matched by ID | 32 of 32 (40 detected) |
| Amount at risk, counted / summed per label | 5162.40 / 5704.73 |
| `break_aging` total / `merchant_scorecard` total | 5162.40 / 2732.20 |
| Daily snapshot rows for 2026-12-29 after both builds | 40 |
| Streamlit dashboard in Snowflake mode | loads; 40 breaks, 22 high, 5,162.40 |

These match the DuckDB figures.

## Breaks detected

| break_type | breaks | counted amount at risk |
|---|---|---|
| amount_break | 14 | 41.51 |
| coverage_exceeded | 4 | 1476.64 |
| duplicate_claim | 3 | 1177.22 |
| orphan_claim | 4 | 820.08 |
| orphan_contract | 5 | 671.72 |
| overpayment | 4 | 432.90 |
| timing_break | 6 | 542.33 |

## Change scenarios

`python scripts/check_snowflake_scenarios.py`, run on 2026-12-29 in a temporary
schema `RECON_TEST`, dropped afterwards. Each build was PASS=77, ERROR=0.

| Scenario | Result |
|---|---|
| Merchant M001 category changed | old version closed, new version current |
| One break fixed, same-day rebuild | breaks 40 to 39; today's snapshot 39 rows; 40 older rows unchanged |
| Snapshot table missing `counted_amount_at_risk` | column added, older rows kept |
| All breaks removed | 0 breaks; today's snapshot empty; older rows unchanged |

The older rows were inserted by the script with yesterday's date. The pytest
suites themselves run on DuckDB only.

## Log of the first build

```
Running with dbt=1.12.5
Registered adapter: snowflake=1.12.1
Running with dbt=1.12.5
Registered adapter: snowflake=1.12.1
Found 11 models, 59 data tests, 6 seeds, 1 snapshot, 6 sources, 565 macros
Concurrency: 4 threads (target='snowflake')
1 of 77 OK loaded seed file RECON.claims ....................................... [INSERT 29 in 2.27s]
4 of 77 OK loaded seed file RECON.merchants .................................... [INSERT 8 in 2.26s]
2 of 77 OK loaded seed file RECON.contracts .................................... [INSERT 305 in 2.29s]
3 of 77 OK loaded seed file RECON.merchant_sales ............................... [INSERT 300 in 2.30s]
7 of 77 PASS source_not_null_raw_claims_claim_id ............................... [PASS in 0.37s]
8 of 77 PASS source_not_null_raw_contracts_contract_id ......................... [PASS in 0.46s]
10 of 77 PASS source_not_null_raw_merchant_sales_sale_id ....................... [PASS in 0.16s]
9 of 77 PASS source_not_null_raw_merchant_sales_merchant_id .................... [PASS in 0.31s]
12 of 77 PASS source_not_null_raw_servicer_reimbursements_reimbursement_id ..... [PASS in 0.18s]
11 of 77 PASS source_not_null_raw_merchants_merchant_id ........................ [PASS in 0.35s]
13 of 77 PASS source_not_null_raw_servicers_servicer_id ........................ [PASS in 0.16s]
15 of 77 PASS source_unique_raw_claims_claim_id ................................ [PASS in 0.13s]
6 of 77 OK loaded seed file RECON.servicers .................................... [INSERT 4 in 1.24s]
14 of 77 PASS source_relationships_raw_merchant_sales_merchant_id__merchant_id__source_raw_merchants_  [PASS in 0.33s]
5 of 77 OK loaded seed file RECON.servicer_reimbursements ...................... [INSERT 28 in 1.37s]
16 of 77 PASS source_unique_raw_contracts_contract_id .......................... [PASS in 0.22s]
17 of 77 PASS source_unique_raw_merchant_sales_sale_id ......................... [PASS in 0.21s]
18 of 77 PASS source_unique_raw_merchants_merchant_id .......................... [PASS in 0.28s]
19 of 77 PASS source_unique_raw_servicer_reimbursements_reimbursement_id ....... [PASS in 0.25s]
20 of 77 PASS source_unique_raw_servicers_servicer_id .......................... [PASS in 0.37s]
22 of 77 OK created sql view model RECON.stg_contracts ......................... [SUCCESS 1 in 0.27s]
21 of 77 OK created sql view model RECON.stg_claims ............................ [SUCCESS 1 in 0.44s]
23 of 77 OK created sql view model RECON.stg_merchant_sales .................... [SUCCESS 1 in 0.43s]
27 of 77 PASS not_null_stg_contracts_coverage_limit ............................ [PASS in 0.27s]
26 of 77 PASS not_null_stg_contracts_contract_id ............................... [PASS in 0.28s]
25 of 77 OK created sql view model RECON.stg_servicer_reimbursements ........... [SUCCESS 1 in 0.35s]
29 of 77 PASS not_null_stg_contracts_sale_id ................................... [PASS in 0.26s]
30 of 77 PASS unique_stg_contracts_contract_id ................................. [PASS in 0.22s]
28 of 77 PASS not_null_stg_contracts_premium ................................... [PASS in 0.31s]
31 of 77 PASS not_null_stg_claims_claim_amount ................................. [PASS in 0.31s]
32 of 77 PASS not_null_stg_claims_claim_id ..................................... [PASS in 0.32s]
33 of 77 PASS not_null_stg_claims_contract_id .................................. [PASS in 0.30s]
24 of 77 OK snapshotted RECON.merchants_snapshot ............................... [SUCCESS 8 in 1.22s]
36 of 77 PASS not_null_stg_merchant_sales_premium_charged ...................... [PASS in 0.23s]
35 of 77 PASS not_null_stg_merchant_sales_merchant_id .......................... [PASS in 0.24s]
34 of 77 PASS unique_stg_claims_claim_id ....................................... [PASS in 0.36s]
37 of 77 PASS not_null_stg_merchant_sales_product_price ........................ [PASS in 0.33s]
39 of 77 PASS unique_stg_merchant_sales_sale_id ................................ [PASS in 0.23s]
40 of 77 PASS not_null_stg_servicer_reimbursements_claim_id .................... [PASS in 0.22s]
38 of 77 PASS not_null_stg_merchant_sales_sale_id .............................. [PASS in 0.40s]
41 of 77 PASS not_null_stg_servicer_reimbursements_paid_amount ................. [PASS in 0.32s]
42 of 77 PASS not_null_stg_servicer_reimbursements_reimbursement_id ............ [PASS in 0.21s]
44 of 77 PASS unique_stg_servicer_reimbursements_reimbursement_id .............. [PASS in 0.17s]
46 of 77 OK created sql view model RECON.int_contract_lifecycle ................ [SUCCESS 1 in 0.42s]
43 of 77 PASS reimbursement_never_exceeds_coverage ............................. [PASS in 0.73s]
45 of 77 OK created sql table model RECON.dim_merchant_history ................. [SUCCESS 8 in 0.84s]
47 of 77 OK created sql view model RECON.int_claim_lifecycle ................... [SUCCESS 1 in 0.40s]
50 of 77 PASS not_null_dim_merchant_history_is_current ......................... [PASS in 0.26s]
51 of 77 PASS not_null_dim_merchant_history_merchant_history_key ............... [PASS in 0.18s]
48 of 77 PASS dim_merchant_history_no_overlap .................................. [PASS in 0.35s]
49 of 77 PASS dim_merchant_history_one_current_row ............................. [PASS in 0.38s]
52 of 77 PASS not_null_dim_merchant_history_merchant_id ........................ [PASS in 0.15s]
53 of 77 PASS not_null_dim_merchant_history_valid_from ......................... [PASS in 0.31s]
54 of 77 PASS unique_dim_merchant_history_merchant_history_key ................. [PASS in 0.31s]
55 of 77 OK created sql table model RECON.fct_recon_breaks ..................... [SUCCESS 40 in 1.42s]
59 of 77 PASS not_null_fct_recon_breaks_amount_at_risk ......................... [PASS in 0.26s]
57 of 77 PASS accepted_values_fct_recon_breaks_entity_type__contract__claim__reimbursement  [PASS in 0.28s]
58 of 77 PASS accepted_values_fct_recon_breaks_severity__high__medium__low ..... [PASS in 0.33s]
56 of 77 PASS accepted_values_fct_recon_breaks_break_type__orphan_contract__timing_break__amount_break__orphan_claim__duplicate_claim__overpayment__coverage_exceeded  [PASS in 0.33s]
61 of 77 PASS not_null_fct_recon_breaks_break_type ............................. [PASS in 0.21s]
60 of 77 PASS not_null_fct_recon_breaks_break_key .............................. [PASS in 0.27s]
62 of 77 PASS not_null_fct_recon_breaks_counted_amount_at_risk ................. [PASS in 0.23s]
63 of 77 PASS not_null_fct_recon_breaks_days_open .............................. [PASS in 0.28s]
64 of 77 PASS not_null_fct_recon_breaks_entity_id .............................. [PASS in 0.16s]
66 of 77 PASS not_null_fct_recon_breaks_severity ............................... [PASS in 0.12s]
67 of 77 PASS premium_counted_once ............................................. [PASS in 0.15s]
68 of 77 PASS unique_fct_recon_breaks_break_key ................................ [PASS in 0.13s]
65 of 77 PASS not_null_fct_recon_breaks_entity_type ............................ [PASS in 0.48s]
69 of 77 OK created sql table model RECON.break_aging .......................... [SUCCESS 12 in 0.95s]
71 of 77 OK created sql table model RECON.merchant_scorecard ................... [SUCCESS 8 in 1.13s]
72 of 77 PASS report_totals_use_counted_amount ................................. [PASS in 0.36s]
70 of 77 OK created sql incremental model RECON.fct_daily_break_snapshot ....... [SUCCESS 40 in 1.60s]
73 of 77 PASS accepted_values_fct_daily_break_snapshot_break_type__orphan_contract__timing_break__amount_break__orphan_claim__duplicate_claim__overpayment__coverage_exceeded  [PASS in 0.27s]
74 of 77 PASS daily_snapshot_unique_key ........................................ [PASS in 0.29s]
75 of 77 PASS not_null_fct_daily_break_snapshot_break_key ...................... [PASS in 0.29s]
76 of 77 PASS not_null_fct_daily_break_snapshot_break_type ..................... [PASS in 0.30s]
77 of 77 PASS not_null_fct_daily_break_snapshot_snapshot_date .................. [PASS in 0.23s]
Finished running 1 incremental model, 6 seeds, 1 snapshot, 4 table models, 59 data tests, 6 view models in 0 hours 0 minutes and 14.69 seconds (14.69s).
Completed successfully
Done. PASS=77 WARN=0 ERROR=0 SKIP=0 NO-OP=0 REUSED=0 TOTAL=77
Running with dbt=1.12.5
Registered adapter: snowflake=1.12.1
Found 11 models, 59 data tests, 6 seeds, 1 snapshot, 1 sql operation, 6 sources, 565 macros
Concurrency: 4 threads (target='snowflake')
```

## Earlier record

2026-11-19: PASS=64 (10 models, 48 data tests), before the work on this branch.
