-- ============================================================
-- BlackStores AI Platform — Complete Database Schema
-- Schemas: retail, analytics
-- ============================================================

-- ======================== SCHEMAS ========================
CREATE SCHEMA IF NOT EXISTS retail;
CREATE SCHEMA IF NOT EXISTS analytics;

-- ======================== RETAIL TABLES ========================

-- Products catalog
CREATE TABLE retail.products (
    product_id      INT PRIMARY KEY IDENTITY(1,1),
    name            NVARCHAR(200) NOT NULL,
    category        NVARCHAR(100) NOT NULL,
    subcategory     NVARCHAR(100),
    unit_price      DECIMAL(10,2) NOT NULL,
    unit_of_measure NVARCHAR(20) DEFAULT 'piece',
    reorder_point   INT DEFAULT 10,
    shelf_life_days INT,
    is_active       BIT DEFAULT 1,
    created_at      DATETIME DEFAULT GETDATE()
);

-- Dark store warehouses
CREATE TABLE retail.warehouses (
    warehouse_id    INT PRIMARY KEY IDENTITY(1,1),
    name            NVARCHAR(200) NOT NULL,
    city            NVARCHAR(100) DEFAULT 'Hyderabad',
    zone            NVARCHAR(50),
    capacity_units  INT DEFAULT 5000,
    is_active       BIT DEFAULT 1,
    created_at      DATETIME DEFAULT GETDATE()
);

-- Customers
CREATE TABLE retail.customers (
    customer_id     INT PRIMARY KEY IDENTITY(1,1),
    name            NVARCHAR(200) NOT NULL,
    email           NVARCHAR(200),
    phone           NVARCHAR(15),
    zone            NVARCHAR(50),
    registered_at   DATETIME DEFAULT GETDATE(),
    is_active       BIT DEFAULT 1
);

-- Inventory per product per warehouse
CREATE TABLE retail.inventory (
    inventory_id    INT PRIMARY KEY IDENTITY(1,1),
    product_id      INT NOT NULL FOREIGN KEY REFERENCES retail.products(product_id),
    warehouse_id    INT NOT NULL FOREIGN KEY REFERENCES retail.warehouses(warehouse_id),
    current_stock   INT DEFAULT 0,
    last_updated    DATETIME DEFAULT GETDATE(),
    expiry_date     DATE,
    batch_number    NVARCHAR(50)
);

-- Orders
CREATE TABLE retail.orders (
    order_id        INT PRIMARY KEY IDENTITY(1,1),
    customer_id     INT NOT NULL FOREIGN KEY REFERENCES retail.customers(customer_id),
    warehouse_id    INT NOT NULL FOREIGN KEY REFERENCES retail.warehouses(warehouse_id),
    order_date      DATETIME DEFAULT GETDATE(),
    delivery_date   DATETIME,
    status          NVARCHAR(30) DEFAULT 'pending',
    total_amount    DECIMAL(10,2)
);

-- Order line items
CREATE TABLE retail.order_items (
    item_id         INT PRIMARY KEY IDENTITY(1,1),
    order_id        INT NOT NULL FOREIGN KEY REFERENCES retail.orders(order_id),
    product_id      INT NOT NULL FOREIGN KEY REFERENCES retail.products(product_id),
    quantity        INT NOT NULL,
    unit_price      DECIMAL(10,2) NOT NULL,
    subtotal        AS (quantity * unit_price) PERSISTED
);

-- ======================== ANALYTICS TABLES ========================

-- ML demand forecasts
CREATE TABLE analytics.demand_forecasts (
    forecast_id         INT PRIMARY KEY IDENTITY(1,1),
    product_id          INT NOT NULL FOREIGN KEY REFERENCES retail.products(product_id),
    warehouse_id        INT NOT NULL FOREIGN KEY REFERENCES retail.warehouses(warehouse_id),
    forecast_date       DATE NOT NULL,
    predicted_quantity  INT,
    lower_bound         INT,
    upper_bound         INT,
    model_version       NVARCHAR(50) DEFAULT 'v1.0',
    created_at          DATETIME DEFAULT GETDATE()
);

