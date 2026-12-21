# GreenLeaf Grocers — Inventory & Sales Management System

A complete, modern full-stack web application for grocery retail inventory control, supplier management, Point-of-Sale (POS) billing, PDF invoicing, and live Pandas/Plotly analytics.

![Python](https://img.shields.io/badge/Python-3.11%2B-166534?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-2.3%2B-16A34A?logo=flask&logoColor=white)
![SQLite](https://img.shields.io/badge/Database-SQLite-0F766E)
![Tests](https://img.shields.io/badge/Tests-Pytest-2563EB)
[![Live Demo](https://img.shields.io/badge/Live%20Demo-Render-46E3B7?logo=render&logoColor=white)](https://greenleaf-grocers-ri5w.onrender.com)

**Live Demo:** https://greenleaf-grocers-ri5w.onrender.com *(free-tier cold start may take ~30–50s after inactivity)*

---

## Problem Statement

Independent grocery retailers frequently juggle disconnected spreadsheets, manual bills, and intuition-based restocking — resulting in stockouts, expired-goods shrinkage, billing errors, and poor visibility into revenue drivers.

## Project Objectives

- Provide a fast, error-proof **POS billing system** with automatic real-time stock deduction and PDF invoicing.
- Surface proactive **inventory health alerts** (low stock, out of stock, near expiry within 15 days, expired items, and slow-moving SKUs).
- Deliver **live business analytics** computed directly from SQLite using Pandas and visualized with interactive Plotly charts.
- Enforce **role-based access control** and security best practices (Werkzeug password hashing, CSRF protection, transactional integrity, input validation).

---

## Key Features

- **Authentication & RBAC**: Secure login/logout with Admin and Cashier roles plus admin staff account management.
- **Admin Analytics Dashboard**: 6 live KPI cards with period-over-period comparisons, 5 interactive Plotly charts (Daily Revenue, Monthly Revenue, Category Donut, Top 10 Products, Inventory Stock Overview), custom date filters, recent transactions, and alert panels.
- **Product Management**: Full CRUD, search, category & stock status filters, sorting, pagination, validated CSV import, sample template download, and CSV export.
- **Supplier Management**: Add, edit, search, safe delete (prevents deleting vendors with active products), and view linked products per supplier.
- **POS Billing**: Search by name or product ID, category filters, dynamic cart with quantity controls, flat/percentage discounts, blocked expired/out-of-stock items, atomic SQLite commit/rollback, printable HTML invoice, and **ReportLab PDF invoice downloads**.
- **Inventory Alerts Center**: Tabbed views for Low Stock, Out of Stock, Near Expiry (15 days), Expired, Slow-Moving (30 days), and full stock list with quick Restock actions.
- **Analytics & Reports**: 10 database-backed reports with custom date ranges, Revenue vs. Quantity view toggle, documented Stock Turnover analysis, and CSV exports.

---

## Technology Stack

- **Backend**: Python, Flask, Flask-SQLAlchemy, Flask-Login, Flask-WTF (CSRF), Werkzeug
- **Database**: SQLite (with `PRAGMA foreign_keys=ON` and `Numeric`/`Decimal` money columns)
- **Frontend**: HTML5, CSS3, JavaScript, Bootstrap 5, Bootstrap Icons, Jinja2
- **Analytics**: Pandas & Plotly
- **Documents & Data**: ReportLab (PDF), CSV utilities, Faker + `random`
- **Testing**: Pytest (isolated in-memory SQLite database)

---

## Architecture & Project Structure

```text
GreenLeaf-Grocers/
├── app.py                   # App factory, extensions, security headers, CLI, error handlers
├── config.py                # Environment-based configuration classes
├── requirements.txt
├── seed_data.py             # Idempotent generator (58 products, 7 suppliers, 620 sales)
├── models/                  # SQLAlchemy ORM models (users, suppliers, products, sales, sale_items)
├── routes/                  # Modular Flask Blueprints (auth, dashboard, products, suppliers, billing, inventory, reports, users)
├── services/                # Business logic (billing, inventory, analytics, pdf)
├── utils/                   # RBAC decorators, validators, CSV import/export
├── templates/               # Responsive Jinja2 views (Bootstrap 5)
├── static/                  # Custom SaaS stylesheet (style.css) & UI JS (main.js)
├── database/                # SQLite database storage (greenleaf.db)
├── tests/                   # Pytest unit & integration test suite
└── docs/                    # ER_DIAGRAM.md & PROJECT_REPORT.md
```

---

## Database Schema

5 normalized relational tables: `users`, `suppliers`, `products`, `sales`, and `sale_items`.
View the full Mermaid ER diagram and constraint documentation in [docs/ER_DIAGRAM.md](docs/ER_DIAGRAM.md).

---

## Installation & Setup

1. **Clone / open the project folder:**
   ```bash
   cd GreenLeaf-Grocers
   ```

2. **Install dependencies** (virtual environment recommended):
   ```bash
   python -m venv venv
   # Windows:
   venv\Scripts\activate
   # macOS / Linux:
   source venv/bin/activate

   pip install -r requirements.txt
   ```

3. **Optional environment variables** (create a `.env` file for production):
   ```env
   SECRET_KEY=replace-with-a-strong-random-secret
   FLASK_ENV=development
   SESSION_COOKIE_SECURE=false
   ```

4. **Generate sample data (idempotent):**
   ```bash
   python seed_data.py
   ```

5. **Run the application:**
   ```bash
   python app.py
   ```
   Open **http://127.0.0.1:5000** in your browser.

---

## Demo Credentials

| Role | Username | Password | Access |
| :--- | :--- | :--- | :--- |
| **Admin** | `admin` | `Admin@123` | Full access (Dashboard, Products, Suppliers, Inventory, Reports, Users, POS) |
| **Cashier** | `cashier` | `Cashier@123` | POS Billing & permitted Sales History / Invoices only |

*(All passwords are stored exclusively as Werkzeug hashes in SQLite.)*

---

## Running Automated Tests

```bash
pytest -v
```

Tests run against a completely separate temporary in-memory SQLite database (`TestingConfig`) so your live `database/greenleaf.db` is never modified.

---

## Screenshots

### Login Portal
![GreenLeaf Grocers Login](docs/screenshots/login.png)

### Admin Dashboard — Hero & Live KPIs
![GreenLeaf Grocers Dashboard](docs/screenshots/dashboard.png)

### Browse by Category & Inventory Health Banner
![GreenLeaf Grocers Categories](docs/screenshots/dashboard_categories.png)

### Interactive Plotly Analytics Charts
![GreenLeaf Grocers Charts](docs/screenshots/dashboard_charts.png)

### Point of Sale (POS) Billing & Cart
![GreenLeaf Grocers POS Billing](docs/screenshots/pos_billing.png)

### Product Catalog Management
![GreenLeaf Grocers Products](docs/screenshots/products.png)

### Inventory Alerts & Stock Monitoring
![GreenLeaf Grocers Inventory Alerts](docs/screenshots/inventory.png)

### Business Intelligence & Reports
![GreenLeaf Grocers Reports](docs/screenshots/reports.png)

---

## Future Enhancements

- Barcode / QR scanner support on the POS billing screen.
- Purchase orders & supplier restock email notifications.
- Multi-branch inventory tracking and role granularity (Store Manager, Auditor).
- Customer loyalty profiles, GST slab breakdown, and automated daily backups.

---

## Documentation

- [Entity-Relationship Diagram](docs/ER_DIAGRAM.md)
- [Full Project Report](docs/PROJECT_REPORT.md)
