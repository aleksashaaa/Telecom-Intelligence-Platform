"""Read the raw XLSX files, clean them and build normalised core frames."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

import numpy as np
import pandas as pd

from .config import (
    CONTRACT_NAME_TO_ID,
    CONTRACT_TYPES,
    PAYMENT_METHODS,
    PAYMENT_NAME_TO_ID,
    PRODUCT_CATALOG,
    PRODUCT_PRICE,
    RAW_COLUMNS,
    RAW_FILES,
    SERVICE_INSTANCE_CODES,
)
from .issues import IssueCollector


# ---------------------------------------------------------------------------
# Cleaning functions
# ---------------------------------------------------------------------------

def normalize_columns(columns: Iterable[str]) -> list[str]:
    result = []
    for column in columns:
        name = str(column).strip().lower()
        name = "".join(ch if ch.isalnum() else "_" for ch in name) #get rid of numbers and special characters
        name = "_".join(part for part in name.split("_") if part)
        result.append(name)
    return result


def clean_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


def parse_bool(value: Any) -> bool | None:
    text = clean_text(value)
    if text is None:
        return None
    key = text.lower()
    if key == "yes":
        return True
    if key == "no":
        return False
    if key in {"no phone service", "no internet service"}:
        return False
    return None


def is_yes(value: Any) -> bool:
    return parse_bool(value) is True


def parse_number(value: Any) -> float | None:
    text = clean_text(value)
    if text is None:
        return None
    text = text.replace(" ", "")
    if "," in text and "." in text:
        text = text.replace(",", "")
    elif "," in text:
        text = text.replace(",", ".")
    try:
        number = float(text)
    except ValueError:
        return None
    return None if np.isnan(number) else number


def numeric_series(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series.map(parse_number), errors="coerce")


def integer_series(series: pd.Series) -> pd.Series:
    return numeric_series(series).astype("Int64")


def coalesce_text(primary: pd.Series, fallback: pd.Series) -> pd.Series: # conflicts in columns, prefer primary, fallback if primary is missing
    first = primary.map(clean_text)
    second = fallback.map(clean_text)
    return first.where(first.notna(), second)


def map_lookup(series: pd.Series, lookup: dict[str, int]) -> pd.Series: # name to id mapping
    return series.map(
        lambda value: lookup.get(value.lower()) if isinstance(value, str) else None
    )


def canonical_contract(value: Any) -> str | None:
    text = clean_text(value)
    if text is None:
        return None
    for _contract_id, name in CONTRACT_TYPES:
        if name.lower() == text.lower():
            return name
    return None


def canonical_payment(value: Any) -> str | None:
    text = clean_text(value)
    if text is None:
        return None
    for _payment_id, name in PAYMENT_METHODS:
        if name.lower() == text.lower():
            return name
    return None


def canonical_internet(value: Any) -> str | None:
    text = clean_text(value)
    if text is None:
        return None
    key = text.lower()
    if key in {"no", "none", "no internet service"}:
        return "None"
    if key == "dsl":
        return "DSL"
    if key in {"cable", "cable internet"}:
        return "Cable"
    if key in {"fiber optic", "fiber optic cable", "fiber"}:
        return "Fiber optic"
    return None


def canonical_customer_status(value: Any) -> str | None:
    text = clean_text(value)
    if text is None:
        return None
    return {"churned": "Churned", "stayed": "Stayed", "joined": "Joined"}.get(text.lower())


def _drop_invalid(frame: pd.DataFrame, required: list[str],  #check for missing required fields and drop rows with missing values
                  issues: IssueCollector, table: str,) -> pd.DataFrame:
    if frame.empty:
        return frame
    bad_mask = pd.Series(False, index=frame.index)
    for column in required:
        bad_mask |= frame[column].isna()
    if bad_mask.any():
        for _, row in frame.loc[bad_mask].iterrows():
            missing = [column for column in required if pd.isna(row[column])]
            issues.add(
                "MISSING_REQUIRED_CORE_FIELD",
                customer_id=row.get("customer_id"),
                field_name=",".join(missing),
                table=table,
                missing=missing,
            )
        frame = frame.loc[~bad_mask].copy()
    return frame


# ----------------------------------------------------------------------------
# Read raw files
# ----------------------------------------------------------------------------

def read_raw_files(data_dir: Path) -> dict[str, pd.DataFrame]:
    raw: dict[str, pd.DataFrame] = {}
    for key, filename in RAW_FILES.items():
        path = data_dir / filename
        if not path.exists():
            raise FileNotFoundError(f"Raw file not found: {path}")
        frame = pd.read_excel(path, dtype=str, keep_default_na=False)
        frame.columns = normalize_columns(frame.columns)
        frame = frame.rename(columns={"customerid": "customer_id", "count": "source_count"})
        expected = RAW_COLUMNS[key]
        actual = list(frame.columns)
        if actual != expected:
            missing = [column for column in expected if column not in actual]
            extra = [column for column in actual if column not in expected]
            raise ValueError(
                f"Unexpected columns in {filename}. Missing={missing}; extra={extra}; actual={actual}"
            )
        raw[key] = frame
    return raw


# ---------------------------------------------------------------------------
# Core frames (normalized db)
# ---------------------------------------------------------------------------

@dataclass
class CoreFrames:
    locations: pd.DataFrame
    contract_types: pd.DataFrame
    payment_methods: pd.DataFrame
    customers: pd.DataFrame
    product_catalog: pd.DataFrame
    service_instances: pd.DataFrame
    customer_billing: pd.DataFrame
    status: pd.DataFrame

    def tables(self) -> dict[str, pd.DataFrame]:
        return {
            "core.locations": self.locations,
            "core.contract_types": self.contract_types,
            "core.payment_methods": self.payment_methods,
            "core.customers": self.customers,
            "core.product_catalog": self.product_catalog,
            "core.service_instances": self.service_instances,
            "core.customer_billing": self.customer_billing,
            "core.status": self.status,
        }


def build_locations(customers_raw: pd.DataFrame, issues: IssueCollector) -> pd.DataFrame:
    locations = customers_raw[["zip_code", "country", "state", "city", "latitude", "longitude"]].copy()
    for column in ["zip_code", "country", "state", "city"]:
        locations[column] = locations[column].map(clean_text)
    locations["latitude"] = numeric_series(locations["latitude"])
    locations["longitude"] = numeric_series(locations["longitude"])

    before = len(locations)
    locations = locations.dropna(subset=["zip_code", "country", "state", "city", "latitude", "longitude"])
    if len(locations) != before:
        issues.add(
            "MISSING_LOCATION_FIELD",
            table="core.locations",
            dropped_rows=before - len(locations),
        )

    grouped = locations.groupby("zip_code").agg(
        city_n=("city", "nunique"),
        state_n=("state", "nunique"),
        country_n=("country", "nunique"),
        lat_n=("latitude", "nunique"),
        lon_n=("longitude", "nunique"),
    )
    inconsistent = grouped[
        (grouped.city_n > 1) | (grouped.state_n > 1) | (grouped.country_n > 1)
        | (grouped.lat_n > 1) | (grouped.lon_n > 1)
    ]
    for zip_code, row in inconsistent.iterrows():
        issues.add(
            "ZIP_MULTIPLE_LOCATION_VALUES",
            zip_code=zip_code,
            city_n=int(row.city_n),
            state_n=int(row.state_n),
            latitude_n=int(row.lat_n),
            longitude_n=int(row.lon_n),
        )

    locations = locations.drop_duplicates(subset=["zip_code"], keep="first")
    return locations.reset_index(drop=True)


def build_customers(merged: pd.DataFrame, issues: IssueCollector) -> pd.DataFrame:
    contract_raw = coalesce_text(merged["contract_s"], merged["contract_c"])
    tenure_raw = coalesce_text(merged["tenure_in_months"], merged["tenure_months"])
    paperless_raw = coalesce_text(merged["paperless_billing_s"], merged["paperless_billing_c"])
    internet_raw = coalesce_text(merged["internet_type"], merged["internet_service_c"])
    payment_raw = merged["payment_method_c"]

    contract = contract_raw.map(canonical_contract)
    payment = payment_raw.map(canonical_payment)
    internet = internet_raw.map(canonical_internet)

    for column, raw_series, resolved, issue_type in [
        ("contract", contract_raw, contract, "UNKNOWN_CONTRACT"),
        ("payment_method", payment_raw.map(clean_text), payment, "UNKNOWN_PAYMENT_METHOD"),
        ("internet_service_type", internet_raw.map(clean_text), internet, "UNKNOWN_INTERNET_SERVICE"),
    ]:
        bad = raw_series.notna() & resolved.isna()
        for idx in merged.index[bad]:
            issues.add(
                issue_type,
                customer_id=merged.at[idx, "customer_id"],
                field_name=column,
                source_value=raw_series.at[idx],
            )

    now = pd.Timestamp.now(tz="UTC")
    customers = pd.DataFrame(
        {
            "customer_id": merged["customer_id"].map(clean_text),
            "gender": merged["gender"].map(clean_text),
            "senior_citizen": merged["senior_citizen"].map(parse_bool).astype("boolean"),
            "partner": merged["partner"].map(parse_bool).astype("boolean"),
            "dependents": merged["dependents"].map(parse_bool).astype("boolean"),
            "zip_code": merged["zip_code"].map(clean_text),
            "tenure_months": integer_series(tenure_raw),
            "contract_type_id": map_lookup(contract, CONTRACT_NAME_TO_ID).astype("Int64"),
            "paperless_billing": paperless_raw.map(parse_bool).astype("boolean"),
            "payment_method_id": map_lookup(payment, PAYMENT_NAME_TO_ID).astype("Int64"),
            "referrals": integer_series(merged["number_of_referrals"]).fillna(0).astype("Int64"),
            "internet_service_type": internet,
            "unlimited_data": merged["unlimited_data"].map(parse_bool).fillna(False).astype(bool),
            "created_when": now,
            "modified_when": now,
        }
    )
    customers = _drop_invalid(
        customers,
        [
            "customer_id", "gender", "senior_citizen", "partner", "dependents",
            "zip_code", "tenure_months", "contract_type_id", "paperless_billing",
            "payment_method_id", "referrals", "internet_service_type", "unlimited_data",
        ],
        issues,
        "core.customers",
    )
    return customers.reset_index(drop=True)


def build_service_instances(merged: pd.DataFrame, valid_customer_ids: set[str], issues: IssueCollector,) -> pd.DataFrame:
    customer_id = merged["customer_id"].map(clean_text)

    def flag(column: str) -> pd.Series:
        return merged[column].map(is_yes).fillna(False).astype(bool)

    phone = flag("phone_service_s")
    multiple_lines = flag("multiple_lines_s")
    internet_type = merged["internet_type"].map(canonical_internet)

    masks = {
        "PROD_PHONE": phone,
        "PROD_MULTI_LINE": multiple_lines,
        "PROD_INTERNET_DSL": internet_type.eq("DSL"),
        "PROD_INTERNET_CABLE": internet_type.eq("Cable"),
        "PROD_INTERNET_FIBER": internet_type.eq("Fiber optic"),
        "PROD_ONLINE_SECURITY": flag("online_security_s"),
        "PROD_ONLINE_BACKUP": flag("online_backup_s"),
        "PROD_DEVICE_PROTECTION": flag("device_protection_plan"),
        "PROD_TECH_SUPPORT": flag("premium_tech_support"),
        "PROD_STREAMING_TV": flag("streaming_tv_s"),
        "PROD_STREAMING_MOVIES": flag("streaming_movies_s"),
        "PROD_STREAMING_MUSIC": flag("streaming_music"),
    }

    if (multiple_lines & ~phone).any():
        for cid in customer_id[multiple_lines & ~phone]:
            issues.add(
                "MULTIPLE_LINES_WITHOUT_PHONE",
                customer_id=cid,
                field_name="multiple_lines",
            )

    parts: list[pd.DataFrame] = []
    for product_id, mask in masks.items():
        selected_ids = customer_id[mask]
        if selected_ids.empty:
            continue
        part = pd.DataFrame(
            {
                "service_instance_id": selected_ids + "-" + SERVICE_INSTANCE_CODES[product_id],
                "customer_id": selected_ids,
                "product_id": product_id,
                "monthly_price": PRODUCT_PRICE[product_id],
                "started_at": None,
                "ended_at": None,
            }
        )
        parts.append(part)

    columns = ["service_instance_id", "customer_id", "product_id",
        "monthly_price", "started_at", "ended_at",]
    if not parts:
        return pd.DataFrame(columns=columns)

    instances = pd.concat(parts, ignore_index=True)
    instances = instances[instances["customer_id"].isin(valid_customer_ids)].copy()
    duplicate = instances.duplicated(subset=["customer_id", "product_id"], keep=False)
    if duplicate.any():
        for _, row in instances.loc[duplicate].iterrows():
            issues.add(
                "DUPLICATE_SERVICE_INSTANCE",
                customer_id=row.customer_id,
                field_name="product_id",
                source_value=row.product_id,
            )
        instances = instances.drop_duplicates(subset=["customer_id", "product_id"])
    return instances.reset_index(drop=True)


def build_billing(merged: pd.DataFrame, service_instances: pd.DataFrame, issues: IssueCollector,) -> pd.DataFrame:
    monthly_charge = numeric_series(merged["monthly_charges"])
    fallback_monthly = numeric_series(merged["monthly_charge"])
    monthly_charge = monthly_charge.where(monthly_charge.notna(), fallback_monthly)

    total = numeric_series(merged["total_charges_s"])
    fallback = numeric_series(merged["total_charges_c"])
    total = total.where(total.notna(), fallback)

    service_price = (
        service_instances.groupby("customer_id")["monthly_price"].sum()
        if not service_instances.empty
        else pd.Series(dtype="float64")
    )

    now_date = pd.Timestamp.now(tz="UTC").date()
    billing = pd.DataFrame(
        {
            "customer_id": merged["customer_id"].map(clean_text),
            "monthly_charge": monthly_charge,
            "monthly_adjustments": None,
            "total_charges": total,
            "total_refunds": numeric_series(merged["total_refunds"]).fillna(0),
            "total_extra_data_charges": numeric_series(merged["total_extra_data_charges"]).fillna(0),
            "total_long_dist_charges": numeric_series(merged["total_long_distance_charges"]).fillna(0),
            "total_revenue": numeric_series(merged["total_revenue"]).fillna(0),
            "avg_mothly_long_dist": numeric_series(merged["avg_monthly_long_distance_charges"]).fillna(0),
            "avg_monthly_GB": numeric_series(merged["avg_monthly_gb_download"]).fillna(0),
            "modified_when": now_date,
        }
    )
    billing["monthly_adjustments"] = (billing["monthly_charge"] - billing["customer_id"].map(service_price).fillna(0)).round(2)
    billing = _drop_invalid(
        billing,
        ["customer_id", "monthly_charge"],
        issues,
        "core.customer_billing",
    )
    return billing.reset_index(drop=True)


def build_status(status_raw: pd.DataFrame, issues: IssueCollector) -> pd.DataFrame:
    now_date = pd.Timestamp.now(tz="UTC").date()
    status = pd.DataFrame(
        {
            "customer_id": status_raw["customer_id"].map(clean_text),
            "status": status_raw["customer_status"].map(canonical_customer_status),
            "satisfaction_score": integer_series(status_raw["satisfaction_score"]),
            "churn_category": status_raw["churn_category"].map(clean_text),
            "churn_reason": status_raw["churn_reason"].map(clean_text),
            "cltv": numeric_series(status_raw["cltv"]),
            "modified_when": now_date,
        }
    )

    churned = status["status"].eq("Churned")
    missing_reason = churned & (
        status["churn_category"].isna() | status["churn_reason"].isna()
    )
    for _, row in status.loc[missing_reason].iterrows():
        issues.add(
            "CHURNED_WITHOUT_REASON",
            customer_id=row.customer_id,
            field_name="churn_category/churn_reason",
        )
    status.loc[missing_reason, "churn_category"] = "Unknown"
    status.loc[missing_reason, "churn_reason"] = "Unknown"

    not_churned = ~churned
    unexpected_reason = not_churned & (
        status["churn_category"].notna() | status["churn_reason"].notna()
    )
    for _, row in status.loc[unexpected_reason].iterrows():
        issues.add(
            "NON_CHURNED_WITH_REASON",
            customer_id=row.customer_id,
            field_name="churn_category/churn_reason",
        )
    status.loc[unexpected_reason, ["churn_category", "churn_reason"]] = None

    status = _drop_invalid(
        status,
        ["customer_id", "status", "satisfaction_score", "cltv"],
        issues,
        "core.status",
    )
    return status.reset_index(drop=True)


def build_core_frames(raw: dict[str, pd.DataFrame], issues: IssueCollector,) -> CoreFrames:
    customers_raw = raw["customers"]
    services_raw = raw["services"]
    status_raw = raw["status"]

    merged = customers_raw.merge(
        services_raw, on="customer_id", how="outer", suffixes=("_c", "_s"), indicator=True
    ).sort_values("customer_id").reset_index(drop=True)

    locations = build_locations(customers_raw, issues)
    customers = build_customers(merged, issues)
    valid_ids = set(customers["customer_id"])

    contract_types = pd.DataFrame(CONTRACT_TYPES, columns=["contract_type_id", "name"])
    payment_methods = pd.DataFrame(PAYMENT_METHODS, columns=["payment_method_id", "name"])
    product_catalog = pd.DataFrame(PRODUCT_CATALOG,
        columns=["product_id", "name", "type", "category", "price", "is_active"],
    )

    service_instances = build_service_instances(merged, valid_ids, issues)
    billing = build_billing(merged, service_instances, issues)
    status = build_status(status_raw, issues)
    status = status[status["customer_id"].isin(valid_ids)].copy()

    return CoreFrames(
        locations=locations,
        contract_types=contract_types,
        payment_methods=payment_methods,
        customers=customers,
        product_catalog=product_catalog,
        service_instances=service_instances,
        customer_billing=billing,
        status=status,
    )


# ---------------------------------------------------------------------------
# Quality checks: raw keys/constants and source conflicts
# ---------------------------------------------------------------------------

def _add_row_issues(issues: IssueCollector, mask: pd.Series, frame: pd.DataFrame, issue_type: str,
    field_name: str, source_column: str, other_column: str, resolution: str,) -> None:
    for idx in frame.index[mask.fillna(False)]:
        issues.add(
            issue_type,
            customer_id=frame.at[idx, "customer_id"],
            field_name=field_name,
            source_value=frame.at[idx, source_column],
            other_value=frame.at[idx, other_column],
            resolution=resolution,
        )


def check_keys_and_constants(raw: dict[str, pd.DataFrame], issues: IssueCollector) -> None:
    for key, frame in raw.items():
        if not frame["customer_id"].is_unique:
            issues.add(
                "DUPLICATE_CUSTOMER_ID",
                source=key,
                count=int(frame["customer_id"].duplicated().sum()),
            )
        if frame["customer_id"].map(clean_text).isna().any():
            issues.add(
                "MISSING_CUSTOMER_ID",
                source=key,
                count=int(frame["customer_id"].map(clean_text).isna().sum()),
            )

    id_sets = {
        key: set(frame["customer_id"].map(clean_text).dropna())
        for key, frame in raw.items()
    }
    base = id_sets["customers"]
    for key, ids in id_sets.items():
        if key == "customers":
            continue
        if ids != base:
            issues.add(
                "CUSTOMER_ID_SET_MISMATCH",
                source=key,
                only_in_base=len(base - ids),
                only_in_other=len(ids - base),
            )

    services = raw["services"]
    status = raw["status"]
    customers = raw["customers"]

    if not services["service_id"].is_unique:
        issues.add("DUPLICATE_SERVICE_ID", count=int(services["service_id"].duplicated().sum()))
    if not status["status_id"].is_unique:
        issues.add("DUPLICATE_STATUS_ID", count=int(status["status_id"].duplicated().sum()))

    for key, frame in [("customers", customers), ("services", services), ("status", status)]:
        counts = frame["source_count"].map(clean_text).dropna().unique().tolist()
        if len(counts) != 1 or counts[0] != "1":
            issues.add("COUNT_NOT_CONSTANT", source=key, values=counts)

    for key, frame in [("services", services), ("status", status)]:
        quarters = frame["quarter"].map(clean_text).dropna().unique().tolist()
        if len(quarters) != 1:
            issues.add("MULTIPLE_QUARTERS", source=key, values=quarters)
        else:
            issues.add("INFO_SNAPSHOT_QUARTER", source=key, value=quarters[0])


def check_source_conflicts(raw: dict[str, pd.DataFrame], issues: IssueCollector) -> None:
    c = raw["customers"]
    s = raw["services"]
    t = raw["status"]

    cs = c.merge(s, on="customer_id", how="outer", suffixes=("_c", "_s"))
    ct = c.merge(t, on="customer_id", how="outer", suffixes=("_c", "_t"))

    # Contract: services is the later operational snapshot (upgrades).
    c_contract = cs["contract_c"].map(clean_text).str.lower()
    s_contract = cs["contract_s"].map(clean_text).str.lower()
    mask = c_contract.notna() & s_contract.notna() & (c_contract != s_contract)
    _add_row_issues(issues, mask, cs, "SOURCE_CONFLICT", "contract",
                    "contract_c", "contract_s", "services")

    # Tenure: services has the later value.
    c_tenure = numeric_series(cs["tenure_months"])
    s_tenure = numeric_series(cs["tenure_in_months"])
    mask = c_tenure.notna() & s_tenure.notna() & (c_tenure != s_tenure)
    _add_row_issues(issues, mask, cs, "SOURCE_CONFLICT", "tenure_months",
                    "tenure_months", "tenure_in_months", "services")

    # Internet technology: services contains Cable, so it is the pricing source.
    c_internet = cs["internet_service_c"].map(clean_text).str.lower()
    s_internet = cs["internet_type"].map(clean_text).str.lower()
    mask = s_internet.notna() & c_internet.notna() & (c_internet != s_internet)

    c_monthly = numeric_series(cs["monthly_charges"])
    s_monthly = numeric_series(cs["monthly_charge"])
    mask = c_monthly.notna() & s_monthly.notna() & ((c_monthly - s_monthly).abs() > 0.01)
    _add_row_issues(issues, mask, cs, "SOURCE_CONFLICT", "monthly_charge",
                    "monthly_charges", "monthly_charge", "customers")

    c_total = numeric_series(cs["total_charges_c"])
    s_total = numeric_series(cs["total_charges_s"])
    mask = c_total.notna() & s_total.notna() & ((c_total - s_total).abs() > 0.01)
    _add_row_issues(issues, mask, cs, "SOURCE_CONFLICT", "total_charges",
                    "total_charges_c", "total_charges_s", "services")
    missing_total = c_total.isna() & s_total.notna()
    for idx in cs.index[missing_total]:
        issues.add(
            "TOTAL_CHARGES_FILLED_FROM_SERVICES",
            customer_id=cs.at[idx, "customer_id"],
            source_value=cs.at[idx, "total_charges_c"],
            other_value=cs.at[idx, "total_charges_s"],
            resolution="services",
        )

    # Churn score/reason differ; status is the source of truth.
    for field in ["churn_score", "churn_reason", "cltv"]:
        left = ct[f"{field}_c"]
        right = ct[f"{field}_t"]
        if field == "churn_reason":
            left = left.map(clean_text).str.lower()
            right = right.map(clean_text).str.lower()
        else:
            left = numeric_series(left)
            right = numeric_series(right)
        mask = left.notna() & right.notna() & (left != right)
        _add_row_issues(issues, mask, ct, "SOURCE_CONFLICT", field,
                        f"{field}_c", f"{field}_t", "status")

    flag_pairs = [
        ("phone_service", "phone_service_c", "phone_service_s"),
        ("multiple_lines", "multiple_lines_c", "multiple_lines_s"),
        ("online_security", "online_security_c", "online_security_s"),
        ("online_backup", "online_backup_c", "online_backup_s"),
        ("device_protection", "device_protection", "device_protection_plan"),
        ("tech_support", "tech_support", "premium_tech_support"),
        ("streaming_tv", "streaming_tv_c", "streaming_tv_s"),
        ("streaming_movies", "streaming_movies_c", "streaming_movies_s"),
    ]
    for field, c_col, s_col in flag_pairs:
        if c_col not in cs.columns or s_col not in cs.columns:
            continue
        left = cs[c_col].map(parse_bool)
        right = cs[s_col].map(parse_bool)
        mask = left.notna() & right.notna() & (left != right)
        _add_row_issues(issues, mask, cs, "SERVICE_FLAG_CONFLICT", field,
                        c_col, s_col, "services")


def check_core(core: CoreFrames, issues: IssueCollector) -> None:
    if not core.customers["customer_id"].is_unique:
        issues.add("CORE_DUPLICATE_CUSTOMER_ID", count=int(core.customers["customer_id"].duplicated().sum()))

    for table, frame in [("core.customer_billing", core.customer_billing), ("core.status", core.status),]:
        missing = set(core.customers["customer_id"]) - set(frame["customer_id"])
        if missing:
            issues.add("CORE_MISSING_RELATED_ROW", table=table, count=len(missing))

    duplicate_instances = core.service_instances.duplicated(subset=["customer_id", "product_id"], keep=False)
    if duplicate_instances.any():
        issues.add("CORE_DUPLICATE_SERVICE_INSTANCE", count=int(duplicate_instances.sum()))

    if core.locations["zip_code"].duplicated().any():
        issues.add("CORE_DUPLICATE_ZIP",
                   count=int(core.locations["zip_code"].duplicated().sum()))


def check_ranges(core: CoreFrames, issues: IssueCollector) -> None:
    ranges = [
        ("core.customers", "tenure_months", core.customers, 0, 120),
        ("core.status", "satisfaction_score", core.status, 1, 5),
        ("core.status", "cltv", core.status, 0, None),
        ("core.customer_billing", "monthly_charge", core.customer_billing, 0, None),
        ("core.customer_billing", "total_revenue", core.customer_billing, 0, None),
        ("core.locations", "latitude", core.locations, -90, 90),
        ("core.locations", "longitude", core.locations, -180, 180),
    ]
    for table, column, frame, minimum, maximum in ranges:
        values = pd.to_numeric(frame[column], errors="coerce")
        bad = values.isna() | (values < minimum)
        if maximum is not None:
            bad |= values > maximum
        for idx in frame.index[bad]:
            issues.add(
                "VALUE_OUT_OF_RANGE",
                customer_id=frame.at[idx, "customer_id"] if "customer_id" in frame.columns else None,
                table=table,
                field_name=column,
                value=frame.at[idx, column],
                minimum=minimum,
                maximum=maximum,
            )


def run_checks(raw: dict[str, pd.DataFrame], core: CoreFrames, issues: IssueCollector) -> None:
    check_keys_and_constants(raw, issues)
    check_source_conflicts(raw, issues)
    check_core(core, issues)
    check_ranges(core, issues)