-- Anomaly detection logs
CREATE TABLE analytics.anomaly_logs (
    anomaly_id      INT PRIMARY KEY IDENTITY(1,1),
    product_id      INT FOREIGN KEY REFERENCES retail.products(product_id),
    warehouse_id    INT FOREIGN KEY REFERENCES retail.warehouses(warehouse_id),
    detected_at     DATETIME DEFAULT GETDATE(),
    anomaly_type    NVARCHAR(50) NOT NULL,
    severity        NVARCHAR(10) NOT NULL CHECK (severity IN ('LOW','MEDIUM','CRITICAL')),
    description     NVARCHAR(MAX),
    is_resolved     BIT DEFAULT 0
);

-- Agent conversation sessions
CREATE TABLE analytics.agent_sessions (
    session_id      INT PRIMARY KEY IDENTITY(1,1),
    user_type       NVARCHAR(20) NOT NULL CHECK (user_type IN ('customer','admin')),
    started_at      DATETIME DEFAULT GETDATE(),
    ended_at        DATETIME,
    total_messages  INT DEFAULT 0,
    escalated       BIT DEFAULT 0
);

-- ======================== INDEXES ========================
CREATE INDEX idx_inventory_product ON retail.inventory(product_id);
CREATE INDEX idx_inventory_warehouse ON retail.inventory(warehouse_id);
CREATE INDEX idx_orders_customer ON retail.orders(customer_id);
CREATE INDEX idx_orders_warehouse ON retail.orders(warehouse_id);
CREATE INDEX idx_orders_date ON retail.orders(order_date);
CREATE INDEX idx_order_items_order ON retail.order_items(order_id);
CREATE INDEX idx_forecasts_date ON analytics.demand_forecasts(forecast_date);
CREATE INDEX idx_anomaly_severity ON analytics.anomaly_logs(severity);

-- ============================================================
-- SEED DATA
-- ============================================================

-- 5 Warehouses across Hyderabad
INSERT INTO retail.warehouses (name, city, zone, capacity_units) VALUES
('DarkStore Madhapur',      'Hyderabad', 'West',    6000),
('DarkStore Kondapur',      'Hyderabad', 'West',    4500),
('DarkStore Gachibowli',    'Hyderabad', 'West',    5500),
('DarkStore Kukatpally',    'Hyderabad', 'North',   7000),
('DarkStore Secunderabad',  'Hyderabad', 'Central', 8000);

