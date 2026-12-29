# GreenLeaf Grocers — Inventory & Sales Management System

A full-stack retail web application built with **Python, Flask, SQLAlchemy, SQLite, pandas, Plotly, ReportLab, and Bootstrap 5** to replace paper registers and spreadsheets at GreenLeaf Grocers.

## ✨ Key Features

- **Role-Based Access Control (server-enforced)**: Admin and Cashier roles protected with Flask-Login, salted password hashing (`werkzeug.security`), and CSRF tokens (`Flask-WTF`).
- **Exact INR Currency Handling**: Stored as exact integer **paise** inside SQLite via a custom `MoneyType`, eliminating floating-point rounding bugs (`0.1 + 0.2 != 0.3`).
- **Atomic POS Billing**: Multi-item billing with search, flat discount validation, live totals, expired-product blocking, and atomic conditional stock deduction (all-or-nothing transaction rollback).
- **Inventory & Supplier Management**: Search by name, filter by category and stock status, soft-delete (deactivate) products so old sales stay intact, bulk CSV import with row-level error reporting and atomic rollback.
- **Invoices**: Print-ready view, ReportLab **PDF invoice download**, and **CSV export** per bill (accessible only to admins or the cashier who created the bill).
- **Analytics Dashboard**: KPI cards, daily & monthly sales trends, Top 10 products (revenue/quantity toggle), category share donut chart, slow-moving (<5 units / 30d), low stock, and expiry alerts (expired & ≤15 days).
- **Custom Error Pages**: Friendly `403`, `404`, and `500` pages (never exposes tracebacks).

---

## 🗄️ Entity-Relationship Diagram

```mermaid
erDiagram
    USERS ||--o{ SALES : "creates"
    SUPPLIERS ||--o{ PRODUCTS : "supplies"
    SALES ||--|{ SALE_ITEMS : "contains"
    PRODUCTS ||--o{ SALE_ITEMS : "billed in"

    USERS {
        int user_id PK
        string username UK "unique, not null"
        string password_hash "not null"
        string role "admin | cashier"
    }

    SUPPLIERS {
        int supplier_id PK
        string name UK "not null"
        string phone "not null"
        string email "not null"
    }

    PRODUCTS {
        int product_id PK
        string name "not null"
        string category "not null"
        int unit_price "paise (> 0)"
        int stock_qty ">= 0"
        int reorder_level ">= 0"
        date expiry_date "nullable"
        int supplier_id FK
        bool is_active "soft-delete flag"
    }

    SALES {
        int sale_id PK
        date sale_date "indexed"
        time sale_time "not null"
        int user_id FK
        int discount "paise (>= 0)"
        int total_amount "paise (>= 0)"
    }

    SALE_ITEMS {
        int sale_item_id PK
        int sale_id FK
        int product_id FK "indexed"
        int quantity "> 0"
        int price "paise snapshot (> 0)"
    }
```

---

## 📁 Folder Structure

```text
├── app/
│   ├── __init__.py          # App factory, extensions, blueprints, error handlers
│   ├── database.py          # SQLAlchemy instance, PRAGMA foreign_keys=ON, MoneyType
│   ├── models/              # User, Supplier, Product, Sale, SaleItem
│   ├── routes/              # auth, admin, products, suppliers, billing, reports
│   ├── reports/             # analytics.py (pandas), charts.py (plotly), pdf_bill.py (reportlab)
│   ├── utils/               # decorators.py, money.py, validators.py
│   ├── templates/           # Jinja2 + Bootstrap 5 responsive UI
│   └── static/              # style.css (with @media print) & billing.js
├── sample_data/
│   └── products_sample.csv  # Sample valid CSV for bulk import
├── docs/
│   ├── PROJECT_REPORT.md    # Design choices, challenges, learnings
│   ├── DEMO_SCRIPT.md       # 5-minute viva presentation script
│   └── TEST_REPORT.md       # Automated pytest report
├── tests/                   # 16+ pytest tests on isolated in-memory SQLite DB
├── config.py                # Dev / Testing / Production configs
├── seed_data.py             # Fixed-seed realistic grocery data generator
├── run.py                   # Application entry point
└── requirements.txt
```

---

## 🚀 Setup & Run Instructions

### Option 1: Run the Flask Web App (Bootstrap 5 + Jinja2)

```powershell
# 1. Create and activate virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r requirements.txt

# 3. Seed realistic sample data (56 products, 7 suppliers, 3 users, 560 sales)
python seed_data.py

# 4. Run the development server
python run.py
```

Open **http://127.0.0.1:5000** in your browser.

### Option 2: Run / Deploy with Streamlit (`streamlit_app.py`)

Because Streamlit Community Cloud runs Streamlit scripts (not Flask/WSGI apps), this repo also includes `streamlit_app.py`, which reuses the exact same SQLAlchemy models, exact-paise money logic, validation, PDF invoice generator, and `pandas` analytics. The database auto-seeds on first launch.

```powershell
streamlit run streamlit_app.py
```

To deploy on **Streamlit Community Cloud**:
1. Go to https://share.streamlit.io and sign in with GitHub.
2. Click **Create app**.
3. Select this repository, branch **`main`** (or **`master`**), and main file path **`streamlit_app.py`**.
4. Click **Deploy!**

To wipe and re-seed the database:
```powershell
python seed_data.py --reset
```

---

## 🔐 Demo Login Credentials

| Role | Username | Password | Access |
|---|---|---|---|
| Admin | `admin` | `Admin@123` | Full access (dashboard, products, suppliers, CSV import, billing, reports) |
| Cashier | `priya` | `Cashier@123` | Cashier dashboard, new bill, own bills only |
| Cashier | `arjun` | `Cashier@123` | Cashier dashboard, new bill, own bills only |

---

## 🧪 Running Tests

```powershell
pytest -v
```

---

## 📊 Stock Turnover Estimation Method

`Stock Turnover = units_sold_in_period / estimated_average_stock`

Because this system tracks live inventory counts rather than daily historical restock ledgers:
- `opening_stock_estimate = closing_stock + units_sold_in_period`
- `estimated_average_stock = (opening_stock_estimate + closing_stock) / 2`

---

## 📸 Screenshots (Placeholders)

- `![Login Page](docs/screenshots/login.png)` — Sign-in page with demo credentials
- `![Admin Dashboard](docs/screenshots/admin_dashboard.png)` — KPI cards, alerts, today's sales
- `![POS Billing](docs/screenshots/pos_billing.png)` — Tablet-friendly multi-item billing screen
- `![Invoice PDF](docs/screenshots/invoice.png)` — Printable bill & PDF invoice download
- `![Analytics Reports](docs/screenshots/reports.png)` — Interactive Plotly charts & CSV exports

---

## 🔮 Optional Next Enhancements (Not Yet Added)

Ask before adding any of these:
1. 7-day sales forecast
2. Barcode scanner input on the billing screen
3. Automated low-stock email alerts
4. Docker containerization (`Dockerfile` & `docker-compose.yml`)
