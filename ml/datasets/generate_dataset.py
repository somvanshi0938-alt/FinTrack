"""Reproducible synthetic Indian personal finance dataset generator for FinTrackK."""

from pathlib import Path
import random
import pandas as pd

SEED = 2026

CATEGORY_TEMPLATES = {
    "Food and Dining": [
        ("Swiggy", ["Swiggy food order", "UPI/Swiggy dinner delivery", "Swiggy Instamart snacks", "Lunch order Swiggy"]),
        ("Zomato", ["Zomato online food", "UPI/Zomato biryani order", "Zomato Gold dining", "Zomato weekend order"]),
        ("Blinkit", ["Blinkit groceries & milk", "Blinkit fresh vegetables", "Quick grocery delivery Blinkit"]),
        ("Zepto", ["Zepto 10 min grocery", "Zepto coffee & snacks", "Zepto pantry order"]),
        ("Starbucks India", ["Starbucks latte cafe", "Coffee meeting Starbucks"]),
        ("Haldirams", ["Haldirams family lunch", "Snacks and sweets Haldirams"]),
        ("DMart", ["DMart monthly groceries", "DMart supermarket ration"]),
    ],
    "Shopping": [
        ("Amazon India", ["Amazon.in electronics purchase", "Amazon Prime shopping order", "Amazon household items"]),
        ("Flipkart", ["Flipkart Big Billion order", "Flipkart fashion apparel", "Flipkart home accessories"]),
        ("Myntra", ["Myntra clothing & shoes", "Myntra ethnic wear order"]),
        ("Croma", ["Croma headphones purchase", "Croma laptop accessory"]),
        ("Reliance Trends", ["Reliance Trends apparel shopping", "Casual wear Reliance Trends"]),
        ("Nykaa", ["Nykaa skincare & grooming", "Nykaa cosmetics order"]),
    ],
    "Transportation": [
        ("Uber India", ["Uber Auto cab ride", "Uber Premier airport trip", "UPI/Uber daily commute"]),
        ("Ola Cabs", ["Ola Mini ride to office", "Ola Prime station drop"]),
        ("IRCTC", ["IRCTC train ticket booking", "Indian Railways sleeper reservation"]),
        ("Delhi Metro", ["DMRC Metro smart card recharge", "Metro rail commute pass"]),
        ("IndiGo", ["IndiGo domestic flight ticket", "IndiGo web check-in baggage"]),
        ("HPCL Petrol Pump", ["HPCL fuel petrol refill", "Two wheeler petrol HPCL"]),
        ("Fastag", ["NHAI Fastag highway toll recharge", "Toll plaza Fastag"]),
    ],
    "Rent": [
        ("NoBroker Pay", ["Monthly apartment house rent", "Flat 2BHK rent transfer", "House rent NoBroker"]),
        ("Landlord UPI", ["Monthly PG accommodation rent", "Room rent payment", "Hostel monthly rent"]),
        ("MyGate", ["Society maintenance & flat rent", "Apartment lease rent"]),
    ],
    "Utilities": [
        ("BESCOM", ["BESCOM monthly electricity bill", "Home power electricity payment"]),
        ("Tata Power", ["Tata Power electricity utility bill", "Power supply bill"]),
        ("Mahanagar Gas", ["PNG piped gas monthly bill", "Cooking gas cylinder refill"]),
        ("Municipal Water", ["Water supply utility bill", "Municipal water tax"]),
        ("Airtel Postpaid", ["Airtel broadband fiber bill", "Airtel postpaid mobile bill"]),
        ("JioFiber", ["JioFiber home wifi recharge", "Jio broadband monthly plan"]),
    ],
    "Entertainment": [
        ("BookMyShow", ["BookMyShow movie tickets", "BMS weekend cinema"]),
        ("PVR Cinemas", ["PVR IMAX movie snacks & tickets", "PVR multiplex booking"]),
        ("PlayStation Store", ["PS5 digital game purchase", "Gaming wallet topup"]),
        ("District Zomato", ["Live concert event ticket", "Comedy show weekend pass"]),
    ],
    "Healthcare": [
        ("Apollo Pharmacy", ["Apollo Pharmacy medicines", "Prescription tablets Apollo"]),
        ("Tata 1mg", ["1mg online medicine order", "1mg full body lab blood test"]),
        ("Practo", ["Practo doctor consultation fee", "Dental clinic checkup"]),
        ("Pharmeasy", ["Pharmeasy wellness & vitamins", "Diagnostic health check"]),
    ],
    "Education": [
        ("Udemy", ["Udemy Python & ML course", "Online programming bootcamp Udemy"]),
        ("Coursera", ["Coursera specialization subscription", "Data engineering certificate"]),
        ("Amazon Books", ["Technical reference textbooks", "GATE exam preparation books"]),
        ("University Fee", ["College semester exam fee", "Lab registration fee"]),
    ],
    "Salary": [
        ("TechCorp Payroll", ["NEFT Monthly Salary Credit", "Software Intern Stipend Credit", "Payroll salary deposit"]),
        ("Freelance Client", ["Consulting invoice payout", "Backend API freelance milestone"]),
    ],
    "Investments": [
        ("Zerodha", ["Zerodha Coin SIP mutual fund", "Zerodha Kite equity delivery"]),
        ("Groww", ["Groww Nifty 50 index SIP", "Groww ELSS tax saver fund"]),
        ("PPF Deposit", ["Public Provident Fund contribution", "NPS Tier 1 pension deposit"]),
    ],
    "Subscriptions": [
        ("Netflix India", ["Netflix monthly streaming plan", "Netflix UHD auto renewal"]),
        ("Spotify India", ["Spotify Premium student plan", "Spotify duo subscription"]),
        ("YouTube Premium", ["YouTube Premium family membership", "Google One cloud storage"]),
        ("Amazon Prime", ["Amazon Prime annual membership", "ChatGPT Plus or GitHub Pro subscription"]),
        ("CultFit", ["Cult.fit gym fitness membership", "Yoga studio monthly pass"]),
    ],
    "Other": [
        ("Gift Transfer", ["Birthday gift transfer to friend", "Wedding shagun UPI"]),
        ("Charity Donation", ["NGO relief fund donation", "Community welfare contribution"]),
        ("ATM Withdrawal", ["Cash ATM withdrawal misc", "Branch service charge misc"]),
        ("Courier India Post", ["Speed Post parcel courier", "Delhivery courier pickup"]),
    ],
}

