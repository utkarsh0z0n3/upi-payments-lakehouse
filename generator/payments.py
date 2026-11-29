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