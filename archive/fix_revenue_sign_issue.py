# -*- coding: utf-8 -*-
"""
Fix the revenue sign issue in raw extracted data.

The edgar library extracted the correct XBRL tag but with inverted sign
(negative instead of positive) for many companies after ~2012.

This script:
1. Scans all ticker folders for negative revenue in IS.csv
2. Flips negative revenue to positive
3. Saves corrected version
"""

import pandas as pd
import numpy as np
from pathlib import Path
import os

BASE_DIR = Path(r"D:\code\SEC_Fundamentals")

print("Scanning for tickers with revenue sign issues...")
print("="*80)

# Get all ticker directories
ticker_dirs = [d for d in BASE_DIR.iterdir() if d.is_dir() and len(d.name) <= 5]

print(f"Found {len(ticker_dirs)} ticker directories")

fixed_tickers = []
skipped_tickers = []
error_tickers = []

for ticker_dir in ticker_dirs:
    ticker = ticker_dir.name
    is_file = ticker_dir / "IS.csv"

    if not is_file.exists():
        skipped_tickers.append(ticker)
        continue

    try:
        # Read income statement
        df = pd.read_csv(is_file)

        if 'Revenue' not in df.columns:
            skipped_tickers.append(ticker)
            continue

        # Check if revenue has negative values
        df['Revenue'] = pd.to_numeric(df['Revenue'], errors='coerce')
        negative_count = (df['Revenue'] < 0).sum()
        total_count = df['Revenue'].notna().sum()

        if negative_count == 0:
            # No issue - skip
            continue

        if negative_count > 0 and total_count > 0:
            # Has negative revenue - fix it
            print(f"\n{ticker}: {negative_count}/{total_count} negative revenue values")

            # Flip negative to positive
            df.loc[df['Revenue'] < 0, 'Revenue'] = -df.loc[df['Revenue'] < 0, 'Revenue']

            # Save corrected version
            df.to_csv(is_file, index=False)

            fixed_tickers.append(ticker)

            # Show sample
            print(f"  Sample corrected values (last 3):")
            for _, row in df[['filing_date', 'form', 'Revenue']].tail(3).iterrows():
                rev = row['Revenue'] / 1e9 if pd.notna(row['Revenue']) else np.nan
                print(f"    {row['filing_date']:<15} {row['form']:<8} ${rev:>10.2f}B")

    except Exception as e:
        error_tickers.append((ticker, str(e)))
        continue

    # Progress update
    if (len(fixed_tickers) + len(skipped_tickers)) % 100 == 0:
        print(f"\nProcessed {len(fixed_tickers) + len(skipped_tickers)} tickers...")

print("\n" + "="*80)
print("SUMMARY")
print("="*80)
print(f"Total tickers scanned: {len(ticker_dirs)}")
print(f"Tickers with negative revenue (FIXED): {len(fixed_tickers)}")
print(f"Tickers skipped (no issue or no data): {len(skipped_tickers)}")
print(f"Tickers with errors: {len(error_tickers)}")

if len(fixed_tickers) > 0:
    print(f"\nFixed tickers: {', '.join(sorted(fixed_tickers)[:50])}...")

if len(error_tickers) > 0:
    print(f"\nErrors:")
    for ticker, error in error_tickers[:10]:
        print(f"  {ticker}: {error}")

print("\n" + "="*80)
print("Next steps:")
print("  1. Re-run your data consolidation/processing scripts")
print("  2. This will create new summary_statement files with correct revenue")
print("  3. Re-run Q4 fix on the corrected data")
print("="*80)
