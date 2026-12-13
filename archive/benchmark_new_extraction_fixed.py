# -*- coding: utf-8 -*-
"""
Benchmark newly extracted data against SimFin (FIXED)
"""

import pandas as pd
import numpy as np
from pathlib import Path

BASE_DIR = Path(r"D:\code\SEC_Fundamentals")

print("="*80)
print("Benchmarking New Extraction vs SimFin")
print("="*80)

# Load SimFin
simfin_file = BASE_DIR / "simfin_data" / "simfin_unified_quarterly.csv"
df_simfin = pd.read_csv(simfin_file)
df_simfin['filing_date'] = pd.to_datetime(df_simfin['filing_date'])

# Get extracted tickers
ticker_dirs = sorted([d.name for d in BASE_DIR.iterdir()
                      if d.is_dir() and len(d.name) <= 5 and (d / "IS.csv").exists()])

# Find common tickers
simfin_tickers = set(df_simfin['ticker'].unique())
common_tickers = [t for t in ticker_dirs if t in simfin_tickers]

print(f"\nFound {len(ticker_dirs)} extracted tickers")
print(f"Common with SimFin: {len(common_tickers)}")

# Test first 20
test_tickers = common_tickers[:20]
print(f"\nTesting: {', '.join(test_tickers)}")

print("\n" + "="*80)
results = []

for ticker in test_tickers:
    try:
        # Load your data
        df_yours = pd.read_csv(BASE_DIR / ticker / "IS.csv")
        df_yours['filing_date'] = pd.to_datetime(df_yours['filing_date'])

        # Check for Revenue column
        if 'Revenue' not in df_yours.columns:
            print(f"[SKIP] {ticker:6} - No Revenue column")
            continue

        # Get SimFin data
        df_sim = df_simfin[df_simfin['ticker'] == ticker][['filing_date', 'Revenue']].copy()

        # Merge
        df_yours_sub = df_yours[['filing_date', 'Revenue', 'form']].copy()
        df_yours_sub = df_yours_sub.rename(columns={'Revenue': 'Rev_yours'})
        df_sim = df_sim.rename(columns={'Revenue': 'Rev_simfin'})

        merged = pd.merge_asof(
            df_yours_sub.sort_values('filing_date'),
            df_sim.sort_values('filing_date'),
            on='filing_date',
            direction='nearest',
            tolerance=pd.Timedelta('30D')
        )

        # Convert to numeric
        merged['Rev_yours'] = pd.to_numeric(merged['Rev_yours'], errors='coerce')
        merged['Rev_simfin'] = pd.to_numeric(merged['Rev_simfin'], errors='coerce')

        # Calculate
        valid = (merged['Rev_yours'].notna()) & (merged['Rev_simfin'].notna()) & (merged['Rev_simfin'] != 0)

        if valid.sum() > 0:
            pct_diffs = ((merged['Rev_yours'] - merged['Rev_simfin']) / merged['Rev_simfin'].abs() * 100)[valid]

            w5 = (pct_diffs.abs() <= 5).sum()
            w10 = (pct_diffs.abs() <= 10).sum()
            total = valid.sum()
            neg_count = (merged['Rev_yours'] < 0).sum()

            results.append({
                'ticker': ticker,
                'matches': total,
                'within_5': w5,
                'within_10': w10,
                'median_diff': pct_diffs.median(),
                'has_negative': neg_count > 0
            })

            status = "[OK]" if w10 >= total * 0.8 else "[WARN]"
            neg_flag = " [NEG!]" if neg_count > 0 else ""
            print(f"{status} {ticker:6} - {w10:>2}/{total:>2} within 10% ({w10/total*100:>5.1f}%), median: {pct_diffs.median():>6.1f}%{neg_flag}")

    except Exception as e:
        print(f"[ERR] {ticker:6} - {str(e)[:40]}")

# Summary
if results:
    df_r = pd.DataFrame(results)

    print("\n" + "="*80)
    print("SUMMARY")
    print("="*80)

    total_matches = df_r['matches'].sum()
    total_w5 = df_r['within_5'].sum()
    total_w10 = df_r['within_10'].sum()
    neg_tickers = df_r['has_negative'].sum()

    print(f"\nOverall:")
    print(f"  Comparisons: {total_matches:,}")
    print(f"  Within 5%:   {total_w5:>4} / {total_matches:>4} = {total_w5/total_matches*100:>5.1f}%")
    print(f"  Within 10%:  {total_w10:>4} / {total_matches:>4} = {total_w10/total_matches*100:>5.1f}%")
    print(f"  Negative revenue: {neg_tickers} tickers")

    acc = total_w10 / total_matches * 100

    print("\n" + "="*80)
    if neg_tickers == 0 and acc >= 70:
        print("[EXCELLENT] Library upgrade successful!")
        print(f"  {acc:.1f}% accuracy, no negative values")
    elif neg_tickers == 0 and acc >= 50:
        print("[GOOD] Library working well")
        print(f"  {acc:.1f}% accuracy, no negative values")
    else:
        print(f"[INFO] Accuracy: {acc:.1f}%")
        if neg_tickers > 0:
            print(f"  {neg_tickers} tickers have negative revenue")

print("\n" + "="*80)
