# -*- coding: utf-8 -*-
"""
Compare your SEC-parsed data against SimFin benchmark data.
Identifies differences and potential parsing issues.
"""

import pandas as pd
import numpy as np
from pathlib import Path


def load_data():
    """Load your data and SimFin benchmark data."""

    your_data_path = Path(r"D:\code\SEC_Fundamentals\summary_statement\summary_statement_with_features.csv")
    simfin_path = Path(r"D:\code\SEC_Fundamentals\simfin_data\simfin_unified_quarterly.csv")

    if not your_data_path.exists():
        raise FileNotFoundError(f"Your data not found: {your_data_path}")

    if not simfin_path.exists():
        raise FileNotFoundError(
            f"SimFin data not found. Run download_simfin_benchmark.py first!"
        )

    your_df = pd.read_csv(your_data_path)
    simfin_df = pd.read_csv(simfin_path)

    # Ensure dates are datetime
    your_df['filing_date'] = pd.to_datetime(your_df['filing_date'])
    simfin_df['filing_date'] = pd.to_datetime(simfin_df['filing_date'])

    return your_df, simfin_df


def match_common_fields():
    """
    Map your column names to SimFin column names.
    Returns dictionary of {your_column: simfin_column}
    """

    # Common mappings (you may need to adjust these based on actual column names)
    field_mappings = {
        # Income Statement
        'totalrevenue_is': 'revenue_is',
        'netincome_is': 'netincome_is',
        'costofrevenue_is': 'costofrevenue_is',
        'operatingincome_is': 'operatingincome_is',

        # Balance Sheet
        'totalassets_bs': 'totalassets_bs',
        'totalliabilities_bs': 'totalliabilities_bs',
        'totalequity_bs': 'shareholdersequity_bs',
        'cashandcashequivalents_bs': 'cashandcashequivalents_bs',

        # Cash Flow
        'netcashprovidedbyoperatingactivities_cs': 'netcashfromoperations_cs',
    }

    return field_mappings


def compare_ticker_over_time(your_df, simfin_df, ticker, field_your, field_simfin):
    """
    Compare a specific field for a ticker over time.

    Returns:
    --------
    pd.DataFrame with comparison metrics
    """

    # Get data for this ticker
    your_ticker = your_df[your_df['ticker'] == ticker].copy()
    simfin_ticker = simfin_df[simfin_df['ticker'] == ticker].copy()

    # Merge on filing_date (or closest date)
    merged = pd.merge_asof(
        your_ticker.sort_values('filing_date')[['filing_date', field_your]],
        simfin_ticker.sort_values('filing_date')[['filing_date', field_simfin]],
        on='filing_date',
        direction='nearest',
        tolerance=pd.Timedelta('30D')
    )

    # Calculate differences
    merged['difference'] = merged[field_your] - merged[field_simfin]
    merged['pct_difference'] = (merged['difference'] / merged[field_simfin].abs()) * 100
    merged['pct_difference'] = merged['pct_difference'].replace([np.inf, -np.inf], np.nan)

    return merged


def analyze_all_tickers(your_df, simfin_df, field_your, field_simfin):
    """
    Analyze a field across all common tickers.
    """

    # Find common tickers
    common_tickers = set(your_df['ticker']) & set(simfin_df['ticker'])

    results = []

    for ticker in common_tickers:
        comparison = compare_ticker_over_time(
            your_df, simfin_df, ticker, field_your, field_simfin
        )

        if not comparison.empty:
            # Calculate summary stats
            results.append({
                'ticker': ticker,
                'n_matches': len(comparison.dropna()),
                'mean_pct_diff': comparison['pct_difference'].mean(),
                'median_pct_diff': comparison['pct_difference'].median(),
                'max_abs_pct_diff': comparison['pct_difference'].abs().max(),
                'large_diffs': (comparison['pct_difference'].abs() > 10).sum()
            })

    return pd.DataFrame(results).sort_values('mean_pct_diff', ascending=False)


