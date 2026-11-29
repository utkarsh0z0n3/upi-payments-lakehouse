# Data contract: UPI payments lakehouse (v1)

What the generator produces and what every pipeline stage can rely on.
All data is synthetic: names, phone numbers and VPAs are fake.

## 1. payment_events (stream)

**Grain:** one row = one status update of one payment. A payment has two or more updates.
**Keys:** `event_id` identifies an update (dedup key). `txn_id` groups updates into one payment.
**Clocks:** `event_ts` = when the status changed (business time). `_ingested_at` = when the row landed in bronze (added by the pipeline, not the generator).

| Field | Type | Required | Example | Notes |
|---|---|---|---|---|
| event_id | string (UUID) | yes | `3f2c9a1e-...` | Unique per update |
| txn_id | string | yes | `T20261128000123` | Same for every update of one payment |
| status | string | yes | `SUCCESS` | `INITIATED`, `SUCCESS` or `FAILED` |
| event_ts | timestamp (ISO 8601, IST offset) | yes | `2026-11-28T10:00:03+05:30` | When it happened |
| txn_type | string | yes | `P2M` | `P2M` (to a merchant) or `P2P` (to a person) |
| payer_customer_id | string | yes | `C000123` | Joins to customers |
| payer_vpa | string | yes | `asha.k@pspone` | Format `name@psp` |
| payee_vpa | string | yes | `chaiwala@psptwo` | Format `name@psp` |
| merchant_id | string | P2M only | `M00045` | Must be empty for P2P |
| payee_customer_id | string | P2P only | `C000987` | Must be empty for P2M |
| amount | decimal(12,2) | yes | `40.00` | INR |
| failure_reason | string | FAILED only | `INSUFFICIENT_FUNDS` | Empty unless status is FAILED |
| device_id | string | yes | `D0001234` | Used by velocity alerts |
| city | string | yes | `Pune` | Where the payer was |
| schema_version | int | yes | `1` | Increases when fields are added |

### Rules

1. **Status flow:** `INITIATED` → `SUCCESS` or `INITIATED` → `FAILED`. `SUCCESS` and `FAILED` are final.
2. **Duplicates:** two rows with the same `event_id` are the same update sent twice. Keep the first one that arrived.
3. **Final status of a payment:** for each `txn_id`, take the update with the latest `event_ts`, never the latest arrival.
   - A final status is never replaced by `INITIATED`, even with a later `event_ts` (protects against small clock differences between servers).
   - If two updates share the same `event_ts`, the final status wins.
4. **Arrival order is not guaranteed.** Updates can arrive late or out of order. Lateness is measured as `_ingested_at - event_ts` and tracked as a pipeline metric.
5. **Invalid rows go to quarantine with a reason code, never silently dropped:**
   - `MISSING_REQUIRED_FIELD`: any required field empty
   - `INVALID_AMOUNT`: amount ≤ 0 or above 1,00,000 (this project's cap)
   - `INVALID_STATUS`: status not in the allowed list
   - `INVALID_VPA`: payer or payee VPA not in `name@psp` format
   - `PAYEE_MISMATCH`: P2M without merchant_id, P2P without payee_customer_id, or both filled
   - `MISSING_FAILURE_REASON`: status FAILED with no failure_reason

## 2. customers (batch, daily change files)

**Grain:** one row = one version of a customer's details, as of `updated_at`. Silver keeps the full history (SCD Type 2).
**Key:** `customer_id`. **Clock:** `updated_at` = when the detail changed in the source system.

| Field | Type | Example | Notes |
|---|---|---|---|
| customer_id | string | `C000123` | |
| full_name | string | `Asha Kulkarni` | PII |
| phone | string | `9XXXXXXXXX` | PII, masked in gold |
| vpa | string | `asha.k@pspone` | |
| home_city | string | `Pune` | Changes when a customer moves |
| risk_band | string | `LOW` | `LOW`, `MEDIUM`, `HIGH`; changes over time |
| updated_at | timestamp | `2026-11-28T09:00:00+05:30` | |

## 3. merchants (batch, daily change files)

**Grain:** one row = one version of a merchant's details, as of `updated_at`. Silver keeps the full history (SCD Type 2).
**Key:** `merchant_id`. **Clock:** `updated_at`.

| Field | Type | Example | Notes |
|---|---|---|---|
| merchant_id | string | `M00045` | |
| merchant_name | string | `Shree Ganesh Kirana` | |
| mcc | string | `5411` | 4-digit merchant category code |
| category | string | `GROCERY` | |
| city | string | `Pune` | |
| status | string | `ACTIVE` | `ACTIVE` or `SUSPENDED`; changes over time |
| updated_at | timestamp | `2026-11-28T09:00:00+05:30` | |

## 4. Messiness the generator adds on purpose

Each rate is a setting in the generator config.

| Problem | Default rate | Handled by |
|---|---|---|
| Duplicate update (same event_id sent twice) | 2% of updates | Rule 2, silver dedup (Phase 3) |
| Out of order (final status arrives before INITIATED) | 3% of payments | Rule 3 (Phase 3) |
| Late update (arrives minutes to hours after event_ts) | 1% of updates | Rule 4, watermarks (Phase 6) |
| Invalid row | 0.5% of updates | Rule 5, quarantine (Phase 3) |
| New optional field added | once, on a set day | Schema evolution in bronze (Phase 2) |
| Customer and merchant detail changes | daily | SCD Type 2 (Phase 4) |