CITIES = ["BLR", "MUM", "DEL", "PUNE", "HYD", "AHM", ""]
PREFIXES = ["UPI", "IMPS", "POS", "ECOM", "NEFT", ""]


def generate_synthetic_transactions(samples_per_category: int = 200, seed: int = SEED) -> pd.DataFrame:
    rng = random.Random(seed)
    rows = []
    for category, entries in CATEGORY_TEMPLATES.items():
        for i in range(samples_per_category):
            merchant, templates = rng.choice(entries)
            # Introduce ~5% realistic ambiguous merchant/UPI descriptions (e.g. Amazon Pay / generic UPI)
            if rng.random() < 0.05:
                ambig = rng.choice(
                    [
                        ("Amazon Pay", "Amazon Pay UPI bill & merchant payment"),
                        ("PhonePe Merchant", "PhonePe QR code store payment"),
                        ("HDFC Card", "POS retail card swipe"),
                        ("Google Pay", "GPay instant merchant transfer"),
                    ]
                )
                merchant, desc = ambig
            else:
                desc = rng.choice(templates)
            prefix = rng.choice(PREFIXES)
            city = rng.choice(CITIES)
            ref = rng.randint(100000, 999999)
            parts = [p for p in [prefix, desc, city, f"REF{ref}" if rng.random() > 0.4 else ""] if p]
            full_desc = " / ".join(parts) if prefix else " ".join(parts)

            if category == "Salary":
                amount = round(rng.uniform(18000, 145000), 2)
                tx_type = "income"
            elif category == "Rent":
                amount = round(rng.uniform(8000, 38000), 2)
                tx_type = "expense"
            elif category == "Investments":
                amount = round(rng.uniform(1500, 25000), 2)
                tx_type = "expense"
            elif category == "Subscriptions":
                amount = round(rng.choice([149, 199, 299, 499, 649, 999, 1499]), 2)
                tx_type = "expense"
            else:
                amount = round(rng.uniform(60, 6500), 2)
                tx_type = "expense"

            rows.append(
                {
                    "merchant": merchant,
                    "description": full_desc,
                    "amount": amount,
                    "transaction_type": tx_type,
                    "category": category,
                }
            )
    rng.shuffle(rows)
    return pd.DataFrame(rows)


