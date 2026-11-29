from datetime import datetime

from generator.payments import IST

FIRST_NAMES = ["Asha", "Ravi", "Meena", "Arjun", "Priya", "Kiran", "Sanjay", "Neha", "Vikram", "Pooja"]
LAST_NAMES = ["Kulkarni", "Sharma", "Iyer", "Reddy", "Patel", "Singh", "Das", "Nair", "Joshi", "Khan"]
CITIES = ["Pune", "Mumbai", "Bengaluru", "Hyderabad", "Delhi", "Chennai", "Kolkata", "Jaipur"]
PSPS = ["pspone", "psptwo", "pspthree"]

# (mcc, category, name templates)
MERCHANT_TYPES = [
    ("5411", "GROCERY", ["{} Kirana", "{} Supermart"]),
    ("5812", "FOOD", ["{} Tiffin Centre", "{} Cafe"]),
    ("5912", "PHARMACY", ["{} Medicals"]),
    ("5541", "FUEL", ["{} Petrol Pump"]),
    ("5732", "ELECTRONICS", ["{} Mobiles"]),
]
MERCHANT_WORDS = ["Shree Ganesh", "Laxmi", "Sai", "Balaji", "Om", "Krishna", "Durga", "Annapurna"]

START = datetime(2026, 11, 1, 9, 0, tzinfo=IST)


def make_customers(rng, n):
    """Version 1 of every customer: the people who pay."""
    customers = []
    for i in range(1, n + 1):
        first, last = rng.choice(FIRST_NAMES), rng.choice(LAST_NAMES)
        customers.append({
            "customer_id": f"C{i:06d}",
            "full_name": f"{first} {last}",
            "phone": "9" + "".join(str(rng.randint(0, 9)) for _ in range(9)),
            "vpa": f"{first.lower()}.{last.lower()}{i}@{rng.choice(PSPS)}",
            "home_city": rng.choice(CITIES),
            "risk_band": rng.choices(["LOW", "MEDIUM", "HIGH"], weights=[80, 15, 5])[0],
            "updated_at": START.isoformat(timespec="milliseconds"),
        })
    return customers


def make_merchants(rng, n):
    """Version 1 of every merchant: the shops that get paid."""
    merchants = []
    for i in range(1, n + 1):
        mcc, category, templates = rng.choice(MERCHANT_TYPES)
        name = rng.choice(templates).format(rng.choice(MERCHANT_WORDS))
        merchants.append({
            "merchant_id": f"M{i:05d}",
            "merchant_name": name,
            "vpa": f"{name.lower().replace(' ', '')}{i}@{rng.choice(PSPS)}",
            "mcc": mcc,
            "category": category,
            "city": rng.choice(CITIES),
            "status": "ACTIVE",
            "updated_at": START.isoformat(timespec="milliseconds"),
        })
    return merchants