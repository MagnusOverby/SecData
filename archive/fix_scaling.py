# -*- coding: utf-8 -*-
"""
Fix the scaling issue in your fundamental data.
The edgar library returns values that are 1,000,000x too large.
"""

import pandas as pd
from pathlib import Path

# Load your data
input_file = r"D:\code\SEC_Fundamentals\summary_statement\summary_statement_with_features.csv"
output_file = r"D:\code\SEC_Fundamentals\summary_statement\summary_statement_with_features_FIXED.csv"

print("Loading data...")
df = pd.read_csv(input_file)

print(f"Loaded {len(df):,} rows")

# Identify numeric columns (excluding dates, tickers, etc.)
exclude_cols = ['ticker', 'filing_date', 'sector', 'Unnamed: 0'] + \
               [c for c in df.columns if c.startswith('Unnamed')]

numeric_cols = df.select_dtypes(include=['float64', 'int64']).columns
cols_to_fix = [c for c in numeric_cols if c not in exclude_cols]

print(f"\nFixing {len(cols_to_fix)} numeric columns...")
print("Dividing all values by 1,000,000 (converting from wrong scale to actual dollars)")

# Apply the fix
df_fixed = df.copy()
for col in cols_to_fix:
    if col in df_fixed.columns:
        df_fixed[col] = df_fixed[col] / 1_000_000

# Save fixed version
df_fixed.to_csv(output_file, index=False)

print(f"\nSaved fixed data to: {output_file}")

# Verify the fix
print("\nVERIFICATION:")
print("="*70)

# Check a sample ticker
sample_ticker = 'AA'
if sample_ticker in df['ticker'].values:
    original = df[df['ticker'] == sample_ticker].iloc[0]
    fixed = df_fixed[df_fixed['ticker'] == sample_ticker].iloc[0]

    if 'totalrevenue_is' in df.columns:
        print(f"Sample: {sample_ticker} - Total Revenue")
        print(f"  Original: ${original['totalrevenue_is']:,.0f}")
        print(f"  Fixed:    ${fixed['totalrevenue_is']:,.0f}")
        print(f"  Expected: ~$2.9 billion for Alcoa")

print("\n" + "="*70)
print("IMPORTANT:")
print("  1. Review the fixed file to ensure values look correct")
print("  2. Compare with SimFin to verify")
print("  3. Replace your original file once verified")
print("  4. Re-run your feature engineering with correct values")
print("="*70)
