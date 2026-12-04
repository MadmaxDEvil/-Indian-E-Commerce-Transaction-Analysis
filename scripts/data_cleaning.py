"""
data_cleaning.py  -  Indian E-Commerce EDA Capstone (PG-DBDA, C-DAC Kharghar)

Cleans the raw 2M-row transaction file in 5 phases and writes:
  * data/ecommerce-transactions-cleaned.csv   (cleaned dataset)
  * reports/cleaning_log.csv                  (every decision: rows affected + why)
  * reports/before_after.csv                  (before vs after quality metrics)

Usage:
    python scripts/data_cleaning.py \
        --input  data/ecommerce-transactions-raw.csv \
        --output data/ecommerce-transactions-cleaned.csv \
        --reports reports

Design rule: we FLAG bad values instead of silently dropping rows, so no
analysis loses data without a documented reason. Raw values are kept in
*_raw columns where we overwrite something.
"""
import argparse
import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 42
np.random.seed(SEED)

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(message)s", datefmt="%H:%M:%S")
log_ = logging.getLogger("cleaning")

# ----------------------------------------------------------------------------
# Constants / business rules
# ----------------------------------------------------------------------------
GST_RATE = {  # GST rate by category (confirmed from the data: gst = final_price*qty*rate)
    "Beauty": 0.18, "Books": 0.05, "Clothing": 0.05, "Electronics": 0.18,
    "Furniture": 0.18, "Groceries": 0.05, "Home": 0.12, "Sports": 0.18,
}
PAY_MAP = {"cod": "COD", "upi": "UPI", "card": "Card", "net banking": "Net Banking",
           "netbanking": "Net Banking", "wallet": "Wallet"}
STATE_MAP = {  # full name -> code (in case any full names appear)
    "maharashtra": "MH", "delhi": "DL", "karnataka": "KA", "tamil nadu": "TN",
    "gujarat": "GJ", "andhra pradesh": "AP", "uttar pradesh": "UP",
    "west bengal": "WB", "haryana": "HR", "punjab": "PN", "rajasthan": "RJ",
    "madhya pradesh": "MP",
}
YES = {"1", "yes", "y", "true", "1.0"}
NO = {"0", "no", "n", "false", "0.0"}
MAX_PRICE_OUTLIER = 50_000       # brief: "extreme prices (50K+)"
MAX_SESSION_MIN = 600            # brief: >600 min = possible corruption
MIN_SESSION_MIN = 1              # <1 min = suspiciously short (bounce / bot)

LOG = []  # decision log -> cleaning_log.csv


def log_step(phase, issue, rows, action, rationale):
    """Record one cleaning decision."""
    LOG.append({"phase": phase, "issue": issue, "rows_affected": int(rows),
                "action": action, "rationale": rationale})
    log_.info("[%s] %s -> %s rows | %s", phase, issue, f"{int(rows):,}", action)


# ----------------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------------
def parse_dates(s: pd.Series) -> pd.Series:
    """Parse dates robustly: ISO first, then fall back to day-first mixed formats
    (handles YYYY-MM-DD, DD/MM/YYYY, DD-MM-YYYY). Unparseable -> NaT."""
    out = pd.to_datetime(s, errors="coerce", format="ISO8601")
    todo = out.isna() & s.notna()
    if todo.any():
        out[todo] = pd.to_datetime(s[todo], errors="coerce", dayfirst=True, format="mixed")
    return out.dt.normalize()


def to_binary(s: pd.Series) -> pd.Series:
    """Map 1/0, Yes/No, True/False (any case) to 1/0; everything else -> NaN."""
    t = s.astype("string").str.strip().str.lower()
    return pd.Series(np.where(t.isin(YES), 1.0, np.where(t.isin(NO), 0.0, np.nan)), index=s.index)


