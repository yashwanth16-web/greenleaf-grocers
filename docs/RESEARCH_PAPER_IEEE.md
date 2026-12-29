# Design and Evaluation of a Transactional Inventory, Billing, and Analytics Web System for Small Grocery Retailers

*Data Analyst Internship at Unified Mentor · Academic Year: 2026–2027*

**Submitted by**  
**KARAMALA DIVYA YASWANTH**  
UMID: `UMID150826105841`  
Internship Role: Data Analyst Intern · Organization: Unified Mentor  
Internship Duration: 20/08/2026 – 20/02/2027  
Bachelor of Technology (B.Tech), Department of Computer Science and Engineering  
Vellore Institute of Technology (VIT), Vellore

---

*Abstract*—Most small neighborhood grocery stores still keep track of their daily business with paper notebooks and copied spreadsheets. It works up to a point, yet small problems quietly pile up. Popular items run out before anyone thinks to reorder them. Packets expire at the back of a shelf and still get sold during the evening rush. Manual discounts turn into billing mistakes, and at the end of the month the owner cannot easily tell which cashier handled a bill or which products bring in the most profit. This paper presents **GreenLeaf Grocers**, a web application built to replace those manual habits without relying on paid enterprise software. It combines a role-based Flask web app for counter work with a companion Streamlit interface hosted on Streamlit Community Cloud, both running on the same backend. Because normal floating-point numbers lose tiny fractions when adding decimal rupee amounts, a custom SQLAlchemy `MoneyType` stores currency as exact integer paise in SQLite while handing clean `Decimal` values to Python. During checkout, stock deduction and bill creation happen inside a single atomic transaction; expired goods are blocked, and if any item fails, the whole bill rolls back. On a seeded six-month dataset (560 bills, 56 products across 7 categories, 7 suppliers, and Rs. 3,33,670.00 in total revenue), the dashboard flags 11 low-stock items, 4 expired items, 12 products expiring within 15 days, and 10 slow-moving items. All 16 automated `pytest` tests pass on an isolated in-memory database.

*Index Terms*—Grocery retail, inventory management, point-of-sale billing, exact currency arithmetic, role-based access control, Flask, SQLAlchemy, Streamlit, SQLite, retail analytics.

---

## I. INTRODUCTION

Walk into almost any local grocery store in India and you will usually see a ruled bill book sitting right beside the weighing scale, sometimes paired with a spreadsheet updated on weekends. Shopkeepers stick with that setup because commercial ERP packages charge recurring fees and take effort to learn. The downside shows up in small daily leaks. When milk or dal moves faster than expected, the shelf empties before anyone calls the distributor. Perishables slip past their expiry date at the back of a rack and still get rung up at a busy hour. Discounts calculated mentally are easy to get wrong by a rupee or ten. Worst of all, when closing the register at month-end, the owner sees a cash total but has no quick answer for which category actually drives revenue or which products barely sold over the last thirty days.

GreenLeaf Grocers was built to solve those five practical headaches inside one readable web application. Instead of adding unnecessary microservices, the project relies on a familiar Python stack: Flask, SQLAlchemy, and SQLite for the core web server [1], [2], [4]; `pandas` and Plotly for reporting and charts [6], [7]; ReportLab for printable PDF invoices [8]; and Streamlit Community Cloud for cloud deployment [9]. Every rule is checked on the server rather than just hidden in the page layout, and the core logic is verified by automated tests [10].

## II. EXISTING APPROACHES AND TRADE-OFFS

Small grocers generally pick between paper registers, spreadsheets, or paid cloud point-of-sale (POS) systems. Paper costs almost nothing and keeps working if the power goes out, yet it cannot search products, deduct stock automatically, warn about expiry dates, or summarize six months of bills in seconds. Spreadsheets speed up basic sums, but one accidental edit can break a formula, nothing stops a negative price or an oversized discount from being typed in, and binary floating-point math can introduce small rounding errors [3]. Commercial SaaS POS software handles all of this well, though monthly subscriptions and closed source code make it hard for small shops and student projects to adopt. Table I lays out those differences side by side.

