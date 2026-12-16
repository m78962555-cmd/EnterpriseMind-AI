-- 保留尚無成交的業務部成員。
SELECT e.employee_id, e.employee_name, count(DISTINCT o.order_id) AS order_count,
       coalesce(sum(i.quantity * i.unit_price), 0) AS revenue
FROM employees e JOIN departments d USING (department_id)
LEFT JOIN orders o ON o.employee_id=e.employee_id AND o.status='已完成'
LEFT JOIN order_items i ON i.order_id=o.order_id
WHERE d.department_name='業務部'
GROUP BY e.employee_id, e.employee_name
ORDER BY revenue DESC, e.employee_id;
