import random
import uuid
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))


def new_event_id(rng: random.Random) -> str:
    """A UUID built from our seeded random generator, so the same seed gives the same IDs."""
    return str(uuid.UUID(int=rng.getrandbits(128), version=4))


def make_payment_events(rng, txn_id, started_at, payer_vpa, payee_vpa, amount, success_rate=0.9):
    """Return the clean status updates for one payment: the truth, before any damage."""
    initiated = {
        "event_id": new_event_id(rng),
        "txn_id": txn_id,
        "status": "INITIATED",
        "event_ts": started_at.isoformat(timespec="milliseconds"),
        "payer_vpa": payer_vpa,
        "payee_vpa": payee_vpa,
        "amount": round(amount, 2),
        "failure_reason": None
    }
    
    finished_at = started_at + timedelta(milliseconds=rng.randint(1000, 5000))
    final_status = "SUCCESS" if rng.random() < success_rate else "FAILED"
    failure_reason  = rng.choice(["INSUFFICIENT_FUNDS", "BANK_TIMEOUT", "WRONG_PIN"]) if final_status == "FAILED" else None

    final = {
        **initiated,
        "event_id": new_event_id(rng),
        "status": final_status,
        "event_ts": finished_at.isoformat(timespec="milliseconds"),
        "failure_reason": failure_reason
    }
    return [initiated, final]

def make_payments(rng, customers, merchants, n, day_start, p2m_share=0.7, success_rate=0.9):
    """Generate n clean payments spread across one day, as a list of status updates sorted by event_ts."""
    events = []
    for i in range(1, n + 1):
        payer = rng.choice(customers)
        started_at = day_start + timedelta(seconds=rng.randint(0, 24 * 60 * 60 - 1))

        if rng.random() < p2m_share:
            merchant = rng.choice(merchants)
            txn_type, payee_vpa, amount = "P2M", merchant["vpa"], rng.uniform(10, 2000)
            merchant_id, payee_customer_id = merchant["merchant_id"], None
        else:
            payee = rng.choice(customers)
            while payee is payer:  # nobody pays themselves
                payee = rng.choice(customers)
            txn_type, payee_vpa, amount = "P2P", payee["vpa"], rng.uniform(100, 5000)
            merchant_id, payee_customer_id = None, payee["customer_id"]

        txn_id = f"T{started_at:%Y%m%d}{i:06d}"
        for event in make_payment_events(rng, txn_id, started_at, payer["vpa"], payee_vpa, amount, success_rate):
            event.update({
                "txn_type": txn_type,
                "payer_customer_id": payer["customer_id"],
                "merchant_id": merchant_id,
                "payee_customer_id": payee_customer_id,
                "device_id": "D" + payer["customer_id"][1:],
                "city": payer["home_city"],
                "schema_version": 1,
            })
            events.append(event)

    return sorted(events, key=lambda e: e["event_ts"])