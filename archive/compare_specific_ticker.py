# -*- coding: utf-8 -*-
"""
Compare a specific ticker in detail to SimFin
"""

import pandas as pd
import numpy as np

print("Loading data...")
df_yours = pd.read_csv(r"D:\code\SEC_Fundamentals\summary_statement\summary_statement_with_features_Q4FIXED.csv")
df_simfin = pd.read_csv(r"D:\code\SEC_Fundamentals\simfin_data\simfin_unified_quarterly.csv")

df_yours['filing_date'] = pd.to_datetime(df_yours['filing_date'])
df_simfin['filing_date'] = pd.to_datetime(df_simfin['filing_date'])

# Pick a ticker to examine
ticker = 'MSFT'  # Try Microsoft

print(f"\n{'='*100}")
print(f"Detailed Comparison: {ticker}")
print(f"{'='*100}")

your_data = df_yours[df_yours['ticker'] == ticker].sort_values('filing_date')[['filing_date', 'totalrevenue_is', 'netincome_is']]
simfin_data = df_simfin[df_simfin['ticker'] == ticker].sort_values('filing_date')[['filing_date', 'Revenue', 'Net Income']]

print(f"\n{ticker} - Your Data (last 10 filings):")
print("-"*100)
print(f"{'Date':<15} {'Revenue ($B)':<20} {'Net Income ($B)':<20}")
print("-"*100)
for _, row in your_data.tail(10).iterrows():
    rev = float(row['totalrevenue_is']) / 1e9 if pd.notna(row['totalrevenue_is']) else np.nan
    ni = float(row['netincome_is']) / 1e9 if pd.notna(row['netincome_is']) else np.nan
    print(f"{str(row['filing_date'].date()):<15} ${rev:>18.2f}  ${ni:>18.2f}")

print(f"\n{ticker} - SimFin Data (last 10 filings):")
print("-"*100)
print(f"{'Date':<15} {'Revenue ($B)':<20} {'Net Income ($B)':<20}")
print("-"*100)
for _, row in simfin_data.tail(10).iterrows():
    rev = float(row['Revenue']) / 1e9 if pd.notna(row['Revenue']) else np.nan
    ni = float(row['Net Income']) / 1e9 if pd.notna(row['Net Income']) else np.nan
    print(f"{str(row['filing_date'].date()):<15} ${rev:>18.2f}  ${ni:>18.2f}")

# Merge and compare
print(f"\n{ticker} - Side-by-Side Comparison:")
print("-"*100)
print(f"{'Date (Yours)':<17} {'Date (SimFin)':<17} {'Your Rev':<15} {'SimFin Rev':<15} {'% Diff':<10}")
print("-"*100)

merged = pd.merge_asof(
    your_data,
    simfin_data,
    on='filing_date',
    direction='nearest',
    tolerance=pd.Timedelta('30D'),
    suffixes=('_yours', '_simfin')
)

for _, row in merged.tail(10).iterrows():
    date_yours = row['filing_date']

    rev_yours = float(row['totalrevenue_is']) / 1e9 if pd.notna(row['totalrevenue_is']) else np.nan
    rev_simfin = float(row['Revenue']) / 1e9 if pd.notna(row['Revenue']) else np.nan

    if pd.notna(rev_yours) and pd.notna(rev_simfin) and rev_simfin != 0:
        pct_diff = ((rev_yours - rev_simfin) / abs(rev_simfin)) * 100
        print(f"{str(date_yours.date()):<17} {str(date_yours.date()):<17} ${rev_yours:>12.2f}B  ${rev_simfin:>12.2f}B  {pct_diff:>8.1f}%")
    else:
        print(f"{str(date_yours.date()):<17} {str(date_yours.date()):<17} ${rev_yours:>12.2f}B  ${rev_simfin:>12.2f}B  N/A")

print("\n" + "="*100)
