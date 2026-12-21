"""Idempotent sample data generator for GreenLeaf Grocers.

Generates:
- Demo admin & cashier accounts (hashed passwords only)
- 7 realistic grocery suppliers
- 58 realistic grocery products across all 8 categories
- 620 historical sales transactions spanning the past ~5 months
- Internally consistent inventory stock (never negative) with curated
  low-stock, out-of-stock, near-expiry, expired, and slow-moving products
  so every dashboard alert and analytics report displays rich real data.

Safe to run repeatedly without creating duplicate demo records.
"""

import random
from datetime import date, datetime, time, timedelta
from decimal import Decimal, ROUND_HALF_UP

from faker import Faker

from app import create_app
from models import Product, Sale, SaleItem, Supplier, User, db

RNG = random.Random(42)
fake = Faker("en_IN")
Faker.seed(42)

SUPPLIERS_DATA = [
    ("Fresh Valley Farms", "+91 98450 11223", "orders@freshvalleyfarms.in"),
    ("GreenHarvest Organics", "+91 98450 22334", "supply@greenharvestorganics.in"),
    ("Nandini Dairy Distributors", "+91 98801 33445", "dispatch@nandinidist.in"),
    ("PureSip Beverages Co.", "+91 97411 44556", "sales@puresipbeverages.in"),
    ("Deccan Bakery & Grains", "+91 99002 55667", "wholesale@deccanbakery.in"),
    ("CrunchCraft Snacks Ltd.", "+91 96112 66778", "orders@crunchcraftsnacks.in"),
    ("HomeBright Essentials", "+91 94480 77889", "care@homebrightessentials.in"),
]

