# 5-Minute Demo Script — GreenLeaf Grocers

## 0:00 – 0:45 | Introduction & Problem
- Open **http://127.0.0.1:5000** on the Login screen.
- Explain the problem: GreenLeaf Grocers used paper registers and spreadsheets, causing stock-outs, expired stock, and billing errors.
- Point out security: salted password hashing, CSRF protection, and role-based access enforced on the server.

## 0:45 – 1:45 | Admin Dashboard & Inventory Management
- Log in as **`admin` / `Admin@123`**.
- Walk through the **5 KPI cards** (30-day revenue, average bill value, stock turnover, low-stock count, top category share), **Inventory Alerts**, and **Today's Sales**.
- Go to **Products**: search by name, filter by **Low Stock** and **Expired**, and explain **soft delete** (`is_active = False` preserves old bills).
- Open **Suppliers** briefly to show normalized foreign-key relationships.

## 1:45 – 2:30 | Bulk CSV Import (Atomic Validation)
- Go to **CSV Import**, click **Download Sample CSV**.
- Mention that invalid rows return exact row numbers (e.g., Row 3, Row 4) and **zero rows are imported** if even one row fails.

## 2:30 – 3:45 | Cashier POS Billing, Access Control & PDF Invoice
- Log out and sign in as **`priya` / `Cashier@123`**.
- Show the **Cashier Dashboard** (only Priya's own bills for today).
- Try typing **`/admin/dashboard`** or **`/reports`** in the address bar → show the custom **403 Forbidden** page (proving server-side enforcement!).
- Click **New Bill**:
  - Show that **Expired** and **Out of Stock** products are blocked.
  - Add 2–3 items, change quantity, enter a flat discount, and click **Confirm & Save Bill**.
- On the **Invoice View**, click **Print** preview, **Download PDF** (ReportLab), and **Download CSV**.

## 3:45 – 4:40 | Analytics & Reports (Admin)
- Log back in as **`admin` / `Admin@123`** and open **Reports**.
- Switch presets (**30D → 6M**) and toggle **Revenue (₹) ↔ Quantity (Units)**.
- Highlight:
  - Daily sales line chart & Monthly trend bar chart
  - Top 10 best sellers & Category-wise donut chart
  - Explicit **Stock Turnover** estimation formula note
  - Slow-moving (<5 units in 30 days), Low stock, Expired & Expiring-within-15-days tables
  - **Export CSV** dropdown

## 4:40 – 5:00 | Code Architecture & Automated Tests
- Show the clean `app/` structure (`models/`, `routes/`, `reports/`, `utils/`, `templates/`), mention `MoneyType` integer paise design.
- Run `pytest -v` in the terminal to prove all automated tests pass on a separate test database.