-- 20 Products across 5 categories
INSERT INTO retail.products (name, category, subcategory, unit_price, unit_of_measure, reorder_point, shelf_life_days) VALUES
-- Dairy (1-4)
('Amul Toned Milk 500ml',      'Dairy', 'Milk',    28.00, 'pack',  50, 5),
('Amul Butter 100g',           'Dairy', 'Butter',  56.00, 'pack',  30, 90),
('Nandini Curd 400g',          'Dairy', 'Curd',    35.00, 'pack',  40, 7),
('Britannia Cheese Slices',    'Dairy', 'Cheese',  95.00, 'pack',  20, 120),
-- Snacks (5-8)
('Lays Classic Salted 52g',    'Snacks', 'Chips',      20.00, 'pack',  60, 180),
('Haldirams Aloo Bhujia 200g', 'Snacks', 'Namkeen',    55.00, 'pack',  40, 150),
('Parle-G Biscuits 250g',      'Snacks', 'Biscuits',   25.00, 'pack',  80, 270),
('Cadbury Dairy Milk 50g',     'Snacks', 'Chocolate',  45.00, 'pack',  35, 365),
-- Beverages (9-12)
('Coca-Cola 750ml',            'Beverages', 'Soft Drink', 40.00, 'bottle', 50, 180),
('Tropicana Orange 1L',        'Beverages', 'Juice',      99.00, 'pack',   25, 90),
('Red Bull 250ml',             'Beverages', 'Energy',    115.00, 'can',    15, 365),
('Bisleri Water 1L',           'Beverages', 'Water',      20.00, 'bottle', 100, 365),
-- Fruits & Vegetables (13-16)
('Bananas 1kg',                'Fruits & Vegetables', 'Fruit',     45.00, 'kg', 30, 4),
('Tomatoes 1kg',               'Fruits & Vegetables', 'Vegetable', 35.00, 'kg', 25, 5),
('Onions 1kg',                 'Fruits & Vegetables', 'Vegetable', 30.00, 'kg', 40, 14),
('Apples Shimla 1kg',          'Fruits & Vegetables', 'Fruit',     180.00,'kg', 15, 10),
-- Personal Care (17-20)
('Dove Soap 100g',             'Personal Care', 'Soap',       55.00, 'pack',  30, 730),
('Colgate MaxFresh 150g',      'Personal Care', 'Toothpaste', 99.00, 'pack',  25, 730),
('Head & Shoulders 180ml',     'Personal Care', 'Shampoo',   199.00, 'bottle',20, 730),
('Nivea Body Lotion 200ml',    'Personal Care', 'Skincare',  225.00, 'bottle',15, 730);

-- 20 Customers
INSERT INTO retail.customers (name, email, phone, zone) VALUES
('Rahul Sharma',     'rahul.sharma@email.com',    '9876543210', 'West'),
('Priya Reddy',      'priya.reddy@email.com',     '9876543211', 'West'),
('Amit Patel',       'amit.patel@email.com',       '9876543212', 'North'),
('Sneha Rao',        'sneha.rao@email.com',        '9876543213', 'Central'),
('Vikram Singh',     'vikram.singh@email.com',     '9876543214', 'West'),
('Anjali Gupta',     'anjali.gupta@email.com',     '9876543215', 'North'),
('Karthik Nair',     'karthik.nair@email.com',     '9876543216', 'Central'),
('Meena Iyer',       'meena.iyer@email.com',       '9876543217', 'West'),
('Suresh Kumar',     'suresh.kumar@email.com',     '9876543218', 'North'),
('Deepa Joshi',      'deepa.joshi@email.com',      '9876543219', 'West'),
('Ravi Teja',        'ravi.teja@email.com',         '9876543220', 'Central'),
('Lakshmi Devi',     'lakshmi.devi@email.com',      '9876543221', 'West'),
('Arjun Mehta',      'arjun.mehta@email.com',       '9876543222', 'North'),
('Pooja Verma',      'pooja.verma@email.com',       '9876543223', 'West'),
('Sanjay Yadav',     'sanjay.yadav@email.com',      '9876543224', 'Central'),
('Divya Krishnan',   'divya.krishnan@email.com',    '9876543225', 'West'),
('Rajesh Babu',      'rajesh.babu@email.com',       '9876543226', 'North'),
('Swathi Menon',     'swathi.menon@email.com',      '9876543227', 'West'),
('Harish Chandra',   'harish.chandra@email.com',    '9876543228', 'Central'),
('Neha Agarwal',     'neha.agarwal@email.com',      '9876543229', 'North');

