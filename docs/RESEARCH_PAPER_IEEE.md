# Design and Evaluation of a Transactional Inventory, Billing, and Analytics Web System for Small Grocery Retailers

*Data Analyst Internship at Unified Mentor · Academic Year: 2026–2027*

**Submitted by**  
**KARAMALA DIVYA YASWANTH**  
UMID: `UMID150826105841`  
Internship Role: Data Analyst Intern · Organization: Unified Mentor  
Internship Duration: 20/08/2026 – 20/02/2027  
Bachelor of Technology (B.Tech), Department of Computer Science and Engineering  
Vellore Institute of Technology (VIT), Vellore  

**Repository:** https://github.com/yashwanth16-web/greenleaf-grocers  
**Live Deployment:** https://greenleaf-grocers-kdva9dhmcnsiz3ynfvqdlf.streamlit.app/

---

*Abstract*—Small neighborhood grocery stores still run much of their day-to-day work on paper notebooks and copied spreadsheets. While cheap and familiar, those habits quietly cause recurring headaches: fast-selling items run out before anyone notices, expired packs stay on shelves, manual discounts slip into billing errors, and owners cannot tell who billed what or which goods actually pay the rent. This paper describes **GreenLeaf Grocers**, a web-based inventory, point-of-sale billing, and analytics system designed to replace that workflow without paid enterprise software. The project uses a layered design with two front ends that share one backend: a role-based Flask web application for everyday counter work and a companion Streamlit interface deployed publicly on Streamlit Community Cloud. Because binary floating-point numbers silently drift when adding decimal rupee amounts, we wrote a small SQLAlchemy `MoneyType` that stores prices in SQLite as exact integer paise while giving Python clean `Decimal` rupees. Billing updates stock and saves invoices inside one atomic database transaction, blocks expired goods, and rolls everything back if a single line fails. Tested on a seeded six-month dataset (560 bills, 56 products across 7 categories, 7 suppliers, total revenue Rs. 3,33,670.00), the reporting engine flags 11 low-stock items, 4 expired packs, 12 near-expiry items, and 10 slow movers, and all 16 automated `pytest` checks pass on an isolated in-memory database.

*Index Terms*—Grocery retail, inventory control, point-of-sale billing, exact currency arithmetic, role-based access control, Flask, SQLAlchemy, Streamlit, SQLite, retail analytics.

---

## I. INTRODUCTION

If you step into almost any independent grocery store in an Indian neighborhood, you will usually find two things beside the weighing scale: a ruled counter register for daily bills and, maybe, a spreadsheet that gets updated late on Sunday night. Shopkeepers keep using them because commercial retail ERP suites cost money every month and take days to learn. The trade-off, however, shows up in small daily leaks. When milk or dal sells faster than usual, the shelf sits empty before anyone phones the distributor. Perishable goods expire at the back of the rack and still get scanned during a busy evening rush. Staff subtract discounts by hand and occasionally miss a rupee or ten. Worst of all, at month-end, the owner knows roughly how much cash is in the drawer but has little idea which category carries the store or which items have barely moved in thirty days.

We built **GreenLeaf Grocers** to fix those five everyday problems inside one straightforward, readable web application that a small shop—or a student demonstrating the software—can actually understand and maintain. Rather than piling on unnecessary microservices, we chose a well-known Python stack: Flask with SQLAlchemy and SQLite for the core web application [1], [2], [4], `pandas` and Plotly for analysis [6], [7], ReportLab for printable PDF bills [8], and Streamlit Community Cloud for a quick public deployment [9]. Every business rule is enforced on the server, not merely disguised behind hidden buttons, and verified with automated tests [10].

The rest of this paper walks through how the system relates to existing options (Section II), how we structured the two front ends over a single backend (Section III), why we stored rupees as integer paise in SQLite (Section IV), how transactions and permissions keep bills trustworthy (Section V), how the analytics KPIs are calculated—including an honest estimate for stock turnover (Section VI), what the six-month dataset actually showed (Section VII), and the real bugs our tests and browser checks caught along the way (Section VIII).

## II. RELATED WORK AND PRACTICAL TRADE-OFFS

