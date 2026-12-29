# Project Report — GreenLeaf Grocers

## 1. Problem Statement
GreenLeaf Grocers previously relied on paper registers and spreadsheets, leading to:
- Unexpected stock-outs of daily essentials
- Expired items remaining on shelves and accidentally being sold
- Manual arithmetic errors while totalling bills and applying discounts
- No cashier accountability (who created which bill)
- Zero visibility into daily revenue trends, best sellers, or slow-moving stock

## 2. Key Design Choices (in Plain English)

| Decision | Why We Chose It |
|---|---|
| **Flask App Factory & Blueprints** | Separates auth, products, suppliers, billing, and reports into small readable files, and lets `pytest` build an isolated test app cleanly. |
| **Integer Paise for Money (`MoneyType`)** | Standard floats cannot store `0.10` or `0.20` accurately (`0.1 + 0.2 = 0.30000000000000004`). Storing ₹50.10 as `5010` paise in SQLite and exposing it as Python `Decimal('50.10')` guarantees exact bills and totals. |
| **SQLite `PRAGMA foreign_keys = ON`** | SQLite disables foreign-key checks by default. Enabling it on every connection protects referential integrity at the database level. |
| **Historical Price Snapshot (`sale_items.price`)** | Changing a product's price next month must not rewrite last month's invoices or revenue totals. |
| **Soft Delete (`is_active = False`)** | Deleting a product hides it from billing while keeping every past bill referencing it accurate. |
| **Single-Transaction Atomic Billing** | Conditional SQL update (`WHERE stock_qty >= qty`) plus `db.session.rollback()` on any error ensures stock never goes negative and partial bills never get saved. |
| **Server-Side Role Enforcement (`@admin_required`)** | Hiding links in HTML is only cosmetic; checking roles in Python guarantees cashiers receive HTTP `403 Forbidden` even if they type `/reports` or another cashier's bill URL directly. |
| **Indexed `sale_date` and `product_id`** | Speeds up date-range sales reports and product-level sales aggregation as historical bills grow. |
| **ReportLab `Rs.` Prefix** | Built-in PDF Helvetica font lacks the Unicode `₹` glyph; `Rs.` guarantees crisp rendering on every PDF viewer. |

## 3. Challenges Faced & How We Solved Them
1. **Preventing overselling in multi-item bills**: Solved by validating and merging duplicate product IDs, executing conditional SQL decrements (`stock_qty >= qty`), and rolling back the entire transaction if any single item fails.
2. **All-or-nothing CSV import**: Instead of inserting row-by-row, `validate_products_csv()` validates every row first, collects all row-numbered errors, and only commits to SQLite when zero errors exist.
3. **Fair Stock Turnover KPI without a stock-movement ledger**: Explicitly documented our estimation method: `opening_estimate = closing_stock + units_sold`, `avg_stock = (opening_estimate + closing_stock) / 2`.
4. **Offline-safe, legible PDF receipts**: Avoided broken Unicode glyph squares by formatting PDF amounts with `Rs.` and Indian digit grouping (`Rs. 1,23,456.50`).

## 4. Key Learnings
- Relational database normalization, check constraints, foreign keys, and indexing
- Handling financial amounts with `Decimal` and integer minor units
- Transaction atomicity and rollback safety in SQLAlchemy
- Building interactive web analytics with `pandas` + `Plotly` inside Flask
- Writing automated integration tests against an isolated in-memory database with `pytest`
