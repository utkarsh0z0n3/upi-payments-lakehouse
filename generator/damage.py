from generator.payments import new_event_id

BREAKS = ["INVALID_AMOUNT", "MISSING_REQUIRED_FIELD", "INVALID_VPA", "PAYEE_MISMATCH", "MISSING_FAILURE_REASON"]


def break_row(rng, event, reason):
    """Return a broken copy of one update, with its own IDs, that fails exactly one contract rule."""
    bad = {**event, "event_id": new_event_id(rng), "txn_id": "TBAD" + event["txn_id"][1:]}
    if reason == "INVALID_AMOUNT":
        bad["amount"] = -bad["amount"]
    elif reason == "MISSING_REQUIRED_FIELD":
        bad["payer_vpa"] = None
    elif reason == "INVALID_VPA":
        bad["payee_vpa"] = bad["payee_vpa"].split("@")[0]
    elif reason == "PAYEE_MISMATCH":
        bad["merchant_id"], bad["payee_customer_id"] = "M99999", "C999999"
    elif reason == "MISSING_FAILURE_REASON":
        bad["status"], bad["failure_reason"] = "FAILED", None
    return bad


def damage(rng, events, dup_rate=0.02, out_of_order_rate=0.03, late_rate=0.01, invalid_rate=0.005):
    """Turn the clean truth (sorted by event_ts) into the messy order things arrive in.

    The clean list is never changed. Returns (arrivals, report).
    """
    # Each update gets an arrival position. Start with "arrives in the order it happened".
    position = {e["event_id"]: float(i) for i, e in enumerate(events)}
    report = {"out_of_order": 0, "late": 0, "duplicates": 0, "invalid": 0}

    # Out of order: the final update overtakes its INITIATED.
    by_txn = {}
    for e in events:
        by_txn.setdefault(e["txn_id"], []).append(e)
    for initiated, final in by_txn.values():
        if rng.random() < out_of_order_rate:
            position[final["event_id"]] = position[initiated["event_id"]] - 0.5
            report["out_of_order"] += 1

    # Late: the update arrives a few hundred positions (several files) later.
    for e in events:
        if rng.random() < late_rate:
            position[e["event_id"]] += rng.randint(200, 800)
            report["late"] += 1

    arrivals = [(position[e["event_id"]], e) for e in events]

    # Duplicates: the same update (same event_id) arrives again a little later.
    for e in events:
        if rng.random() < dup_rate:
            arrivals.append((position[e["event_id"]] + rng.randint(1, 50), dict(e)))
            report["duplicates"] += 1

    # Invalid rows: extra broken updates that must end up in quarantine, not silver.
    for e in events:
        if rng.random() < invalid_rate:
            arrivals.append((position[e["event_id"]] + 0.25, break_row(rng, e, rng.choice(BREAKS))))
            report["invalid"] += 1

    arrivals.sort(key=lambda pair: pair[0])
    return [e for _, e in arrivals], report