Most small grocers choose among paper notebooks, spreadsheets, and paid cloud point-of-sale (POS) platforms. Paper costs almost nothing and survives power cuts, yet it offers no search, no stock deduction, no expiry warning, and no way to summarize six months of sales without hours of counting. Spreadsheets help with totals, but concurrent edits break formulas, nothing stops a cashier from typing a negative price or forgetting a discount limit, and Excel’s standard binary floating-point representation can surprise careful auditors [3]. Commercial SaaS POS tools solve these problems well, though their recurring subscriptions, proprietary formats, and closed codebases often put them out of reach for micro-retailers and academic learners.

Table I summarizes those trade-offs side by side. Our goal was not to out-feature an enterprise supermarket suite; it was to deliver the core reliability guarantees—exact money math, atomic stock updates, expiry checks, proper access control, bulk CSV validation, PDF invoices, and clear charts—in clean, open-source Python code.

| Capability | Paper Ledger | Spreadsheets | Paid POS SaaS | GreenLeaf Grocers |
|---|---|---|---|---|
| Exact INR arithmetic | Manual | Drift-prone | Yes | Yes (integer paise) |
| Atomic multi-item stock update | No | No | Yes | Yes (one SQL transaction) |
| Blocks expired goods at checkout | No | No | Paid tier | Yes (server-checked) |
| Server-enforced role access | No | Weak | Yes | Yes (HTTP 403 guard) |
| All-or-nothing CSV import | No | Manual paste | Varies | Yes (row-numbered errors) |
| Interactive charts & PDF bills | No | Static | Paid tier | Yes (Plotly + ReportLab) |
| Automated test coverage | None | None | Closed | 16 / 16 `pytest` passed |
| Software license cost | Free | Low | Monthly fee | Open-source / free tier |

*TABLE I: Practical comparison of retail tracking approaches.*

## III. SYSTEM ARCHITECTURE

We separated the codebase into three clear layers—presentation, business/analytics logic, and persistence—so each piece can be read, tested, or swapped without breaking the others (Fig. 1).

![Fig. 1. Layered dual-interface architecture sharing one backend.](figures/fig1_architecture.png)

### A. Flask Web Application

The primary counter interface uses Flask’s application factory (`create_app`) and splits routes across six blueprints: `auth`, `admin`, `products`, `suppliers`, `billing`, and `reports` [1]. Keeping separate configuration classes (`DevelopmentConfig`, `TestingConfig`, and `ProductionConfig`) ensures automated tests always point at an in-memory database rather than touching real store records. Bootstrap 5 keeps the screens usable on both a laptop behind the counter and a tablet carried down the aisle, while a dedicated `@media print` stylesheet strips navigation bars when printing an invoice.

### B. Companion Streamlit Cloud Front End

When we prepared to deploy publicly, we hit a practical hosting constraint: Streamlit Community Cloud runs Streamlit scripts, not Flask WSGI servers [9]. Instead of rewriting all business logic from scratch, we wrote a thin `streamlit_app.py` entry point that imports our exact existing SQLAlchemy models, `MoneyType`, validation functions, `pandas` analytics module, and ReportLab PDF builder. On a fresh cloud container where no SQLite file exists yet, it creates the tables and runs our deterministic seed script automatically so reviewers can log in right away.

## IV. DATABASE DESIGN AND EXACT CURRENCY ARITHMETIC

### A. Normalized Relational Schema (3NF)

To prevent duplicate supplier addresses or inconsistent product prices, we normalized the SQLite database into five tables (Table II). Foreign keys tie products to suppliers, bills (`sales`) to the staff member who made them (`users`), and line items (`sale_items`) to both a bill and a product. We indexed `sale_date` and `product_id` because nearly every dashboard query filters by date range or aggregates units sold per item.

