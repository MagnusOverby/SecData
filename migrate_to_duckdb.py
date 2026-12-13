# -*- coding: utf-8 -*-
"""
Migrate all raw per-filing CSVs into a single DuckDB database.
Normalizes the wide CSV format (one column per period date) into a long table.

Usage:
    python migrate_to_duckdb.py              # full migration
    python migrate_to_duckdb.py --resume     # skip tickers already in DB
    python migrate_to_duckdb.py --test 10    # only first 10 tickers

Output: sec_fundamentals.duckdb (~200-500MB)

Schema:
    raw_filings(
        ticker, filing_date, form, statement_type,
        concept, label, standard_concept, period_date, value,
        level, abstract, dimension, is_breakdown,
        balance, weight, preferred_sign, parent_concept
    )
"""

import os
import sys
import time
import argparse
import duckdb
import pandas as pd
from datetime import datetime

# Folder with the per-ticker CSVs. Override with SEC_FUNDAMENTALS_DIR (as the other scripts do).
BASE_DIR = os.environ.get("SEC_FUNDAMENTALS_DIR", r"D:\code\SEC_Fundamentals")
DB_PATH = os.path.join(BASE_DIR, "sec_fundamentals.duckdb")


def get_tickers_with_data():
    """Find all ticker dirs that have new-format IS_/BS_/CF_ CSVs."""
    tickers = []
    for d in sorted(os.listdir(BASE_DIR)):
        dp = os.path.join(BASE_DIR, d)
        if os.path.isdir(dp) and (d.isupper() or "-" in d) and not d.startswith("."):
            has_data = any(
                f.startswith(("IS_", "BS_", "CF_")) and f.endswith(".csv")
                for f in os.listdir(dp)
            )
            if has_data:
                tickers.append(d)
    return tickers


def parse_filename(fname):
    """Extract statement_type, filing_date, form from filename like IS_2024-11-01_10-K.csv"""
    base = fname.replace(".csv", "")
    parts = base.split("_", 2)  # ['IS', '2024-11-01', '10-K']
    if len(parts) < 3:
        return None, None, None
    return parts[0], parts[1], parts[2]


# Metadata columns to keep (non-date columns)
META_COLS = [
    "concept", "label", "standard_concept", "level", "abstract",
    "dimension", "is_breakdown", "balance", "weight", "preferred_sign",
    "parent_concept",
]


def read_and_normalize(fpath, ticker, stmt_type, filing_date, form):
    """
    Read one raw filing CSV and normalize from wide to long format.
    Wide: rows=line items, date columns=period values
    Long: one row per (line item, period_date) with a 'value' column
    """
    try:
        df = pd.read_csv(fpath, low_memory=False)
    except Exception:
        return None

    if df.empty or "label" not in df.columns:
        return None

    # Identify date columns (YYYY-MM-DD format)
    date_cols = [
        c for c in df.columns
        if isinstance(c, str) and len(c) == 10 and c[4] == "-" and c[7] == "-"
    ]
    if not date_cols:
        return None

    # Keep only metadata columns that exist
    meta = [c for c in META_COLS if c in df.columns]

    # Melt: wide → long
    long = df.melt(
        id_vars=meta,
        value_vars=date_cols,
        var_name="period_date",
        value_name="value",
    )

    # Drop rows with no value
    long = long.dropna(subset=["value"])
    if long.empty:
        return None

    # Add filing-level identifiers
    long.insert(0, "ticker", ticker)
    long.insert(1, "filing_date", filing_date)
    long.insert(2, "form", form)
    long.insert(3, "statement_type", stmt_type)

    return long


def create_schema(con):
    """Create the raw_filings table if it doesn't exist."""
    con.execute("""
        CREATE TABLE IF NOT EXISTS raw_filings (
            ticker              VARCHAR,
            filing_date         VARCHAR,
            form                VARCHAR,
            statement_type      VARCHAR,
            concept             VARCHAR,
            label               VARCHAR,
            standard_concept    VARCHAR,
            period_date         VARCHAR,
            value               DOUBLE,
            level               INTEGER,
            abstract            VARCHAR,
            dimension           VARCHAR,
            is_breakdown        VARCHAR,
            balance             VARCHAR,
            weight              DOUBLE,
            preferred_sign      DOUBLE,
            parent_concept      VARCHAR
        )
    """)


