CREATE TABLE IF NOT EXISTS orders (
    order_id integer PRIMARY KEY,
    customer_id integer NOT NULL REFERENCES customers(customer_id),
    employee_id integer NOT NULL REFERENCES employees(employee_id),
    order_date date NOT NULL,
    status text NOT NULL CHECK (status IN ('已完成','已取消','處理中'))
);

CREATE TABLE IF NOT EXISTS order_items (
    item_id integer PRIMARY KEY,
    order_id integer NOT NULL REFERENCES orders(order_id),
    product_id integer NOT NULL REFERENCES products(product_id),
    quantity integer NOT NULL CHECK (quantity > 0),
    unit_price numeric(14,2) NOT NULL CHECK (unit_price >= 0 AND unit_price <> 'NaN'),
    UNIQUE (order_id, product_id)
);