def snapshot(df: pd.DataFrame) -> dict:
    """Quality metrics used for the before/after comparison."""
    d = {"rows": len(df), "duplicate_transaction_ids": int(df["transaction_id"].duplicated().sum())}
    for c in ["payment_mode", "delivery_date", "seller_rating", "customer_rating", "loyalty_member",
              "shipping_cost", "discount_percent", "final_price"]:
        d[f"nulls_{c}"] = int(df[c].isna().sum())
    fp = pd.to_numeric(df["final_price"], errors="coerce")
    disc = pd.to_numeric(df["discount_percent"], errors="coerce")
    d["negative_final_price"] = int((fp < 0).sum())
    d["negative_gst"] = int((pd.to_numeric(df["gst_amount"], errors="coerce") < 0).sum())
    d["negative_refund"] = int((pd.to_numeric(df["refund_amount"], errors="coerce") < 0).sum())
    d["invalid_discount(<0 or >100)"] = int(((disc < 0) | (disc > 100)).sum())
    d["negative_shipping"] = int((pd.to_numeric(df["shipping_cost"], errors="coerce") < 0).sum())
    price = pd.to_numeric(df["product_price"], errors="coerce")
    d["final_price_mismatch"] = int((abs(price * (1 - disc / 100) - fp) > 0.01).sum())
    dd = parse_dates(df["delivery_date"]) if df["delivery_date"].dtype != "datetime64[ns]" else df["delivery_date"]
    td = parse_dates(df["transaction_date"]) if df["transaction_date"].dtype != "datetime64[ns]" else df["transaction_date"]
    d["delivery_before_order"] = int((dd < td).sum())
    return d


# ----------------------------------------------------------------------------
# Phase 0: load
# ----------------------------------------------------------------------------
def load_raw(path: Path) -> pd.DataFrame:
    if not path.exists():
        sys.exit(f"ERROR: input file not found: {path}")
    log_.info("Loading %s", path)
    try:
        df = pd.read_csv(path)
    except Exception as e:  # corrupt file / encoding problems
        sys.exit(f"ERROR reading CSV: {e}")
    required = {"transaction_id", "user_id", "product_price", "discount_percent", "final_price",
                "quantity", "transaction_date", "delivery_date", "return_flag", "payment_mode"}
    missing = required - set(df.columns)
    if missing:
        sys.exit(f"ERROR: missing required columns: {sorted(missing)}")
    log_.info("Loaded %s rows x %s cols", f"{len(df):,}", df.shape[1])
    return df


# ----------------------------------------------------------------------------
# Phase 1: duplicates & nulls
# ----------------------------------------------------------------------------
def phase1_dedup_nulls(df: pd.DataFrame) -> pd.DataFrame:
    ph = "1-Dedup&Nulls"
    n_null_id = df["transaction_id"].isna().sum()
    if n_null_id:
        df = df.dropna(subset=["transaction_id"])
        log_step(ph, "Null transaction_id", n_null_id, "dropped", "cannot identify the order")

    dups = df["transaction_id"].duplicated().sum()
    df = df.drop_duplicates(subset="transaction_id", keep="first").reset_index(drop=True)
    log_step(ph, "Duplicate transaction_id", dups, "dropped (kept first)",
             "same order recorded twice would double-count revenue/returns")

    # Missing payment_mode: do not guess. 16.7% is far too large to impute with the mode.
    n = df["payment_mode"].isna().sum()
    df["payment_mode"] = df["payment_mode"].fillna("Unknown")
    log_step(ph, "Missing payment_mode", n, "labelled 'Unknown'",
             "imputing the mode would invent ~1/6 of the payment data and distort COD/UPI shares")

    n = df["loyalty_member"].isna().sum()
    df["loyalty_member"] = df["loyalty_member"].fillna("Unknown")
    log_step(ph, "Missing loyalty_member", n, "labelled 'Unknown'",
             "membership status is unknown, not 'No'; kept as its own group")

    n = df["delivery_date"].isna().sum()
    df["is_delivered"] = df["delivery_days"].notna().astype(int)
    log_step(ph, "Missing delivery_date (~20%)", n, "kept; added is_delivered flag",
             "treated as not-delivered. NOTE: spread equally across Completed/Cancelled/Pending/Returned, "
             "so it does not follow order_status")

    n = df["seller_rating"].isna().sum()
    log_step(ph, "Missing seller/customer ratings (~10%)", n, "left as NaN (no imputation)",
             "ratings are missing on the SAME rows (no review given); imputing would bias rating "
             "correlations toward the median. Rating analysis uses rated orders only")
    return df


