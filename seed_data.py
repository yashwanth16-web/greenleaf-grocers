"""Seed realistic sample data for GreenLeaf Grocers using a fixed random seed.

Run once after setting up the environment:
    python seed_data.py

To wipe existing data and re-seed fresh:
    python seed_data.py --reset
"""

from datetime import date, time, timedelta
from decimal import Decimal
import random
import sys

from app import create_app
from app.database import db
from app.models.product import Product
from app.models.sale import Sale, SaleItem
from app.models.supplier import Supplier
from app.models.user import User
from app.utils.money import ZERO, to_decimal

SEED = 42

SUPPLIERS_DATA = [
    ("FreshValley Farms", "+91 98450 11223", "orders@freshvalley.in"),
    ("Sahyadri Dairy Cooperative", "+91 98801 22334", "supply@sahyadridairy.in"),
    ("Golden Harvest Foods", "+91 99001 33445", "sales@goldenharvest.in"),
    ("Deccan Spices & Oils", "+91 97400 44556", "trade@deccanspices.in"),
    ("Nilgiri Brews & Teas", "+91 96112 55667", "b2b@nilgiribrews.in"),
    ("PureGlow Home Care", "+91 95350 66778", "care@pureglow.in"),
    ("Metro Grains Wholesale", "+91 94480 77889", "bulk@metrograins.in"),
]

