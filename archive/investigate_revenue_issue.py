# -*- coding: utf-8 -*-
"""
Investigate the revenue extraction issue for Microsoft
"""

import pandas as pd
import numpy as np

print("Loading MSFT raw data...")
df = pd.read_csv(r"D:\code\SEC_Fundamentals\MSFT\IS.csv")

print(f"\nTotal rows: {len(df)}")
print(f"\nColumns: {df.columns.tolist()}")

# Check Revenue values
df['Revenue'] = pd.to_numeric(df['Revenue'], errors='coerce')

print("\n" + "="*80)
print("Revenue Analysis")
print("="*80)

print(f"\nRevenue statistics:")
print(f"  Positive values: {(df['Revenue'] > 0).sum()}")
print(f"  Negative values: {(df['Revenue'] < 0).sum()}")
print(f"  Zero values: {(df['Revenue'] == 0).sum()}")
print(f"  NaN values: {df['Revenue'].isna().sum()}")

# Check when it changed
print("\n" + "="*80)
print("Revenue over time:")
print("="*80)
print(f"\n{'Date':<15} {'Form':<8} {'Revenue ($B)':<20} {'Gross Profit ($B)':<20}")
print("-"*80)

for _, row in df[['filing_date', 'form', 'Revenue', 'Gross Profit']].iterrows():
    rev = row['Revenue'] / 1e9 if pd.notna(row['Revenue']) else np.nan
    gp = row['Gross Profit'] / 1e9 if pd.notna(row['Gross Profit']) else np.nan
    print(f"{row['filing_date']:<15} {row['form']:<8} ${rev:>17.2f}  ${gp:>17.2f}")

print("\n" + "="*80)
print("Analysis:")
print("="*80)

# Find the transition point
for i in range(len(df) - 1):
    if df.iloc[i]['Revenue'] > 0 and df.iloc[i+1]['Revenue'] < 0:
        print(f"\nRevenue turned negative after row {i}:")
        print(f"  {df.iloc[i]['filing_date']} (Form: {df.iloc[i]['form']}): ${df.iloc[i]['Revenue']/1e9:.2f}B")
        print(f"  {df.iloc[i+1]['filing_date']} (Form: {df.iloc[i+1]['form']}): ${df.iloc[i+1]['Revenue']/1e9:.2f}B")
        break

# Check if there's another revenue-related column
print("\n" + "="*80)
print("Looking for alternative revenue columns:")
print("="*80)

revenue_cols = [c for c in df.columns if 'revenue' in c.lower() or 'sales' in c.lower()]
print(f"\nRevenue-related columns: {revenue_cols}")

# Check if 'Gross Profit' has data when Revenue is negative
recent_data = df.tail(10)
print(f"\n\nRecent data (last 10 rows):")
print(f"\n{'Date':<15} {'Revenue':<20} {'Gross Profit':<20} {'Net Income':<20}")
print("-"*80)

for _, row in recent_data.iterrows():
    rev = row['Revenue'] / 1e9 if pd.notna(row['Revenue']) else np.nan
    gp = row['Gross Profit'] / 1e9 if pd.notna(row['Gross Profit']) else np.nan
    ni = row['Net Income'] / 1e9 if pd.notna(row['Net Income']) else np.nan

    print(f"{row['filing_date']:<15} ${rev:>17.2f}B  ${gp:>17.2f}B  ${ni:>17.2f}B")

print("\n" + "="*80)
print("HYPOTHESIS:")
print("  The 'Revenue' column might be capturing revenue DEDUCTIONS")
print("  or cost of revenue, not total revenue.")
print("  Check if the extraction library is parsing the wrong XBRL tag.")
print("="*80)