-- 100 Inventory records (20 products x 5 warehouses)
INSERT INTO retail.inventory (product_id, warehouse_id, current_stock, expiry_date, batch_number) VALUES
(1,1,120,'2026-05-10','B2605-M01'),(1,2,85,'2026-05-11','B2605-K01'),(1,3,95,'2026-05-09','B2605-G01'),(1,4,140,'2026-05-12','B2605-KP01'),(1,5,110,'2026-05-10','B2605-S01'),
(2,1,60,'2026-08-15','B2608-M01'),(2,2,45,'2026-08-20','B2608-K01'),(2,3,55,'2026-08-18','B2608-G01'),(2,4,70,'2026-08-22','B2608-KP01'),(2,5,50,'2026-08-14','B2608-S01'),
(3,1,90,'2026-05-12','B2605-M02'),(3,2,70,'2026-05-13','B2605-K02'),(3,3,80,'2026-05-11','B2605-G02'),(3,4,100,'2026-05-14','B2605-KP02'),(3,5,65,'2026-05-12','B2605-S02'),
(4,1,35,'2026-09-01','B2609-M01'),(4,2,28,'2026-09-05','B2609-K01'),(4,3,30,'2026-09-03','B2609-G01'),(4,4,40,'2026-09-07','B2609-KP01'),(4,5,25,'2026-09-02','B2609-S01'),
(5,1,150,'2026-11-01','B2611-M01'),(5,2,130,'2026-11-05','B2611-K01'),(5,3,140,'2026-11-03','B2611-G01'),(5,4,180,'2026-11-08','B2611-KP01'),(5,5,120,'2026-11-02','B2611-S01'),
(6,1,80,'2026-10-15','B2610-M01'),(6,2,65,'2026-10-18','B2610-K01'),(6,3,70,'2026-10-16','B2610-G01'),(6,4,90,'2026-10-20','B2610-KP01'),(6,5,60,'2026-10-14','B2610-S01'),
(7,1,200,'2027-01-20','B2701-M01'),(7,2,175,'2027-01-22','B2701-K01'),(7,3,190,'2027-01-21','B2701-G01'),(7,4,220,'2027-01-25','B2701-KP01'),(7,5,160,'2027-01-19','B2701-S01'),
(8,1,75,'2027-05-01','B2705-M01'),(8,2,60,'2027-05-03','B2705-K01'),(8,3,65,'2027-05-02','B2705-G01'),(8,4,85,'2027-05-05','B2705-KP01'),(8,5,55,'2027-05-01','B2705-S01'),
(9,1,100,'2026-11-15','B2611-M02'),(9,2,80,'2026-11-18','B2611-K02'),(9,3,90,'2026-11-16','B2611-G02'),(9,4,120,'2026-11-20','B2611-KP02'),(9,5,75,'2026-11-14','B2611-S02'),
(10,1,50,'2026-08-01','B2608-M02'),(10,2,40,'2026-08-05','B2608-K02'),(10,3,45,'2026-08-03','B2608-G02'),(10,4,60,'2026-08-07','B2608-KP02'),(10,5,35,'2026-08-01','B2608-S02'),
(11,1,30,'2027-05-01','B2705-M02'),(11,2,22,'2027-05-03','B2705-K02'),(11,3,25,'2027-05-02','B2705-G02'),(11,4,35,'2027-05-05','B2705-KP02'),(11,5,20,'2027-05-01','B2705-S02'),
(12,1,250,'2027-05-01','B2705-M03'),(12,2,200,'2027-05-03','B2705-K03'),(12,3,220,'2027-05-02','B2705-G03'),(12,4,280,'2027-05-05','B2705-KP03'),(12,5,180,'2027-05-01','B2705-S03'),
(13,1,60,'2026-05-09','B2605-M03'),(13,2,45,'2026-05-09','B2605-K03'),(13,3,50,'2026-05-08','B2605-G03'),(13,4,70,'2026-05-10','B2605-KP03'),(13,5,40,'2026-05-09','B2605-S03'),
(14,1,55,'2026-05-10','B2605-M04'),(14,2,40,'2026-05-10','B2605-K04'),(14,3,45,'2026-05-09','B2605-G04'),(14,4,65,'2026-05-11','B2605-KP04'),(14,5,35,'2026-05-10','B2605-S04'),
(15,1,95,'2026-05-19','B2605-M05'),(15,2,80,'2026-05-19','B2605-K05'),(15,3,85,'2026-05-18','B2605-G05'),(15,4,110,'2026-05-20','B2605-KP05'),(15,5,70,'2026-05-19','B2605-S05'),
(16,1,25,'2026-05-15','B2605-M06'),(16,2,20,'2026-05-15','B2605-K06'),(16,3,22,'2026-05-14','B2605-G06'),(16,4,30,'2026-05-16','B2605-KP06'),(16,5,18,'2026-05-15','B2605-S06'),
(17,1,70,'2028-05-01','B2805-M01'),(17,2,55,'2028-05-03','B2805-K01'),(17,3,60,'2028-05-02','B2805-G01'),(17,4,80,'2028-05-05','B2805-KP01'),(17,5,50,'2028-05-01','B2805-S01'),
(18,1,55,'2028-05-01','B2805-M02'),(18,2,40,'2028-05-03','B2805-K02'),(18,3,45,'2028-05-02','B2805-G02'),(18,4,60,'2028-05-05','B2805-KP02'),(18,5,35,'2028-05-01','B2805-S02'),
(19,1,40,'2028-05-01','B2805-M03'),(19,2,30,'2028-05-03','B2805-K03'),(19,3,35,'2028-05-02','B2805-G03'),(19,4,50,'2028-05-05','B2805-KP03'),(19,5,25,'2028-05-01','B2805-S03'),
(20,1,30,'2028-05-01','B2805-M04'),(20,2,22,'2028-05-03','B2805-K04'),(20,3,25,'2028-05-02','B2805-G04'),(20,4,35,'2028-05-05','B2805-KP04'),(20,5,20,'2028-05-01','B2805-S04');