def migrate_ticker(con, ticker):
    """
    Read all filing CSVs for one ticker and (re)load them into DuckDB.

    Runs in one transaction: the ticker's existing rows are deleted and the
    CSVs inserted, or nothing changes. Rerunning the migration therefore
    replaces a ticker instead of duplicating it, and an interrupted run never
    leaves a half-loaded ticker for --resume to skip.
    """
    con.execute("BEGIN TRANSACTION")
    try:
        con.execute("DELETE FROM raw_filings WHERE ticker = ?", [ticker])
        rows_inserted = _insert_ticker_csvs(con, ticker)
        con.execute("COMMIT")
    except BaseException:
        con.execute("ROLLBACK")
        raise
    return rows_inserted


def _insert_ticker_csvs(con, ticker):
    """Insert every IS_/BS_/CF_ CSV of one ticker. Returns rows inserted."""
    ticker_dir = os.path.join(BASE_DIR, ticker)
    csvs = [
        f for f in os.listdir(ticker_dir)
        if f.startswith(("IS_", "BS_", "CF_")) and f.endswith(".csv")
    ]

    rows_inserted = 0
    for fname in csvs:
        stmt_type, filing_date, form = parse_filename(fname)
        if stmt_type is None:
            continue

        fpath = os.path.join(ticker_dir, fname)
        long_df = read_and_normalize(fpath, ticker, stmt_type, filing_date, form)
        if long_df is None:
            continue

        # Force numeric columns to numeric (some CSVs have dirty data)
        for ncol in ["value", "level", "weight", "preferred_sign"]:
            if ncol in long_df.columns:
                long_df[ncol] = pd.to_numeric(long_df[ncol], errors="coerce")

        # Reorder columns to match table schema exactly
        table_cols = [
            "ticker", "filing_date", "form", "statement_type",
            "concept", "label", "standard_concept", "period_date", "value",
            "level", "abstract", "dimension", "is_breakdown",
            "balance", "weight", "preferred_sign", "parent_concept",
        ]
        # Add any missing columns as NaN
        for col in table_cols:
            if col not in long_df.columns:
                long_df[col] = None
        long_df = long_df[table_cols]

        con.execute("INSERT INTO raw_filings SELECT * FROM long_df")
        rows_inserted += len(long_df)

    return rows_inserted


def main():
    parser = argparse.ArgumentParser(description="Migrate raw CSVs to DuckDB")
    parser.add_argument("--resume", action="store_true",
                        help="Skip tickers already in the database")
    parser.add_argument("--test", type=int, default=0,
                        help="Only process first N tickers")
    args = parser.parse_args()

    tickers = get_tickers_with_data()
    if args.test > 0:
        tickers = tickers[: args.test]
        print(f"TEST MODE: {len(tickers)} tickers")

    print(f"Starting migration at {datetime.now().strftime('%H:%M:%S')}")
    print(f"Tickers to process: {len(tickers)}")
    print(f"Database: {DB_PATH}")

    con = duckdb.connect(DB_PATH)
    create_schema(con)

    # If resuming, find which tickers are already in the DB
    if args.resume:
        existing = set(
            row[0] for row in con.execute(
                "SELECT DISTINCT ticker FROM raw_filings"
            ).fetchall()
        )
        before = len(tickers)
        tickers = [t for t in tickers if t not in existing]
        print(f"  Resume: {before - len(tickers)} already done, {len(tickers)} remaining")

    total = len(tickers)
    total_rows = 0
    errors = 0
    t0 = time.time()

    try:
        for i, ticker in enumerate(tickers, 1):
            try:
                rows = migrate_ticker(con, ticker)
                total_rows += rows
            except Exception as e:
                errors += 1
                print(f"  [{i}/{total}] {ticker}: ERROR {e}")
                continue

            if i % 50 == 0 or i == total or i <= 3:
                elapsed = time.time() - t0
                rate = i / elapsed * 3600 if elapsed > 0 else 0
                eta = (total - i) / (rate / 3600) if rate > 0 else 0
                print(
                    f"  [{i}/{total}] {ticker}: {rows} rows "
                    f"| total={total_rows:,} | {rate:.0f}/hr | ETA {eta:.0f}s | errors={errors}"
                )

    except KeyboardInterrupt:
        print(f"\n*** Interrupted at {i}/{total}. Data so far is committed. ***")
        print(f"  Rerun with --resume to continue.")

    con.close()

    elapsed = time.time() - t0
    print(f"\nDone in {elapsed:.1f}s")
    print(f"  Tickers: {total - errors}")
    print(f"  Total rows: {total_rows:,}")
    print(f"  Errors: {errors}")
    print(f"  Database: {DB_PATH}")

    # Print DB size
    size_mb = os.path.getsize(DB_PATH) / 1e6
    print(f"  Size: {size_mb:.1f} MB")


if __name__ == "__main__":
    main()
