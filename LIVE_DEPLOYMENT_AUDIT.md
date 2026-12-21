# LIVE DEPLOYMENT AUDIT — GreenLeaf Grocers

**Live URL:** https://greenleaf-grocers-ri5w.onrender.com  
**Repository:** https://github.com/TALLURIBALAJI/GreenLeaf-Grocers  
**Audit Date:** 21 December 2026  
**Audit Method:** Live HTTP/API session checks (with real CSRF tokens & cookies), live headless Chrome CDP checks at Desktop (`1440×900`) and Mobile (`390×844`), source/deployment config inspection, and local `pytest` verification. No existing production data was deleted or reset.

---

## Executive Summary

| Metric | Result |
| :--- | :--- |
| Live HTTP / Functional / Security Checks | **37 / 37 effective behaviors verified** (2 initial script assertions flagged the flashed delete toast string; confirmed via clean second GET that both temp records were deleted) |
| Live Headless Chrome Console Errors | **0** |
| Live Failed Network Requests (4xx/5xx) | **0** |
| Live Broken Images | **0** (all images loaded on `/login`, `/dashboard`, `/billing`, `/products`, `/inventory`) |
| Live Horizontal Overflow | **0** (tested `1440×900` desktop & `390×844` mobile) |
| Local Automated Tests (`python -m pytest -v`) | **21 / 21 PASSED** (isolated in-memory SQLite DB) |
| Database Persistence on Render | **EPHEMERAL — Action Required** (SQLite resets on restart/redeploy) |
| Live Cookie `Secure` Flag | **MISSING on current live deploy — Action Required** (fix applied locally in `app.py`, not yet pushed/redeployed) |
| Overall Project Completion | **92%** *(full feature set working; remaining 8% = persistent PostgreSQL, redeploying `app.py` production auto-detection, setting `SECRET_KEY` & `FLASK_ENV=production` in Render dashboard)* |

---

## 1. Features Verified Successfully (Actually Tested Live)

### Authentication & Role-Based Access Control
- **Admin Login (`admin` / `Admin@123`)**: Verified live → `HTTP 302 → /dashboard`.
- **Admin Logout (`POST /logout` with CSRF)**: Verified live → `HTTP 302 → /login`.
- **Cashier Login (`cashier` / `Cashier@123`)**: Verified live → `HTTP 302 → /billing`.
- **Cashier Logout (`POST /logout` with CSRF)**: Verified live → `HTTP 302 → /login`.
- **RBAC Restrictions (Cashier)**: Verified live:
  - `/dashboard` → `302 → /billing`
  - `/products` → `302 → /billing`
  - `/suppliers` → `302 → /billing`
  - `/inventory` → `302 → /billing`
  - `/reports` → `302 → /billing`
  - `/users` → `302 → /billing`
  - `/api/dashboard` → `HTTP 403`
  - `/api/reports` → `HTTP 403`
  - `/billing` → `HTTP 200`, `/sales` → `HTTP 200`

### Dashboard KPI Cards & Plotly Charts
- `/dashboard` rendered `HTTP 200` (`109,784` bytes), **16/16 images loaded**, **5/5 Plotly charts rendered** (`15` `svg.main-svg` layers on both desktop and mobile).
- `/api/dashboard?period=30d` returned live SQLite metrics:
  - Revenue: **₹112,586.45** (`+24.9%` vs prev)
  - Sales: **151** (`+7.9%` vs prev)
  - Products: **58**
  - Avg Bill Value: **₹745.61** (`+15.8%` vs prev)
  - Low Stock: **9** (`2` out of stock)
  - Near Expiry: **19** (`2` expired)
  - Charts returned: `category_share`, `daily_revenue`, `inventory_overview`, `monthly_revenue`, `top_products`.

### Product Management
- `/products` rendered `HTTP 200`, **12/12 visible thumbnails loaded**.
- Live CRUD tested with temporary record `Audit Temp Berry Pack` (`id=59`):
  - **Create** → succeeded (`id=59` visible in search `/products?q=Audit+Temp+Berry+Pack&category=Fruits`)
  - **Search & Category Filter** → succeeded
  - **Edit** → renamed to `Audit Temp Berry Pack Edited` (`price=125.50`, `stock=20`), verified
  - **Delete** → confirmed permanently deleted on subsequent GET (`Temp product still in DB? False`; `total_products` restored to `58`).

### Supplier Management
- `/suppliers` rendered `HTTP 200`.
- `/api/suppliers/<id>/products` returned `HTTP 200` with `7` linked products.
- Live CRUD tested with temporary supplier `Audit Temp Growers Ltd` (`id=8`):
  - **Create**, **Search**, **Edit**, and **Delete** all succeeded (`Temp supplier still in DB? False`).

### POS Billing & Validation (Non-Destructive Live + Full Atomic Test Locally)
- `/billing` rendered `HTTP 200`, **58/58 product images loaded**, zero overflow on desktop and mobile.
- Live API checkout guardrails tested directly on Render (all rejected with `HTTP 400`):
  - Missing CSRF token → `400`
  - Expired product → `400`
  - Out-of-stock product → `400`
  - Insufficient stock (`quantity: 99999`) → `400`
  - Negative quantity (`quantity: -2`) → `400`
  - Invalid discount (`150%`) → `400`