| Capability | Paper | Sheets | SaaS | Ours |
|---|---|---|---|---|
| Exact INR money | Manual | Drift | Yes | Paise |
| Atomic stock update | No | No | Yes | 1 TXN |
| Expiry billing block | No | No | Paid | Yes |
| Server RBAC (403) | No | Weak | Yes | Yes |
| CSV atomic import | No | Manual | Varies | Yes |
| Charts & PDF bills | No | Static | Paid | Yes |
| Automated tests | No | No | Closed | 16/16 |
| Software cost | Free | Low | Monthly | Free |

*TABLE I: Practical comparison of small-retail tracking approaches.*

## III. SYSTEM ARCHITECTURE

The project is organized into three layers: presentation, business and analytics logic, and database persistence (Fig. 1). Keeping them separate makes it easy to test each part or swap an interface later without rewriting core rules.

![Fig. 1. Layered dual-interface architecture sharing one transactional backend and exact-paise SQLite schema.](figures/fig1_architecture.png)

### A. Flask Counter Web Application

The main counter interface uses Flask’s application factory (`create_app`) and divides routes across six blueprints: `auth`, `admin`, `products`, `suppliers`, `billing`, and `reports` [1]. Separate config classes keep automated tests inside an in-memory database so test runs never touch store records. Bootstrap 5 keeps pages comfortable on both laptops and tablets, and a print stylesheet automatically hides menus when printing a bill.

### B. Companion Streamlit Cloud Front End

While preparing cloud hosting, one practical limitation stood out: Streamlit Community Cloud runs Streamlit scripts, not Flask WSGI servers [9]. Rather than duplicating business logic, a compact `streamlit_app.py` entry point imports the same SQLAlchemy models, `MoneyType`, validators, analytics functions, and ReportLab PDF builder. On a fresh container with no database file yet, it creates the tables and runs the fixed-seed script automatically.

## IV. DATABASE AND CURRENCY DESIGN

### A. Normalized Relational Schema (3NF)

The SQLite database is normalized into five tables to avoid repeated supplier details and preserve clean sales records (Table II). Foreign keys connect products to suppliers, bills (`sales`) to the cashier who created them (`users`), and line items (`sale_items`) to both a bill and a product. Indexes on `sale_date` and `product_id` keep date-range and product-velocity queries fast as records grow.

| Table | PK | FK(s) | Key Constraints / Index |
|---|---|---|---|
| `users` | `user_id` | — | `username UNIQUE`; role check |
| `suppliers` | `supplier_id` | — | `name UNIQUE`; phone, email |
| `products` | `product_id` | `supplier_id` | `price>0`; `qty>=0`; `reorder>=0` |
| `sales` | `sale_id` | `user_id` | `disc>=0`; `idx(sale_date)` |
| `sale_items` | `sale_item_id` | `sale, product` | `qty>0`; `idx(product_id)` |

*TABLE II: Normalized 3NF SQLite schema and constraints.*

Three practical safeguards protect historical records from quiet corruption. First, SQLite accepts foreign-key syntax without enforcing it unless `PRAGMA foreign_keys = ON` runs on every connection [4]; a SQLAlchemy connect listener turns it on automatically. Second, `sale_items.price` records a snapshot of the price at checkout time so future price changes never rewrite old receipts. Third, deleting a product only sets `is_active = False` (soft deletion), keeping past invoices readable while hiding discontinued items from new bills.

### B. Exact INR Money with Integer Paise

Standard IEEE 754 floats cannot store `0.10` or `0.20` exactly [3], which is why Python prints `0.1 + 0.2 = 0.30000000000000004`. Over hundreds of grocery bills, those tiny errors start showing up as one-paisa mismatches. Our custom SQLAlchemy `MoneyType` avoids that completely by converting rupees into exact integer paise before writing to SQLite and converting them back into quantized `Decimal` rupees when reading them out:

```python
paise = int((Decimal(str(rs))*100).to_integral_value(ROUND_HALF_UP))
rs    = (Decimal(paise)/Decimal('100')).quantize(Decimal('0.01'))
```

SQLite performs exact integer `SUM()` and `CHECK` comparisons, while Indian number formatting (such as `Rs. 1,23,456.50`) is applied only when displaying values to the user.

