-- 即使沒有缺貨，也能區分「有完整快照」與「沒有庫存資料」。
CREATE VIEW em_reports.replenishment AS
WITH snapshot AS (
    SELECT min(as_of_date) AS first_day, max(as_of_date) AS last_day
    FROM public.inventory
), shortages AS (
    SELECT i.product_id, p.product_name, s.supplier_name, i.stock_quantity,
           i.safety_stock, i.safety_stock - i.stock_quantity AS shortage, i.as_of_date
    FROM public.inventory i
    JOIN public.products p USING (product_id)
    JOIN public.suppliers s USING (supplier_id)
    WHERE i.stock_quantity < i.safety_stock
)
SELECT snapshot.*, shortages.* FROM snapshot LEFT JOIN shortages ON true;
GRANT SELECT ON em_reports.replenishment TO em_report_reader;