- **Multi-product checkout, discount calculation, invoice persistence, atomic stock deduction & rollback**: Verified via local `pytest` (`tests/test_billing.py` — 7/7 passed). *(A live checkout against real production stock was intentionally skipped to avoid creating an undeletable historical invoice on the production database.)*

### Invoice HTML & PDF Download
- Seeded live invoice **`#616`**:
  - HTML invoice (`/billing/invoice/616`) → `HTTP 200`
  - PDF download (`/billing/invoice/616/pdf`) → `HTTP 200`, `Content-Type: application/pdf`, valid `%PDF-` header (`2,939` bytes).

### Inventory Alerts
- All 6 tabs verified live (`HTTP 200`, all thumbnails loaded):
  - `low_stock`, `out_of_stock`, `near_expiry`, `expired`, `slow_moving`, `all`.
- Counts match `/api/dashboard` (`9` low stock, `2` out of stock, `19` near expiry, `2` expired).

### Sales History & CSV Exports
- `/sales` rendered `HTTP 200`.
- All 6 CSV exports verified live (`HTTP 200`, non-empty CSV payload):
  - `/products/export` (`5,707` bytes)
  - `/products/template-csv` (`241` bytes)
  - `/sales/export` (`47,042` bytes)
  - `/inventory/export` (`6,759` bytes)
  - `/reports/export/daily` (`1,459` bytes)
  - `/reports/export/monthly` (`344` bytes)

### Analytics & Reports
- `/reports` and `/reports?view=quantity&period=this_month` rendered `HTTP 200`, **4/4 Plotly charts rendered** (`12` `svg.main-svg` layers) on both desktop and mobile.
- `/api/reports?period=30d&view=revenue` returned: `revenue=112586.45`, `bills=151`, `avg=745.61`, `stock_turnover=0.42`, `top_category=Grains (21.49%)`.

### Responsive Layout (Headless Chrome Live Checks)
- **Desktop (`1440×900`)**: No horizontal overflow on `/login`, `/dashboard`, `/billing`, `/products`, `/inventory`, `/reports`, `/suppliers`, `/users`.
- **Mobile (`390×844`)**: No horizontal overflow (`scrollW == clientW == 390`) on `/login`, `/dashboard`, `/billing`, `/products`, `/inventory`, `/reports`.
- **Browser Console / Network**: `0` JS errors, `0` failed HTTP requests.

### CSRF Protection, Error Handling & Security Headers
- `POST /login` without CSRF token → `HTTP 400` with clean standalone error page (no `AnonymousUserMixin` crash, no traceback).
- `GET /this-page-does-not-exist-audit` → `HTTP 404` with clean error page (no Werkzeug debugger leak).
- Security response headers present on live site:
  - `X-Content-Type-Options: nosniff`
  - `X-Frame-Options: SAMEORIGIN`
  - `Referrer-Policy: strict-origin-when-cross-origin`
- Session cookie flags currently live: `HttpOnly=True`, `SameSite=Lax`, **`Secure=False`** (see Security Issues below).

---

## 2. Features Not Tested Mutatively on Production (Explicitly Noted)

To avoid altering production data or locking demo accounts:
- **Live multi-product checkout creation** (skipped writing a permanent sale to prod DB; verified via `pytest`).
- **Live CSV product import upload** (skipped mutating prod catalog; verified via `pytest` in `test_products.py`).
- **Live Quick Restock submission** (modal/tab renders cleanly; stock not mutated on prod).
- **Live User create/deactivate/delete** (`/users` renders cleanly; demo accounts left untouched; inactive-user login verified via `pytest`).
- **Manual print dialog trigger** (`window.print()` CSS present; PDF endpoint verified directly).

---

## 3. Bugs Found & Fixed

1. **Duplicate `charset=utf-8` on CSV export header (`utils/csv_utils.py`)**
   - *Observed live:* `Content-Type: text/csv; charset=utf-8; charset=utf-8`
   - *Cause:* Flask automatically appends `; charset=utf-8` when `mimetype` starts with `text/`.
   - *Fix applied locally:* Changed `mimetype="text/csv; charset=utf-8"` → `mimetype="text/csv"` in `utils/csv_utils.py`.
2. **Production environment fallback risk on Render (`app.py`)**
   - *Observed live:* `Set-Cookie` lacked the `Secure` flag, indicating the live Render service did not boot under `ProductionConfig` (likely deployed manually without `FLASK_ENV=production` / `SESSION_COOKIE_SECURE=true`, falling back to `DevelopmentConfig` where `DEBUG = True`).
   - *Fix applied locally:* Updated `create_app()` in `app.py` to default to `"production"` automatically whenever Render's `RENDER=true` environment variable is present, and log a clear warning if `SECRET_KEY` is unset in production.
   - *Action needed:* Commit & push these 2 fixes to GitHub so Render redeploys them, **and** explicitly set `FLASK_ENV=production`, `FLASK_DEBUG=false`, `SESSION_COOKIE_SECURE=true`, and a strong random `SECRET_KEY` in Render's Environment tab.

