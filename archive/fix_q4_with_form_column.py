# -*- coding: utf-8 -*-
"""
Fix Q4 (10-K) annual values to quarterly values.
NOW USING THE ACTUAL FORM COLUMN (10-K vs 10-Q)

Problem: 10-K filings report ANNUAL totals, but we need QUARTERLY values.
Solution: Q4_quarterly = Annual_total - (Q1 + Q2 + Q3)
"""

import pandas as pd
import numpy as np

print("Loading data with form column...")
df = pd.read_csv(r"D:\code\SEC_Fundamentals\summary_statement\summary_statement_with_features_FIXED_WITH_FORM.csv")

df['filing_date'] = pd.to_datetime(df['filing_date'])

print(f"Loaded {len(df):,} rows")

# Identify Income Statement and Cash Flow columns (flow items that need conversion)
# Balance Sheet items are point-in-time, so we don't touch them
is_cols = [c for c in df.columns if c.endswith('_is')]
cs_cols = [c for c in df.columns if c.endswith('_cs')]

flow_columns = is_cols + cs_cols

print(f"\nFound {len(flow_columns)} flow columns (IS + CF) that need Q4 conversion")

# Count 10-K vs 10-Q
annual_count = (df['form'] == '10-K').sum()
quarterly_count = (df['form'] == '10-Q').sum()

print(f"\nFiling types:")
print(f"  10-K (annual):    {annual_count:,}")
print(f"  10-Q (quarterly): {quarterly_count:,}")

# Convert Q4 annual to quarterly
df_fixed = df.copy()

converted_count = 0
skipped_count = 0

for ticker in df['ticker'].unique():
    ticker_data = df[df['ticker'] == ticker].sort_values('filing_date')

    # Find all 10-K filings for this ticker
    annual_filings = ticker_data[ticker_data['form'] == '10-K']

    for annual_idx in annual_filings.index:
        annual_date = df.loc[annual_idx, 'filing_date']

        # Get the 3 quarterly filings (10-Q) BEFORE this annual filing
        # within the last 12 months
        prev_quarters = ticker_data[
            (ticker_data['filing_date'] < annual_date) &
            (ticker_data['filing_date'] >= annual_date - pd.Timedelta(days=365)) &
            (ticker_data['form'] == '10-Q')
        ].tail(3)

        if len(prev_quarters) != 3:
            # Can't calculate Q4 without all 3 previous quarters
            skipped_count += 1
            continue

        # Convert flow items
        for col in flow_columns:
            if col not in df.columns:
                continue

            annual_value = df.loc[annual_idx, col]

            if pd.isna(annual_value):
                continue

            # Convert to numeric
            try:
                annual_value = float(annual_value)
            except (ValueError, TypeError):
                continue

            # Sum of Q1 + Q2 + Q3
            ytd_q3 = pd.to_numeric(prev_quarters[col], errors='coerce').sum()

            if pd.notna(ytd_q3):
                # Q4 quarterly = Annual - (Q1 + Q2 + Q3)
                q4_quarterly = annual_value - ytd_q3
                df_fixed.loc[annual_idx, col] = q4_quarterly
                converted_count += 1

print(f"\nConversion results:")
print(f"  10-K filings converted: {len(annual_filings)}")
print(f"  10-K filings skipped (missing Q1-Q3): {skipped_count}")
print(f"  Individual values converted: {converted_count:,}")

# Save
output_file = r"D:\code\SEC_Fundamentals\summary_statement\summary_statement_with_features_FINAL.csv"
df_fixed.to_csv(output_file, index=False)

print(f"\nSaved to: {output_file}")

# Verification
print("\n" + "="*70)
print("VERIFICATION: Compare Apple Q4 before and after")
print("="*70)

ticker = 'AAPL'
if ticker in df['ticker'].values:
    # Get Nov 2024 filing (Q4/10-K)
    aapl_q4_2024 = df[(df['ticker'] == ticker) &
                       (df['filing_date'].dt.year == 2024) &
                       (df['filing_date'].dt.month == 11)]

    aapl_q4_2024_fixed = df_fixed[(df_fixed['ticker'] == ticker) &
                                   (df_fixed['filing_date'].dt.year == 2024) &
                                   (df_fixed['filing_date'].dt.month == 11)]

    if len(aapl_q4_2024) > 0 and len(aapl_q4_2024_fixed) > 0:
        original_rev = aapl_q4_2024.iloc[0]['totalrevenue_is']
        fixed_rev = aapl_q4_2024_fixed.iloc[0]['totalrevenue_is']
        form = aapl_q4_2024.iloc[0]['form']

        print(f"\nApple Q4 2024 (Form: {form}):")
        print(f"  Before (Annual):   ${float(original_rev)/1e9:>8.2f}B")
        print(f"  After (Quarterly): ${float(fixed_rev)/1e9:>8.2f}B")
        print(f"  Expected:          ~$95-100B (should match SimFin)")

print("\n" + "="*70)
print("DONE! Use summary_statement_with_features_FINAL.csv")
print("="*70)
