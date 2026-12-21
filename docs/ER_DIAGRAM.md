# Entity-Relationship (ER) Diagram — GreenLeaf Grocers

## Schema Overview

The database uses **SQLite** with SQLAlchemy ORM and enforces referential integrity via `PRAGMA foreign_keys = ON`. All monetary amounts use fixed-precision `NUMERIC` (`Decimal`) columns to avoid floating-point rounding drift.

## ER Diagram

```mermaid
erDiagram
    USERS ||--o{ SALES : "creates"
    SUPPLIERS ||--o{ PRODUCTS : "supplies"
    SALES ||--|{ SALE_ITEMS : "contains"
    PRODUCTS ||--o{ SALE_ITEMS : "sold_in"

    USERS {
        int user_id PK
        string username UK "NOT NULL, INDEX"
        string full_name
        string password_hash "NOT NULL (Werkzeug)"
        string role "CHECK (admin | cashier)"
        bool is_active_account "NOT NULL, DEFAULT true"
        datetime created_at "NOT NULL"
    }

    SUPPLIERS {
        int supplier_id PK
        string name UK "NOT NULL, INDEX"
        string phone "NOT NULL"
        string email UK "NOT NULL, INDEX"
    }

    PRODUCTS {
        int product_id PK
        string name UK "NOT NULL, INDEX"
        string category "NOT NULL, INDEX"
        decimal unit_price "NUMERIC(10,2), CHECK > 0"
        int stock_qty "NOT NULL, CHECK >= 0"
        int reorder_level "NOT NULL, CHECK >= 0"
        date expiry_date "NULLABLE, INDEX"
        int supplier_id FK "REFERENCES suppliers(supplier_id)"
        datetime created_at "NOT NULL"
    }

    SALES {
        int sale_id PK
        string invoice_number UK "NOT NULL, INDEX"
        date sale_date "NOT NULL, INDEX"
        time sale_time "NOT NULL"
        int user_id FK "REFERENCES users(user_id)"
        decimal subtotal "NUMERIC(12,2), CHECK >= 0"
        decimal discount "NUMERIC(12,2), CHECK >= 0 AND <= subtotal"
        decimal total_amount "NUMERIC(12,2), CHECK >= 0"
    }

    SALE_ITEMS {
        int sale_item_id PK
        int sale_id FK "ON DELETE CASCADE"
        int product_id FK "ON DELETE RESTRICT"
        int quantity "NOT NULL, CHECK > 0"
        decimal price "NUMERIC(10,2), CHECK >= 0"
        decimal item_total "NUMERIC(12,2), CHECK >= 0"
    }
```

## Key Constraints & Relationships

1. **USERS → SALES (1:N)**: Each sale records the authenticated cashier/admin who completed checkout. Deleting a user with sales history is restricted (`ON DELETE RESTRICT`); admins can deactivate accounts safely instead.
2. **SUPPLIERS → PRODUCTS (1:N)**: Every product links to an active supplier. Suppliers with linked products cannot be deleted until products are reassigned.
3. **SALES → SALE_ITEMS (1:N)**: Deleting a sale cascades cleanly to its line items (`ON DELETE CASCADE`).
4. **PRODUCTS → SALE_ITEMS (1:N)**: Historical sale line items preserve the unit price at the time of sale (`price` snapshot) and prevent deleting products that have been sold (`ON DELETE RESTRICT`).
5. **Indexes**: Placed on lookup and filter columns (`username`, `role`, `supplier.name`, `supplier.email`, `product.name`, `category`, `expiry_date`, `invoice_number`, `sale_date`, and all foreign keys).
