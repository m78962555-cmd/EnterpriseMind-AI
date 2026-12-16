-- 一張訂單有多筆明細，訂單數須去重。
SELECT date_trunc('month', o.order_date)::date AS month_start,
       count(DISTINCT o.order_id) AS order_count,
       sum(i.quantity * i.unit_price) AS revenue
FROM orders o JOIN order_items i USING (order_id)
WHERE o.status = '已完成'
GROUP BY 1 ORDER BY 1;
