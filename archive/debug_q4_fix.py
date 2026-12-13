# -*- coding: utf-8 -*-
"""
Debug why Apple Q4 2024 wasn't converted
"""

import pandas as pd
import numpy as np

print("Loading data...")
df = pd.read_csv(r"D:\code\SEC_Fundamentals\summary_statement\summary_statement_with_features_FIXED.csv")

df['filing_date'] = pd.to_datetime(df['filing_date'])
df['year'] = df['filing_date'].dt.year
df['month'] = df['filing_date'].dt.month

# Look at Apple 2024 filings
ticker = 'AAPL'
aapl_2024 = df[(df['ticker'] == ticker) & (df['year'] == 2024)].sort_values('filing_date')

print(f"\n{'='*70}")
print(f"Apple 2024 Filings:")
print(f"{'='*70}")
print(f"\n{'Date':<15} {'Month':<8} {'Revenue (B)':<15}")
print('-'*70)

for _, row in aapl_2024.iterrows():
    rev = row.get('totalrevenue_is', np.nan)
    try:
        rev_val = float(rev) / 1e9
    except:
        rev_val = np.nan

    print(f"{str(row['filing_date'].date()):<15} {row['month']:<8} ${rev_val:>12.2f}B")

# Check if is_q4 logic works
def is_q4_filing(row):
    month = row['filing_date'].month
    if month in [1, 2, 3]:  # Q1 of next year
        return True
    elif month in [10, 11, 12]:
        return True
    return False

aapl_2024['is_q4'] = aapl_2024.apply(is_q4_filing, axis=1)

print(f"\n{'='*70}")
print(f"Q4 Detection:")
print(f"{'='*70}")
print(aapl_2024[['filing_date', 'month', 'is_q4']])

# Check for Nov 2024 filing specifically
nov_filing = aapl_2024[aapl_2024['month'] == 11]

if not nov_filing.empty:
    print(f"\n{'='*70}")
    print(f"November 2024 Filing (Should be Q4):")
    print(f"{'='*70}")

    q4_idx = nov_filing.index[0]
    q4_date = df.loc[q4_idx, 'filing_date']

    print(f"Filing date: {q4_date}")
    print(f"Is Q4: {is_q4_filing(nov_filing.iloc[0])}")

    # Find previous quarters
    aapl_all = df[df['ticker'] == ticker].sort_values('filing_date')

    prev_quarters = aapl_all[
        (aapl_all['filing_date'] < q4_date) &
        (aapl_all['filing_date'] >= q4_date - pd.Timedelta(days=365)) &
        (~aapl_all.apply(is_q4_filing, axis=1))
    ].tail(3)

    print(f"\nFound {len(prev_quarters)} previous quarters:")
    print(prev_quarters[['filing_date', 'totalrevenue_is']])

    if len(prev_quarters) == 3:
        annual_rev = float(df.loc[q4_idx, 'totalrevenue_is'])
        ytd_q3 = pd.to_numeric(prev_quarters['totalrevenue_is'], errors='coerce').sum()
        q4_quarterly = annual_rev - ytd_q3

        print(f"\nCalculation:")
        print(f"  Annual (10-K):  ${annual_rev/1e9:>8.2f}B")
        print(f"  Q1+Q2+Q3:       ${ytd_q3/1e9:>8.2f}B")
        print(f"  Q4 (calculated): ${q4_quarterly/1e9:>8.2f}B")
    else:
        print(f"\nERROR: Need 3 previous quarters, found {len(prev_quarters)}")

print("\n" + "="*70)