## V. SECURITY AND TRANSACTIONAL BILLING

### A. Server-Side Access Control and CSRF

Passwords are saved only as salted Werkzeug hashes, and Flask-WTF adds CSRF tokens to every POST request, including logout [5]. Session cookies use `HttpOnly` and `SameSite=Lax`, and login redirects verify that any target stays local. Simply hiding links in HTML never stops someone from typing a URL directly, so Python decorators return a custom HTTP `403 Forbidden` page whenever a cashier tries to open an admin page or another cashier’s bill.

### B. Atomic Multi-Item Checkout

At checkout, the browser sends only product IDs, quantities, and an optional flat discount. The server looks up the real prices from SQLite, merges duplicate lines, blocks expired or inactive products, keeps the discount within `[0, subtotal]`, and deducts stock with a conditional SQL update:

```sql
UPDATE products SET stock_qty = stock_qty - :q
 WHERE product_id = :id AND is_active = 1 AND stock_qty >= :q;
```

If any line fails validation or updates zero rows, `db.session.rollback()` cancels the whole invoice and restores any earlier stock deductions. Stock can never go negative, and half-saved bills cannot occur.

### C. All-or-Nothing CSV Import and PDF Bills

Half-loaded CSV uploads leave inventory tables in a confusing state. Our importer validates every row first—headers, positive prices (up to two decimals), whole-number stock, `YYYY-MM-DD` dates, and matching supplier names—collecting exact row numbers (`Row 2..N`). If even one row has an error, nothing is saved. Completed bills can be printed, downloaded as CSV, or exported as a ReportLab A4 PDF [8]. Early tests showed that built-in Helvetica lacks the Unicode rupee symbol and renders a black square, so PDF invoices print `Rs. ` for clean viewing everywhere.

## VI. ANALYTICS METHODOLOGY

The reporting module loads bills inside the chosen date range into `pandas` DataFrames [6], aggregating in integer paise so totals always match invoice headers exactly. Along with total revenue ($R$), average bill value ($R / N$), low-stock count (`stock_qty <= reorder_level`), and top category share (%), the app reports an explicitly labeled stock-turnover estimate. Because the database tracks current stock counts rather than a separate daily restock log, it assumes no restocks during the selected window: `Opening_est = Closing + U_sold`, `Avg = (Opening_est + Closing) / 2`, and `Turnover = U_sold / Avg`. Operational alerts also list expired items, items expiring within 15 days, and slow movers selling fewer than 5 units in the past 30 days.

## VII. EXPERIMENTAL RESULTS

Using a fixed random seed (`SEED = 42`), `seed_data.py` generated 7 suppliers, 56 realistic grocery products across 7 categories, 3 staff accounts (1 admin, 2 cashiers), and 560 completed bills covering July to December 2026. Table III lists the resulting KPIs.

| Metric | Last 30 Days | Full 180 Days |
|---|---|---|
| Total revenue | Rs. 82,749.00 | Rs. 3,33,670.00 |
| Discounts granted | Rs. 660.00 | Rs. 3,365.00 |
| Completed bills | 158 | 560 |
| Units sold | 798 | 2,949 |
| Average bill value | Rs. 523.73 | Rs. 595.84 |
| Closing active stock | 1,552 units | 1,552 units |
| Est. average stock | 1,951.0 | 3,026.5 |
| Stock turnover | 0.41x | 0.97x |
| Top category share | Grains (27.6%) | Grains (27.9%) |

*TABLE III: Empirical KPIs from the 180-day seeded dataset.*

![Fig. 2. Monthly revenue and bill volume (Jul–Dec 2026) alongside 60-day daily revenue and 7-day rolling mean.](figures/fig2_sales_trend.png)

Monthly sales rose from 40 bills (`Rs. 23,596.00`) in July to 145 bills (`Rs. 87,542.00`) in November and 151 bills (`Rs. 79,273.00`) in December (Fig. 2). Looking closely at category mix (Fig. 3), *Fresh Produce* sold the highest share of units (`18.9%`, 556 units) yet contributed the smallest share of revenue (`8.5%`, `Rs. 28,788.00`) because produce items cost less per pack. *Grains & Pulses*, on the other hand, led revenue at `27.9%` (`Rs. 94,020.00`), driven by *Sona Masoori Rice (5 kg)* at `Rs. 25,920.00`.

