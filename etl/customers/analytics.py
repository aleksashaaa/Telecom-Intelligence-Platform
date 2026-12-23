"""Build the analytics tables from normalised core data.

The same builder is used in two situations:

* full load - frames come straight from the cleaning pipeline;
* incremental load - frames are read back from ``core`` for the customers
  listed in ``core.data_change_log``.

"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Connection

from .config import (
    FEATURE_COLUMNS_AFTER_EDA,
    FEATURE_SCHEMA_VERSION,
    FEATURE_TABLE_COLUMNS,
    MODEL_FEATURE_COLUMNS,
)
from etl.shared.issues import IssueCollector
from ml.shared.feature_hash import add_feature_hash


SERVICE_FLAG_MAP = {
    "PROD_PHONE": "has_phone_service",
    "PROD_MULTI_LINE": "has_multiple_lines",
    "PROD_ONLINE_SECURITY": "has_online_security",
    "PROD_ONLINE_BACKUP": "has_online_backup",
    "PROD_DEVICE_PROTECTION": "has_device_protection",
    "PROD_TECH_SUPPORT": "has_tech_support",
    "PROD_STREAMING_TV": "has_streaming_tv",
    "PROD_STREAMING_MOVIES": "has_streaming_movies",
    "PROD_STREAMING_MUSIC": "has_streaming_music",
}

ANALYTICS_COLUMNS = [
    "customer_id",
    "country", "state", "city", "zip_code", "latitude", "longitude",
    "gender", "senior_citizen", "partner", "dependents",
    "tenure_months", "contract_type", "paperless_billing", "payment_method",
    "internet_service_type", "unlimited_data", "referrals",
    "service_count",
    "has_phone_service", "has_multiple_lines", "has_internet",
    "has_online_security", "has_online_backup", "has_device_protection",
    "has_tech_support", "has_streaming_tv", "has_streaming_movies",
    "has_streaming_music",
    "monthly_charge", "monthly_adjustments", "total_charges", "total_refunds",
    "total_extra_data_charges", "total_long_dist_charges", "total_revenue",
    "avg_mothly_long_dist", "avg_monthly_GB",
    "status", "satisfaction_score", "churn_category", "churn_reason", "cltv",
    "updated_at",
]


@dataclass
class AnalyticsFrames:
    customer_analytics: pd.DataFrame
    customer_churn_features: pd.DataFrame


KNOWN_CUSTOMER_STATUSES = {"Churned", "Stayed", "Joined"}


def _target_churn(status: pd.Series) -> pd.Series:
    """Derive the training label as a nullable integer.

    Churned -> 1, Stayed/Joined -> 0. A customer without a status row (active,
    outcome not observed yet) gets NULL instead of a silent 0.
    """

    status = status.astype("string").str.strip()
    target = pd.Series(pd.NA, index=status.index, dtype="Int64")
    known = status.isin(KNOWN_CUSTOMER_STATUSES).fillna(False)
    target.loc[known] = (status.loc[known] == "Churned").astype(int)
    return target


def build_analytics(
    customers: pd.DataFrame,
    locations: pd.DataFrame,
    contract_types: pd.DataFrame,
    payment_methods: pd.DataFrame,
    billing: pd.DataFrame,
    status: pd.DataFrame,
    service_instances: pd.DataFrame,
) -> AnalyticsFrames:

    contract = contract_types.rename(columns={"name": "contract_type"})
    payment = payment_methods.rename(columns={"name": "payment_method"})

    frame = (
        customers
        .merge(locations, on="zip_code", how="left")
        .merge(contract, on="contract_type_id", how="left")
        .merge(payment, on="payment_method_id", how="left")
        .merge(billing, on="customer_id", how="left", suffixes=("", "_billing"))
        .merge(status, on="customer_id", how="left", suffixes=("", "_status")))

    products_by_customer = (
        service_instances.groupby("customer_id")["product_id"].agg(set)
        if not service_instances.empty
        else pd.Series(dtype="object")
    )

    for product_id, column in SERVICE_FLAG_MAP.items():
        frame[column] = frame["customer_id"].map(
            lambda cid, pid=product_id: pid in products_by_customer.get(cid, set())
        )

    frame["service_count"] = frame["customer_id"].map(
        lambda cid: len(products_by_customer.get(cid, set()))
    ).astype(int)
    internet_type = frame["internet_service_type"].astype("string").str.strip()

    frame["has_internet"] = (
        internet_type.notna()
        & internet_type.ne("None")
        & internet_type.ne("")
    )
    frame["target_churn"] = _target_churn(frame["status"])

    for column in [
        "latitude", "longitude", "tenure_months", "referrals", "monthly_charge",
        "monthly_adjustments", "total_charges", "total_refunds",
        "total_extra_data_charges", "total_long_dist_charges", "total_revenue",
        "avg_mothly_long_dist", "avg_monthly_GB", "cltv",
    ]:
        frame[column] = pd.to_numeric(frame[column], errors="coerce")

    for column in [
        "senior_citizen", "partner", "dependents", "paperless_billing",
        "unlimited_data", "has_internet", *SERVICE_FLAG_MAP.values(),
    ]:
        frame[column] = frame[column].fillna(False).astype(bool)

    frame["satisfaction_score"] = pd.to_numeric(
        frame["satisfaction_score"], errors="coerce"
    ).astype("Int64")

    frame["updated_at"] = pd.Timestamp.now(tz="UTC")

    analytics = frame[ANALYTICS_COLUMNS].copy()

    features = frame[["customer_id", *MODEL_FEATURE_COLUMNS]].copy()
    features["target_churn"] = frame["target_churn"].astype("Int64")
    features["feature_schema_version"] = FEATURE_SCHEMA_VERSION
    features["updated_at"] = frame["updated_at"]
    # The table keeps all 29 candidates, but the hash covers only the 27 model
    # inputs so changes to excluded columns do not trigger re-prediction.
    features = add_feature_hash(features, FEATURE_COLUMNS_AFTER_EDA)
    features = features[FEATURE_TABLE_COLUMNS]

    return AnalyticsFrames(
        customer_analytics=analytics.reset_index(drop=True),
        customer_churn_features=features.reset_index(drop=True),
    )


# ---------------------------------------------------------------------------
# Database read / rebuild
# ---------------------------------------------------------------------------

def _read(conn: Connection, sql: str, params: dict | None = None) -> pd.DataFrame:
    return pd.read_sql(text(sql), conn, params=params)


def fetch_core_frames(conn: Connection, customer_ids: list[str] | None = None,) -> dict[str, pd.DataFrame]:
    params = {"ids": customer_ids}
    customer_filter = "WHERE customer_id = ANY(:ids)" if customer_ids is not None else ""

    customers = _read(
        conn,
        f"""
        SELECT customer_id, gender, senior_citizen, partner, dependents, zip_code,
               tenure_months, contract_type_id, paperless_billing,
               payment_method_id, referrals, internet_service_type, unlimited_data
        FROM core.customers
        {customer_filter}
        """,
        params if customer_ids is not None else None,
    )

    service_filter = "WHERE customer_id = ANY(:ids)" if customer_ids is not None else ""
    service_instances = _read(
        conn,
        f"""
        SELECT customer_id, product_id, monthly_price
        FROM core.service_instances
        {service_filter}
        """,
        params if customer_ids is not None else None,
    )

    billing_filter = "WHERE customer_id = ANY(:ids)" if customer_ids is not None else ""
    billing = _read(
        conn,
        f"""
        SELECT customer_id, monthly_charge, monthly_adjustments, total_charges,
               total_refunds, total_extra_data_charges, total_long_dist_charges,
               total_revenue, avg_mothly_long_dist, "avg_monthly_GB"
        FROM core.customer_billing
        {billing_filter}
        """,
        params if customer_ids is not None else None,
    )

    status_filter = "WHERE customer_id = ANY(:ids)" if customer_ids is not None else ""
    status = _read(
        conn,
        f"""
        SELECT customer_id, status, satisfaction_score, churn_category,
               churn_reason, cltv
        FROM core.status
        {status_filter}
        """,
        params if customer_ids is not None else None,
    )

    return {
        "customers": customers,
        "locations": _read(
            conn,
            "SELECT zip_code, country, state, city, latitude, longitude FROM core.locations",
        ),
        "contract_types": _read(
            conn, "SELECT contract_type_id, name FROM core.contract_types"
        ),
        "payment_methods": _read(
            conn, "SELECT payment_method_id, name FROM core.payment_methods"
        ),
        "billing": billing,
        "status": status,
        "service_instances": service_instances,
    }


def recompute_monthly_adjustments(conn: Connection, customer_ids: list[str] | None = None,) -> None:
    filter_clause = "WHERE b.customer_id = ANY(:ids)" if customer_ids is not None else ""
    params = {"ids": customer_ids} if customer_ids is not None else None
    conn.execute(
        text(
            f"""
            UPDATE core.customer_billing b
               SET monthly_adjustments = ROUND(
                       b.monthly_charge - COALESCE((
                           SELECT SUM(si.monthly_price)
                           FROM core.service_instances si
                           WHERE si.customer_id = b.customer_id
                       ), 0),
                       2
                   )
            {filter_clause}
            """
        ),
        params,
    )


def rebuild_analytics(conn: Connection, customer_ids: list[str] | None = None,) -> dict[str, int]:
    """Recompute monthly adjustments and rebuild analytics for the given ids.

    ``customer_ids=None`` rebuilds every customer (initial full load).
    """

    from etl.shared.load import upsert_df

    recompute_monthly_adjustments(conn, customer_ids)
    frames = fetch_core_frames(conn, customer_ids)
    analytics = build_analytics(
        customers=frames["customers"],
        locations=frames["locations"],
        contract_types=frames["contract_types"],
        payment_methods=frames["payment_methods"],
        billing=frames["billing"],
        status=frames["status"],
        service_instances=frames["service_instances"],
    )

    counts = {
        "analytics.customer_analytics": upsert_df(
            conn,
            "analytics.customer_analytics",
            analytics.customer_analytics,
            ["customer_id"],
        ),
        "analytics.customer_churn_features": upsert_df(
            conn,
            "analytics.customer_churn_features",
            analytics.customer_churn_features,
            ["customer_id"],
        ),
    }
    return counts


def check_analytics(analytics: AnalyticsFrames, issues: IssueCollector) -> None:
    features = analytics.customer_churn_features
    missing = set(features["customer_id"]) - set(analytics.customer_analytics["customer_id"])
    if missing:
        issues.add("ANALYTICS_MISSING_FEATURE_ROW", count=len(missing))

    null_columns = {
        column: int(count)
        for column, count in features.isna().sum().items()
        if count and column not in {"total_charges", "target_churn"}
    }
    if null_columns:
        issues.add("FEATURE_NULLS", columns=null_columns)

    invalid_targets = sorted(
        {int(value) for value in features["target_churn"].dropna()} - {0, 1}
    )
    if invalid_targets:
        issues.add("FEATURE_TARGET_INVALID", values=invalid_targets)

    bad_hashes = int((~features["feature_hash"].str.fullmatch(r"[0-9a-f]{64}")).sum())
    if bad_hashes:
        issues.add("FEATURE_HASH_INVALID", count=bad_hashes)

    balance = {
        str(int(key)): int(value)
        for key, value in features["target_churn"].dropna().value_counts().items()
    }
    unknown_targets = int(features["target_churn"].isna().sum())
    if unknown_targets:
        balance["unknown"] = unknown_targets
