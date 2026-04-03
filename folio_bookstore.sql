-- ============================================================
--  Folio & Co. Bookstore — MySQL Database
--  
--  How to import:
--    Option A (MySQL Workbench):
--      Server menu → Data Import → Import from Self-Contained File
--      Select this file → Start Import
--
--    Option B (command line):
--      mysql -u root -p < folio_bookstore.sql
--
--    Option C (Workbench query tab):
--      Open this file → run it (lightning bolt button)
-- ============================================================

-- Create and select the database
CREATE DATABASE IF NOT EXISTS folio_bookstore
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

USE folio_bookstore;

-- ──────────────────────────────────────────────
--  TABLES
-- ──────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS users (
    id       INT          NOT NULL AUTO_INCREMENT,
    name     VARCHAR(120) NOT NULL,
    email    VARCHAR(255) NOT NULL,
    password VARCHAR(64)  NOT NULL,   -- SHA-256 hex digest
    role     VARCHAR(20)  NOT NULL DEFAULT 'customer',
    joined   DATE         NOT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_users_email (email)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


CREATE TABLE IF NOT EXISTS books (
    id         INT           NOT NULL AUTO_INCREMENT,
    title      VARCHAR(255)  NOT NULL,
    author     VARCHAR(255)  NOT NULL,
    genre      VARCHAR(100)  NOT NULL,
    price      DECIMAL(8,2)  NOT NULL,
    qty        INT           NOT NULL DEFAULT 0,
    emoji      VARCHAR(8)    NOT NULL DEFAULT '📖',
    color      VARCHAR(10)   NOT NULL DEFAULT '#2d4a3e',
    sale       TINYINT(1)    NOT NULL DEFAULT 0,
    sale_price DECIMAL(8,2)  DEFAULT NULL,
    PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


CREATE TABLE IF NOT EXISTS discounts (
    id     INT          NOT NULL AUTO_INCREMENT,
    code   VARCHAR(50)  NOT NULL,
    type   VARCHAR(10)  NOT NULL,   -- 'percent' or 'fixed'
    value  DECIMAL(8,2) NOT NULL,
    active TINYINT(1)   NOT NULL DEFAULT 1,
    PRIMARY KEY (id),
    UNIQUE KEY uq_discounts_code (code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


CREATE TABLE IF NOT EXISTS orders (
    id            INT           NOT NULL AUTO_INCREMENT,
    user_id       INT           NOT NULL,
    customer_name VARCHAR(120)  NOT NULL,
    date          DATE          NOT NULL,
    total         DECIMAL(8,2)  NOT NULL,
    status        VARCHAR(30)   NOT NULL DEFAULT 'Processing',
    PRIMARY KEY (id),
    CONSTRAINT fk_orders_user FOREIGN KEY (user_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


CREATE TABLE IF NOT EXISTS order_items (
    id       INT          NOT NULL AUTO_INCREMENT,
    order_id INT          NOT NULL,
    title    VARCHAR(255) NOT NULL,
    qty      INT          NOT NULL,
    price    DECIMAL(8,2) NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT fk_order_items_order FOREIGN KEY (order_id) REFERENCES orders (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


-- ──────────────────────────────────────────────
--  SEED DATA — USERS
--  Passwords are SHA-256 hashes:
--    admin123  → 240be518...
--    pass123   → 9b8769a4...
-- ──────────────────────────────────────────────

INSERT INTO users (name, email, password, role, joined) VALUES
('Admin User',  'admin@folio.com',    '240be518fabd2724ddb6f04eeb1da5967448d7e831c08c8fa822809f74c720a9', 'admin',    '2024-01-15'),
('Jane Reader', 'jane@example.com',   '9b8769a4a742959a2d0298c36fb70623f2dfacda8436237df08d8dfd5b37374c', 'customer', '2025-03-10'),
('Bob Books',   'bob@example.com',    '9b8769a4a742959a2d0298c36fb70623f2dfacda8436237df08d8dfd5b37374c', 'customer', '2025-06-22');


-- ──────────────────────────────────────────────
--  SEED DATA — BOOKS
-- ──────────────────────────────────────────────

INSERT INTO books (title, author, genre, price, qty, emoji, color, sale, sale_price) VALUES
('The Midnight Library',   'Matt Haig',            'Fiction',    16.99, 42, '🌙', '#1a3a5c', 0, NULL),
('Atomic Habits',          'James Clear',           'Self-Help',  18.00, 30, '⚛️', '#2d4a3e', 0, NULL),
('Dune',                   'Frank Herbert',         'Sci-Fi',     14.99, 18, '🏜️', '#8b6914', 1, 10.99),
('The Name of the Wind',   'Patrick Rothfuss',      'Fantasy',    15.99, 12, '🎶', '#4a2d6b', 0, NULL),
('Gone Girl',              'Gillian Flynn',         'Mystery',    13.99,  0, '🔪', '#5c1a1a', 0, NULL),
('Sapiens',                'Yuval Noah Harari',     'History',    19.99, 25, '🦴', '#3d3d2d', 1, 14.99),
('The Great Gatsby',       'F. Scott Fitzgerald',   'Classic',     9.99, 55, '🥂', '#1a4a3a', 0, NULL),
('Educated',               'Tara Westover',         'Memoir',     17.50,  8, '📚', '#4a3d2d', 0, NULL),
('Project Hail Mary',      'Andy Weir',             'Sci-Fi',     16.00, 20, '🚀', '#1a2a4a', 0, NULL),
('Normal People',          'Sally Rooney',          'Fiction',    14.50, 33, '💬', '#4a2d4a', 1, 11.99),
('The Alchemist',          'Paulo Coelho',          'Fiction',    12.99, 60, '✨', '#5c4a14', 0, NULL),
('Thinking Fast and Slow', 'Daniel Kahneman',       'Psychology', 20.00, 14, '🧠', '#2d3d4a', 0, NULL);


-- ──────────────────────────────────────────────
--  SEED DATA — DISCOUNTS
-- ──────────────────────────────────────────────

INSERT INTO discounts (code, type, value, active) VALUES
('WELCOME10', 'percent', 10.00, 1),
('SAVE5',     'fixed',    5.00, 1),
('SUMMER25',  'percent', 25.00, 0);


-- ──────────────────────────────────────────────
--  SEED DATA — SAMPLE ORDERS
-- ──────────────────────────────────────────────

INSERT INTO orders (user_id, customer_name, date, total, status) VALUES
(2, 'Jane Reader', '2025-11-01', 43.77, 'Delivered'),
(3, 'Bob Books',   '2025-12-14', 14.06, 'Shipped'),
(2, 'Jane Reader', '2026-01-05', 30.49, 'Processing');

INSERT INTO order_items (order_id, title, qty, price) VALUES
(1, 'Dune',             1, 10.99),
(1, 'Sapiens',          2, 14.99),
(2, 'The Alchemist',    1, 12.99),
(3, 'Project Hail Mary',1, 16.00),
(3, 'Normal People',    1, 11.99);


-- ──────────────────────────────────────────────
--  VERIFY  (optional — run these to confirm)
-- ──────────────────────────────────────────────
-- SELECT 'users'     AS tbl, COUNT(*) AS rows FROM users
-- UNION ALL
-- SELECT 'books',    COUNT(*) FROM books
-- UNION ALL
-- SELECT 'discounts',COUNT(*) FROM discounts
-- UNION ALL
-- SELECT 'orders',   COUNT(*) FROM orders
-- UNION ALL
-- SELECT 'order_items', COUNT(*) FROM order_items;
