CREATE TABLE IF NOT EXISTS customers (
    customer_id integer PRIMARY KEY,
    company_name text NOT NULL CHECK (btrim(company_name) <> ''),
    city text NOT NULL CHECK (btrim(city) <> '')
);

CREATE TABLE IF NOT EXISTS suppliers (
    supplier_id integer PRIMARY KEY,
    supplier_name text NOT NULL CHECK (btrim(supplier_name) <> '')
);

CREATE TABLE IF NOT EXISTS products (
    product_id integer PRIMARY KEY,
    supplier_id integer NOT NULL REFERENCES suppliers(supplier_id),
    product_name text NOT NULL CHECK (btrim(product_name) <> ''),
    price numeric(14,2) NOT NULL CHECK (price >= 0 AND price <> 'NaN')
);

-- 一個商品只能有一筆目前快照。匯入時另驗證所有商品皆有快照。
CREATE TABLE IF NOT EXISTS inventory (
    product_id integer PRIMARY KEY REFERENCES products(product_id),
    stock_quantity integer NOT NULL CHECK (stock_quantity >= 0),
    safety_stock integer NOT NULL CHECK (safety_stock >= 0),
    as_of_date date NOT NULL
);