-- 100 Orders spread across last 90 days (Feb 5 – May 5, 2026)
INSERT INTO retail.orders (customer_id, warehouse_id, order_date, delivery_date, status, total_amount) VALUES
(1,1,'2026-02-06 09:15','2026-02-06 09:45','delivered',263.00),
(2,2,'2026-02-07 10:30','2026-02-07 11:00','delivered',148.00),
(3,4,'2026-02-08 14:00','2026-02-08 14:35','delivered',95.00),
(4,5,'2026-02-09 11:20','2026-02-09 11:55','delivered',410.00),
(5,3,'2026-02-11 08:45','2026-02-11 09:20','delivered',175.00),
(6,4,'2026-02-13 16:10','2026-02-13 16:45','delivered',320.00),
(7,5,'2026-02-14 12:00','2026-02-14 12:30','delivered',89.00),
(8,1,'2026-02-16 09:30','2026-02-16 10:05','delivered',540.00),
(9,4,'2026-02-17 18:00','2026-02-17 18:35','delivered',215.00),
(10,2,'2026-02-19 13:45','2026-02-19 14:20','delivered',156.00),
(11,5,'2026-02-20 10:15','2026-02-20 10:50','delivered',78.00),
(12,1,'2026-02-22 15:30','2026-02-22 16:00','delivered',425.00),
(13,4,'2026-02-23 11:00','2026-02-23 11:30','delivered',192.00),
(14,3,'2026-02-25 08:00','2026-02-25 08:35','delivered',310.00),
(15,5,'2026-02-26 17:45','2026-02-26 18:15','delivered',67.00),
(16,2,'2026-02-28 14:20','2026-02-28 14:55','delivered',245.00),
(17,4,'2026-03-01 09:00','2026-03-01 09:30','delivered',183.00),
(18,1,'2026-03-02 12:30','2026-03-02 13:05','delivered',490.00),
(19,5,'2026-03-04 10:45','2026-03-04 11:20','delivered',127.00),
(20,3,'2026-03-05 16:00','2026-03-05 16:35','delivered',358.00),
(1,2,'2026-03-07 08:30','2026-03-07 09:00','delivered',210.00),
(3,1,'2026-03-08 11:15','2026-03-08 11:50','delivered',145.00),
(5,4,'2026-03-10 14:30','2026-03-10 15:05','delivered',560.00),
(7,5,'2026-03-11 09:45','2026-03-11 10:20','delivered',88.00),
(9,3,'2026-03-13 13:00','2026-03-13 13:30','delivered',275.00),
(2,1,'2026-03-14 17:30','2026-03-14 18:00','delivered',165.00),
(4,2,'2026-03-16 10:00','2026-03-16 10:35','delivered',430.00),
(6,5,'2026-03-17 15:15','2026-03-17 15:50','delivered',92.00),
(8,4,'2026-03-19 08:45','2026-03-19 09:15','delivered',348.00),
(10,1,'2026-03-20 12:00','2026-03-20 12:35','delivered',201.00),
(12,3,'2026-03-22 16:30','2026-03-22 17:00','delivered',115.00),
(14,5,'2026-03-23 09:15','2026-03-23 09:50','delivered',478.00),
(16,4,'2026-03-25 14:00','2026-03-25 14:30','delivered',167.00),
(18,2,'2026-03-26 10:30','2026-03-26 11:05','delivered',295.00),
(20,1,'2026-03-28 08:00','2026-03-28 08:35','delivered',380.00),
(1,5,'2026-03-29 13:45','2026-03-29 14:20','delivered',134.00),
(3,3,'2026-03-31 17:00','2026-03-31 17:35','delivered',520.00),
(5,2,'2026-04-01 11:30','2026-04-01 12:00','delivered',76.00),
(7,4,'2026-04-02 09:00','2026-04-02 09:30','delivered',243.00),
(9,1,'2026-04-04 15:45','2026-04-04 16:20','delivered',189.00),
(11,3,'2026-04-05 10:15','2026-04-05 10:50','delivered',410.00),
(13,5,'2026-04-07 14:30','2026-04-07 15:00','delivered',58.00),
(15,2,'2026-04-08 08:00','2026-04-08 08:30','delivered',325.00),
(17,1,'2026-04-10 13:00','2026-04-10 13:35','delivered',197.00),
(19,4,'2026-04-11 16:45','2026-04-11 17:15','delivered',445.00),
(2,3,'2026-04-13 09:30','2026-04-13 10:05','delivered',112.00),
(4,5,'2026-04-14 12:15','2026-04-14 12:50','delivered',268.00),
(6,1,'2026-04-15 17:00','2026-04-15 17:35','delivered',365.00),
(8,2,'2026-04-17 10:45','2026-04-17 11:15','delivered',83.00),
(10,4,'2026-04-18 14:00','2026-04-18 14:30','delivered',510.00),
(12,5,'2026-04-19 08:30','2026-04-19 09:00','delivered',142.00),
(14,1,'2026-04-20 11:45','2026-04-20 12:15','delivered',290.00),
(16,3,'2026-04-21 15:00','2026-04-21 15:35','delivered',178.00),
(18,4,'2026-04-22 09:15','2026-04-22 09:50','delivered',455.00),
(20,2,'2026-04-23 13:30','2026-04-23 14:00','delivered',99.00),
(1,3,'2026-04-24 16:00','2026-04-24 16:30','delivered',385.00),
(3,5,'2026-04-25 10:30','2026-04-25 11:05','delivered',220.00),
(5,1,'2026-04-26 08:45','2026-04-26 09:15','delivered',167.00),
(7,2,'2026-04-27 14:15','2026-04-27 14:45','delivered',432.00),
(9,4,'2026-04-28 11:00','2026-04-28 11:30','delivered',75.00),
(11,1,'2026-04-28 17:30','2026-04-28 18:00','delivered',298.00),
(13,3,'2026-04-29 09:00','2026-04-29 09:35','delivered',155.00),
(15,5,'2026-04-29 13:45','2026-04-29 14:15','delivered',480.00),
(17,2,'2026-04-29 08:15','2026-04-29 08:50','delivered',120.00),
(19,1,'2026-04-30 12:30','2026-04-30 13:00','delivered',345.00),
(2,4,'2026-04-30 16:00','2026-04-30 16:35','delivered',88.00),
(4,3,'2026-04-30 10:45','2026-04-30 11:20','delivered',530.00),
(6,5,'2026-05-01 09:00','2026-05-01 09:30','delivered',195.00),
(8,1,'2026-05-01 14:30','2026-05-01 15:00','delivered',278.00),
(10,2,'2026-05-01 11:15','2026-05-01 11:50','delivered',412.00),
(12,4,'2026-05-01 17:00','2026-05-01 17:30','delivered',63.00),
(14,5,'2026-05-02 08:30','2026-05-02 09:00','delivered',340.00),
(16,1,'2026-05-02 13:00','2026-05-02 13:35','delivered',187.00),
(18,3,'2026-05-02 10:15','2026-05-02 10:45','delivered',465.00),
(20,4,'2026-05-02 15:45','2026-05-02 16:20','delivered',108.00),
(1,2,'2026-05-03 09:30','2026-05-03 10:00','delivered',295.00),
(3,5,'2026-05-03 12:00','2026-05-03 12:30','delivered',152.00),
(5,3,'2026-05-03 16:30','2026-05-03 17:05','delivered',378.00),
(7,1,'2026-05-03 08:00','2026-05-03 08:35','delivered',225.00),
(9,4,'2026-05-03 14:45','2026-05-03 15:15','delivered',490.00),
(11,2,'2026-05-04 10:00','2026-05-04 10:30','delivered',135.00),
(13,5,'2026-05-04 13:15','2026-05-04 13:50','delivered',310.00),
(15,1,'2026-05-04 17:30','2026-05-04 18:00','delivered',72.00),
(17,3,'2026-05-04 09:45','2026-05-04 10:15','delivered',248.00),
(19,4,'2026-05-04 14:00','2026-05-04 14:30','delivered',415.00),
(2,1,'2026-05-04 11:30','2026-05-04 12:05','delivered',183.00),
(4,2,'2026-05-05 08:15','2026-05-05 08:50','delivered',520.00),
(6,3,'2026-05-05 12:30','2026-05-05 13:00','delivered',97.00),
(8,5,'2026-05-05 10:00','2026-05-05 10:35','delivered',365.00),
(10,1,'2026-05-05 15:00','2026-05-05 15:30','delivered',210.00),
(12,4,'2026-05-05 09:15','2026-05-05 09:45','shipped',158.00),
(14,2,'2026-05-05 13:45','2026-05-05 14:15','shipped',445.00),
(16,5,'2026-05-05 17:00',NULL,'shipped',125.00),
(18,1,'2026-05-05 11:00',NULL,'processing',290.00),
(20,3,'2026-05-05 14:30',NULL,'processing',175.00),
(1,4,'2026-05-06 08:00',NULL,'pending',330.00),
(3,1,'2026-05-06 09:30',NULL,'pending',198.00),
(5,5,'2026-05-06 10:15',NULL,'pending',405.00),
(7,2,'2026-05-06 11:00',NULL,'pending',142.00),
(9,3,'2026-05-06 12:00',NULL,'pending',267.00);

