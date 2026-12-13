# -*- coding: utf-8 -*-
"""
Find tickers with good revenue data and test Q4 fix quality on those
"""

import pandas as pd
import numpy as np

print("Loading data...")
df = pd.read_csv(r"D:\code\SEC_Fundamentals\summary_statement\summary_statement_with_features_FINAL.csv")
df['filing_date'] = pd.to_datetime(df['filing_date'])

print(f"Loaded {len(df):,} rows")

# Find tickers with non-zero/non-negative revenue
good_tickers = []

for ticker in sorted(df['ticker'].unique())[:200]:  # Check first 200
    ticker_data = df[df['ticker'] == ticker]

    if 'totalrevenue_is' not in ticker_data.columns:
        continue

    # Check if ticker has positive revenue values
    rev_values = pd.to_numeric(ticker_data['totalrevenue_is'], errors='coerce')
    positive_rev = (rev_values > 1e9).sum()  # At least 1 billion

    if positive_rev >= 4:  # At least 4 filings with good revenue
        good_tickers.append(ticker)

print(f"\nFound {len(good_tickers)} tickers with good revenue data:")
print(f"  {', '.join(good_tickers[:20])}...")

# Now test Q4 fix quality on these good tickers
print("\n" + "="*80)
print("Testing Q4 Fix Quality on Tickers with Good Data")
print("="*80)

# Load SimFin for comparison
df_simfin = pd.read_csv(r"D:\code\SEC_Fundamentals\simfin_data\simfin_unified_quarterly.csv")
df_simfin['filing_date'] = pd.to_datetime(df_simfin['filing_date'])

# Test a few good tickers
test_tickers = ['AAPL', 'GOOGL', 'AMZN', 'META', 'TSLA', 'NVDA']
test_tickers = [t for t in test_tickers if t in good_tickers and t in df_simfin['ticker'].values]

print(f"\nTesting tickers: {', '.join(test_tickers)}")
print("\n" + "="*80)

for ticker in test_tickers:
    your_data = df[df['ticker'] == ticker].sort_values('filing_date')
    simfin_data = df_simfin[df_simfin['ticker'] == ticker].sort_values('filing_date')

    # Merge
    merged = pd.merge_asof(
        your_data[['filing_date', 'totalrevenue_is', 'form']],
        simfin_data[['filing_date', 'Revenue']],
        on='filing_date',
        direction='nearest',
        tolerance=pd.Timedelta('30D'),
        suffixes=('_yours', '_simfin')
    )

    # Calculate accuracy
    valid = (pd.notna(merged['totalrevenue_is'])) & (pd.notna(merged['Revenue'])) & (merged['Revenue'] != 0)

    if valid.sum() > 0:
        pct_diffs = ((merged['totalrevenue_is'] - merged['Revenue']) / merged['Revenue'].abs() * 100)[valid]
        within_5 = (pct_diffs.abs() <= 5).sum()
        within_10 = (pct_diffs.abs() <= 10).sum()
        total = valid.sum()

        print(f"\n{ticker}:")
        print(f"  Matches: {total}")
        print(f"  Within 5%:  {within_5}/{total} = {within_5/total*100:.1f}%")
        print(f"  Within 10%: {within_10}/{total} = {within_10/total*100:.1f}%")
        print(f"  Median diff: {pct_diffs.median():.1f}%")

        # Show last 5 filings
        print(f"\n  Last 5 filings:")
        print(f"  {'Date':<12} {'Form':<6} {'Your Rev':<12} {'SimFin Rev':<12} {'Diff':<8}")
        print(f"  {'-'*60}")

        for _, row in merged[valid].tail(5).iterrows():
            your_rev = row['totalrevenue_is'] / 1e9
            simfin_rev = row['Revenue'] / 1e9
            diff = ((row['totalrevenue_is'] - row['Revenue']) / row['Revenue']) * 100
            form = row.get('form', 'N/A')

            print(f"  {str(row['filing_date'].date()):<12} {form:<6} ${your_rev:>9.2f}B  ${simfin_rev:>9.2f}B  {diff:>6.1f}%")

print("\n" + "="*80)
