-- 相同銷量並列，商品編號提供固定的顯示順序。
SELECT dense_rank() OVER (ORDER BY sum(i.quantity) DESC) AS sales_rank,
       p.product_id, p.product_name, sum(i.quantity) AS units_sold,
       sum(i.quantity * i.unit_price) AS revenue
FROM orders o JOIN order_items i USING (order_id)
JOIN products p USING (product_id)
WHERE o.status = '已完成'
GROUP BY p.product_id, p.product_name
ORDER BY sales_rank, p.product_id;
