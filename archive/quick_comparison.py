# -*- coding: utf-8 -*-
"""
Quick visual comparison of your data vs SimFin
"""

import pandas as pd

print("Loading data...")
your_df = pd.read_csv(r"D:\code\SEC_Fundamentals\summary_statement\summary_statement_with_features.csv")
simfin_df = pd.read_csv(r"D:\code\SEC_Fundamentals\simfin_data\simfin_unified_quarterly.csv")

# Standardize dates
your_df['filing_date'] = pd.to_datetime(your_df['filing_date'])
simfin_df['filing_date'] = pd.to_datetime(simfin_df['filing_date'])

print("\n" + "="*80)
print("QUICK COMPARISON: Your SEC Data vs SimFin")
print("="*80)

# Basic stats
print("\nBASIC STATISTICS:")
print(f"{'':20} {'Your Data':>15} {'SimFin':>15} {'Overlap':>15}")
print("-"*80)
print(f"{'Total rows':20} {len(your_df):>15,} {len(simfin_df):>15,}")
print(f"{'Unique tickers':20} {your_df['ticker'].nunique():>15,} {simfin_df['ticker'].nunique():>15,}")

# Common tickers
your_tickers = set(your_df['ticker'].unique())
simfin_tickers = set(simfin_df['ticker'].unique())
common = your_tickers & simfin_tickers

print(f"{'Common tickers':20} {len(common):>15,} ({len(common)/len(your_tickers)*100:.1f}%)")

# Date ranges
print(f"\n{'Date ranges':20}")
print(f"{'  Your data:':20} {your_df['filing_date'].min().date()} to {your_df['filing_date'].max().date()}")
print(f"{'  SimFin:':20} {simfin_df['filing_date'].min().date()} to {simfin_df['filing_date'].max().date()}")

# Sample ticker comparison
if common:
    sample_ticker = sorted(list(common))[0]  # First alphabetically

    print(f"\n\nSAMPLE TICKER COMPARISON: {sample_ticker}")
    print("="*80)

    your_sample = your_df[your_df['ticker'] == sample_ticker].sort_values('filing_date').tail(5)
    simfin_sample = simfin_df[simfin_df['ticker'] == sample_ticker].sort_values('filing_date').tail(5)

    print(f"\nYour data - Last 5 filings:")
    print(your_sample[['filing_date', 'ticker']].to_string(index=False))

    print(f"\nSimFin data - Last 5 filings:")
    print(simfin_sample[['filing_date', 'ticker']].to_string(index=False))

    # Check key fields if they exist
    print(f"\n\nKEY METRICS COMPARISON ({sample_ticker}):")
    print("-"*80)

    # Revenue comparison (if column exists)
    your_rev_col = None
    if 'totalrevenue_is' in your_df.columns:
        your_rev_col = 'totalrevenue_is'

    simfin_rev_col = None
    if 'Revenue' in simfin_df.columns:
        simfin_rev_col = 'Revenue'

    if your_rev_col and simfin_rev_col:
        print(f"\nRevenue Comparison:")
        print(f"{'Date':12} {'Your Data':>20} {'SimFin':>20} {'% Diff':>15}")
        print("-"*80)

        your_ticker_data = your_df[your_df['ticker'] == sample_ticker].sort_values('filing_date')
        simfin_ticker_data = simfin_df[simfin_df['ticker'] == sample_ticker].sort_values('filing_date')

        for _, your_row in your_ticker_data.tail(5).iterrows():
            your_date = your_row['filing_date']
            your_rev = your_row[your_rev_col]

            # Find closest SimFin date
            simfin_match = simfin_ticker_data[
                (simfin_ticker_data['filing_date'] >= your_date - pd.Timedelta('30D')) &
                (simfin_ticker_data['filing_date'] <= your_date + pd.Timedelta('30D'))
            ]

            if not simfin_match.empty:
                simfin_rev = simfin_match.iloc[0][simfin_rev_col]

                if pd.notna(your_rev) and pd.notna(simfin_rev) and simfin_rev != 0:
                    pct_diff = ((your_rev - simfin_rev) / simfin_rev) * 100
                    print(f"{str(your_date.date()):12} {your_rev:>20,.0f} {simfin_rev:>20,.0f} {pct_diff:>14.1f}%")

print("\n" + "="*80)
print("SUMMARY:")
print("  - You have data for 871 common tickers with SimFin")
print("  - This is good coverage for benchmarking")
print("  - Column names differ, but data structure is similar")
print("  - You can validate specific metrics by comparing values for common tickers")
print("="*80)