def generate_sample_bank_csv(output_path: Path) -> None:
    """Create a realistic synthetic Indian bank statement CSV for import demos."""
    sample_rows = [
        ("2026-11-01", "NEFT-TECHCORP-NOV-SALARY", "TechCorp Payroll", "", "72000.00", "bank_transfer"),
        ("2026-11-02", "UPI/NOBROKER/FLAT-RENT-NOV", "NoBroker Pay", "18500.00", "", "upi"),
        ("2026-11-03", "UPI/ZERODHA/NIFTY50-SIP", "Zerodha", "8000.00", "", "upi"),
        ("2026-11-04", "UPI/BESCOM/ELECTRICITY-BILL", "BESCOM", "1840.00", "", "upi"),
        ("2026-11-05", "UPI/JIOFIBER/BROADBAND-PLAN", "JioFiber", "999.00", "", "upi"),
        ("2026-11-06", "UPI/SWIGGY/DINNER-ORDER-441", "Swiggy", "485.50", "", "upi"),
        ("2026-11-07", "UPI/UBER/OFFICE-COMMUTE", "Uber India", "320.00", "", "upi"),
        ("2026-11-09", "UPI/BLINKIT/GROCERIES-MILK", "Blinkit", "1120.00", "", "upi"),
        ("2026-11-11", "POS/NETFLIX/UHD-SUBSCRIPTION", "Netflix India", "649.00", "", "credit_card"),
        ("2026-11-12", "ECOM/AMAZON/HEADPHONES-CABLE", "Amazon India", "2499.00", "", "credit_card"),
        ("2026-11-14", "UPI/APOLLO/MEDICINES-VITAMINS", "Apollo Pharmacy", "860.00", "", "upi"),
        ("2026-11-16", "UPI/BOOKMYSHOW/MOVIE-TICKETS", "BookMyShow", "780.00", "", "upi"),
        ("2026-11-18", "ECOM/UDEMY/PYTHON-FASTAPI-COURSE", "Udemy", "599.00", "", "credit_card"),
        ("2026-11-20", "UPI/ZOMATO/WEEKEND-LUNCH", "Zomato", "690.00", "", "upi"),
        ("2026-11-24", "UPI/HPCL/PETROL-REFILL", "HPCL Petrol Pump", "1500.00", "", "upi"),
        ("2026-11-27", "UPI/DMART/MONTHLY-RATION", "DMart", "4250.00", "", "upi"),
    ]
    df = pd.DataFrame(
        sample_rows,
        columns=["Date", "Narration", "Merchant", "Debit", "Credit", "PaymentMethod"],
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_path, index=False)


if __name__ == "__main__":
    base = Path(__file__).resolve().parent
    df_train = generate_synthetic_transactions(samples_per_category=220)
    df_train.to_csv(base / "synthetic_transactions_in.csv", index=False)
    generate_sample_bank_csv(base / "sample_indian_bank_statement.csv")
    print(f"Generated {len(df_train)} training rows and sample_indian_bank_statement.csv")
