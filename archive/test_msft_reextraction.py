# -*- coding: utf-8 -*-
"""
Test if upgraded edgar library fixes the revenue sign issue.

1. Re-extract MSFT data using GetData.py
2. Check if revenue is now positive (fixed)
3. Compare with SimFin benchmark
"""

import sys
import os
import pandas as pd
import numpy as np

# Add current directory to path so we can import GetData
sys.path.insert(0, r"D:\code\SEC_Fundamentals")

from GetData import GetAccountingData_Redux, set_identity

print("="*80)
print("Testing Upgraded Edgar Library - Microsoft Extraction")
print("="*80)

# Set identity for SEC API
set_identity("magnus@pagnus.com")

# Create a test directory
test_dir = r"D:\code\SEC_Fundamentals\test_extraction"
os.makedirs(test_dir, exist_ok=True)

print("\nStep 1: Re-extracting MSFT data with upgraded library...")
print("-"*80)

try:
    # Extract last 5 filings for MSFT
    GetAccountingData_Redux("MSFT", howFarBack=5, base_dir=test_dir)
    print("[OK] Extraction completed")
except Exception as e:
    print(f"[ERROR] Extraction failed: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

print("\nStep 2: Checking extracted data...")
print("-"*80)

# Read the extracted IS.csv
is_file = os.path.join(test_dir, "MSFT", "IS.csv")

if not os.path.exists(is_file):
    print(f"[ERROR] IS.csv not found at {is_file}")
    sys.exit(1)

df_is = pd.read_csv(is_file)
print(f"[OK] Loaded IS.csv: {len(df_is)} rows")

# Check revenue column
if 'Revenue' not in df_is.columns:
    print("[ERROR] Revenue column not found!")
    print(f"Available columns: {df_is.columns.tolist()}")
    sys.exit(1)

df_is['Revenue'] = pd.to_numeric(df_is['Revenue'], errors='coerce')

print(f"\nRevenue statistics:")
print(f"  Total values: {df_is['Revenue'].notna().sum()}")
print(f"  Positive values: {(df_is['Revenue'] > 0).sum()}")
print(f"  Negative values: {(df_is['Revenue'] < 0).sum()}")
print(f"  Zero values: {(df_is['Revenue'] == 0).sum()}")

# Show recent values
print(f"\nRecent revenue values:")
print(f"{'Date':<15} {'Form':<8} {'Revenue ($B)':<20}")
print("-"*60)
for _, row in df_is[['filing_date', 'form', 'Revenue']].tail(5).iterrows():
    rev = row['Revenue'] / 1e9 if pd.notna(row['Revenue']) else np.nan
    print(f"{row['filing_date']:<15} {row['form']:<8} ${rev:>17.2f}")

# Determine if fixed
negative_count = (df_is['Revenue'] < 0).sum()
positive_count = (df_is['Revenue'] > 0).sum()

if negative_count > 0:
    print(f"\n[ERROR] ISSUE PERSISTS: Found {negative_count} negative revenue values")
    print("  The library upgrade did NOT fix the sign issue.")
else:
    print(f"\n[OK] FIXED: All revenue values are positive!")
    print("  The library upgrade successfully fixed the sign issue.")

print("\nStep 3: Comparing with SimFin benchmark...")
print("-"*80)

# Load SimFin data
simfin_file = r"D:\code\SEC_Fundamentals\simfin_data\simfin_unified_quarterly.csv"
if not os.path.exists(simfin_file):
    print("[ERROR] SimFin data not found")
    sys.exit(1)

df_simfin = pd.read_csv(simfin_file)
df_simfin['filing_date'] = pd.to_datetime(df_simfin['filing_date'])
df_is['filing_date'] = pd.to_datetime(df_is['filing_date'])

# Get MSFT from SimFin
msft_simfin = df_simfin[df_simfin['ticker'] == 'MSFT'].sort_values('filing_date')

print(f"SimFin MSFT data: {len(msft_simfin)} rows")

# Merge on filing_date
merged = pd.merge_asof(
    df_is[['filing_date', 'Revenue', 'form']],
    msft_simfin[['filing_date', 'Revenue']],
    on='filing_date',
    direction='nearest',
    tolerance=pd.Timedelta('30D'),
    suffixes=('_yours', '_simfin')
)

print(f"\nComparison (last 5 filings):")
print(f"{'Date':<12} {'Form':<6} {'Your Rev ($B)':<15} {'SimFin ($B)':<15} {'Diff %':<10}")
print("-"*80)

for _, row in merged.tail(5).iterrows():
    rev_yours = row['Revenue_yours'] / 1e9 if pd.notna(row['Revenue_yours']) else np.nan
    rev_simfin = row['Revenue_simfin'] / 1e9 if pd.notna(row['Revenue_simfin']) else np.nan

    if pd.notna(rev_yours) and pd.notna(rev_simfin) and rev_simfin != 0:
        diff_pct = ((rev_yours - rev_simfin) / abs(rev_simfin)) * 100
        print(f"{str(row['filing_date'].date()):<12} {row['form']:<6} ${rev_yours:>12.2f}  ${rev_simfin:>12.2f}  {diff_pct:>8.1f}%")
    else:
        print(f"{str(row['filing_date'].date()):<12} {row['form']:<6} ${rev_yours:>12.2f}  ${rev_simfin:>12.2f}  N/A")

# Calculate accuracy
valid = (pd.notna(merged['Revenue_yours'])) & (pd.notna(merged['Revenue_simfin'])) & (merged['Revenue_simfin'] != 0)
if valid.sum() > 0:
    pct_diffs = ((merged['Revenue_yours'] - merged['Revenue_simfin']) / merged['Revenue_simfin'].abs() * 100)[valid]
    within_5 = (pct_diffs.abs() <= 5).sum()
    within_10 = (pct_diffs.abs() <= 10).sum()
    total = valid.sum()

    print(f"\nAccuracy:")
    print(f"  Matches: {total}")
    print(f"  Within 5%: {within_5}/{total} = {within_5/total*100:.1f}%")
    print(f"  Within 10%: {within_10}/{total} = {within_10/total*100:.1f}%")
    print(f"  Mean absolute difference: {pct_diffs.abs().mean():.1f}%")

print("\n" + "="*80)
print("CONCLUSION:")
print("="*80)

if negative_count == 0 and valid.sum() > 0:
    avg_diff = pct_diffs.abs().mean()
    if avg_diff < 5:
        print("[OK] SUCCESS: Library upgrade fixed the issue!")
        print("  - All revenue values are positive")
        print("  - Data matches SimFin within 5%")
        print("\nRECOMMENDATION: Re-extract all tickers with upgraded library")
    else:
        print("[WARNING] PARTIAL FIX: Revenue is positive but doesn't match SimFin")
        print(f"  - Average difference: {avg_diff:.1f}%")
        print("\nINVESTIGATE: There may be other data quality issues")
else:
    print("[ERROR] ISSUE PERSISTS: Library upgrade did not fix the sign issue")
    print("\nRECOMMENDATION: Continue using the sign-flip workaround")

print("="*80)
