# -*- coding: utf-8 -*-
"""
Add the 'form' column (10-K vs 10-Q) from raw data to the processed data.
This allows us to properly identify annual vs quarterly reports.
"""

import pandas as pd
from pathlib import Path
import os

print("Loading processed data...")
df = pd.read_csv(r"D:\code\SEC_Fundamentals\summary_statement\summary_statement_with_features_FIXED.csv")
df['filing_date'] = pd.to_datetime(df['filing_date'])

print(f"Loaded {len(df):,} rows with {df['ticker'].nunique()} unique tickers")

# Add form column
df['form'] = None

base_dir = Path(r"D:\code\SEC_Fundamentals")

# Process each ticker
tickers_processed = 0
tickers_missing = 0

for ticker in df['ticker'].unique():
    ticker_dir = base_dir / ticker

    if not ticker_dir.exists():
        tickers_missing += 1
        continue

    # Try to read IS.csv (Income Statement) which should have the form column
    is_file = ticker_dir / "IS.csv"

    if not is_file.exists():
        continue

    try:
        # Read raw IS data
        is_raw = pd.read_csv(is_file)

        if 'form' not in is_raw.columns or 'filing_date' not in is_raw.columns:
            continue

        is_raw['filing_date'] = pd.to_datetime(is_raw['filing_date'])

        # Get ticker rows from main df
        ticker_mask = df['ticker'] == ticker

        # Match by filing_date and add form
        for idx in df[ticker_mask].index:
            filing_date = df.loc[idx, 'filing_date']

            # Find matching row in raw data
            match = is_raw[is_raw['filing_date'] == filing_date]

            if len(match) > 0:
                df.loc[idx, 'form'] = match.iloc[0]['form']

        tickers_processed += 1

        if tickers_processed % 100 == 0:
            print(f"  Processed {tickers_processed} tickers...")

    except Exception as e:
        print(f"  Error processing {ticker}: {e}")
        continue

print(f"\nResults:")
print(f"  Tickers processed: {tickers_processed}")
print(f"  Tickers missing raw data: {tickers_missing}")

# Check results
form_counts = df['form'].value_counts()
print(f"\nForm distribution:")
for form, count in form_counts.items():
    print(f"  {form}: {count:,} ({count/len(df)*100:.1f}%)")

# Save with form column
output_file = r"D:\code\SEC_Fundamentals\summary_statement\summary_statement_with_features_FIXED_WITH_FORM.csv"
df.to_csv(output_file, index=False)

print(f"\nSaved to: {output_file}")

# Verification
print("\n" + "="*70)
print("VERIFICATION: Check Microsoft")
print("="*70)

msft = df[df['ticker'] == 'MSFT'].sort_values('filing_date').tail(10)
print(f"\n{'Date':<15} {'Form':<10} {'Revenue ($B)':<20}")
print("-"*70)
for _, row in msft.iterrows():
    date = row['filing_date'].date()
    form = row['form'] if pd.notna(row['form']) else 'N/A'
    rev = float(row['totalrevenue_is']) / 1e9 if pd.notna(row['totalrevenue_is']) else 0
    print(f"{str(date):<15} {form:<10} ${rev:>18.2f}")

print("\n" + "="*70)
