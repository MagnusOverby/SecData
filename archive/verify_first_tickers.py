# -*- coding: utf-8 -*-
"""
Verify the first batch of extracted tickers
Check data quality and identify any issues
"""

import os
import pandas as pd
import numpy as np
from pathlib import Path

BASE_DIR = Path(r"D:\code\SEC_Fundamentals")

print("="*80)
print("Verifying First Extracted Tickers")
print("="*80)

# Get all ticker directories
ticker_dirs = [d for d in BASE_DIR.iterdir()
               if d.is_dir() and len(d.name) <= 5 and (d / "IS.csv").exists()]

print(f"\nFound {len(ticker_dirs)} tickers with data")

if len(ticker_dirs) == 0:
    print("\n[ERROR] No ticker data found!")
    print("Make sure extraction has completed for at least a few tickers.")
    exit()

# Analyze first 10 tickers
tickers_to_check = sorted([d.name for d in ticker_dirs])[:10]

print(f"\nAnalyzing first {len(tickers_to_check)} tickers:")
print(f"  {', '.join(tickers_to_check)}")

print("\n" + "="*80)
print("Data Quality Check")
print("="*80)

results = []

for ticker in tickers_to_check:
    ticker_dir = BASE_DIR / ticker

    # Check files exist
    is_file = ticker_dir / "IS.csv"
    bs_file = ticker_dir / "BS.csv"
    cf_file = ticker_dir / "CF.csv"

    files_exist = {
        'IS': is_file.exists(),
        'BS': bs_file.exists(),
        'CF': cf_file.exists()
    }

    # Read IS data if exists
    revenue_status = "N/A"
    row_count = 0

    if is_file.exists():
        try:
            df_is = pd.read_csv(is_file)
            row_count = len(df_is)

            if 'Revenue' in df_is.columns:
                df_is['Revenue'] = pd.to_numeric(df_is['Revenue'], errors='coerce')

                # Check revenue sign
                positive_count = (df_is['Revenue'] > 0).sum()
                negative_count = (df_is['Revenue'] < 0).sum()
                total_count = df_is['Revenue'].notna().sum()

                if negative_count > 0:
                    revenue_status = f"[WARNING] {negative_count}/{total_count} negative"
                elif positive_count > 0:
                    revenue_status = f"[OK] {positive_count} positive"
                else:
                    revenue_status = "[WARNING] No revenue data"
            else:
                revenue_status = "[ERROR] No Revenue column"
        except Exception as e:
            revenue_status = f"[ERROR] {str(e)[:30]}"

    results.append({
        'ticker': ticker,
        'IS': files_exist['IS'],
        'BS': files_exist['BS'],
        'CF': files_exist['CF'],
        'rows': row_count,
        'revenue_status': revenue_status
    })

# Display results
print(f"\n{'Ticker':<8} {'Files':<12} {'Rows':<8} {'Revenue Status':<40}")
print("-"*80)

for r in results:
    files_str = ''.join([
        'IS' if r['IS'] else '--',
        ' ',
        'BS' if r['BS'] else '--',
        ' ',
        'CF' if r['CF'] else '--'
    ])

    print(f"{r['ticker']:<8} {files_str:<12} {r['rows']:<8} {r['revenue_status']:<40}")

# Sample data from first ticker
print("\n" + "="*80)
print(f"Sample Data: {tickers_to_check[0]}")
print("="*80)

sample_ticker = BASE_DIR / tickers_to_check[0]
is_file = sample_ticker / "IS.csv"

if is_file.exists():
    df = pd.read_csv(is_file)

    print(f"\nShape: {df.shape}")
    print(f"\nColumns: {df.columns.tolist()[:10]}...")  # First 10 columns

    if 'Revenue' in df.columns and 'filing_date' in df.columns and 'form' in df.columns:
        print(f"\nRecent filings:")
        print(f"{'Date':<15} {'Form':<8} {'Revenue ($B)':<20}")
        print("-"*60)

        for _, row in df[['filing_date', 'form', 'Revenue']].tail(5).iterrows():
            try:
                rev = float(row['Revenue']) / 1e9
                print(f"{row['filing_date']:<15} {row['form']:<8} ${rev:>17.2f}")
            except:
                print(f"{row['filing_date']:<15} {row['form']:<8} N/A")

# Overall assessment
print("\n" + "="*80)
print("ASSESSMENT")
print("="*80)

all_have_files = all(r['IS'] for r in results)
any_negative_revenue = any('[WARNING]' in r['revenue_status'] or '[ERROR]' in r['revenue_status'] for r in results)

if all_have_files and not any_negative_revenue:
    print("\n[OK] All tickers extracted successfully!")
    print("  - All have Income Statement data")
    print("  - Revenue values are positive (library upgrade working!)")
    print("\nNext steps:")
    print("  1. Continue extraction for remaining tickers")
    print("  2. Once complete, consolidate into summary_statement")
    print("  3. Apply Q4 fix and scaling if needed")

elif all_have_files and any_negative_revenue:
    print("\n[WARNING] Data extracted but revenue sign issues detected")
    print("  This might be expected if you haven't upgraded the library yet.")
    print("  - Run fix_revenue_sign_issue.py after extraction completes")

else:
    print("\n[WARNING] Some issues detected")
    print("  - Check extraction logs for errors")
    print("  - Some tickers may have missing data")

print("\n" + "="*80)
