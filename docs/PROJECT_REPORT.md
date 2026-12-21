# Project Report: GreenLeaf Grocers — Inventory & Sales Management System

## 1. Introduction

**GreenLeaf Grocers** is a full-stack web application designed to modernize inventory tracking, supplier coordination, point-of-sale (POS) billing, and sales analytics for small-to-medium grocery retailers. Built with **Python (Flask)**, **SQLAlchemy**, **SQLite**, **Pandas**, **Plotly**, **ReportLab**, and **Bootstrap 5**, the system combines commercial SaaS usability with strict data integrity and automated testing.

## 2. Existing System

Small grocery stores commonly rely on paper ledgers, standalone spreadsheets, or disconnected billing machines. These approaches lead to:
- Delayed stock updates and unexpected stockouts on popular items.
- Spoilage losses caused by missing near-expiry visibility.
- Manual calculation errors during discounting and multi-item billing.
- Lack of structured sales history for forecasting demand or identifying slow-moving SKUs.

## 3. Proposed System

GreenLeaf Grocers centralizes every core store workflow in a single role-secured web platform:
- **Role-Based Access Control**: Separate experiences for **Admin** (full control + analytics) and **Cashier** (POS billing + permitted invoices).
- **Transactional POS Billing**: Multi-item cart, live stock validation, expiry blocking, flat or percentage discounts, atomic SQLite commit/rollback, printable HTML invoice, and ReportLab PDF receipt export.
- **Automated Inventory Health**: Instant stock deduction on checkout, low-stock alerts (`stock_qty <= reorder_level`), out-of-stock flags, 15-day near-expiry alerts, expired item sale prevention, and 30-day slow-moving detection.
- **Live Analytics Dashboard & Reports**: Real-time Pandas computations and interactive Plotly charts with custom date filtering, revenue/quantity views, and CSV exports.

## 4. System Architecture

The codebase follows a clean modular layered architecture:

- **Presentation Layer (`templates/`, `static/`)**: Jinja2 templates styled with Bootstrap 5 and a custom design system (`#166534` Forest Green, `#16A34A` Emerald Green, `#DCFCE7` Soft Mint).
- **Controller / Route Layer (`routes/`)**: Flask Blueprints organized by domain (`auth`, `dashboard`, `products`, `suppliers`, `billing`, `inventory`, `reports`, `users`).
- **Service Layer (`services/`)**: Isolated business logic (`billing_service`, `inventory_service`, `analytics_service`, `pdf_service`) so routes stay thin and testable.
- **Data Access Layer (`models/`)**: Normalized SQLAlchemy ORM models with explicit check constraints, foreign keys, and indexes.
- **Utility Layer (`utils/`)**: RBAC decorators, input validators, and CSV import/export helpers.

## 5. Database Design

Five normalized tables power the SQLite database (`database/greenleaf.db`):
- `users` — Staff authentication, roles, and active status.
- `suppliers` — Vendor contact information.
- `products` — Item catalog, decimal pricing, stock levels, reorder points, expiry dates, and supplier FK.
- `sales` — Invoice headers with cashier attribution, subtotal, discount, and total.
- `sale_items` — Line-item snapshots preserving historical selling prices.

See [ER_DIAGRAM.md](ER_DIAGRAM.md) for the complete Mermaid ER diagram and constraint table.

## 6. Implementation Highlights

1. **Monetary Precision**: All prices, discounts, subtotals, and totals use Python `Decimal` and SQLAlchemy `Numeric` columns rounded via `ROUND_HALF_UP`.
2. **Atomic Checkout**: `process_sale()` validates every line item, checks expiry and stock, persists `Sale` and `SaleItem` rows, and decrements `Product.stock_qty` inside a single database transaction — rolling back completely if any rule fails.
3. **Security Hardening**: Werkzeug password hashing, Flask-Login session cookies (`HttpOnly`, `SameSite=Lax`), Flask-WTF CSRF protection on all forms and JSON POST requests, SQLAlchemy parameterized queries, strict file-extension validation on CSV uploads, and CSV formula-injection escaping on exports.
4. **PDF Invoice Generation**: ReportLab builds branded, print-ready A4 tax invoices with store metadata, GSTIN, itemized table, and discount breakdown.

## 7. Analytics Methodology

All KPIs and charts are computed dynamically from live SQLite records using **Pandas**:

- **Total Revenue** = `SUM(sales.total_amount)` for the selected date range.
- **Average Bill Value** = `Total Revenue / Number of Bills`.
- **Top Category Share** = `(Revenue of Highest-Selling Category / Total Item Revenue) × 100`.
- **Low Stock Items** = Count of products where `stock_qty <= reorder_level`.
- **Stock Turnover (Retail Proxy)**: Because supplier purchase cost (COGS) and historical daily stock snapshots are not stored in the schema:
  - `Value Turnover = Period Sales Revenue ÷ Current Inventory Retail Value`
  - `Annualized Turnover = Value Turnover × (365 ÷ Period Days)`
  - `Unit Turnover = Period Units Sold ÷ Current Units in Stock`
  - `Estimated Days of Supply = Period Days ÷ Turnover Ratio`

## 8. Testing

Automated verification uses **Pytest** against an isolated temporary in-memory SQLite database (`TestingConfig`):
- Authentication & password hashing (`test_auth.py`)
- RBAC route restrictions between admin and cashier (`test_auth.py`)
- Product CRUD, negative-value validation, and CSV import (`test_products.py`)
- Billing calculation, percentage/flat discounts, stock deduction, insufficient stock rejection, expired product blocking, and DB persistence (`test_billing.py`)
- Inventory alerts, analytics calculations, PDF invoice generation, and CSV exports (`test_reports.py`)

## 9. Results

The application ships pre-seeded with **58 grocery products** across **8 categories**, **7 suppliers**, **3 staff accounts**, and **620 historical transactions** spanning ~5 months. All pages render cleanly across desktop, tablet, and mobile viewports with zero hardcoded metrics or placeholder actions.

## 10. Challenges & Solutions

- **SQLite Foreign Key Enforcement**: SQLite disables FK checks by default; resolved via a SQLAlchemy `Engine.connect` event listener issuing `PRAGMA foreign_keys=ON`.
- **ReportLab Currency Glyph Support**: Standard PDF fonts omit the Unicode `₹` symbol; resolved by formatting amounts as `Rs. X,XXX.XX` in PDFs for universal viewer compatibility while using `₹` in the web UI.
- **Consistent Historical Stock**: Seed data curates realistic low-stock, out-of-stock, near-expiry, expired, and slow-moving products while ensuring stock never turns negative.

## 11. Conclusion

GreenLeaf Grocers delivers a cohesive, production-quality retail management system demonstrating sound software architecture, relational database design, transactional integrity, data analytics, security best practices, and responsive UI/UX design.
