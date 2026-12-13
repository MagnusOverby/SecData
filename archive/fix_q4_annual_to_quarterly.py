# -*- coding: utf-8 -*-
"""
Fix Q4 (10-K) annual values to quarterly values.

Problem: 10-K filings report ANNUAL totals, but we need QUARTERLY values.
Solution: Q4_quarterly = Annual_total - (Q1 + Q2 + Q3)
"""

import pandas as pd
import numpy as np

print("Loading data...")
df = pd.read_csv(r"D:\code\SEC_Fundamentals\summary_statement\summary_statement_with_features_FIXED.csv")

df['filing_date'] = pd.to_datetime(df['filing_date'])

print(f"Loaded {len(df):,} rows")

# Identify Income Statement and Cash Flow columns (flow items that need conversion)
# Balance Sheet items are point-in-time, so we don't touch them
is_cols = [c for c in df.columns if c.endswith('_is')]
cs_cols = [c for c in df.columns if c.endswith('_cs')]

flow_columns = is_cols + cs_cols

print(f"\nFound {len(flow_columns)} flow columns (IS + CF) that need Q4 conversion")

# Add fiscal year and quarter
df['year'] = df['filing_date'].dt.year
df['quarter'] = df['filing_date'].dt.quarter

# Better approach: detect annual filings by comparing revenue to adjacent quarters
# If a filing's revenue is significantly larger (~3-5x) than surrounding quarters, it's annual

def detect_annual_filings(ticker_data):
    """
    Detect annual (10-K) filings by checking if revenue is abnormally large.
    Annual filings contain full-year totals, so revenue should be ~4x quarterly.
    """
    ticker_data = ticker_data.sort_values('filing_date').copy()
    ticker_data['is_annual'] = False

    if len(ticker_data) < 2:
        return ticker_data

    # Use revenue as indicator (most companies report revenue)
    if 'totalrevenue_is' not in ticker_data.columns:
        return ticker_data

    for i in range(len(ticker_data)):
        current_rev = ticker_data.iloc[i]['totalrevenue_is']

        if pd.isna(current_rev):
            continue

        try:
            current_rev = float(current_rev)
        except:
            continue

        # Compare to adjacent quarters (before and after)
        adjacent_revs = []

        # Previous quarter
        if i > 0:
            prev_rev = ticker_data.iloc[i-1]['totalrevenue_is']
            if pd.notna(prev_rev):
                try:
                    adjacent_revs.append(float(prev_rev))
                except:
                    pass

        # Next quarter
        if i < len(ticker_data) - 1:
            next_rev = ticker_data.iloc[i+1]['totalrevenue_is']
            if pd.notna(next_rev):
                try:
                    adjacent_revs.append(float(next_rev))
                except:
                    pass

        if len(adjacent_revs) > 0:
            avg_adjacent = np.mean(adjacent_revs)

            # If current is 2.5x or more than adjacent average, it's likely annual
            if current_rev > avg_adjacent * 2.5:
                ticker_data.iloc[i, ticker_data.columns.get_loc('is_annual')] = True

    return ticker_data

# Apply to each ticker
print("Detecting annual (10-K) filings...")
df['is_annual'] = False

dfs = []
for ticker in df['ticker'].unique():
    ticker_data = df[df['ticker'] == ticker].copy()
    ticker_data = detect_annual_filings(ticker_data)
    dfs.append(ticker_data)

df = pd.concat(dfs, ignore_index=True)
df = df.rename(columns={'is_annual': 'is_q4'})  # Keep same column name for consistency

print(f"\nIdentified {df['is_q4'].sum():,} potential Q4/annual filings")

# Convert Q4 annual to quarterly
df_fixed = df.copy()

converted_count = 0

for ticker in df['ticker'].unique():
    ticker_data = df[df['ticker'] == ticker].sort_values('filing_date')

    # Group by fiscal year
    for year in ticker_data['year'].unique():
        year_data = ticker_data[ticker_data['year'] == year]

        # Check if we have Q4 filing
        q4_rows = year_data[year_data['is_q4']]

        if len(q4_rows) == 0:
            continue

        # Get Q1, Q2, Q3 for this year (if they exist)
        # For calendar year filers: Q1=Jan-Mar, Q2=Apr-Jun, Q3=Jul-Sep, Q4=Oct-Dec
        # But filing dates lag, so we need to look at previous year too

        # More robust: get the 3 filings BEFORE the Q4 filing
        q4_idx = q4_rows.index[0]
        q4_date = df.loc[q4_idx, 'filing_date']

        # Get previous 3 quarters (within last 12 months before Q4)
        prev_quarters = ticker_data[
            (ticker_data['filing_date'] < q4_date) &
            (ticker_data['filing_date'] >= q4_date - pd.Timedelta(days=365)) &
            (~ticker_data['is_q4'])
        ].tail(3)

        if len(prev_quarters) == 3:
            # We have Q1, Q2, Q3 - can calculate Q4 quarterly

            for col in flow_columns:
                if col not in df.columns:
                    continue

                annual_value = df.loc[q4_idx, col]

                if pd.notna(annual_value):
                    # Convert to numeric if string
                    try:
                        annual_value = float(annual_value)
                    except (ValueError, TypeError):
                        continue

                    # Sum of Q1 + Q2 + Q3
                    ytd_q3 = pd.to_numeric(prev_quarters[col], errors='coerce').sum()

                    if pd.notna(ytd_q3) and ytd_q3 != 0:
                        # Q4 quarterly = Annual - (Q1 + Q2 + Q3)
                        q4_quarterly = annual_value - ytd_q3
                        df_fixed.loc[q4_idx, col] = q4_quarterly
                        converted_count += 1

print(f"\nConverted {converted_count:,} Q4 annual values to quarterly")

# Remove helper columns
df_fixed = df_fixed.drop(columns=['year', 'quarter', 'is_q4'])

# Save
output_file = r"D:\code\SEC_Fundamentals\summary_statement\summary_statement_with_features_Q4FIXED.csv"
df_fixed.to_csv(output_file, index=False)

print(f"\nSaved to: {output_file}")

# Verification
print("\n" + "="*70)
print("VERIFICATION: Compare Apple Q4 before and after")
print("="*70)

ticker = 'AAPL'
if ticker in df['ticker'].values:
    # Get Nov 2024 filing (Q4)
    aapl_q4_2024 = df[(df['ticker'] == ticker) &
                       (df['filing_date'].dt.year == 2024) &
                       (df['filing_date'].dt.month == 11)]

    aapl_q4_2024_fixed = df_fixed[(df_fixed['ticker'] == ticker) &
                                   (df_fixed['filing_date'].dt.year == 2024) &
                                   (df_fixed['filing_date'].dt.month == 11)]

    if len(aapl_q4_2024) > 0 and len(aapl_q4_2024_fixed) > 0:
        original_rev = aapl_q4_2024.iloc[0]['totalrevenue_is']
        fixed_rev = aapl_q4_2024_fixed.iloc[0]['totalrevenue_is']

        print(f"\nApple Q4 2024 Revenue:")
        print(f"  Before (Annual):  ${original_rev/1e9:>8.2f}B")
        print(f"  After (Quarterly): ${fixed_rev/1e9:>8.2f}B")
        print(f"  Expected:          ~$95-100B (should match SimFin)")

print("\n" + "="*70)
print("DONE! Use summary_statement_with_features_Q4FIXED.csv")
print("="*70)
