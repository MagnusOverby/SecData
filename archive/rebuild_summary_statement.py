# -*- coding: utf-8 -*-
"""
Rebuild summary_statement from corrected raw ticker data.

This consolidates IS.csv, BS.csv, and CF.csv from each ticker folder
into a unified summary_statement file.
"""

import pandas as pd
import numpy as np
from pathlib import Path
import os

BASE_DIR = Path(r"D:\code\SEC_Fundamentals")

print("Rebuilding summary_statement from corrected raw data...")
print("="*80)

# Get all ticker directories
ticker_dirs = [d for d in BASE_DIR.iterdir() if d.is_dir() and len(d.name) <= 5]

print(f"Found {len(ticker_dirs)} ticker directories")

all_data = []
processed_tickers = 0
skipped_tickers = 0

for ticker_dir in ticker_dirs:
    ticker = ticker_dir.name

    # Read the three statement files
    is_file = ticker_dir / "IS.csv"
    bs_file = ticker_dir / "BS.csv"
    cf_file = ticker_dir / "CF.csv"

    # Skip if no files
    if not is_file.exists() and not bs_file.exists() and not cf_file.exists():
        skipped_tickers += 1
        continue

    try:
        # Read each statement
        df_is = pd.read_csv(is_file) if is_file.exists() else pd.DataFrame()
        df_bs = pd.read_csv(bs_file) if bs_file.exists() else pd.DataFrame()
        df_cf = pd.read_csv(cf_file) if cf_file.exists() else pd.DataFrame()

        # Add suffix to column names
        if not df_is.empty:
            df_is.columns = [c if c in ['filing_date', 'accession_no', 'form', 'ticker'] else f"{c}_is" for c in df_is.columns]
        if not df_bs.empty:
            df_bs.columns = [c if c in ['filing_date', 'accession_no', 'form', 'ticker'] else f"{c}_bs" for c in df_bs.columns]
        if not df_cf.empty:
            df_cf.columns = [c if c in ['filing_date', 'accession_no', 'form', 'ticker'] else f"{c}_cs" for c in df_cf.columns]

        # Merge on filing_date
        if not df_is.empty:
            df = df_is
            if not df_bs.empty:
                df = pd.merge(df, df_bs, on=['filing_date', 'accession_no', 'form'], how='outer', suffixes=('', '_bs_dup'))
            if not df_cf.empty:
                df = pd.merge(df, df_cf, on=['filing_date', 'accession_no', 'form'], how='outer', suffixes=('', '_cf_dup'))
        elif not df_bs.empty:
            df = df_bs
            if not df_cf.empty:
                df = pd.merge(df, df_cf, on=['filing_date', 'accession_no', 'form'], how='outer', suffixes=('', '_cf_dup'))
        elif not df_cf.empty:
            df = df_cf
        else:
            skipped_tickers += 1
            continue

        # Add ticker column if not present
        if 'ticker' not in df.columns:
            df['ticker'] = ticker

        # Clean up ticker column (remove _is, _bs, _cs suffixes if present)
        if 'ticker_is' in df.columns:
            df['ticker'] = df['ticker_is']
            df = df.drop(columns=['ticker_is'])
        if 'ticker_bs' in df.columns:
            if 'ticker' not in df.columns:
                df['ticker'] = df['ticker_bs']
            df = df.drop(columns=['ticker_bs'])
        if 'ticker_cs' in df.columns:
            if 'ticker' not in df.columns:
                df['ticker'] = df['ticker_cs']
            df = df.drop(columns=['ticker_cs'])

        all_data.append(df)
        processed_tickers += 1

        if processed_tickers % 100 == 0:
            print(f"  Processed {processed_tickers} tickers...")

    except Exception as e:
        print(f"  Error processing {ticker}: {e}")
        skipped_tickers += 1
        continue

print(f"\nCombining {len(all_data)} ticker dataframes...")

# Combine all
df_combined = pd.concat(all_data, ignore_index=True, sort=False)

print(f"\nCombined shape: {df_combined.shape}")
print(f"  Rows: {len(df_combined):,}")
print(f"  Columns: {len(df_combined.columns)}")

# Sort by ticker and filing_date
df_combined['filing_date'] = pd.to_datetime(df_combined['filing_date'])
df_combined = df_combined.sort_values(['ticker', 'filing_date'])

# Standardize column names (lowercase, remove special chars)
def clean_col_name(col):
    return col.lower().replace(' ', '').replace('(', '').replace(')', '').replace(',', '').replace('-', '')

# Rename common columns
rename_map = {
    'Revenue_is': 'totalrevenue_is',
    'Net Income_is': 'netincome_is',
    'Total Assets_bs': 'totalassets_bs',
    'Total Equity_bs': 'totalequity_bs',
    'Shareholders Equity_bs': 'totalequity_bs',
}

df_combined = df_combined.rename(columns=rename_map)

# Save
output_file = BASE_DIR / "summary_statement" / "summary_statement_REBUILT.csv"
output_file.parent.mkdir(exist_ok=True)
df_combined.to_csv(output_file, index=False)

print(f"\n{'='*80}")
print(f"Saved to: {output_file}")
print(f"{'='*80}")

# Verification
print(f"\nVerification:")
print(f"  Total rows: {len(df_combined):,}")
print(f"  Unique tickers: {df_combined['ticker'].nunique()}")
print(f"  Date range: {df_combined['filing_date'].min()} to {df_combined['filing_date'].max()}")

# Check Microsoft revenue
if 'MSFT' in df_combined['ticker'].values:
    msft = df_combined[df_combined['ticker'] == 'MSFT'].sort_values('filing_date').tail(5)
    print(f"\nMicrosoft - Last 5 filings:")
    print(f"{'Date':<15} {'Form':<8} {'Revenue ($B)':<20}")
    print("-"*60)
    for _, row in msft.iterrows():
        rev = row.get('Revenue_is', row.get('totalrevenue_is', np.nan))
        rev_val = float(rev) / 1e9 if pd.notna(rev) else np.nan
        form = row.get('form', 'N/A')
        print(f"{str(row['filing_date'].date()):<15} {form:<8} ${rev_val:>17.2f}")

print(f"\n{'='*80}")
print("SUCCESS!")
print("Next step: Apply scaling fix and Q4 fix to this rebuilt data")
print(f"{'='*80}")
