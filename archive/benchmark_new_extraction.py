# -*- coding: utf-8 -*-
"""
Benchmark newly extracted data against SimFin
Verify the upgraded library is producing correct data
"""

import pandas as pd
import numpy as np
from pathlib import Path

BASE_DIR = Path(r"D:\code\SEC_Fundamentals")

print("="*80)
print("Benchmarking New Extraction vs SimFin")
print("="*80)

# Load SimFin benchmark
simfin_file = BASE_DIR / "simfin_data" / "simfin_unified_quarterly.csv"
if not simfin_file.exists():
    print("\n[ERROR] SimFin benchmark data not found")
    exit(1)

print("\nLoading SimFin benchmark...")
df_simfin = pd.read_csv(simfin_file)
df_simfin['filing_date'] = pd.to_datetime(df_simfin['filing_date'])
print(f"  SimFin: {len(df_simfin):,} rows, {df_simfin['ticker'].nunique()} tickers")

# Get newly extracted tickers
ticker_dirs = sorted([d.name for d in BASE_DIR.iterdir()
                      if d.is_dir() and len(d.name) <= 5 and (d / "IS.csv").exists()])

print(f"\nFound {len(ticker_dirs)} extracted tickers")

# Find common tickers with SimFin
simfin_tickers = set(df_simfin['ticker'].unique())
common_tickers = [t for t in ticker_dirs if t in simfin_tickers]

print(f"Common tickers with SimFin: {len(common_tickers)}")

if len(common_tickers) == 0:
    print("\n[ERROR] No common tickers found for comparison")
    exit(1)

# Test first 20 common tickers
test_tickers = common_tickers[:20]
print(f"\nTesting first {len(test_tickers)} tickers:")
print(f"  {', '.join(test_tickers)}")

print("\n" + "="*80)
print("Quality Check Results")
print("="*80)

results = []

for ticker in test_tickers:
    # Load your extracted data
    is_file = BASE_DIR / ticker / "IS.csv"
    if not is_file.exists():
        continue

    try:
        df_yours = pd.read_csv(is_file)
        df_yours['filing_date'] = pd.to_datetime(df_yours['filing_date'])

        # Find revenue column (might be named differently)
        revenue_col = None
        for col in df_yours.columns:
            if 'revenue' in col.lower() and 'cost' not in col.lower():
                revenue_col = col
                break

        if not revenue_col:
            print(f"{ticker:6} - No revenue column found")
            continue

        # Get SimFin data for this ticker
        df_simfin_ticker = df_simfin[df_simfin['ticker'] == ticker].sort_values('filing_date')

        if len(df_simfin_ticker) == 0:
            continue

        # Merge on filing_date with tolerance
        merged = pd.merge_asof(
            df_yours[['filing_date', revenue_col, 'form']].sort_values('filing_date'),
            df_simfin_ticker[['filing_date', 'Revenue']].sort_values('filing_date'),
            on='filing_date',
            direction='nearest',
            tolerance=pd.Timedelta('30D'),
            suffixes=('_yours', '_simfin')
        )

        # Calculate differences
        merged[revenue_col] = pd.to_numeric(merged[revenue_col], errors='coerce')
        merged['Revenue'] = pd.to_numeric(merged['Revenue'], errors='coerce')

        valid = (pd.notna(merged[revenue_col])) & (pd.notna(merged['Revenue'])) & (merged['Revenue'] != 0)

        if valid.sum() > 0:
            pct_diffs = ((merged[revenue_col] - merged['Revenue']) / merged['Revenue'].abs() * 100)[valid]

            within_5 = (pct_diffs.abs() <= 5).sum()
            within_10 = (pct_diffs.abs() <= 10).sum()
            total = valid.sum()

            # Check for negative revenue
            negative_count = (merged[revenue_col] < 0).sum()

            results.append({
                'ticker': ticker,
                'matches': total,
                'within_5pct': within_5,
                'within_10pct': within_10,
                'median_diff': pct_diffs.median(),
                'mean_abs_diff': pct_diffs.abs().mean(),
                'has_negative': negative_count > 0
            })

            # Print individual result
            status = "[OK]" if within_10 >= total * 0.8 and not negative_count else "[WARN]"
            print(f"{status} {ticker:6} - {within_10}/{total} within 10% ({within_10/total*100:>5.1f}%), median diff: {pct_diffs.median():>6.1f}%")

    except Exception as e:
        print(f"[ERR] {ticker:6} - {str(e)[:50]}")

# Summary statistics
if results:
    df_results = pd.DataFrame(results)

    print("\n" + "="*80)
    print("SUMMARY STATISTICS")
    print("="*80)

    total_matches = df_results['matches'].sum()
    total_within_5 = df_results['within_5pct'].sum()
    total_within_10 = df_results['within_10pct'].sum()
    tickers_with_negatives = df_results['has_negative'].sum()

    print(f"\nOverall Accuracy:")
    print(f"  Total comparisons: {total_matches:,}")
    print(f"  Within 5%:  {total_within_5:>6,} / {total_matches:>6,} = {total_within_5/total_matches*100:>5.1f}%")
    print(f"  Within 10%: {total_within_10:>6,} / {total_matches:>6,} = {total_within_10/total_matches*100:>5.1f}%")

    print(f"\nData Quality Indicators:")
    print(f"  Tickers with negative revenue: {tickers_with_negatives} / {len(df_results)}")
    print(f"  Median difference: {df_results['median_diff'].median():.1f}%")
    print(f"  Mean absolute difference: {df_results['mean_abs_diff'].mean():.1f}%")

    # Best performers
    print(f"\nBest Matches (100% within 10%):")
    perfect = df_results[df_results['within_10pct'] == df_results['matches']]
    if len(perfect) > 0:
        print(f"  {', '.join(perfect['ticker'].tolist())}")
    else:
        print("  None")

    # Overall assessment
    print("\n" + "="*80)
    print("ASSESSMENT")
    print("="*80)

    overall_accuracy = total_within_10 / total_matches * 100

    if tickers_with_negatives == 0 and overall_accuracy >= 70:
        print("\n[EXCELLENT] Library upgrade successful!")
        print(f"  - {overall_accuracy:.1f}% of data within 10% of SimFin")
        print("  - No negative revenue values detected")
        print("  - Data quality is production-ready")

    elif tickers_with_negatives == 0 and overall_accuracy >= 50:
        print("\n[GOOD] Library upgrade working well")
        print(f"  - {overall_accuracy:.1f}% of data within 10% of SimFin")
        print("  - No negative revenue values")
        print("  - Some minor discrepancies (acceptable)")

    elif tickers_with_negatives > 0:
        print("\n[WARNING] Revenue sign issues detected")
        print(f"  - {tickers_with_negatives} tickers have negative revenue")
        print("  - Library upgrade may not have worked correctly")
        print("  - OR: These tickers use different XBRL structure")

    else:
        print("\n[NEEDS REVIEW] Data quality issues")
        print(f"  - Only {overall_accuracy:.1f}% within 10%")
        print("  - Further investigation needed")

else:
    print("\n[ERROR] No valid comparisons could be made")

print("\n" + "="*80)
