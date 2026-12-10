"""Seed realistic synthetic Indian financial demo data for FinTrackK."""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import random
import sys

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.core.security import hash_password
from app.database.session import Base, SessionLocal, engine
import app.models  # noqa: F401
from app.models.finance import Account, TransactionCategory
from app.models.planning import Budget, RecurringRule, SavingsGoal
from app.models.user import User, UserPreference
from app.services.audit_service import ensure_system_categories
from app.services.categorizer_service import categorizer_service
from app.services.finance_service import create_ledger_transaction
from app.services.ml_engine_service import detect_anomalies


def seed_demo():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        ensure_system_categories(db)
        categorizer_service.sync_model_version(db)

        users_spec = [
            ("ritesh@fintrackk.dev", "Ritesh Singh", "FinTrackK@2026", "standard"),
            ("demo@fintrackk.dev", "Demo Reviewer", "DemoView@2026", "demo"),
            ("admin@fintrackk.dev", "FinTrackK Admin", "AdminSec@2026", "admin"),
        ]
        created = {}
        for email, name, pwd, role in users_spec:
            u = db.query(User).filter(User.email == email).first()
            if not u:
                u = User(
                    email=email,
                    full_name=name,
                    password_hash=hash_password(pwd),
                    role=role,
                    default_currency="INR",
                )
                db.add(u)
                db.flush()
                db.add(UserPreference(user_id=u.id))
            created[role] = u
        db.commit()

        cats = {c.name: c for c in db.query(TransactionCategory).filter(TransactionCategory.is_system.is_(True)).all()}

        # Seed identical rich synthetic portfolio for both 'standard' and 'demo' users if empty
        for role_key in ("standard", "demo"):
            user = created[role_key]
            existing_acc = db.query(Account).filter(Account.user_id == user.id).count()
            if existing_acc > 0:
                continue

            hdfc = Account(
                user_id=user.id,
                name="HDFC Salary Savings",
                account_type="bank",
                currency="INR",
                institution="HDFC Bank",
                opening_balance=Decimal("45000.00"),
                current_balance=Decimal("45000.00"),
            )
            icici_cc = Account(
                user_id=user.id,
                name="ICICI Coral Credit Card",
                account_type="credit_card",
                currency="INR",
                institution="ICICI Bank",
                opening_balance=Decimal("0.00"),
                current_balance=Decimal("0.00"),
            )
            upi_wallet = Account(
                user_id=user.id,
                name="UPI Cash & Wallet",
                account_type="digital_wallet",
                currency="INR",
                institution="BHIM / PhonePe",
                opening_balance=Decimal("8500.00"),
                current_balance=Decimal("8500.00"),
            )
            db.add_all([hdfc, icici_cc, upi_wallet])
            db.flush()

            today = datetime.now(timezone.utc).date()
            rng = random.Random(2026)

            # Generate 6 months of realistic transactions so forecasting + analytics are populated
            for months_ago in range(5, -1, -1):
                m_year = today.year
                m_month = today.month - months_ago
                while m_month <= 0:
                    m_month += 12
                    m_year -= 1
                base_day = date(m_year, m_month, 1)

                monthly_txs = [
                    (hdfc.id, Decimal("78000.00"), "income", "Salary", "TechCorp Payroll", "NEFT Monthly Salary Credit", 1, "bank_transfer"),
                    (hdfc.id, Decimal("18500.00"), "expense", "Rent", "NoBroker Pay", "Monthly 2BHK Apartment Rent", 2, "upi"),
                    (hdfc.id, Decimal("9000.00"), "expense", "Investments", "Zerodha", "Zerodha Nifty 50 Index SIP", 4, "upi"),
                    (hdfc.id, Decimal(str(rng.randint(1600, 2400))), "expense", "Utilities", "BESCOM", "BESCOM Electricity & Power Bill", 6, "upi"),
                    (hdfc.id, Decimal("999.00"), "expense", "Utilities", "JioFiber", "JioFiber Broadband Unlimited Plan", 7, "upi"),
                    (icici_cc.id, Decimal("649.00"), "expense", "Subscriptions", "Netflix India", "Netflix UHD Monthly Plan", 9, "credit_card"),
                    (upi_wallet.id, Decimal(str(rng.randint(420, 890))), "expense", "Food and Dining", "Swiggy", "Swiggy Dinner Order", 10, "upi"),
                    (upi_wallet.id, Decimal(str(rng.randint(1800, 3200))), "expense", "Food and Dining", "DMart", "DMart Monthly Groceries", 12, "upi"),
                    (upi_wallet.id, Decimal(str(rng.randint(350, 750))), "expense", "Transportation", "Uber India", "Uber Auto & Airport Ride", 14, "upi"),
                    (icici_cc.id, Decimal(str(rng.randint(1200, 3600))), "expense", "Shopping", "Amazon India", "Amazon.in Household & Tech Order", 16, "credit_card"),
                    (upi_wallet.id, Decimal(str(rng.randint(450, 950))), "expense", "Food and Dining", "Zomato", "Zomato Weekend Lunch", 18, "upi"),
                    (upi_wallet.id, Decimal("1500.00"), "expense", "Transportation", "HPCL Petrol Pump", "HPCL Fuel Petrol Refill", 20, "upi"),
                    (icici_cc.id, Decimal(str(rng.randint(500, 1200))), "expense", "Entertainment", "BookMyShow", "BookMyShow Weekend Movie Tickets", 22, "credit_card"),
                    (upi_wallet.id, Decimal(str(rng.randint(550, 1400))), "expense", "Healthcare", "Apollo Pharmacy", "Apollo Pharmacy Medicines & Health", 24, "upi"),
                ]
                for acc_id, amt, ttype, cat_name, merch, desc, day_num, method in monthly_txs:
                    tx_date = datetime(
                        base_day.year,
                        base_day.month,
                        min(day_num, today.day if months_ago == 0 else 28),
                        11,
                        30,
                        tzinfo=timezone.utc,
                    )
                    create_ledger_transaction(
                        db,
                        user_id=user.id,
                        account_id=acc_id,
                        amount=amt,
                        transaction_type=ttype,
                        description=desc,
                        merchant=merch,
                        category_id=cats[cat_name].id if cat_name in cats else None,
                        transaction_date=tx_date,
                        payment_method=method,
                        auto_categorize=False,
                    )

            # Add one realistic high-value transaction in the current month for anomaly detection demo
            create_ledger_transaction(
                db,
                user_id=user.id,
                account_id=icici_cc.id,
                amount=Decimal("24999.00"),
                transaction_type="expense",
                description="Croma Electronics Laptop Monitor Upgrade",
                merchant="Croma",
                category_id=cats["Shopping"].id,
                transaction_date=datetime.combine(today, datetime.min.time(), tzinfo=timezone.utc),
                payment_method="credit_card",
                auto_categorize=False,
            )

            # Budgets for current month
            month_start = today.replace(day=1)
            next_m = (month_start + timedelta(days=32)).replace(day=1)
            month_end = next_m - timedelta(days=1)

            db.add_all(
                [
                    Budget(
                        user_id=user.id,
                        name="Food & Groceries Monthly",
                        category_id=cats["Food and Dining"].id,
                        period_type="monthly",
                        limit_amount=Decimal("8000.00"),
                        currency="INR",
                        start_date=month_start,
                        end_date=month_end,
                    ),
                    Budget(
                        user_id=user.id,
                        name="Shopping & Lifestyle",
                        category_id=cats["Shopping"].id,
                        period_type="monthly",
                        limit_amount=Decimal("10000.00"),
                        currency="INR",
                        start_date=month_start,
                        end_date=month_end,
                    ),
                    Budget(
                        user_id=user.id,
                        name="Commute & Fuel",
                        category_id=cats["Transportation"].id,
                        period_type="monthly",
                        limit_amount=Decimal("4500.00"),
                        currency="INR",
                        start_date=month_start,
                        end_date=month_end,
                    ),
                ]
            )

            # Savings Goals
            db.add_all(
                [
                    SavingsGoal(
                        user_id=user.id,
                        name="Emergency Reserve (6 Months)",
                        category="Emergency Fund",
                        target_amount=Decimal("300000.00"),
                        current_amount=Decimal("145000.00"),
                        currency="INR",
                        target_date=today + timedelta(days=365),
                    ),
                    SavingsGoal(
                        user_id=user.id,
                        name="Developer Workstation Upgrade",
                        category="Laptop Purchase",
                        target_amount=Decimal("120000.00"),
                        current_amount=Decimal("68000.00"),
                        currency="INR",
                        target_date=today + timedelta(days=150),
                    ),
                ]
            )

            # Subscriptions
            db.add_all(
                [
                    RecurringRule(
                        user_id=user.id,
                        account_id=icici_cc.id,
                        category_id=cats["Subscriptions"].id,
                        name="Netflix India UHD",
                        merchant="Netflix India",
                        subscription_type="ott",
                        amount=Decimal("649.00"),
                        currency="INR",
                        frequency="monthly",
                        next_payment_date=today + timedelta(days=2),
                        reminder_days_before=5,
                    ),
                    RecurringRule(
                        user_id=user.id,
                        account_id=hdfc.id,
                        category_id=cats["Utilities"].id,
                        name="JioFiber Broadband",
                        merchant="JioFiber",
                        subscription_type="internet",
                        amount=Decimal("999.00"),
                        currency="INR",
                        frequency="monthly",
                        next_payment_date=today + timedelta(days=7),
                        reminder_days_before=3,
                    ),
                    RecurringRule(
                        user_id=user.id,
                        account_id=hdfc.id,
                        category_id=cats["Rent"].id,
                        name="Apartment House Rent",
                        merchant="NoBroker Pay",
                        subscription_type="rent",
                        amount=Decimal("18500.00"),
                        currency="INR",
                        frequency="monthly",
                        next_payment_date=today + timedelta(days=18),
                        reminder_days_before=5,
                    ),
                ]
            )
            db.commit()
            detect_anomalies(db, user.id, currency="INR")

        print("Demo seed completed cleanly.")
    finally:
        db.close()


if __name__ == "__main__":
    seed_demo()