def generate_benchmark_report(your_df, simfin_df):
    """
    Generate comprehensive benchmark report.
    """

    print("\n" + "="*80)
    print("BENCHMARK REPORT: Your SEC Data vs. SimFin")
    print("="*80)

    # Get common tickers
    your_tickers = set(your_df['ticker'])
    simfin_tickers = set(simfin_df['ticker'])
    common = your_tickers & simfin_tickers

    print(f"\n1. COVERAGE:")
    print(f"   Your data:        {len(your_df):,} rows, {len(your_tickers):,} tickers")
    print(f"   SimFin data:      {len(simfin_df):,} rows, {len(simfin_tickers):,} tickers")
    print(f"   Common tickers:   {len(common):,}")

    # Field comparison
    print(f"\n2. COMMON FIELDS ANALYSIS:")

    field_mappings = match_common_fields()

    for your_field, simfin_field in list(field_mappings.items())[:3]:  # Test first 3 fields

        if your_field in your_df.columns and simfin_field in simfin_df.columns:
            print(f"\n   Field: {your_field} vs {simfin_field}")

            analysis = analyze_all_tickers(your_df, simfin_df, your_field, simfin_field)

            if not analysis.empty:
                print(f"   Analyzed {len(analysis)} tickers")
                print(f"   Median % difference: {analysis['median_pct_diff'].median():.2f}%")
                print(f"   Tickers with >10% diff: {(analysis['mean_pct_diff'].abs() > 10).sum()}")

                # Show top differences
                if len(analysis) > 0:
                    print(f"\n   Top 5 tickers with largest differences:")
                    top_diffs = analysis.nlargest(5, 'mean_pct_diff')[
                        ['ticker', 'mean_pct_diff', 'n_matches']
                    ]
                    print(top_diffs.to_string(index=False))

    # Sample detailed comparison
    if common:
        sample_ticker = list(common)[0]
        print(f"\n3. DETAILED EXAMPLE (Ticker: {sample_ticker}):")

        for your_field, simfin_field in list(field_mappings.items())[:2]:
            if your_field in your_df.columns and simfin_field in simfin_df.columns:
                comp = compare_ticker_over_time(
                    your_df, simfin_df, sample_ticker, your_field, simfin_field
                )

                if not comp.empty:
                    print(f"\n   {your_field}:")
                    print(comp[['filing_date', your_field, simfin_field, 'pct_difference']].tail(5).to_string(index=False))

    print("\n" + "="*80)
    print("INTERPRETATION:")
    print("  - <5% difference: Excellent match")
    print("  - 5-10% difference: Good, minor variations")
    print("  - >10% difference: Investigate - possible parsing issue")
    print("="*80)


# ==============================================================================
# Main execution
# ==============================================================================

if __name__ == "__main__":

    try:
        print("Loading data...")
        your_df, simfin_df = load_data()

        print(f"Loaded your data: {len(your_df):,} rows")
        print(f"Loaded SimFin data: {len(simfin_df):,} rows")

        # Generate report
        generate_benchmark_report(your_df, simfin_df)

        # Save detailed comparison for manual review
        print("\nGenerating detailed comparison file...")

        # Example: Compare total revenue for all common tickers
        field_mappings = match_common_fields()

        if 'totalrevenue_is' in your_df.columns:
            your_field = 'totalrevenue_is'
            simfin_field = field_mappings.get(your_field, 'revenue_is')

            if simfin_field in simfin_df.columns:
                detailed = analyze_all_tickers(your_df, simfin_df, your_field, simfin_field)

                output_path = Path(r"D:\code\SEC_Fundamentals\benchmark_comparison_results.csv")
                detailed.to_csv(output_path, index=False)
                print(f"Saved detailed comparison to: {output_path}")

    except FileNotFoundError as e:
        print(f"\nERROR: {e}")
        print("\nPlease run download_simfin_benchmark.py first to get SimFin data!")
    except Exception as e:
        print(f"\nERROR: {e}")
        import traceback
        traceback.print_exc()
