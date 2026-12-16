-- 將在職條件放在 JOIN 內，保留沒有在職員工的部門。
SELECT d.department_name, COUNT(e.employee_id) AS active_count
FROM departments AS d
LEFT JOIN employees AS e
  ON e.department_id = d.department_id AND e.status = '在職'
GROUP BY d.department_id, d.department_name
ORDER BY d.department_id;