# Tuple format: (name, category, price_str, stock_qty, reorder_level, expiry_offset_days_or_None, supplier_name, demand_tier)
# demand_tier: 'high', 'medium', 'low' (slow-moving < 5 units in last 30 days)
PRODUCTS_DATA = [
    # Dairy (8)
    ("Fresh Toned Milk (1L)", "Dairy", "56.00", 48, 20, 4, "Sahyadri Dairy Cooperative", "high"),
    ("Full Cream Milk (1L)", "Dairy", "68.00", 12, 18, 3, "Sahyadri Dairy Cooperative", "high"),  # low + expiring soon
    ("Farm Fresh Paneer (200g)", "Dairy", "92.00", 18, 10, 6, "Sahyadri Dairy Cooperative", "high"),
    ("Thick Set Curd (500g)", "Dairy", "42.00", 26, 12, 5, "Sahyadri Dairy Cooperative", "high"),
    ("Salted Table Butter (100g)", "Dairy", "58.00", 34, 12, 65, "Sahyadri Dairy Cooperative", "medium"),
    ("Cheese Slices (10 pcs)", "Dairy", "135.00", 8, 10, 50, "Sahyadri Dairy Cooperative", "medium"),  # low stock
    ("Desi Cow Ghee (500ml)", "Dairy", "385.00", 22, 8, 190, "Sahyadri Dairy Cooperative", "medium"),
    ("Greek Yogurt Blueberry (100g)", "Dairy", "65.00", 6, 8, -4, "Sahyadri Dairy Cooperative", "low"),  # EXPIRED + low

    # Grains & Pulses (9)
    ("Basmati Rice Aged (1 kg)", "Grains & Pulses", "145.00", 62, 15, None, "Metro Grains Wholesale", "high"),
    ("Sona Masoori Rice (5 kg)", "Grains & Pulses", "320.00", 28, 10, None, "Metro Grains Wholesale", "high"),
    ("Chakki Whole Wheat Atta (5 kg)", "Grains & Pulses", "245.00", 36, 12, 120, "Metro Grains Wholesale", "high"),
    ("Toor Dal Unpolished (1 kg)", "Grains & Pulses", "168.00", 9, 12, 240, "Metro Grains Wholesale", "high"),  # low stock
    ("Moong Dal Yellow (1 kg)", "Grains & Pulses", "142.00", 30, 10, 210, "Metro Grains Wholesale", "medium"),
    ("Chana Dal (1 kg)", "Grains & Pulses", "112.00", 25, 10, 200, "Metro Grains Wholesale", "medium"),
    ("Kabuli Chana (500g)", "Grains & Pulses", "95.00", 24, 8, 180, "Metro Grains Wholesale", "medium"),
    ("Thick Poha Flakes (500g)", "Grains & Pulses", "46.00", 40, 10, 150, "Metro Grains Wholesale", "medium"),
    ("Organic Quinoa (500g)", "Grains & Pulses", "285.00", 14, 5, 220, "Golden Harvest Foods", "low"),  # slow-moving

    # Fresh Produce (9)
    ("Red Onions (1 kg)", "Fresh Produce", "42.00", 75, 25, 18, "FreshValley Farms", "high"),
    ("Farm Tomatoes (1 kg)", "Fresh Produce", "38.00", 52, 20, 7, "FreshValley Farms", "high"),
    ("Fresh Potatoes (1 kg)", "Fresh Produce", "32.00", 85, 25, 25, "FreshValley Farms", "high"),
    ("Robusta Bananas (1 dozen)", "Fresh Produce", "60.00", 22, 15, 4, "FreshValley Farms", "high"),
    ("Shimla Apples (1 kg)", "Fresh Produce", "180.00", 14, 10, 14, "FreshValley Farms", "medium"),
    ("Crisp Carrots (500g)", "Fresh Produce", "34.00", 30, 10, 9, "FreshValley Farms", "medium"),
    ("Green Capsicum (500g)", "Fresh Produce", "48.00", 5, 10, 5, "FreshValley Farms", "medium"),  # low + expiring soon
    ("Fresh Baby Spinach (250g)", "Fresh Produce", "28.00", 0, 10, 2, "FreshValley Farms", "medium"),  # OUT OF STOCK
    ("Imported Dragon Fruit (1 pc)", "Fresh Produce", "130.00", 11, 5, -2, "FreshValley Farms", "low"),  # EXPIRED + slow

    # Beverages (8)
    ("Assam CTC Tea (250g)", "Beverages", "135.00", 44, 12, 260, "Nilgiri Brews & Teas", "high"),
    ("Filter Coffee Blend (200g)", "Beverages", "165.00", 29, 10, 180, "Nilgiri Brews & Teas", "high"),
    ("Green Tea Lemon Honey (25 bags)", "Beverages", "175.00", 26, 8, 220, "Nilgiri Brews & Teas", "medium"),
    ("Cold-Pressed Orange Juice (1L)", "Beverages", "125.00", 16, 10, 11, "Nilgiri Brews & Teas", "medium"),
    ("Tender Coconut Water (200ml)", "Beverages", "35.00", 48, 15, 45, "Nilgiri Brews & Teas", "high"),
    ("Masala Chai Premix (140g)", "Beverages", "110.00", 6, 8, 90, "Nilgiri Brews & Teas", "medium"),  # low stock
    ("Sparkling Ginger Ale (300ml)", "Beverages", "55.00", 28, 8, 140, "Nilgiri Brews & Teas", "low"),  # slow-moving
    ("Kombucha Hibiscus (330ml)", "Beverages", "145.00", 10, 5, -9, "Nilgiri Brews & Teas", "low"),  # EXPIRED + slow

    # Snacks & Biscuits (8)
    ("Multigrain Digestive Biscuits (250g)", "Snacks & Biscuits", "48.00", 54, 15, 130, "Golden Harvest Foods", "high"),
    ("Salted Potato Chips (90g)", "Snacks & Biscuits", "30.00", 64, 20, 95, "Golden Harvest Foods", "high"),
    ("Roasted Makhana (100g)", "Snacks & Biscuits", "145.00", 18, 8, 110, "Golden Harvest Foods", "medium"),
    ("Peanut Chikki Bar (150g)", "Snacks & Biscuits", "65.00", 35, 10, 80, "Golden Harvest Foods", "medium"),
    ("Crunchy Granola Honey (400g)", "Snacks & Biscuits", "240.00", 16, 6, 12, "Golden Harvest Foods", "medium"),  # expiring soon
    ("Dark Chocolate 70% (100g)", "Snacks & Biscuits", "175.00", 22, 8, 160, "Golden Harvest Foods", "medium"),
    ("Cream Wafer Rolls (120g)", "Snacks & Biscuits", "85.00", 7, 10, -15, "Golden Harvest Foods", "low"),  # EXPIRED + low
    ("Quinoa Puffs Cheese (60g)", "Snacks & Biscuits", "55.00", 19, 6, 95, "Golden Harvest Foods", "low"),  # slow-moving

    # Spices & Oils (8)
    ("Cold-Pressed Sunflower Oil (1L)", "Spices & Oils", "168.00", 38, 15, 240, "Deccan Spices & Oils", "high"),
    ("Extra Virgin Olive Oil (500ml)", "Spices & Oils", "540.00", 12, 6, 300, "Deccan Spices & Oils", "medium"),
    ("Mustard Oil Kachi Ghani (1L)", "Spices & Oils", "195.00", 20, 10, 220, "Deccan Spices & Oils", "medium"),
    ("Organic Turmeric Powder (200g)", "Spices & Oils", "78.00", 45, 12, 270, "Deccan Spices & Oils", "high"),
    ("Kashmiri Red Chilli Powder (200g)", "Spices & Oils", "132.00", 8, 10, 260, "Deccan Spices & Oils", "medium"),  # low stock
    ("Garam Masala Classic (100g)", "Spices & Oils", "88.00", 32, 10, 200, "Deccan Spices & Oils", "medium"),
    ("Iodised Sea Salt (1 kg)", "Spices & Oils", "28.00", 90, 20, None, "Deccan Spices & Oils", "high"),
    ("Smoked Paprika Jar (50g)", "Spices & Oils", "165.00", 15, 4, 240, "Deccan Spices & Oils", "low"),  # slow-moving

    # Personal Care & Home (6)
    ("Lemon Dishwash Liquid (500ml)", "Personal Care & Home", "115.00", 36, 12, None, "PureGlow Home Care", "high"),
    ("Herbal Bath Soap (Pack of 4)", "Personal Care & Home", "148.00", 29, 10, 360, "PureGlow Home Care", "high"),
    ("Laundry Detergent Liquid (1L)", "Personal Care & Home", "215.00", 7, 10, None, "PureGlow Home Care", "medium"),  # low stock
    ("Floor Cleaner Pine (1L)", "Personal Care & Home", "130.00", 24, 8, None, "PureGlow Home Care", "medium"),
    ("Bamboo Toothbrush (Pack of 2)", "Personal Care & Home", "110.00", 18, 6, None, "PureGlow Home Care", "low"),  # slow-moving
    ("Kitchen Tissue Roll (2 pcs)", "Personal Care & Home", "95.00", 0, 8, None, "PureGlow Home Care", "medium"),  # OUT OF STOCK
]


