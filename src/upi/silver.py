from pyspark.sql import Column, DataFrame
from pyspark.sql import functions as F

ALLOWED_STATUSES = ["INITIATED", "SUCCESS", "FAILED"]
REQUIRED = ["event_id", "txn_id", "status", "event_ts", "txn_type", "payer_customer_id",
            "payer_vpa", "payee_vpa", "amount", "device_id", "city", "schema_version"]
VPA_PATTERN = r"^[a-z0-9._-]+@[a-z0-9]+$"
MAX_AMOUNT = 100000


def reject_reason() -> Column:
    """The first data contract rule a row breaks, or null if it breaks none."""
    amount = F.col("amount").cast("double")
    status, txn_type = F.col("status"), F.col("txn_type")
    merchant, payee_customer = F.col("merchant_id"), F.col("payee_customer_id")

    any_required_missing = F.lit(False)
    for name in REQUIRED:
        any_required_missing = any_required_missing | F.col(name).isNull()

    payee_ok = (
        ((txn_type == "P2M") & merchant.isNotNull() & payee_customer.isNull())
        | ((txn_type == "P2P") & payee_customer.isNotNull() & merchant.isNull())
    )

    return (
        F.when(any_required_missing, "MISSING_REQUIRED_FIELD")
        .when(amount.isNull() | (amount <= 0) | (amount > MAX_AMOUNT), "INVALID_AMOUNT")
        .when(~status.isin(ALLOWED_STATUSES), "INVALID_STATUS")
        .when(~F.col("payer_vpa").rlike(VPA_PATTERN) | ~F.col("payee_vpa").rlike(VPA_PATTERN), "INVALID_VPA")
        .when(~payee_ok, "PAYEE_MISMATCH")
        .when((status == "FAILED") & F.col("failure_reason").isNull(), "MISSING_FAILURE_REASON")
    )


def split_valid_and_rejected(bronze: DataFrame):
    """Check every row against the contract. Returns (valid rows, rejected rows with a reason)."""
    checked = bronze.withColumn("reject_reason", reject_reason())
    valid = checked.filter(F.col("reject_reason").isNull()).drop("reject_reason")
    rejected = checked.filter(F.col("reject_reason").isNotNull()).withColumn("rejected_at", F.current_timestamp())
    return valid, rejected


def keep_first_copy(valid: DataFrame) -> DataFrame:
    """Remove duplicate updates: for each event_id keep only the copy that arrived first."""
    from pyspark.sql import Window

    first_arrival = Window.partitionBy("event_id").orderBy("_ingested_at", "_source_file")
    return (
        valid.withColumn("_copy_no", F.row_number().over(first_arrival))
        .filter(F.col("_copy_no") == 1)
        .drop("_copy_no")
    )


def one_row_per_payment(updates: DataFrame) -> DataFrame:
    """Collapse deduplicated updates into one row per payment, holding its final status.

    Data contract rule 3: a final status (SUCCESS / FAILED) always beats INITIATED, whatever
    the timestamps say; otherwise the update with the latest event_ts wins.
    """
    from pyspark.sql import Window

    typed = (
        updates.withColumn("event_ts", F.to_timestamp("event_ts"))
        .withColumn("amount", F.col("amount").cast("decimal(12,2)"))
        .withColumn("is_final", F.col("status").isin("SUCCESS", "FAILED"))
    )

    per_payment = Window.partitionBy("txn_id")
    winner_first = per_payment.orderBy(F.col("is_final").desc(), F.col("event_ts").desc())

    return (
        typed.withColumn("initiated_at", F.min("event_ts").over(per_payment))
        .withColumn("_rank", F.row_number().over(winner_first))
        .filter(F.col("_rank") == 1)
        .select(
            "txn_id", "status", "txn_type", "amount", "payer_customer_id", "payer_vpa", "payee_vpa",
            "merchant_id", "payee_customer_id", "failure_reason", "device_id", "city",
            "initiated_at", F.col("event_ts").alias("status_at"),
        )
    )


# ---------------------------------------------------------------------------
# Incremental silver: process only new bronze rows and MERGE them in.
# ---------------------------------------------------------------------------

CATALOG = "workspace"   
PAYMENT_COLUMNS = [
    "txn_id", "status", "txn_type", "amount", "payer_customer_id", "payer_vpa", "payee_vpa",
    "merchant_id", "payee_customer_id", "failure_reason", "device_id", "city", "initiated_at", "status_at",
]

# The new row wins if it is final and the stored one is not, or if both are equally
# final and the new one happened later. Same rule as one_row_per_payment's sort order.
NEW_ROW_WINS = """
     (s.status IN ('SUCCESS', 'FAILED') AND t.status = 'INITIATED')
  OR ((s.status IN ('SUCCESS', 'FAILED')) = (t.status IN ('SUCCESS', 'FAILED'))
      AND s.status_at > t.status_at)
"""


def process_batch(batch: DataFrame, batch_id: int) -> None:
    """Called by Spark once per micro-batch of new bronze rows."""
    spark = batch.sparkSession
    valid, rejected = split_valid_and_rejected(batch)

    # 1. Quarantine: insert rejected rows we haven't seen before.
    rejected.createOrReplaceTempView("new_rejected")
    spark.sql(f"""
        MERGE INTO {CATALOG}.silver.payments_quarantine AS t
        USING new_rejected AS s
        ON t.event_id = s.event_id
        WHEN NOT MATCHED THEN INSERT *
    """)

    # 2. Updates: drop duplicates inside this batch, then insert only event_ids not stored yet.
    keep_first_copy(valid).createOrReplaceTempView("batch_updates")
    spark.sql(f"""
        MERGE INTO {CATALOG}.silver.payment_updates AS t
        USING batch_updates AS s
        ON t.event_id = s.event_id
        WHEN NOT MATCHED THEN INSERT *
    """)

    # 3. Payments: one winning row per txn_id in this batch (MERGE needs at most one
    #    source row per target row), then apply the contract rule against what's stored.
    one_row_per_payment(spark.table("batch_updates")).createOrReplaceTempView("batch_payments")
    update_all = ", ".join(f"t.{c} = s.{c}" for c in PAYMENT_COLUMNS if c != "initiated_at")
    spark.sql(f"""
        MERGE INTO {CATALOG}.silver.payments AS t
        USING batch_payments AS s
        ON t.txn_id = s.txn_id
        WHEN MATCHED AND ({NEW_ROW_WINS}) THEN
          UPDATE SET {update_all}, t.initiated_at = LEAST(t.initiated_at, s.initiated_at)
        WHEN MATCHED AND s.initiated_at < t.initiated_at THEN
          UPDATE SET t.initiated_at = s.initiated_at
        WHEN NOT MATCHED THEN INSERT *
    """)