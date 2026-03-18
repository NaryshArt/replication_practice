CREATE TABLE customers (
    id          SERIAL PRIMARY KEY,
    name        VARCHAR(100) NOT NULL,
    email       VARCHAR(150) UNIQUE NOT NULL,
    created_at  TIMESTAMP DEFAULT NOW(),
    deleted_at  TIMESTAMP DEFAULT NULL
);

CREATE TABLE products (
    id          SERIAL PRIMARY KEY,
    name        VARCHAR(200) NOT NULL,
    category    VARCHAR(100) NOT NULL,
    price       NUMERIC(10, 2) NOT NULL,
    created_at  TIMESTAMP DEFAULT NOW(),
    deleted_at  TIMESTAMP DEFAULT NULL
);

CREATE TABLE orders (
    id           SERIAL PRIMARY KEY,
    customer_id  INT REFERENCES customers(id) ON DELETE CASCADE,
    status       VARCHAR(50) DEFAULT 'pending',
    total_amount NUMERIC(10, 2) NOT NULL DEFAULT 0,
    created_at   TIMESTAMP DEFAULT NOW(),
    updated_at   TIMESTAMP DEFAULT NOW(),
    deleted_at   TIMESTAMP DEFAULT NULL
);


CREATE TABLE order_items (
    id          SERIAL PRIMARY KEY,
    order_id    INT REFERENCES orders(id) ON DELETE CASCADE,
    product_id  INT REFERENCES products(id) ON DELETE CASCADE,
    quantity    INT NOT NULL DEFAULT 1,
    unit_price  NUMERIC(10, 2) NOT NULL,
    created_at  TIMESTAMP DEFAULT NOW()
);



CREATE INDEX idx_orders_updated     ON orders(updated_at);
CREATE INDEX idx_orders_deleted     ON orders(deleted_at);
CREATE INDEX idx_customers_created  ON customers(created_at);
CREATE INDEX idx_customers_deleted  ON customers(deleted_at);
CREATE INDEX idx_products_created   ON products(created_at);
CREATE INDEX idx_order_items_order  ON order_items(order_id);
CREATE INDEX idx_order_items_product ON order_items(product_id);



CREATE OR REPLACE FUNCTION update_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_orders_updated_at
    BEFORE UPDATE ON orders
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();



INSERT INTO customers (name, email) VALUES
    ('Иван Петров',    'ivan@example.com'),
    ('Мария Сидорова', 'maria@example.com'),
    ('Алексей Козлов', 'alexey@example.com');

INSERT INTO products (name, category, price) VALUES
    ('Ноутбук',    'Электроника',  75000.00),
    ('Мышь',       'Периферия',     1500.00),
    ('Монитор',    'Электроника',  35000.00),
    ('Клавиатура', 'Периферия',     3200.00),
    ('Наушники',   'Аудио',         8900.00),
    ('Веб-камера', 'Периферия',     4500.00),
    ('SSD 1TB',    'Комплектующие',12000.00),
    ('USB-хаб',    'Периферия',     2100.00);

INSERT INTO orders (customer_id, status, total_amount) VALUES
    (1, 'completed', 76500.00),
    (1, 'pending',    1500.00),
    (2, 'shipped',   35000.00),
    (3, 'completed', 12200.00);

INSERT INTO order_items (order_id, product_id, quantity, unit_price) VALUES
    (1, 1, 1, 75000.00),
    (1, 2, 1,  1500.00),
    (2, 2, 1,  1500.00),
    (3, 3, 1, 35000.00),
    (4, 7, 1, 12000.00),
    (4, 8, 1,  2100.00);



INSERT INTO customers (name, email, created_at)
SELECT
    'Customer_' || i,
    'user_' || i || '@shop.test',
    NOW() - (random() * INTERVAL '365 days')
FROM generate_series(4, 10000) AS s(i);

INSERT INTO products (name, category, price, created_at)
SELECT
    'Product_' || i,
    (ARRAY['Электроника','Периферия','Аудио','Комплектующие','Прочее'])[ceil(random()*5)::int],
    round((random() * 99000 + 100)::numeric, 2),
    NOW() - (random() * INTERVAL '365 days')
FROM generate_series(9, 50008) AS s(i);

INSERT INTO orders (customer_id, status, total_amount, created_at, updated_at)
SELECT
    (random() * 9999 + 1)::int,
    (ARRAY['pending','completed','shipped','cancelled'])[ceil(random()*4)::int],
    round((random() * 200000 + 100)::numeric, 2),
    NOW() - (random() * INTERVAL '300 days'),
    NOW() - (random() * INTERVAL '10 days')
FROM generate_series(1, 500000) AS s(i);


INSERT INTO order_items (order_id, product_id, quantity, unit_price)
SELECT
    o.id,
    (random() * 50007 + 1)::int,
    (random() * 4 + 1)::int,
    round((random() * 50000 + 100)::numeric, 2)
FROM orders o,
     generate_series(1, 2) AS s(i)
WHERE o.id > 4;

UPDATE customers SET deleted_at = NOW() - INTERVAL '5 days' WHERE id IN (5, 10, 15);
UPDATE orders    SET deleted_at = NOW() - INTERVAL '2 days' WHERE id IN (20, 30, 40);