def seed(reset: bool = False) -> None:
    app = create_app()
    with app.app_context():
        if reset:
            print("Resetting database tables...")
            db.drop_all()
            db.create_all()

        if User.query.first() is not None and not reset:
            print("Database already contains data. Run `python seed_data.py --reset` to rebuild.")
            _print_demo_logins()
            return

        rng = random.Random(SEED)
        today = date.today()

        # 1. Users
        admin = User(username="admin", role="admin")
        admin.set_password("Admin@123")
        priya = User(username="priya", role="cashier")
        priya.set_password("Cashier@123")
        arjun = User(username="arjun", role="cashier")
        arjun.set_password("Cashier@123")
        db.session.add_all([admin, priya, arjun])
        db.session.flush()

        # 2. Suppliers
        supplier_map = {}
        for name, phone, email in SUPPLIERS_DATA:
            supplier = Supplier(name=name, phone=phone, email=email)
            db.session.add(supplier)
            supplier_map[name] = supplier
        db.session.flush()

        # 3. Products
        high_demand = []
        medium_demand = []
        low_demand = []

        for (
            name,
            category,
            price_str,
            stock_qty,
            reorder_level,
            expiry_offset,
            supplier_name,
            tier,
        ) in PRODUCTS_DATA:
            expiry_date = (today + timedelta(days=expiry_offset)) if expiry_offset is not None else None
            product = Product(
                name=name,
                category=category,
                unit_price=Decimal(price_str),
                stock_qty=stock_qty,
                reorder_level=reorder_level,
                expiry_date=expiry_date,
                supplier_id=supplier_map[supplier_name].supplier_id,
                is_active=True,
            )
            db.session.add(product)
            db.session.flush()

            if tier == "high":
                high_demand.append(product)
            elif tier == "medium":
                medium_demand.append(product)
            else:
                low_demand.append(product)

        # Build weighted pool so best sellers & slow movers emerge naturally
        weighted_pool = (high_demand * 6) + (medium_demand * 2)
        cashiers = [priya, arjun]

        # 4. Generate 560 realistic historical sales over the last 180 days (including today!)
        total_sales_created = 0
        slow_recent_counts = {p.product_id: 0 for p in low_demand}

        for i in range(560):
            # Ensure ~8 sales fall on today so dashboards immediately shine
            if i < 8:
                days_ago = 0
            else:
                # Slight upward growth trend in recent months
                roll = rng.random()
                if roll < 0.28:
                    days_ago = rng.randint(1, 29)
                elif roll < 0.52:
                    days_ago = rng.randint(30, 59)
                elif roll < 0.72:
                    days_ago = rng.randint(60, 89)
                elif roll < 0.87:
                    days_ago = rng.randint(90, 129)
                else:
                    days_ago = rng.randint(130, 179)

            sale_date = today - timedelta(days=days_ago)
            hour = rng.choices(
                [9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20],
                weights=[3, 5, 6, 7, 5, 4, 4, 6, 9, 11, 10, 6],
            )[0]
            minute = rng.randint(0, 59)
            second = rng.randint(0, 59)
            sale_time = time(hour, minute, second)

            cashier = rng.choice(cashiers) if rng.random() < 0.92 else admin

            # Pick 2 to 5 distinct items per bill
            num_items = rng.choices([1, 2, 3, 4, 5], weights=[12, 26, 30, 20, 12])[0]
            chosen = []
            seen_ids = set()

            for _ in range(num_items * 3):
                if len(chosen) >= num_items:
                    break
                # Rarely include slow-moving items (max 2 units total in last 30 days)
                if rng.random() < 0.04 and low_demand:
                    candidate = rng.choice(low_demand)
                    if days_ago <= 30 and slow_recent_counts[candidate.product_id] >= 2:
                        continue
                else:
                    candidate = rng.choice(weighted_pool)

                if candidate.product_id in seen_ids:
                    continue
                seen_ids.add(candidate.product_id)
                qty = 1 if candidate in low_demand else rng.choices([1, 2, 3, 4], weights=[45, 32, 15, 8])[0]
                if days_ago <= 30 and candidate.product_id in slow_recent_counts:
                    slow_recent_counts[candidate.product_id] += qty
                chosen.append((candidate, qty))

            if not chosen:
                continue

            subtotal = ZERO
            for prod, qty in chosen:
                subtotal = to_decimal(subtotal + to_decimal(prod.unit_price * qty))

            # Occasional flat retail discount (about 25% of bills)
            if rng.random() < 0.25 and subtotal >= Decimal("100.00"):
                discount = to_decimal(rng.choice([10, 15, 20, 25, 30, 50]))
                if discount > subtotal:
                    discount = ZERO
            else:
                discount = ZERO

            total_amount = to_decimal(subtotal - discount)

            sale = Sale(
                sale_date=sale_date,
                sale_time=sale_time,
                user_id=cashier.user_id,
                discount=discount,
                total_amount=total_amount,
            )
            db.session.add(sale)
            db.session.flush()

            for prod, qty in chosen:
                db.session.add(
                    SaleItem(
                        sale_id=sale.sale_id,
                        product_id=prod.product_id,
                        quantity=qty,
                        price=prod.unit_price,
                    )
                )
            total_sales_created += 1

        db.session.commit()

        print(f"Seeded successfully (fixed seed={SEED}):")
        print(f"  Suppliers : {len(SUPPLIERS_DATA)}")
        print(f"  Products  : {len(PRODUCTS_DATA)} across 7 categories")
        print(f"  Users     : 3 (1 admin, 2 cashiers)")
        print(f"  Sales     : {total_sales_created} bills over the last 180 days")
        _print_demo_logins()


def _print_demo_logins() -> None:
    print("\nDemo Logins:")
    print("  Admin    -> username: admin   | password: Admin@123")
    print("  Cashier  -> username: priya   | password: Cashier@123")
    print("  Cashier  -> username: arjun   | password: Cashier@123")


if __name__ == "__main__":
    seed(reset="--reset" in sys.argv)