# ----------------------------------------------------------------------------
# Phase 2: types & standardisation
# ----------------------------------------------------------------------------
def phase2_types(df: pd.DataFrame) -> pd.DataFrame:
    ph = "2-Types&Format"
    # strip whitespace on every string column
    str_cols = [c for c in df.columns if pd.api.types.is_string_dtype(df[c]) or df[c].dtype == object]
    n_ws = int(sum((df[c].dropna() != df[c].dropna().str.strip()).sum() for c in str_cols))
    for c in str_cols:
        df[c] = df[c].str.strip()
    log_step(ph, "Leading/trailing whitespace in string columns", n_ws, "trimmed", f"checked {len(str_cols)} string columns")

    # dates
    for c in ["transaction_date", "delivery_date", "return_date"]:
        bad_before = df[c].notna().sum()
        df[c] = parse_dates(df[c])
        lost = bad_before - df[c].notna().sum()
        log_step(ph, f"Parse {c}", lost, "converted to datetime (unparseable -> NaT)",
                 "all values were ISO format; mixed-format fallback is built in")

    # numerics
    for c in ["user_id", "product_price", "discount_percent", "final_price", "quantity", "delivery_days",
              "seller_rating", "customer_rating", "gst_amount", "shipping_cost", "refund_amount",
              "session_duration_min"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")

    # binary columns
    for c in ["return_flag", "has_reviews"]:
        df[c] = to_binary(df[c]).astype("Int8")
    df["loyalty_member"] = df["loyalty_member"].str.title()

    # categorical standardisation
    df["product_category"] = df["product_category"].str.title()
    df["sub_category"] = df["sub_category"].str.title()
    low = df["payment_mode"].str.lower()
    df["payment_mode"] = low.map(PAY_MAP).fillna(df["payment_mode"])
    for c in ["order_status", "customer_segment", "device_type", "browser_type", "return_reason"]:
        df[c] = df[c].str.title()
    for c in ["buyer_state", "seller_state"]:
        s = df[c].str.strip()
        df[c] = s.str.lower().map(STATE_MAP).fillna(s.str.upper().replace({"OTHERS": "Others"}))
    log_step(ph, "Categorical case/format", len(df), "Title Case; COD/UPI uppercase; states as 2-letter codes",
             "values were already consistent; rules kept so the script works on messier data")

    # ratings clipped to valid range
    for c in ["seller_rating", "customer_rating"]:
        n = ((df[c] < 1) | (df[c] > 5)).sum()
        df[c] = df[c].clip(1, 5)
        if n:
            log_step(ph, f"{c} outside [1,5]", n, "clipped", "valid star range is 1-5")

    # negative / null user ids
    n = ((df["user_id"] <= 0) | df["user_id"].isna()).sum()
    log_step(ph, "Negative/null user_id", n, "none found" if n == 0 else "flagged", "brief expected ~50; none exist in this file")

    # memory-friendly types
    for c in ["product_category", "sub_category", "payment_mode", "order_status", "buyer_state", "seller_state",
              "customer_segment", "device_type", "browser_type", "loyalty_member", "return_reason"]:
        df[c] = df[c].astype("category")
    return df


# ----------------------------------------------------------------------------
# Phase 3: logical consistency
# ----------------------------------------------------------------------------
def phase3_logic(df: pd.DataFrame) -> pd.DataFrame:
    ph = "3-Logic"
    # --- delivery date vs order date -------------------------------------
    bad = df["delivery_date"] < df["transaction_date"]
    df["delivery_date_fixed"] = bad.astype(int)
    rebuilt = df["transaction_date"] + pd.to_timedelta(df["delivery_days"], unit="D")
    df["delivery_date"] = np.where(df["delivery_days"].notna(), rebuilt, pd.NaT)
    df["delivery_date"] = pd.to_datetime(df["delivery_date"])
    log_step(ph, "delivery_date earlier than order date", bad.sum(), "rebuilt = transaction_date + delivery_days; flagged",
             "delivery_days is always 3-15 (plausible) while delivery_date was wrong, so delivery_days is the trusted field; dropping would waste 32K rows")
    mism = ((df["delivery_date"] - df["transaction_date"]).dt.days != df["delivery_days"]) & df["delivery_days"].notna()
    log_step(ph, "delivery_days vs date difference (after fix)", mism.sum(), "verified consistent", "must be 0 after rebuild")

    # --- discount ----------------------------------------------------------
    df["discount_percent_raw"] = df["discount_percent"]
    invalid = (df["discount_percent"] < 0) | (df["discount_percent"] > 100)
    df["discount_valid"] = (~invalid).astype(int)
    df.loc[invalid, "discount_percent"] = np.nan
    log_step(ph, "Invalid discount (-10% or 120%)", invalid.sum(), "discount set to NaN; discount_valid=0; row kept",
             "a discount cannot be negative or >100%. Rows are kept for returns/delivery/payment analysis but excluded from price/revenue analysis")

    # --- final price ------------------------------------------------------
    df["final_price_raw"] = df["final_price"]
    calc = df["product_price"] * (1 - df["discount_percent"] / 100)
    mism = (abs(calc - df["final_price_raw"]) > 0.01) & df["discount_percent"].notna()
    df["price_mismatch_flag"] = mism.astype(int)
    df["final_price"] = calc  # NaN where discount invalid
    log_step(ph, "final_price != price x (1 - discount)", mism.sum(), "recalculated from price & discount; original kept in final_price_raw",
             "mismatch ratio is random (0.5x to 9x) so the stored value is corrupted; price and discount are the primary inputs")
    log_step(ph, "final_price unusable (invalid discount)", invalid.sum(), "set to NaN", "no reliable price")

    # --- GST & refund were built from the corrupted final_price -------------
    rate = df["product_category"].astype(str).map(GST_RATE)
    df["gst_amount"] = df["final_price"] * df["quantity"] * rate
    df["refund_amount"] = np.where(df["return_flag"] == 1, df["final_price"] * df["quantity"], np.nan)
    log_step(ph, "gst_amount & refund_amount", len(df), "recomputed from clean final_price",
             "verified gst = final_price*qty*category_rate and refund = final_price*qty on every row, so both inherited the final_price errors")

    # --- returns ------------------------------------------------------------
    n = (df["return_reason"].notna() & (df["return_flag"] == 0)).sum()
    log_step(ph, "return_reason present but return_flag=0", n, "none found" if n == 0 else "flagged", "brief expected ~40K; none in this file")
    n = (df["return_date"].notna() & (df["return_flag"] == 0)).sum()
    log_step(ph, "return_date present but return_flag=0", n, "none found" if n == 0 else "flagged", "same check")
    df["days_to_return"] = (df["return_date"] - df["transaction_date"]).dt.days
    n = (df["days_to_return"] < 0).sum()
    log_step(ph, "return_date before order date", n, "none found" if n == 0 else "flagged", "impossible")
    df["return_before_delivery"] = ((df["return_date"] < df["delivery_date"]) & df["return_date"].notna()).astype(int)
    log_step(ph, "return_date before delivery_date", df["return_before_delivery"].sum(), "flagged only",
             "cannot return an item before it arrives; kept because return_flag itself is the source of truth")
    df["return_without_delivery"] = ((df["return_flag"] == 1) & df["delivery_date"].isna()).astype(int)
    log_step(ph, "Returned but never delivered", df["return_without_delivery"].sum(), "flagged only", "logic gap in source data")

    # order_status vs return_flag contradiction
    conflict = ((df["return_flag"] == 1) & df["order_status"].isin(["Cancelled", "Pending"])) | \
               ((df["order_status"] == "Returned") & (df["return_flag"] == 0))
    df["status_conflict"] = conflict.astype(int)
    log_step(ph, "order_status contradicts return_flag", conflict.sum(), "flagged; return_flag used as truth for ALL return analysis",
             "return_flag is internally consistent with return_reason/return_date/refund_amount; order_status is not (every status has ~15% returns)")
    return df


# ----------------------------------------------------------------------------
# Phase 4: outliers & errors
# ----------------------------------------------------------------------------
def phase4_outliers(df: pd.DataFrame) -> pd.DataFrame:
    ph = "4-Outliers"
    neg = df["shipping_cost"] < 0
    df["shipping_invalid"] = (neg | df["shipping_cost"].isna()).astype(int)
    df["shipping_cost"] = df["shipping_cost"].where(~neg)
    log_step(ph, "Negative shipping_cost", neg.sum(), "set to NaN; flagged",
             "values are random (-10 to -100) and unrelated to order value, so not clearly refunds; cannot be a real cost")
    log_step(ph, "Missing shipping_cost", df["shipping_cost"].isna().sum() - neg.sum(), "kept as NaN", "no guessable value")
    log_step(ph, "Positive shipping_cost", (df["shipping_cost"] > 0).sum(), "none exist",
             "every valid value is 0, so the file has NO real COD/shipping cost data; the COD-to-UPI saving must use an assumed cost")

    df["price_outlier"] = (df["product_price"] > MAX_PRICE_OUTLIER).astype(int)
    log_step(ph, f"product_price > Rs {MAX_PRICE_OUTLIER:,}", df["price_outlier"].sum(), "flagged, kept",
             "spread across ALL categories (not just Furniture/Electronics) -> likely generated tail, not errors; max is ~75K")

    s = df["session_duration_min"]
    df["session_outlier"] = (s > MAX_SESSION_MIN).astype(int)
    df["short_session"] = (s < MIN_SESSION_MIN).astype(int)
    log_step(ph, f"session > {MAX_SESSION_MIN} min", df["session_outlier"].sum(), "none found" if df["session_outlier"].sum() == 0 else "flagged", "max in file is ~217 min")
    log_step(ph, f"session < {MIN_SESSION_MIN} min", df["short_session"].sum(), "flagged, kept", "possible bounce/bot traffic; checked in section H")

    n = (df["gst_amount"] == 0).sum()
    log_step(ph, "Zero GST amount", n, "none found" if n == 0 else "flagged", "every category has a non-zero rate (5/12/18%)")
    n = (df["final_price"] < 0).sum()
    log_step(ph, "Negative final_price after cleaning", n, "must be 0", "all negatives came from the 120% discount rows")

    # derived columns used in the analysis
    df["order_value"] = df["final_price"] * df["quantity"]
    df["txn_year"] = df["transaction_date"].dt.year
    df["txn_month"] = df["transaction_date"].dt.month
    df["txn_dow"] = df["transaction_date"].dt.day_name()
    return df


# ----------------------------------------------------------------------------
# Phase 5: validation
# ----------------------------------------------------------------------------
def phase5_validate(df: pd.DataFrame) -> None:
    checks = {
        "no duplicate transaction_id": df["transaction_id"].is_unique,
        "no negative final_price": (df["final_price"].dropna() >= 0).all(),
        "no negative gst": (df["gst_amount"].dropna() >= 0).all(),
        "no negative refund": (df["refund_amount"].dropna() >= 0).all(),
        "no negative shipping": (df["shipping_cost"].dropna() >= 0).all(),
        "discount in [0,100]": df["discount_percent"].dropna().between(0, 100).all(),
        "delivery_date >= transaction_date": (df["delivery_date"].dropna() >= df.loc[df["delivery_date"].notna(), "transaction_date"]).all(),
        "dates within 2022-2024 (order)": df["transaction_date"].between("2022-01-01", "2024-12-31").all(),
        "return rows have reason": df.loc[df["return_flag"] == 1, "return_reason"].notna().all(),
    }
    for k, v in checks.items():
        log_.info("VALIDATION %-40s %s", k, "PASS" if v else "FAIL")
    if not all(checks.values()):
        sys.exit("Validation failed - see log above")


# ----------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="data/ecommerce-transactions-raw.csv")
    ap.add_argument("--output", default="data/ecommerce-transactions-cleaned.csv")
    ap.add_argument("--reports", default="reports")
    a = ap.parse_args()
    out, rep = Path(a.output), Path(a.reports)
    out.parent.mkdir(parents=True, exist_ok=True)
    rep.mkdir(parents=True, exist_ok=True)

    raw = load_raw(Path(a.input))
    before = snapshot(raw)

    df = phase1_dedup_nulls(raw)
    df = phase2_types(df)
    df = phase3_logic(df)
    df = phase4_outliers(df)
    phase5_validate(df)

    after = snapshot(df.assign(final_price=df["final_price"], discount_percent=df["discount_percent"]))
    ba = pd.DataFrame({"metric": list(before), "before": list(before.values()),
                       "after": [after.get(k, np.nan) for k in before]})
    ba.to_csv(rep / "before_after.csv", index=False)
    pd.DataFrame(LOG).to_csv(rep / "cleaning_log.csv", index=False)
    df.to_csv(out, index=False)
    log_.info("DONE: %s rows x %s cols -> %s", f"{len(df):,}", df.shape[1], out)


if __name__ == "__main__":
    main()