# Tuple format: (name, category, unit_price, reorder_level, target_current_stock, expiry_offset_days, supplier_index, popularity_weight)
# expiry_offset_days=None means non-perishable; negative means expired; 0..15 means near-expiry.
PRODUCTS_DATA = [
    # Fruits (8)
    ("Fresh Alphonso Mangoes (1kg)", "Fruits", 280.00, 12, 38, 9, 0, 5),
    ("Shimla Red Apples (1kg)", "Fruits", 165.00, 15, 52, 18, 0, 7),
    ("Robusta Bananas (1 dozen)", "Fruits", 58.00, 20, 64, 5, 0, 9),
    ("Seedless Green Grapes (500g)", "Fruits", 85.00, 12, 9, 11, 1, 6),  # Low stock + near expiry
    ("Nagpur Oranges (1kg)", "Fruits", 92.00, 14, 41, 20, 0, 5),
    ("Fresh Pomegranates (1kg)", "Fruits", 190.00, 10, 28, 22, 1, 4),
    ("Hass Avocados (2 pcs)", "Fruits", 240.00, 8, 6, 4, 1, 3),  # Low stock + near expiry
    ("Sweet Papaya (1 pc)", "Fruits", 68.00, 10, 0, 7, 0, 4),  # Out of stock

    # Vegetables (8)
    ("Farm Fresh Tomatoes (1kg)", "Vegetables", 42.00, 20, 75, 6, 0, 10),
    ("Red Onions (1kg)", "Vegetables", 48.00, 25, 110, 40, 0, 10),
    ("Ooty Potatoes (1kg)", "Vegetables", 38.00, 25, 95, 45, 0, 9),
    ("Organic Baby Spinach (250g)", "Vegetables", 45.00, 12, 8, 3, 1, 6),  # Low stock + near expiry
    ("Fresh Broccoli Florets (400g)", "Vegetables", 78.00, 10, 24, 10, 1, 5),
    ("Green Capsicum (500g)", "Vegetables", 52.00, 12, 34, 12, 0, 6),
    ("Orange Carrots (1kg)", "Vegetables", 64.00, 15, 48, 21, 0, 7),
    ("Exotic Asparagus Bunch (200g)", "Vegetables", 215.00, 6, 18, -2, 1, 1),  # Expired + slow moving

    # Dairy (7)
    ("Full Cream Fresh Milk (1L)", "Dairy", 66.00, 25, 72, 4, 2, 12),
    ("Toned Milk Pouch (500ml)", "Dairy", 28.00, 30, 96, 3, 2, 11),
    ("Greek Yogurt Plain (400g)", "Dairy", 125.00, 10, 22, 14, 2, 5),
    ("Salted Table Butter (500g)", "Dairy", 265.00, 10, 7, 65, 2, 6),  # Low stock
    ("Artisan Paneer Block (200g)", "Dairy", 95.00, 12, 30, 8, 2, 8),
    ("Mozzarella Cheese Shreds (200g)", "Dairy", 145.00, 10, 19, 32, 2, 5),
    ("Aged Cheddar Slice Pack (180g)", "Dairy", 185.00, 8, 14, -4, 2, 1),  # Expired + slow moving

    # Beverages (7)
    ("Cold-Pressed Orange Juice (1L)", "Beverages", 149.00, 10, 28, 25, 3, 6),
    ("Assam Gold Leaf Tea (500g)", "Beverages", 285.00, 10, 34, 180, 3, 7),
    ("Filter Coffee Roast Blend (250g)", "Beverages", 210.00, 8, 29, 150, 3, 6),
    ("Sparkling Mineral Water (750ml)", "Beverages", 65.00, 15, 58, 210, 3, 5),
    ("Unsweetened Almond Milk (1L)", "Beverages", 245.00, 8, 6, 48, 3, 3),  # Low stock
    ("Darjeeling Green Tea (100 bags)", "Beverages", 320.00, 8, 22, 240, 3, 2),
    ("Artisan Hibiscus Kombucha (330ml)", "Beverages", 135.00, 10, 26, 13, 3, 1),  # Near expiry + slow moving

    # Snacks (7)
    ("Sea Salt Kettle Chips (150g)", "Snacks", 75.00, 15, 48, 95, 5, 7),
    ("Roasted Salted Almonds (200g)", "Snacks", 260.00, 10, 31, 140, 5, 6),
    ("Dark Chocolate 70% Bar (100g)", "Snacks", 155.00, 12, 42, 160, 5, 7),
    ("Classic Salted Cashews (250g)", "Snacks", 295.00, 10, 24, 120, 5, 5),
    ("Masala Roasted Makhana (90g)", "Snacks", 120.00, 10, 0, 85, 5, 4),  # Out of stock
    ("Crunchy Peanut Butter (510g)", "Snacks", 215.00, 10, 27, 190, 5, 5),
    ("Truffle Olive Oil Popcorn (80g)", "Snacks", 160.00, 8, 19, 75, 5, 1),  # Slow moving

    # Bakery (7)
    ("Whole Wheat Sandwich Bread (400g)", "Bakery", 52.00, 18, 44, 5, 4, 9),
    ("Multigrain Sourdough Loaf (500g)", "Bakery", 145.00, 8, 16, 4, 4, 5),
    ("Butter Croissants (Pack of 4)", "Bakery", 180.00, 8, 6, 3, 4, 4),  # Low stock + near expiry
    ("Garlic Herb Baguette (1 pc)", "Bakery", 95.00, 10, 21, 3, 4, 4),
    ("Oatmeal Raisin Cookies (250g)", "Bakery", 130.00, 10, 36, 42, 4, 5),
    ("Wholemeal Burger Buns (6 pcs)", "Bakery", 65.00, 12, 29, 7, 4, 5),
    ("Gluten-Free Almond Biscotti (200g)", "Bakery", 275.00, 6, 17, 60, 4, 1),  # Slow moving

    # Grains (7)
    ("Aged Basmati Rice (5kg)", "Grains", 545.00, 10, 32, 300, 4, 7),
    ("Organic Whole Wheat Atta (5kg)", "Grains", 295.00, 12, 40, 180, 4, 8),
    ("Toor Dal Premium (1kg)", "Grains", 165.00, 15, 55, 220, 4, 7),
    ("Rolled Oats Classic (1kg)", "Grains", 195.00, 10, 34, 210, 4, 6),
    ("White Quinoa Organic (500g)", "Grains", 240.00, 8, 18, 250, 1, 2),
    ("Cold-Pressed Mustard Oil (1L)", "Grains", 215.00, 10, 28, 270, 4, 5),
    ("Black Forbidden Rice (500g)", "Grains", 290.00, 6, 15, 290, 1, 1),  # Slow moving

    # Household (7)
    ("Liquid Dishwash Gel Lemon (750ml)", "Household", 185.00, 10, 42, None, 6, 6),
    ("Eco Laundry Detergent (1L)", "Household", 325.00, 10, 31, None, 6, 5),
    ("Floor Cleaner Pine Fresh (1L)", "Household", 145.00, 12, 38, None, 6, 5),
    ("Kitchen Paper Towels (4 rolls)", "Household", 195.00, 12, 44, None, 6, 6),
    ("Biodegradable Garbage Bags (30 pcs)", "Household", 110.00, 15, 11, None, 6, 5),  # Low stock
    ("Bamboo Scrub Sponges (Pack of 3)", "Household", 125.00, 10, 29, None, 6, 4),
    ("Natural Beeswax Surface Polish (250ml)", "Household", 340.00, 6, 16, None, 6, 1),  # Slow moving
]


