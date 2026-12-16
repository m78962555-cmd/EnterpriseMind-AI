SELECT p.product_id, p.product_name, s.supplier_name,
       i.stock_quantity, i.safety_stock,
       i.safety_stock - i.stock_quantity AS shortage, i.as_of_date
FROM inventory AS i
JOIN products AS p ON p.product_id = i.product_id
JOIN suppliers AS s ON s.supplier_id = p.supplier_id
WHERE i.stock_quantity < i.safety_stock
ORDER BY shortage DESC, p.product_id;
