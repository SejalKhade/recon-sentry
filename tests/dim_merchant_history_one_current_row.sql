-- Every merchant in the source has exactly one current version.

select
    m.merchant_id,
    count(d.merchant_history_key) as current_rows
from {{ source('raw', 'merchants') }} m
left join {{ ref('dim_merchant_history') }} d
    on m.merchant_id = d.merchant_id
    and d.is_current = true
group by m.merchant_id
having count(d.merchant_history_key) <> 1
