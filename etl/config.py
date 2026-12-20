"""Project-wide constants for the customer ETL pipeline."""

from __future__ import annotations

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA_DIR = PROJECT_ROOT / "data" / "customer_raw"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "data" / "processed"
SQL_DIR = PROJECT_ROOT / "sql"

RAW_FILES = {
    "customers": "Telco_customer_churn.xlsx",
    "services": "Telco_customer_churn_services.xlsx",
    "status": "Telco_customer_churn_status.xlsx",
}

# Source columns after normalisation. The lists are explicit so a silently
# renamed or missing source column fails the pipeline instead of loading a
# partially wrong table.
RAW_COLUMNS = {
    "customers": [
        "customer_id", "source_count", "country", "state", "city", "zip_code",
        "lat_long", "latitude", "longitude", "gender", "senior_citizen",
        "partner", "dependents", "tenure_months", "phone_service",
        "multiple_lines", "internet_service", "online_security",
        "online_backup", "device_protection", "tech_support", "streaming_tv",
        "streaming_movies", "contract", "paperless_billing", "payment_method",
        "monthly_charges", "total_charges", "churn_label", "churn_value",
        "churn_score", "cltv", "churn_reason",
    ],
    "services": [
        "service_id", "customer_id", "source_count", "quarter",
        "referred_a_friend", "number_of_referrals", "tenure_in_months",
        "offer", "phone_service", "avg_monthly_long_distance_charges",
        "multiple_lines", "internet_service", "internet_type",
        "avg_monthly_gb_download", "online_security", "online_backup",
        "device_protection_plan", "premium_tech_support", "streaming_tv",
        "streaming_movies", "streaming_music", "unlimited_data", "contract",
        "paperless_billing", "payment_method", "monthly_charge",
        "total_charges", "total_refunds", "total_extra_data_charges",
        "total_long_distance_charges", "total_revenue",
    ],
    "status": [
        "status_id", "customer_id", "source_count", "quarter",
        "satisfaction_score", "customer_status", "churn_label", "churn_value",
        "churn_score", "cltv", "churn_category", "churn_reason",
    ],
}

CONTRACT_TYPES = [
    (1, "Month-to-month"),
    (2, "One year"),
    (3, "Two year"),
]

PAYMENT_METHODS = [
    (1, "Electronic check"),
    (2, "Mailed check"),
    (3, "Bank transfer (automatic)"),
    (4, "Credit card (automatic)"),
]

CONTRACT_NAME_TO_ID = {name.lower(): cid for cid, name in CONTRACT_TYPES}
PAYMENT_NAME_TO_ID = {name.lower(): pid for pid, name in PAYMENT_METHODS}

# Prices are OLS estimates from notebooks/customers/02_pricing_regression.ipynb.
PRODUCT_CATALOG = [
    ("PROD_PHONE", "Phone Service", "Base", "Voice", 20.90, True),
    ("PROD_MULTI_LINE", "Multiple Lines", "Add-on", "Voice", 5.27, True),
    ("PROD_INTERNET_DSL", "Internet DSL", "Base", "Internet", 25.62, True),
    ("PROD_INTERNET_CABLE", "Internet Cable", "Base", "Internet", 27.50, True),
    ("PROD_INTERNET_FIBER", "Internet Fiber", "Base", "Internet", 50.02, True),
    ("PROD_ONLINE_SECURITY", "Online Security", "Add-on", "Security", 4.63, True),
    ("PROD_ONLINE_BACKUP", "Online Backup", "Add-on", "Security", 4.89, True),
    ("PROD_DEVICE_PROTECTION", "Device Protection", "Add-on", "Protection", 4.98, True),
    ("PROD_TECH_SUPPORT", "Premium Tech Support", "Add-on", "Support", 4.63, True),
    ("PROD_STREAMING_TV", "Streaming TV", "Add-on", "Entertainment", 10.19, True),
    ("PROD_STREAMING_MOVIES", "Streaming Movies", "Add-on", "Entertainment", 10.46, True),
    ("PROD_STREAMING_MUSIC", "Streaming Music", "Add-on", "Entertainment", 0.00, True),
]

PRODUCT_PRICE = {product_id: price for product_id, _n, _t, _c, price, _a in PRODUCT_CATALOG}

SERVICE_INSTANCE_CODES = {
    "PROD_PHONE": "PHONE",
    "PROD_MULTI_LINE": "MLINE",
    "PROD_INTERNET_DSL": "DSL",
    "PROD_INTERNET_CABLE": "CABLE",
    "PROD_INTERNET_FIBER": "FIBER",
    "PROD_ONLINE_SECURITY": "SEC",
    "PROD_ONLINE_BACKUP": "BACKUP",
    "PROD_DEVICE_PROTECTION": "DEVP",
    "PROD_TECH_SUPPORT": "TECH",
    "PROD_STREAMING_TV": "TV",
    "PROD_STREAMING_MOVIES": "MOV",
    "PROD_STREAMING_MUSIC": "MUSIC",
}

FEATURE_SCHEMA_VERSION = "v2"

# Candidate model inputs stored in analytics.customer_churn_features and in the
# train/validation/test Parquet files. All candidates are kept after the split
# so train-only EDA (notebooks/customers/03_ml_eda.ipynb) stays reproducible.
# Target, ids, versions and timestamps are not included.
MODEL_FEATURE_COLUMNS = [
    "gender", "senior_citizen", "partner", "dependents",
    "tenure_months", "contract_type", "paperless_billing", "payment_method",
    "internet_service_type", "unlimited_data",
    "monthly_charge", "total_charges", "total_refunds",
    "total_extra_data_charges", "total_long_dist_charges", "total_revenue",
    "avg_mothly_long_dist", "avg_monthly_GB", "referrals",
    "has_phone_service", "has_multiple_lines", "has_internet",
    "has_online_security", "has_online_backup", "has_device_protection",
    "has_tech_support", "has_streaming_tv", "has_streaming_movies",
    "has_streaming_music",
]

# Final model inputs (27 of the 29 candidates). total_revenue and
# avg_mothly_long_dist stay in the feature table and splits for EDA
# reproducibility, but are excluded from training, model_versions.feature_list
# and the feature hash.
FEATURE_COLUMNS_AFTER_EDA = [
    "gender", "senior_citizen", "partner", "dependents",
    "tenure_months", "contract_type", "paperless_billing", "payment_method",
    "internet_service_type", "unlimited_data",
    "monthly_charge", "total_charges", "total_refunds",
    "total_extra_data_charges", "total_long_dist_charges",
    "avg_monthly_GB", "referrals",
    "has_phone_service", "has_multiple_lines", "has_internet",
    "has_online_security", "has_online_backup", "has_device_protection",
    "has_tech_support", "has_streaming_tv", "has_streaming_movies",
    "has_streaming_music",
]

FEATURE_TABLE_COLUMNS = [
    "customer_id", *MODEL_FEATURE_COLUMNS,
    "target_churn", "feature_schema_version", "feature_hash", "updated_at",
]