| Table | Primary Key | Foreign Key(s) | Constraints & Indexes |
|---|---|---|---|
| `users` | `user_id` | — | `username UNIQUE`, `role IN ('admin','cashier')` |
| `suppliers` | `supplier_id` | — | `name UNIQUE`, phone & email required |
| `products` | `product_id` | `supplier_id` | `unit_price > 0`, `stock_qty >= 0`, `reorder_level >= 0` |
| `sales` | `sale_id` | `user_id` | `discount >= 0`, `total_amount >= 0`, `idx(sale_date)` |
| `sale_items` | `sale_item_id` | `sale_id`, `product_id` | `quantity > 0`, `price > 0`, `idx(product_id)` |

*TABLE II: Normalized third normal form (3NF) SQLite schema.*

Working closely with SQLite taught us three practical lessons we baked straight into the models. First, SQLite accepts foreign-key syntax silently without enforcing it unless you explicitly run `PRAGMA foreign_keys = ON` on every connection [4]; we attached a SQLAlchemy `Engine` connect listener so broken references are always rejected. Second, `sale_items.price` captures a snapshot of the product’s unit price at checkout time—so raising the price of rice next month never alters last month’s receipts. Third, deleting a product only flips `is_active = False` (soft deletion), keeping historical invoices readable while hiding discontinued items from new bills.

### B. Avoiding Floating-Point Errors with Integer Paise

Standard IEEE 754 floats cannot represent decimal fractions such as `0.10` or `0.20` exactly [3]. In Python, `0.1 + 0.2` famously evaluates to `0.30000000000000004`. In a single test print that looks harmless, but across hundreds of grocery bills it creates odd one-paisa discrepancies.

Our custom SQLAlchemy `TypeDecorator`, called `MoneyType`, solves this cleanly by converting rupee amounts to integer paise right before SQLite writes them, and back to quantized two-decimal `Decimal` rupees when Python reads them:

```python
paise  = int((Decimal(str(rupees)) * 100).to_integral_value(ROUND_HALF_UP))
rupees = (Decimal(paise) / Decimal("100")).quantize(Decimal("0.01"))
```

Because SQLite stores plain integers, `SUM()` queries and `CHECK (unit_price > 0)` constraints perform exact integer math, while Indian grouping (`₹1,23,456.50`) is applied only when rendering screens.

## V. SECURITY, PERMISSIONS, AND TRANSACTIONAL BILLING

### A. Authentication and Server-Side Access Control

Staff passwords are never stored in plain text; Werkzeug hashes every password with a salt, and Flask-WTF embeds CSRF tokens in every POST form, including logout [5]. Session cookies set `HttpOnly` and `SameSite=Lax`, and login redirects check that any `next` parameter stays on the same host.

A common student mistake is hiding admin links in HTML templates and assuming cashiers cannot reach them. In practice, anyone can type `/reports` or `/billing/12` into the address bar. We therefore enforce permissions inside Python using an `@admin_required` decorator and an explicit bill-ownership check (`current_user.is_admin or sale.user_id == current_user.user_id`). Unauthorized requests immediately receive a custom HTTP `403 Forbidden` page without exposing stack traces.

### B. Single-Transaction Atomic Billing

During checkout, the browser submits only product IDs, requested quantities, and an optional flat discount. The server ignores any client-side price, merges duplicate product lines, checks that every item is active and unexpired (`expiry_date >= today`), verifies that the discount lies between `0` and the subtotal, and decrements stock with a conditional SQL update:

```sql
UPDATE products
   SET stock_qty = stock_qty - :qty
 WHERE product_id = :pid AND is_active = 1 AND stock_qty >= :qty;
```

If even one item lacks sufficient stock or updates zero rows, `db.session.rollback()` discards the entire invoice and restores any earlier items in the same bill. Stock can therefore never drop below zero, and half-saved bills cannot exist.

### C. All-or-Nothing CSV Import and PDF Invoices

Bulk imports are notoriously messy when half a spreadsheet loads and half fails. Our CSV importer reads the entire file first, validates headers, positive prices (up to two decimals), non-negative integer stock, `YYYY-MM-DD` dates, and matching supplier names, and collects every problem with its exact CSV row number (`Row 2..N`). If even one row is invalid, nothing is inserted.