*(Note: In the first automated audit script run, `deleted=False` was a false positive because the flashed success toast message `"Product 'Audit Temp Berry Pack Edited' deleted successfully."` still contained the record name in the HTML immediately after redirect. A clean second GET confirmed both temp records were permanently deleted.)*

---

## 4. Database Persistence Audit (CRITICAL)

- **Engine currently used on Render:** SQLite (`database/greenleaf.db`).
- **Evidence:** Live Render DB has `58` products and `151` 30-day sales (`620` seeded baseline), whereas the local machine DB has `59` products and `621` sales — confirming Render creates its own fresh SQLite file via `python seed_data.py`.
- **Does Render use an ephemeral filesystem?** **YES.** `render.yaml` specifies `plan: free` with **no persistent disk (`disks:`)** and **no `DATABASE_URL`**. Render free web services do not support persistent disks.
- **Is `database/greenleaf.db` persistent?** **NO.**
- **Impact of redeploy or container restart:** **All new sales, invoices, products, suppliers, stock changes, and user accounts created on Render WILL be erased** when Render redeploys, restarts, or replaces the free-tier container. `python seed_data.py` then silently re-seeds the baseline demo data.
- **Safest Persistent Solution (Recommended):**
  1. In Render dashboard: **New + → PostgreSQL** (Free or paid tier) → **Create Database**.
  2. Copy the **Internal Database URL**.
  3. Open Web Service **greenleaf-grocers → Environment → Add `DATABASE_URL`**.
  4. Redeploy. *(Your `config.py` and `requirements.txt` already support PostgreSQL via `psycopg2-binary`, normalize legacy `postgres://` URLs, and only apply SQLite's `check_same_thread` argument when using SQLite.)*
  - *Alternative (keeping SQLite):* Upgrade to a paid Render instance with a mounted **Persistent Disk** at `/opt/render/project/src/database`, or host on PythonAnywhere.

---

## 5. Security Issues & Hardening Recommendations

| Severity | Finding | Status |
| :--- | :--- | :--- |
| **HIGH** | Live `Set-Cookie` lacks `Secure` flag → live Render instance appears to be missing `FLASK_ENV=production` / `SESSION_COOKIE_SECURE=true`, risking `DevelopmentConfig` (`DEBUG=True`) fallback | **Fix applied locally in `app.py`**, must push & set env vars in Render |
| **MEDIUM** | `config.py` contains a hardcoded dev fallback `SECRET_KEY` string if the env var is omitted | Ensure strong random `SECRET_KEY` is set in Render Environment (warning log added in `app.py`) |
| **MEDIUM** | Public demo credentials (`admin/Admin@123`, `cashier/Cashier@123`) are shown on `/login` for portfolio demo convenience | Fine for student demo; remove quick-fill box & rotate passwords before real store use |
| **LOW** | No rate limiting on `/login` | Consider `Flask-Limiter` for future production hardening |
| **INFO** | Security headers (`nosniff`, `SAMEORIGIN`, `Referrer-Policy`), CSRF protection, Werkzeug password hashing, SQLAlchemy parameterized queries, `HttpOnly` + `SameSite=Lax` cookies, and CSV formula-injection escaping are all active and verified | Passed |

---

## 6. Remaining Work

1. **Push local fixes (`app.py`, `utils/csv_utils.py`, `LIVE_DEPLOYMENT_AUDIT.md`)** to GitHub so Render redeploys them.
2. **Set Render Environment Variables** (`FLASK_ENV=production`, `FLASK_DEBUG=false`, `SESSION_COOKIE_SECURE=true`, strong `SECRET_KEY`) and verify the live `Set-Cookie` header includes `Secure`.
3. **Migrate Render database to PostgreSQL** (set `DATABASE_URL`) so runtime sales, products, and users survive restarts/redeploys.
4. *(Optional)* Add a **Live Demo** badge pointing to `https://greenleaf-grocers-ri5w.onrender.com` at the top of `README.md`.
5. *(Optional)* Add `Flask-Limiter` on `/login` and remove public demo credential quick-fill before real commercial use.

---

## 7. Automated Test Verification

Local test suite (`python -m pytest -v`) run against isolated in-memory SQLite (`TestingConfig`):
- **`21 passed, 0 failed`** (`test_auth.py`: 7, `test_billing.py`: 7, `test_products.py`: 4, `test_reports.py`: 3).
- 2 harmless third-party deprecation warnings (Python/ReportLab internals).

---

## 8. Final Project Completion Assessment

**92% Complete** — Based on actual verified evidence:
- Core features, UI/UX, POS, PDF invoices, CSV exports, analytics, RBAC, CSRF, responsive layouts, docs, screenshots, GitHub repo, live Render deployment, and 21/21 automated tests are complete and working.
- Remaining **8%**: Persistent PostgreSQL setup on Render (`DATABASE_URL`), pushing the `app.py`/`csv_utils.py` fixes, and explicitly configuring production env vars on Render (`Secure` cookie verification).
