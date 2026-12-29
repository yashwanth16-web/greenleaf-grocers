# Automated Test Report — GreenLeaf Grocers

- **Executed on:** 2026-12-29
- **Environment:** Python 3.11.9 · Windows · pytest 9.2.0
- **Test Database:** Isolated in-memory SQLite (`TestingConfig` — `sqlite:///:memory:`), completely separate from `instance/greenleaf.db`
- **Result:** **16 passed, 0 failed** (`20.07s`)

## Test Results Summary

| # | Test File | Test Case | Status | What It Verifies |
|---|---|---|---|---|
| 1 | `tests/test_auth.py` | `test_correct_login_redirects_by_role` | PASSED | Admin → `/admin/dashboard`, Cashier → `/cashier/dashboard` |
| 2 | `tests/test_auth.py` | `test_wrong_login_rejected` | PASSED | Bad password and unknown username return HTTP 401 |
| 3 | `tests/test_auth.py` | `test_cashier_blocked_from_admin_pages` | PASSED | Server returns HTTP 403 on all 8 admin routes |
| 4 | `tests/test_auth.py` | `test_unauthenticated_user_redirected_to_login` | PASSED | Guests redirected to `/login` |
| 5 | `tests/test_auth.py` | `test_duplicate_username_constraint` | PASSED | SQLite `UNIQUE` constraint rejects duplicate usernames |
| 6 | `tests/test_billing.py` | `test_bill_total_exact_decimal_and_stock_deduction` | PASSED | Exact INR `Decimal` subtotal/discount/total, price snapshot, stock deduction |
| 7 | `tests/test_billing.py` | `test_discount_above_subtotal_and_negative_rejected` | PASSED | Discount > subtotal and negative discount rejected, nothing saved |
| 8 | `tests/test_billing.py` | `test_overselling_rolls_back_entire_transaction` | PASSED | Multi-item bill where item 2 exceeds stock rolls back item 1 stock & bill |
| 9 | `tests/test_billing.py` | `test_negative_and_zero_quantity_rejected` | PASSED | `0`, `-3`, `1.5`, and `"abc"` rejected cleanly |
| 10 | `tests/test_billing.py` | `test_expired_product_cannot_be_billed` | PASSED | Expired SKU blocked on server with HTTP 400 |
| 11 | `tests/test_billing.py` | `test_bill_view_access_and_pdf_csv_downloads` | PASSED | Own cashier & admin allowed (`%PDF`, `text/csv`); other cashier gets 403 |
| 12 | `tests/test_products_csv.py` | `test_csv_import_errors_import_nothing` | PASSED | Reports Row 3, Row 4, Row 5 errors and imports 0 rows atomically |
| 13 | `tests/test_products_csv.py` | `test_csv_import_valid_succeeds` | PASSED | Valid CSV imports rows including optional empty `expiry_date` |
| 14 | `tests/test_products_csv.py` | `test_product_soft_delete_keeps_sales_history` | PASSED | Soft-delete sets `is_active=False`, preserves old sales, blocks new billing |
| 15 | `tests/test_products_csv.py` | `test_admin_product_validation_rejects_negative_price_and_stock` | PASSED | Negative price and negative stock rejected with friendly messages |
| 16 | `tests/test_products_csv.py` | `test_reports_page_and_csv_export` | PASSED | Analytics page (`metric=quantity`) & CSV export return HTTP 200 |

## Seeded Database Verification (`instance/greenleaf.db`)

- **Suppliers:** 7
- **Products:** 56 across 7 categories
- **Users:** 3 (`admin`, `priya`, `arjun`)
- **Sales:** 560 bills over the last 180 days (8 bills for today)
- **Active Alerts:** 11 low-stock · 4 expired · 12 expiring within 15 days · 10 slow-moving (<5 units in 30 days)
- **Last 30 Days:** Revenue `₹82,749.00` · Avg bill `₹523.73` · Stock turnover `0.41×`

## Raw Pytest Output

```text
============================= test session starts =============================
platform win32 -- Python 3.11.9, pytest-9.2.0, pluggy-1.7.0
collecting ... collected 16 items

tests/test_auth.py::test_correct_login_redirects_by_role PASSED          [  6%]
tests/test_auth.py::test_wrong_login_rejected PASSED                     [ 12%]
tests/test_auth.py::test_cashier_blocked_from_admin_pages PASSED         [ 18%]
tests/test_auth.py::test_unauthenticated_user_redirected_to_login PASSED [ 25%]
tests/test_auth.py::test_duplicate_username_constraint PASSED            [ 31%]
tests/test_billing.py::test_bill_total_exact_decimal_and_stock_deduction PASSED [ 37%]
tests/test_billing.py::test_discount_above_subtotal_and_negative_rejected PASSED [ 43%]
tests/test_billing.py::test_overselling_rolls_back_entire_transaction PASSED [ 50%]
tests/test_billing.py::test_negative_and_zero_quantity_rejected PASSED   [ 56%]
tests/test_billing.py::test_expired_product_cannot_be_billed PASSED      [ 62%]
tests/test_billing.py::test_bill_view_access_and_pdf_csv_downloads PASSED [ 68%]
tests/test_products_csv.py::test_csv_import_errors_import_nothing PASSED [ 75%]
tests/test_products_csv.py::test_csv_import_valid_succeeds PASSED        [ 81%]
tests/test_products_csv.py::test_product_soft_delete_keeps_sales_history PASSED [ 87%]
tests/test_products_csv.py::test_admin_product_validation_rejects_negative_price_and_stock PASSED [ 93%]
tests/test_products_csv.py::test_reports_page_and_csv_export PASSED      [100%]

============================= 16 passed in 20.07s =============================
```