Completed bills render in three ways: a clean print preview, an itemized CSV copy, and a ReportLab A4 PDF tax invoice [8]. One minor quirk we discovered early was that ReportLab’s built-in Helvetica font lacks the Unicode `₹` symbol and prints a dark square box instead; formatting PDF prices with `Rs. ` avoids that glyph issue on every PDF viewer.

## VI. ANALYTICS METHODOLOGY

The reporting module loads bills and line items within any selected date range into `pandas` DataFrames [6], keeping all intermediate totals in integer paise so summary tables match bill headers exactly. Five headline KPIs guide store decisions:

- **Total Revenue** ($R$): sum of `total_amount` across completed bills in the period.
- **Average Bill Value** ($\text{ABV}$): $R / N$, where $N$ is bill count ($0$ if no bills exist).
- **Stock Turnover (Estimated)**: Because this version records live stock counts rather than a separate daily restock ledger, we state our assumption plainly on the dashboard: assuming no restocks occurred during the window, opening stock is approximated as $\text{Opening}_{\text{est}} = \text{Closing} + U_{\text{sold}}$, giving $\overline{I}_{\text{est}} = (\text{Opening}_{\text{est}} + \text{Closing}) / 2$ and $\text{Turnover} = U_{\text{sold}} / \overline{I}_{\text{est}}$.
- **Low-Stock Item Count**: active SKUs with `stock_qty <= reorder_level`.
- **Top Category Share (%)**: largest single category’s share of gross item revenue.

Alongside those KPIs, continuous operational alerts list expired items, items expiring within 15 days, and slow-moving products that sold fewer than 5 units over the rolling last 30 days.

## VII. EXPERIMENTAL RESULTS

To evaluate the system realistically without waiting six months for live counter traffic, `seed_data.py` uses a fixed random seed (`SEED = 42`) to generate 7 Indian grocery suppliers, 56 products across 7 categories, 3 staff accounts (1 admin, 2 cashiers), and 560 bills spanning July–December 2026.

| Metric | Last 30 Days | Full 180 Days |
|---|---|---|
| Total revenue | Rs. 82,749.00 | Rs. 3,33,670.00 |
| Total discounts granted | Rs. 660.00 | Rs. 3,365.00 |
| Completed bills | 158 | 560 |
| Total units sold | 798 | 2,949 |
| Average bill value | Rs. 523.73 | Rs. 595.84 |
| Closing active stock | 1,552 units | 1,552 units |
| Estimated average stock | 1,951.0 units | 3,026.5 units |
| Stock turnover ratio | 0.41× | 0.97× |
| Top category (revenue share) | Grains & Pulses (27.6%) | Grains & Pulses (27.9%) |

*TABLE III: Key performance indicators computed from the 180-day seeded database.*

![Fig. 2. Monthly revenue and bill count alongside 60-day daily revenue and 7-day rolling mean.](figures/fig2_sales_trend.png)

As shown in Fig. 2, monthly bill volume climbed from 40 bills (`Rs. 23,596.00`) in July 2026 to 145 bills (`Rs. 87,542.00`) in November and 151 bills (`Rs. 79,273.00`) in December. The 7-day rolling mean highlights steady late-year growth while ironing out sharp single-day swings.

![Fig. 3. Category revenue share versus unit share, and top 10 SKUs by gross revenue.](figures/fig3_categories_top10.png)

Fig. 3 reveals a classic grocery pattern that raw cash-drawer totals hide. **Fresh Produce** moves the highest share of units (`18.9%`, 556 units) yet contributes the smallest share of revenue (`8.5%`, `Rs. 28,788.00`) simply because vegetables and fruits carry lower unit prices. By contrast, **Grains & Pulses** drives `27.9%` of revenue (`Rs. 94,020.00`), led by *Sona Masoori Rice (5 kg)* (`Rs. 25,920.00`) and followed closely by *Extra Virgin Olive Oil (500ml)* (`Rs. 21,060.00`).

![Fig. 4. Active inventory alert counts and 30-day SKU sales velocity distribution.](figures/fig4_inventory_health.png)

Fig. 4 summarizes current shelf health: out of 56 active SKUs, 34 sit comfortably in stock, while the alert engine surfaces 11 low-stock items (2 already at zero), 4 expired products blocked from checkout, 12 items expiring within 15 days, and 10 slow movers below the 5-unit monthly threshold.

