# -*- coding: utf-8 -*-
"""
Process manually downloaded SimFin CSV files.
Run this AFTER you've downloaded the files from https://simfin.com/data/bulk
"""

import pandas as pd
from pathlib import Path
import glob
import zipfile

SIMFIN_DIR = Path(r"D:\code\SEC_Fundamentals\simfin")
OUTPUT_DIR = Path(r"D:\code\SEC_Fundamentals\simfin_data")
OUTPUT_DIR.mkdir(exist_ok=True)

print("="*70)
print("Processing SimFin Manual Downloads")
print("="*70)
print()

# Extract ZIP files first
zip_files = list(SIMFIN_DIR.glob("*.zip"))
if zip_files:
    print(f"Found {len(zip_files)} ZIP files. Extracting...")
    for zip_file in zip_files:
        print(f"  Extracting {zip_file.name}...")
        try:
            with zipfile.ZipFile(zip_file, 'r') as z:
                z.extractall(OUTPUT_DIR)
                print(f"    Extracted {len(z.namelist())} files")
        except Exception as e:
            print(f"    ERROR: {e}")
    print()

# Find CSV files (either directly downloaded or extracted from ZIPs)
csv_files = list(OUTPUT_DIR.glob("*.csv"))
if not csv_files:
    csv_files = list(SIMFIN_DIR.glob("*.csv"))

if not csv_files:
    print("ERROR: No CSV files found in simfin_data/")
    print()
    print("Please download files from: https://simfin.com/data/bulk")
    print()
    print("Download these 3 files:")
    print("  1. US Income Statements (Quarterly)")
    print("  2. US Balance Sheets (Quarterly)")
    print("  3. US Cash Flow Statements (Quarterly)")
    print()
    print(f"Save them to: {SIMFIN_DIR}")
    exit()

print(f"Found {len(csv_files)} CSV files:")
for f in csv_files:
    print(f"  - {f.name}")
print()

# Process each file
statements = {}

for csv_file in csv_files:
    filename = csv_file.name.lower()

    # Determine statement type from filename
    if 'income' in filename or 'pl' in filename:
        stmt_type = 'income_statement'
    elif 'balance' in filename or 'bs' in filename:
        stmt_type = 'balance_sheet'
    elif 'cash' in filename or 'cf' in filename:
        stmt_type = 'cashflow_statement'
    else:
        print(f"Skipping unknown file: {csv_file.name}")
        continue

    print(f"Processing {stmt_type}...")

    try:
        # SimFin CSVs use semicolon delimiter
        df = pd.read_csv(csv_file, delimiter=';')

        print(f"  Loaded {len(df):,} rows")
        print(f"  Tickers: {df['Ticker'].nunique():,}")
        print(f"  Columns: {len(df.columns)}")

        # Standardize column names
        df = df.rename(columns={
            'Ticker': 'ticker',
            'Publish Date': 'filing_date',
            'Report Date': 'period_end_date'
        })

        # Convert dates
        df['filing_date'] = pd.to_datetime(df['filing_date'])
        if 'period_end_date' in df.columns:
            df['period_end_date'] = pd.to_datetime(df['period_end_date'])

        statements[stmt_type] = df

        # Save processed version
        output_file = OUTPUT_DIR / f"simfin_{stmt_type}_processed.csv"
        df.to_csv(output_file, index=False)
        print(f"  Saved to: {output_file.name}")

    except Exception as e:
        print(f"  ERROR: {e}")

    print()

if statements:
    print("="*70)
    print("Creating unified dataframe...")
    print("="*70)
    print()

    # Start with income statement (most complete)
    if 'income_statement' in statements:
        unified = statements['income_statement'].copy()

        # Merge balance sheet
        if 'balance_sheet' in statements:
            bs = statements['balance_sheet']
            unified = pd.merge(
                unified, bs,
                on=['ticker', 'filing_date'],
                how='left',
                suffixes=('_is', '_bs')
            )
            print(f"Merged balance sheet: {len(unified):,} rows")

        # Merge cash flow
        if 'cashflow_statement' in statements:
            cf = statements['cashflow_statement']
            unified = pd.merge(
                unified, cf,
                on=['ticker', 'filing_date'],
                how='left',
                suffixes=('', '_cs')
            )
            print(f"Merged cash flow: {len(unified):,} rows")

        # Save unified
        unified_file = OUTPUT_DIR / "simfin_unified_quarterly.csv"
        unified.to_csv(unified_file, index=False)

        print()
        print(f"UNIFIED DATA SAVED: {unified_file}")
        print(f"  Rows: {len(unified):,}")
        print(f"  Tickers: {unified['ticker'].nunique():,}")
        print(f"  Date range: {unified['filing_date'].min()} to {unified['filing_date'].max()}")
        print()
        print("="*70)
        print("SUCCESS! Now run: benchmark_comparison.py")
        print("="*70)

    else:
        print("ERROR: No income statement found")
else:
    print("ERROR: No statements processed")
