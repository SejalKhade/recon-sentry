-- No two versions of one merchant are valid at the same time.

select
    a.merchant_id,
    a.valid_from,
    b.valid_from as overlapping_valid_from
from {{ ref('dim_merchant_history') }} a
join {{ ref('dim_merchant_history') }} b
    on a.merchant_id = b.merchant_id
    and a.merchant_history_key <> b.merchant_history_key
    and a.valid_from >= b.valid_from
    and a.valid_from < coalesce(b.valid_to, cast('9999-12-31' as timestamp))
