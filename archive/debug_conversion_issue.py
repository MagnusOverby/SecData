# -*- coding: utf-8 -*-
"""
Debug why the Q4 fix is creating negative/zero values
"""

import pandas as pd
import numpy as np

print("Loading both versions...")
df_before = pd.read_csv(r"D:\code\SEC_Fundamentals\summary_statement\summary_statement_with_features_FIXED.csv")
df_after = pd.read_csv(r"D:\code\SEC_Fundamentals\summary_statement\summary_statement_with_features_Q4FIXED.csv")

df_before['filing_date'] = pd.to_datetime(df_before['filing_date'])
df_after['filing_date'] = pd.to_datetime(df_after['filing_date'])

# Look at Apple specifically
ticker = 'AAPL'
aapl_before = df_before[df_before['ticker'] == ticker].sort_values('filing_date').tail(8)
aapl_after = df_after[df_after['ticker'] == ticker].sort_values('filing_date').tail(8)

print("\n" + "="*80)
print(f"Apple Revenue Comparison (Last 8 filings)")
print("="*80)
print(f"\n{'Date':<15} {'Before ($B)':<15} {'After ($B)':<15} {'Change':<15}")
print("-"*80)

for i in range(len(aapl_before)):
    date = aapl_before.iloc[i]['filing_date'].date()
    rev_before = float(aapl_before.iloc[i]['totalrevenue_is']) / 1e9
    rev_after = float(aapl_after.iloc[i]['totalrevenue_is']) / 1e9

    change = "CONVERTED" if abs(rev_before - rev_after) > 0.1 else "Same"

    print(f"{str(date):<15} ${rev_before:>12.2f}  ${rev_after:>12.2f}  {change:<15}")

# Check for negative or zero values
print("\n" + "="*80)
print("Checking for problematic conversions...")
print("="*80)

# Count negatives and zeros in revenue
neg_count = (df_after['totalrevenue_is'] < 0).sum()
zero_count = (df_after['totalrevenue_is'] == 0).sum()
total_count = df_after['totalrevenue_is'].notna().sum()

print(f"\nRevenue field:")
print(f"  Negative values: {neg_count:,} / {total_count:,} ({neg_count/total_count*100:.1f}%)")
print(f"  Zero values: {zero_count:,} / {total_count:,} ({zero_count/total_count*100:.1f}%)")

# Find specific examples of negative revenue
neg_examples = df_after[df_after['totalrevenue_is'] < 0][['ticker', 'filing_date', 'totalrevenue_is']].head(10)

if len(neg_examples) > 0:
    print(f"\nExamples of NEGATIVE revenue (shouldn't happen!):")
    print("-"*80)
    for _, row in neg_examples.iterrows():
        print(f"  {row['ticker']:6} {str(row['filing_date'].date()):<12} ${row['totalrevenue_is']/1e9:>10.2f}B")

        # Check what it was before
        before_val = df_before[
            (df_before['ticker'] == row['ticker']) &
            (df_before['filing_date'] == row['filing_date'])
        ]['totalrevenue_is']

        if len(before_val) > 0:
            print(f"           Before: ${float(before_val.iloc[0])/1e9:>10.2f}B")

print("\n" + "="*80)