-- Sample order_items for first 20 orders
INSERT INTO retail.order_items (order_id, product_id, quantity, unit_price) VALUES
(1,1,3,28.00),(1,2,1,56.00),(1,5,2,20.00),(1,9,2,40.00),
(2,3,2,35.00),(2,7,1,25.00),(2,13,1,45.00),(2,15,1,30.00),
(3,4,1,95.00),
(4,16,1,180.00),(4,19,1,199.00),(4,10,1,99.00),
(5,14,2,35.00),(5,6,1,55.00),(5,12,1,20.00),(5,1,1,28.00),
(6,8,2,45.00),(6,17,2,55.00),(6,18,1,99.00),
(7,7,2,25.00),(7,5,1,20.00),(7,12,1,20.00),
(8,20,1,225.00),(8,19,1,199.00),(8,11,1,115.00),
(9,1,3,28.00),(9,3,2,35.00),(9,14,1,35.00),
(10,6,1,55.00),(10,9,1,40.00),(10,5,2,20.00),(10,7,1,25.00),
(11,12,2,20.00),(11,1,1,28.00),(11,15,1,30.00),
(12,16,2,180.00),(12,8,1,45.00),(12,13,1,45.00),
(13,2,2,56.00),(13,5,2,20.00),(13,9,1,40.00),
(14,19,1,199.00),(14,17,1,55.00),(14,2,1,56.00),
(15,7,1,25.00),(15,12,1,20.00),(15,5,1,20.00),
(16,10,1,99.00),(16,3,2,35.00),(16,6,1,55.00),(16,7,1,25.00),
(17,1,2,28.00),(17,13,1,45.00),(17,14,1,35.00),(17,5,2,20.00),
(18,20,1,225.00),(18,11,1,115.00),(18,8,2,45.00),(18,9,1,40.00),
(19,12,2,20.00),(19,7,1,25.00),(19,3,1,35.00),(19,15,1,30.00),
(20,16,1,180.00),(20,19,1,199.00);

