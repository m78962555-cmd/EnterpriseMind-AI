-- 建立全新的報表空間，若名稱已被使用則整筆交易回滾。
CREATE ROLE em_report_reader LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;
ALTER ROLE em_report_reader SET default_transaction_read_only = on;
ALTER ROLE em_report_reader SET statement_timeout = '3s';
GRANT CONNECT ON DATABASE enterprise_ai TO em_report_reader;
SET LOCAL ROLE enterprise_app;
CREATE SCHEMA em_reports;
CREATE VIEW em_reports.headcount AS
SELECT d.department_id, d.department_name, count(e.employee_id) AS active_count
FROM public.departments d LEFT JOIN public.employees e
ON d.department_id=e.department_id AND e.status='在職'
GROUP BY d.department_id,d.department_name;

CREATE VIEW em_reports.low_stock AS
SELECT product_id, product_name, stock_quantity, safety_stock,
       safety_stock-stock_quantity AS shortage, as_of_date
FROM public.inventory JOIN public.products USING(product_id)
WHERE stock_quantity < safety_stock;

CREATE VIEW em_reports.products AS
SELECT product_id, product_name, sum(quantity*i.unit_price) AS revenue
FROM public.orders o JOIN public.order_items i USING(order_id)
JOIN public.products USING(product_id)
WHERE o.status='已完成'
GROUP BY product_id,product_name;

CREATE VIEW em_reports.daily AS
SELECT o.order_date, sum(i.quantity*i.unit_price) AS revenue
FROM public.orders o JOIN public.order_items i USING(order_id)
WHERE o.status='已完成' GROUP BY o.order_date;

GRANT USAGE ON SCHEMA em_reports TO em_report_reader;
GRANT SELECT ON em_reports.headcount, em_reports.low_stock,
    em_reports.products, em_reports.daily TO em_report_reader;