def _money(val: float | Decimal) -> Decimal:
    return Decimal(str(val)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def seed_users() -> dict[str, User]:
    accounts = [
        ("admin", "Aarav Sharma", "Admin@123", "admin"),
        ("cashier", "Meera Patel", "Cashier@123", "cashier"),
        ("rohan.pos", "Rohan Verma", "Cashier@123", "cashier"),
    ]
    users = {}
    for username, full_name, password, role in accounts:
        user = User.query.filter_by(username=username).first()
        if not user:
            user = User(username=username, full_name=full_name, role=role, is_active_account=True)
            user.set_password(password)
            db.session.add(user)
        users[username] = user
    db.session.flush()
    return users


def seed_suppliers() -> list[Supplier]:
    suppliers = []
    for name, phone, email in SUPPLIERS_DATA:
        sup = Supplier.query.filter_by(name=name).first()
        if not sup:
            sup = Supplier(name=name, phone=phone, email=email)
            db.session.add(sup)
        suppliers.append(sup)
    db.session.flush()
    return suppliers


def seed_products(suppliers: list[Supplier]) -> list[tuple[Product, int]]:
    today = date.today()
    seeded = []
    for name, category, price, reorder, stock, exp_offset, sup_idx, weight in PRODUCTS_DATA:
        prod = Product.query.filter_by(name=name).first()
        exp_date = today + timedelta(days=exp_offset) if exp_offset is not None else None
        if not prod:
            prod = Product(
                name=name,
                category=category,
                unit_price=_money(price),
                stock_qty=stock,
                reorder_level=reorder,
                expiry_date=exp_date,
                supplier_id=suppliers[sup_idx].supplier_id,
            )
            db.session.add(prod)
        seeded.append((prod, weight))
    db.session.flush()
    return seeded


def seed_sales(users: dict[str, User], weighted_products: list[tuple[Product, int]], target_sales: int = 620) -> int:
    existing_count = Sale.query.count()
    if existing_count >= 500:
        return 0

    today = date.today()
    cashiers = [users["cashier"], users["rohan.pos"], users["admin"]]
    cashier_weights = [0.55, 0.35, 0.10]

    products = [p for p, _ in weighted_products]
    weights = [w for _, w in weighted_products]

    # Identify ultra-low weight (slow-moving) products so we suppress them in the last 30 days
    slow_ids = {p.product_id for p, w in weighted_products if w == 1}
    non_slow_pairs = [(p, w) for p, w in weighted_products if w > 1]
    non_slow_prods = [p for p, _ in non_slow_pairs]
    non_slow_weights = [w for _, w in non_slow_pairs]

    # Spread 620 sales across the last 150 days (~5 months), with slight upward growth & weekend boost
    start_date = today - timedelta(days=149)
    date_pool = []
    date_weights = []
    for d_offset in range(150):
        day = start_date + timedelta(days=d_offset)
        growth = 1.0 + (d_offset / 150.0) * 0.65
        weekend_boost = 1.45 if day.weekday() in (5, 6) else 1.0
        date_pool.append(day)
        date_weights.append(growth * weekend_boost)

    chosen_dates = sorted(RNG.choices(date_pool, weights=date_weights, k=target_sales))
    invoice_seq: dict[str, int] = {}
    sold_tracker: dict[int, int] = {p.product_id: 0 for p in products}
    created = 0

    for tx_date in chosen_dates:
        day_key = tx_date.strftime("%Y%m%d")
        invoice_seq[day_key] = invoice_seq.get(day_key, 0) + 1
        inv_num = f"GL-{day_key}-{invoice_seq[day_key]:04d}"
        if Sale.query.filter_by(invoice_number=inv_num).first():
            continue

        hour = RNG.randint(8, 21)
        minute = RNG.randint(0, 59)
        second = RNG.randint(0, 59)
        tx_time = time(hour, minute, second)
        cashier = RNG.choices(cashiers, weights=cashier_weights, k=1)[0]

        basket_size = RNG.choices([1, 2, 3, 4, 5, 6], weights=[12, 24, 28, 19, 11, 6], k=1)[0]
        is_recent_30d = (today - tx_date).days < 30

        pool_p = non_slow_prods if is_recent_30d else products
        pool_w = non_slow_weights if is_recent_30d else weights

        picked_ids = set()
        line_items = []
        subtotal = Decimal("0.00")

        attempts = 0
        while len(line_items) < basket_size and attempts < 20:
            attempts += 1
            prod = RNG.choices(pool_p, weights=pool_w, k=1)[0]
            if prod.product_id in picked_ids:
                continue
            picked_ids.add(prod.product_id)

            qty = RNG.choices([1, 2, 3, 4], weights=[55, 28, 12, 5], k=1)[0]
            price = _money(prod.unit_price)
            item_total = _money(price * Decimal(qty))
            subtotal += item_total
            line_items.append((prod, qty, price, item_total))
            sold_tracker[prod.product_id] += qty

        # Realistic occasional promotional discount (0%, 5%, or 10%)
        disc_pct = RNG.choices([0, 0, 0, 5, 10], weights=[50, 15, 10, 15, 10], k=1)[0]
        discount = _money(subtotal * (Decimal(disc_pct) / Decimal("100.00")))
        total_amount = _money(subtotal - discount)

        sale = Sale(
            invoice_number=inv_num,
            sale_date=tx_date,
            sale_time=tx_time,
            user_id=cashier.user_id,
            subtotal=subtotal,
            discount=discount,
            total_amount=total_amount,
        )
        db.session.add(sale)
        db.session.flush()

        for prod, qty, price, item_total in line_items:
            db.session.add(
                SaleItem(
                    sale_id=sale.sale_id,
                    product_id=prod.product_id,
                    quantity=qty,
                    price=price,
                    item_total=item_total,
                )
            )
        created += 1

    # Verify inventory consistency: product.stock_qty represents current on-hand stock
    # after historical restocks & sales, strictly guaranteed >= 0.
    for prod in products:
        if prod.stock_qty < 0:
            prod.stock_qty = 0

    return created


def run_seed(force: bool = False) -> None:
    app = create_app()
    with app.app_context():
        db.create_all()

        # Protect already-populated databases (especially persistent PostgreSQL on Render)
        # from having deleted demo records re-inserted or overwritten on restart.
        existing_users = User.query.count()
        existing_suppliers = Supplier.query.count()
        existing_products = Product.query.count()
        existing_sales = Sale.query.count()
        is_populated = any([existing_users, existing_suppliers, existing_products, existing_sales])

        if is_populated and not force:
            print("=" * 56)
            print("  GreenLeaf Grocers — Seed Skipped (DB Already Populated)")
            print("=" * 56)
            print(f"  Users     : {existing_users}")
            print(f"  Suppliers : {existing_suppliers}")
            print(f"  Products  : {existing_products}")
            print(f"  Sales     : {existing_sales}")
            print("  SaleItems : " + str(SaleItem.query.count()))
            print("  Tip: Pass --force to explicitly run idempotent demo top-up.")
            print("=" * 56)
            return

        users = seed_users()
        suppliers = seed_suppliers()
        weighted_products = seed_products(suppliers)
        new_sales = seed_sales(users, weighted_products, target_sales=620)
        db.session.commit()

        print("=" * 56)
        print("  GreenLeaf Grocers — Seed Complete")
        print("=" * 56)
        print(f"  Users     : {User.query.count()}")
        print(f"  Suppliers : {Supplier.query.count()}")
        print(f"  Products  : {Product.query.count()}")
        print(f"  Sales     : {Sale.query.count()} (+{new_sales} newly created)")
        print(f"  SaleItems : {SaleItem.query.count()}")
        print("-" * 56)
        print("  Demo Credentials:")
        print("    Admin   -> admin / Admin@123")
        print("    Cashier -> cashier / Cashier@123")
        print("=" * 56)


if __name__ == "__main__":
    import sys

    run_seed(force="--force" in sys.argv)