## VIII. VERIFICATION AND LESSONS FROM TESTING

We wrote 16 automated tests using `pytest` against an isolated in-memory SQLite database (`TestingConfig`) [10]. Table IV lists what each group checks. All 16 tests pass (100%).

| Test Group | Count | Guarantees Checked | Result |
|---|---|---|---|
| Auth & RBAC | 5 | Role redirects, invalid password `401`, admin `403` guard, unique username | 5 / 5 PASS |
| Billing & Rollback | 6 | Exact `Decimal` math, discount cap, oversell rollback, expiry block, PDF/CSV | 6 / 6 PASS |
| CSV & Soft Delete | 5 | Row-error atomic rollback, valid import, soft delete keeps history, reports `200` | 5 / 5 PASS |
| **Total Suite** | **16** | **Isolated `:memory:` SQLite DB** | **16 / 16 PASS** |

*TABLE IV: Automated `pytest` verification summary.*

Testing in a real browser also caught a subtle issue that unit tests alone missed: our Flask pages returned HTTP `200`, yet the Plotly charts appeared blank with `ReferenceError: Plotly is not defined` because the chart script tag loaded at the bottom of the page after Plotly’s inline `newPlot()` call. Moving the matching `plotly.min.js` (v7.3.0) into `<head>` and serving it locally solved both the execution-order bug and any CDN hiccup, bringing console errors down to zero.

## IX. LIMITATIONS AND FUTURE WORK

Two honest limitations remain. First, free-tier Streamlit Community Cloud containers use ephemeral local storage; while automatic re-seeding keeps the live demo healthy, a real store would swap SQLite for managed PostgreSQL. Second, our stock turnover estimate assumes zero restocks during the selected date window; adding a dedicated `stock_movements` ledger for deliveries and wastage would turn that estimate into an exact figure. Natural next additions include a 7-day sales forecast, barcode scanner input at the POS screen, automated low-stock email alerts, and Docker packaging.

## X. CONCLUSION

GreenLeaf Grocers shows that small retailers do not need costly enterprise subscriptions to gain reliable billing and clear business insight. Using a clean, student-readable Python stack—Flask, SQLAlchemy, SQLite, `pandas`, Plotly, ReportLab, and Streamlit—the system guarantees exact INR accounting with integer paise, prevents expired-stock sales and partial overselling through single-transaction SQL updates, enforces real server-side access control, and delivers actionable inventory alerts. Both the local Flask counter application and the public Streamlit Cloud deployment run off one shared backend, verified end-to-end by 16 passing automated tests and real browser checks.

## REFERENCES

[1] Pallets Projects, *Flask Web Framework Documentation (v3.1)*. Available: https://flask.palletsprojects.com/  
[2] SQLAlchemy Authors, *SQLAlchemy 2.0 ORM and Core Documentation*. Available: https://docs.sqlalchemy.org/  
[3] IEEE Computer Society, *IEEE Standard for Floating-Point Arithmetic (IEEE 754-2019)*, IEEE Std 754-2019, 2019.  
[4] SQLite Consortium, *SQLite Foreign Key Support*. Available: https://www.sqlite.org/foreignkeys.html  
[5] OWASP Foundation, *Cross-Site Request Forgery Prevention and Access Control Cheat Sheets*. Available: https://cheatsheetseries.owasp.org/  
[6] W. McKinney, “Data structures for statistical computing in Python,” in *Proc. 9th Python in Science Conf. (SciPy)*, Austin, TX, 2010, pp. 56–61.  
[7] Plotly Technologies Inc., *Plotly Python Graphing Library*. Available: https://plotly.com/python/  
[8] ReportLab Europe Ltd., *ReportLab PDF Generation Toolkit User Guide*. Available: https://www.reportlab.com/docs/  
[9] Snowflake Inc., *Streamlit Community Cloud Documentation*. Available: https://docs.streamlit.io/  
[10] H. Krekel *et al.*, *pytest: Simple Powerful Testing with Python*. Available: https://docs.pytest.org/
