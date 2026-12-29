/**
 * Interactive POS Billing Cart for GreenLeaf Grocers.
 *
 * Security note: All prices, stock checks, expiry checks, and totals are
 * ALWAYS re-verified on the Flask server inside one database transaction.
 * This script only provides fast live feedback for cashiers on laptop/tablet.
 */

(function () {
  const products = window.POS_PRODUCTS || [];
  const productMap = new Map(products.map((p) => [p.product_id, p]));
  const cart = new Map(); // product_id -> { product, qty }

  const catalogEl = document.getElementById("pos-catalog");
  const searchInput = document.getElementById("pos-search");
  const categorySelect = document.getElementById("pos-category");
  const cartBody = document.getElementById("cart-body");
  const cartEmpty = document.getElementById("cart-empty");
  const hiddenInputs = document.getElementById("cart-hidden-inputs");
  const discountInput = document.getElementById("discount-input");
  const subtotalEl = document.getElementById("cart-subtotal");
  const discountEl = document.getElementById("cart-discount");
  const totalEl = document.getElementById("cart-total");
  const itemCountEl = document.getElementById("cart-item-count");
  const submitBtn = document.getElementById("confirm-bill-btn");
  const clearBtn = document.getElementById("clear-cart-btn");
  const errorBox = document.getElementById("pos-error-box");

  if (!catalogEl) return;

  function formatINR(paise) {
    const rupees = (paise / 100).toFixed(2);
    const [intPart, decPart] = rupees.split(".");
    let formatted = intPart;
    if (intPart.length > 3) {
      const lastThree = intPart.slice(-3);
      let rest = intPart.slice(0, -3);
      const groups = [];
      while (rest.length > 2) {
        groups.unshift(rest.slice(-2));
        rest = rest.slice(0, -2);
      }
      if (rest) groups.unshift(rest);
      formatted = groups.join(",") + "," + lastThree;
    }
    return `₹${formatted}.${decPart}`;
  }

  function toPaise(strVal) {
    const num = Number(strVal);
    if (!Number.isFinite(num) || num < 0) return 0;
    return Math.round(num * 100);
  }

  function showError(msg) {
    if (!msg) {
      errorBox.classList.add("d-none");
      errorBox.textContent = "";
      return;
    }
    errorBox.textContent = msg;
    errorBox.classList.remove("d-none");
  }

  function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text;
    return div.innerHTML;
  }

  function renderCatalog() {
    const query = (searchInput.value || "").trim().toLowerCase();
    const cat = categorySelect.value || "";

    const filtered = products.filter((p) => {
      const matchName =
        !query ||
        p.name.toLowerCase().includes(query) ||
        p.category.toLowerCase().includes(query);
      const matchCat = !cat || p.category === cat;
      return matchName && matchCat;
    });

    if (filtered.length === 0) {
      catalogEl.innerHTML =
        '<div class="col-12 text-center text-muted py-5">No matching products found.</div>';
      return;
    }

    catalogEl.innerHTML = filtered
      .map((p) => {
        const disabled = !p.billable;
        let statusBadge = `<span class="badge badge-soft-success">Stock: ${p.stock_qty}</span>`;
        if (p.is_expired) {
          statusBadge = `<span class="badge badge-soft-danger">Expired</span>`;
        } else if (p.is_out_of_stock) {
          statusBadge = `<span class="badge badge-soft-danger">Out of Stock</span>`;
        } else if (p.is_expiring_soon) {
          statusBadge = `<span class="badge badge-soft-warning">Exp Soon · ${p.stock_qty}</span>`;
        } else if (p.stock_qty <= p.reorder_level) {
          statusBadge = `<span class="badge badge-soft-warning">Low · ${p.stock_qty}</span>`;
        }

        const inCartQty = cart.has(p.product_id) ? cart.get(p.product_id).qty : 0;
        const btnLabel = disabled
          ? p.is_expired
            ? "Expired"
            : "No Stock"
          : inCartQty > 0
          ? `Add (+1) · ${inCartQty} in bill`
          : "Add to Bill";

        return `
          <div class="col-12 col-sm-6 col-xl-4">
            <div class="pos-product-card ${disabled ? "is-disabled" : ""}">
              <div>
                <div class="d-flex justify-content-between align-items-start gap-2 mb-1">
                  <span class="small text-muted">${escapeHtml(p.category)}</span>
                  ${statusBadge}
                </div>
                <div class="fw-semibold mb-2">${escapeHtml(p.name)}</div>
              </div>
              <div>
                <div class="d-flex justify-content-between align-items-center mb-2">
                  <span class="fs-6 fw-bold text-success">₹${escapeHtml(p.unit_price)}</span>
                  ${
                    p.expiry_date
                      ? `<span class="small text-muted">Exp: ${escapeHtml(p.expiry_date)}</span>`
                      : ""
                  }
                </div>
                <button
                  type="button"
                  class="btn btn-sm w-100 ${disabled ? "btn-outline-secondary" : "btn-gl"}"
                  data-add-id="${p.product_id}"
                  ${disabled ? "disabled" : ""}
                >
                  <i class="bi ${disabled ? "bi-slash-circle" : "bi-plus-lg"} me-1"></i>${btnLabel}
                </button>
              </div>
            </div>
          </div>
        `;
      })
      .join("");
  }

  function renderCart() {
    let subtotalPaise = 0;
    let totalUnits = 0;

    if (cart.size === 0) {
      cartBody.innerHTML = "";
      cartEmpty.classList.remove("d-none");
      hiddenInputs.innerHTML = "";
      subtotalEl.textContent = formatINR(0);
      discountEl.textContent = formatINR(0);
      totalEl.textContent = formatINR(0);
      itemCountEl.textContent = "0 items";
      submitBtn.disabled = true;
      showError("");
      renderCatalog();
      return;
    }

    cartEmpty.classList.add("d-none");
    const rowsHtml = [];
    const inputsHtml = [];

    cart.forEach(({ product, qty }) => {
      const pricePaise = toPaise(product.unit_price);
      const linePaise = pricePaise * qty;
      subtotalPaise += linePaise;
      totalUnits += qty;

      rowsHtml.push(`
        <tr>
          <td>
            <div class="fw-semibold small">${escapeHtml(product.name)}</div>
            <div class="text-muted" style="font-size:0.75rem;">₹${escapeHtml(product.unit_price)} each · max ${product.stock_qty}</div>
          </td>
          <td style="width:116px;">
            <div class="input-group input-group-sm">
              <button class="btn btn-outline-secondary" type="button" data-dec-id="${product.product_id}">−</button>
              <input type="number" class="form-control text-center px-1" min="1" max="${product.stock_qty}" value="${qty}" data-qty-id="${product.product_id}">
              <button class="btn btn-outline-secondary" type="button" data-inc-id="${product.product_id}">+</button>
            </div>
          </td>
          <td class="text-end fw-semibold small">${formatINR(linePaise)}</td>
          <td class="text-end" style="width:32px;">
            <button type="button" class="btn btn-link btn-sm text-danger p-0" data-rem-id="${product.product_id}" title="Remove">
              <i class="bi bi-x-lg"></i>
            </button>
          </td>
        </tr>
      `);

      inputsHtml.push(
        `<input type="hidden" name="product_id" value="${product.product_id}">`,
        `<input type="hidden" name="quantity" value="${qty}">`
      );
    });

    cartBody.innerHTML = rowsHtml.join("");
    hiddenInputs.innerHTML = inputsHtml.join("");

    const discountRaw = (discountInput.value || "").trim();
    const discountPaise = discountRaw === "" ? 0 : toPaise(discountRaw);
    let validationMsg = "";
    if (Number(discountRaw) < 0) {
      validationMsg = "Discount cannot be negative.";
    } else if (discountPaise > subtotalPaise) {
      validationMsg = `Discount cannot exceed subtotal (${formatINR(subtotalPaise)}).`;
    }

    const effectiveDiscount = Math.min(Math.max(discountPaise, 0), subtotalPaise);
    const totalPaise = subtotalPaise - effectiveDiscount;

    subtotalEl.textContent = formatINR(subtotalPaise);
    discountEl.textContent = "− " + formatINR(effectiveDiscount);
    totalEl.textContent = formatINR(totalPaise);
    itemCountEl.textContent = `${totalUnits} unit${totalUnits === 1 ? "" : "s"}`;
    submitBtn.disabled = Boolean(validationMsg);
    showError(validationMsg);
    renderCatalog();
  }

  function addToCart(productId) {
    const product = productMap.get(productId);
    if (!product || !product.billable) return;

    const current = cart.get(productId);
    if (current) {
      if (current.qty >= product.stock_qty) {
        showError(`Only ${product.stock_qty} unit(s) of "${product.name}" available in stock.`);
        return;
      }
      current.qty += 1;
    } else {
      cart.set(productId, { product, qty: 1 });
    }
    renderCart();
  }

  catalogEl.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-add-id]");
    if (!btn) return;
    addToCart(Number(btn.dataset.addId));
  });

  cartBody.addEventListener("click", (e) => {
    const incBtn = e.target.closest("[data-inc-id]");
    if (incBtn) {
      addToCart(Number(incBtn.dataset.incId));
      return;
    }
    const decBtn = e.target.closest("[data-dec-id]");
    if (decBtn) {
      const id = Number(decBtn.dataset.decId);
      const entry = cart.get(id);
      if (!entry) return;
      if (entry.qty <= 1) cart.delete(id);
      else entry.qty -= 1;
      renderCart();
      return;
    }
    const remBtn = e.target.closest("[data-rem-id]");
    if (remBtn) {
      cart.delete(Number(remBtn.dataset.remId));
      renderCart();
    }
  });

  cartBody.addEventListener("change", (e) => {
    const input = e.target.closest("[data-qty-id]");
    if (!input) return;
    const id = Number(input.dataset.qtyId);
    const entry = cart.get(id);
    if (!entry) return;
    let val = parseInt(input.value, 10);
    if (!Number.isFinite(val) || val < 1) val = 1;
    if (val > entry.product.stock_qty) {
      val = entry.product.stock_qty;
      showError(`Max available stock for "${entry.product.name}" is ${entry.product.stock_qty}.`);
    }
    entry.qty = val;
    renderCart();
  });

  searchInput.addEventListener("input", renderCatalog);
  categorySelect.addEventListener("change", renderCatalog);
  discountInput.addEventListener("input", renderCart);
  clearBtn.addEventListener("click", () => {
    cart.clear();
    discountInput.value = "0";
    renderCart();
  });

  renderCatalog();
  renderCart();
})();