-- Sample anomaly_logs
INSERT INTO analytics.anomaly_logs (product_id, warehouse_id, detected_at, anomaly_type, severity, description, is_resolved) VALUES
(1,  1, '2026-04-28 14:30', 'stock_spike',    'MEDIUM',   'Milk stock dropped 40% faster than forecast in Madhapur', 1),
(13, 3, '2026-04-30 09:00', 'expiry_risk',     'CRITICAL', 'Banana batch B2605-G03 expires in 2 days, 50 units remaining', 0),
(5,  4, '2026-05-01 16:45', 'demand_surge',    'LOW',      'Chips demand 25% above forecast in Kukatpally — weekend effect', 1),
(9,  2, '2026-05-03 11:20', 'stock_out_risk',  'CRITICAL', 'Coca-Cola projected to stock out within 18 hours at Kondapur', 0),
(16, 1, '2026-05-04 08:15', 'price_anomaly',   'MEDIUM',   'Apple unit cost increased 15% vs supplier baseline', 0);

-- Sample demand_forecasts
INSERT INTO analytics.demand_forecasts (product_id, warehouse_id, forecast_date, predicted_quantity, lower_bound, upper_bound, model_version) VALUES
(1,1,'2026-05-07',45,38,52,'v1.0'),(1,1,'2026-05-08',42,35,49,'v1.0'),(1,1,'2026-05-09',50,42,58,'v1.0'),
(1,2,'2026-05-07',32,26,38,'v1.0'),(1,2,'2026-05-08',30,24,36,'v1.0'),
(5,4,'2026-05-07',65,55,75,'v1.0'),(5,4,'2026-05-08',58,48,68,'v1.0'),
(9,2,'2026-05-07',28,22,34,'v1.0'),(9,2,'2026-05-08',35,28,42,'v1.0'),
(13,1,'2026-05-07',22,18,26,'v1.0'),(13,3,'2026-05-07',18,14,22,'v1.0');

-- Sample agent_sessions
INSERT INTO analytics.agent_sessions (user_type, started_at, ended_at, total_messages, escalated) VALUES
('customer', '2026-05-04 10:00', '2026-05-04 10:12', 8, 0),
('customer', '2026-05-04 11:30', '2026-05-04 11:45', 12, 1),
('admin',    '2026-05-04 14:00', '2026-05-04 14:25', 6, 0),
('customer', '2026-05-05 09:15', '2026-05-05 09:28', 10, 0),
('admin',    '2026-05-05 15:00', '2026-05-05 15:40', 15, 1);

-- ============================================================
-- END OF SCHEMA + SEED DATA
-- ============================================================