![Fig. 3. Category share (revenue vs. units) and top 10 products by gross revenue over 180 days.](figures/fig3_categories_top10.png)

![Fig. 4. Active inventory alert counts (n = 56 SKUs) and 30-day SKU sales velocity histogram.](figures/fig4_inventory_health.png)

Fig. 4 summarizes shelf health across all 56 active products: 34 items sit comfortably in stock, while automated alerts flag 11 low-stock items (2 already at zero), 4 expired items blocked from checkout, 12 products expiring within 15 days, and 10 slow movers selling under 5 units over the last 30 days. Both running interfaces are shown in Fig. 5.

## VIII. VERIFICATION AND LESSONS

Sixteen automated `pytest` tests run against an isolated in-memory SQLite database [10], checking every key rule with a 100% pass rate (Table IV).

| Test Group | N | Key Checks | Pass |
|---|---|---|---|
| Auth & RBAC | 5 | Redirect, 401, 403, unique user | 5/5 |
| Billing TXN | 6 | Decimal, cap, rollback, expiry, PDF | 6/6 |
| CSV & Delete | 5 | Row errors, soft delete, reports | 5/5 |
| **Total** | **16** | **Isolated `:memory:` SQLite** | **16/16** |

*TABLE IV: Automated `pytest` verification summary.*

Testing in a real browser also caught one bug that unit tests alone missed: Flask returned HTTP `200`, yet Plotly charts stayed blank with `ReferenceError: Plotly is not defined` because the script tag loaded at the bottom of the template after Plotly’s inline chart call. Bundling the exact matching `plotly.min.js` (v7.3.0) inside `<head>` fixed the load order and made charts render reliably offline with zero console errors.

## IX. LIMITATIONS AND FUTURE WORK

Two practical limitations remain. First, free Streamlit Community Cloud containers clear local SQLite storage when they sleep or restart; auto-seeding restores the seeded data cleanly, but a real store should move to managed PostgreSQL. Second, adding a `stock_movements` table for deliveries and wastage would turn the stock-turnover estimate into an exact measure. Good next additions include a 7-day sales forecast, barcode scanner input, low-stock email alerts, and Docker packaging.

## X. CONCLUSION

GreenLeaf Grocers shows that small shops do not need costly enterprise suites to get dependable billing and useful sales insights. Using a clean, readable Python stack—Flask, SQLAlchemy, SQLite, `pandas`, Plotly, ReportLab, and Streamlit—the application stores money safely as integer paise, prevents expired sales and overselling inside single SQL transactions, enforces server-side permissions, and raises timely inventory alerts across both local and cloud deployments.

## REFERENCES

[1] Pallets Projects, *Flask Web Framework Documentation (v3.1)*. Available: https://flask.palletsprojects.com/  
[2] SQLAlchemy Authors, *SQLAlchemy 2.0 ORM and Core Documentation*. Available: https://docs.sqlalchemy.org/  
[3] IEEE Computer Society, *IEEE Standard for Floating-Point Arithmetic*, IEEE Std 754-2019, 2019.  
[4] SQLite Consortium, *SQLite Foreign Key Support*. Available: https://www.sqlite.org/foreignkeys.html  
[5] OWASP Foundation, *Cross-Site Request Forgery Prevention and Access Control Cheat Sheets*. Available: https://cheatsheetseries.owasp.org/  
[6] W. McKinney, “Data structures for statistical computing in Python,” in *Proc. 9th Python in Science Conf.*, 2010, pp. 56–61.  
[7] Plotly Technologies Inc., *Plotly Python Graphing Library*. Available: https://plotly.com/python/  
[8] ReportLab Europe Ltd., *ReportLab PDF Generation Toolkit User Guide*. Available: https://www.reportlab.com/docs/  
[9] Snowflake Inc., *Streamlit Community Cloud Documentation*. Available: https://docs.streamlit.io/  
[10] H. Krekel *et al.*, *pytest: Simple Powerful Testing with Python*. Available: https://docs.pytest.org/
