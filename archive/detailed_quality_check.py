# -*- coding: utf-8 -*-
"""
Detailed data quality comparison: Your FIXED data vs SimFin
"""

import pandas as pd
import numpy as np

print("Loading data...")
df_yours = pd.read_csv(r"D:\code\SEC_Fundamentals\summary_statement\summary_statement_with_features_FIXED.csv")
df_simfin = pd.read_csv(r"D:\code\SEC_Fundamentals\simfin_data\simfin_unified_quarterly.csv")

df_yours['filing_date'] = pd.to_datetime(df_yours['filing_date'])
df_simfin['filing_date'] = pd.to_datetime(df_simfin['filing_date'])

# Find common tickers
common_tickers = set(df_yours['ticker']) & set(df_simfin['ticker'])
common_tickers = sorted(list(common_tickers))[:50]  # Test first 50

print(f"\nTesting {len(common_tickers)} common tickers...")

# Field mappings
field_pairs = [
    ('totalrevenue_is', 'Revenue', 'Revenue'),
    ('netincome_is', 'Net Income', 'Net Income'),
    ('totalassets_bs', 'Total Assets', 'Total Assets'),
    ('totalequity_bs', 'Total Equity', 'Shareholders Equity'),
]

results = []

for ticker in common_tickers:
    your_ticker = df_yours[df_yours['ticker'] == ticker].sort_values('filing_date')
    simfin_ticker = df_simfin[df_simfin['ticker'] == ticker].sort_values('filing_date')

    if len(your_ticker) == 0 or len(simfin_ticker) == 0:
        continue

    # Merge on date with tolerance
    merged = pd.merge_asof(
        your_ticker[['filing_date'] + [f[0] for f in field_pairs if f[0] in your_ticker.columns]],
        simfin_ticker[['filing_date'] + [f[1] for f in field_pairs if f[1] in simfin_ticker.columns]],
        on='filing_date',
        direction='nearest',
        tolerance=pd.Timedelta('30D'),
        suffixes=('_yours', '_simfin')
    )

    # Calculate differences for each field
    for your_col, simfin_col, field_name in field_pairs:
        your_data = merged.get(your_col + '_yours' if your_col + '_yours' in merged.columns else your_col)
        simfin_data = merged.get(simfin_col + '_simfin' if simfin_col + '_simfin' in merged.columns else simfin_col)

        if your_data is None or simfin_data is None:
            continue

        # Calculate percentage differences
        valid = (pd.notna(your_data)) & (pd.notna(simfin_data)) & (simfin_data != 0)

        if valid.sum() > 0:
            pct_diffs = ((your_data - simfin_data) / simfin_data.abs() * 100)[valid]

            results.append({
                'ticker': ticker,
                'field': field_name,
                'n_matches': valid.sum(),
                'mean_pct_diff': pct_diffs.mean(),
                'median_pct_diff': pct_diffs.median(),
                'abs_mean_pct_diff': pct_diffs.abs().mean(),
                'within_5pct': (pct_diffs.abs() <= 5).sum(),
                'within_10pct': (pct_diffs.abs() <= 10).sum(),
                'within_20pct': (pct_diffs.abs() <= 20).sum(),
            })

df_results = pd.DataFrame(results)

print("\n" + "="*80)
print("DATA QUALITY REPORT: Your Data vs SimFin Benchmark")
print("="*80)

if len(df_results) > 0:
    # Overall statistics
    print("\nOVERALL STATISTICS:")
    print(f"  Total comparisons: {len(df_results):,}")
    print(f"  Tickers analyzed: {df_results['ticker'].nunique()}")
    print(f"  Fields analyzed: {df_results['field'].nunique()}")

    # By field
    print("\nACCURACY BY FIELD:")
    print("-"*80)
    print(f"{'Field':20} {'Comparisons':>12} {'Median Diff':>12} {'Within 5%':>12} {'Within 10%':>12}")
    print("-"*80)

    for field in df_results['field'].unique():
        field_data = df_results[df_results['field'] == field]
        total_matches = field_data['n_matches'].sum()
        median_diff = field_data['median_pct_diff'].median()
        within_5 = field_data['within_5pct'].sum() / total_matches * 100 if total_matches > 0 else 0
        within_10 = field_data['within_10pct'].sum() / total_matches * 100 if total_matches > 0 else 0

        print(f"{field:20} {total_matches:>12,} {median_diff:>11.1f}% {within_5:>11.1f}% {within_10:>11.1f}%")

    # Best matches
    print("\n\nBEST MATCHES (tickers with <5% difference):")
    print("-"*80)

    good_matches = df_results[df_results['abs_mean_pct_diff'] < 5].groupby('ticker').agg({
        'abs_mean_pct_diff': 'mean',
        'n_matches': 'sum'
    }).sort_values('abs_mean_pct_diff').head(10)

    if len(good_matches) > 0:
        print(f"{'Ticker':10} {'Avg % Diff':>15} {'Total Matches':>15}")
        print("-"*80)
        for ticker, row in good_matches.iterrows():
            print(f"{ticker:10} {row['abs_mean_pct_diff']:>14.2f}% {row['n_matches']:>15.0f}")
    else:
        print("  No tickers with <5% average difference")

    # Problem areas
    print("\n\nLARGEST DISCREPANCIES (may indicate issues):")
    print("-"*80)

    bad_matches = df_results[df_results['abs_mean_pct_diff'] > 50].groupby('ticker').agg({
        'abs_mean_pct_diff': 'mean',
        'n_matches': 'sum'
    }).sort_values('abs_mean_pct_diff', ascending=False).head(10)

    if len(bad_matches) > 0:
        print(f"{'Ticker':10} {'Avg % Diff':>15} {'Total Matches':>15}")
        print("-"*80)
        for ticker, row in bad_matches.iterrows():
            print(f"{ticker:10} {row['abs_mean_pct_diff']:>14.1f}% {row['n_matches']:>15.0f}")

    # Overall distribution
    print("\n\nDISTRIBUTION OF ACCURACY:")
    print("-"*80)

    total_comparisons = df_results['n_matches'].sum()
    within_5 = df_results['within_5pct'].sum()
    within_10 = df_results['within_10pct'].sum()
    within_20 = df_results['within_20pct'].sum()

    print(f"  Within 5%:   {within_5:>6,} / {total_comparisons:>6,} = {within_5/total_comparisons*100:>5.1f}%")
    print(f"  Within 10%:  {within_10:>6,} / {total_comparisons:>6,} = {within_10/total_comparisons*100:>5.1f}%")
    print(f"  Within 20%:  {within_20:>6,} / {total_comparisons:>6,} = {within_20/total_comparisons*100:>5.1f}%")

    print("\n" + "="*80)
    print("INTERPRETATION:")
    print("  - >70% within 10%: EXCELLENT data quality")
    print("  - 50-70% within 10%: GOOD data quality")
    print("  - 30-50% within 10%: ACCEPTABLE (likely due to YTD vs Quarterly)")
    print("  - <30% within 10%: INVESTIGATE parsing issues")
    print("="*80)

else:
    print("No matching data found to compare!")

# Save detailed results
df_results.to_csv(r"D:\code\SEC_Fundamentals\quality_check_results.csv", index=False)
print(f"\nDetailed results saved to: quality_check_results.csv")
