# -*- coding: utf-8 -*-
"""
Build a unified SimFin dataframe and run it through the FeaturePipeline.
Then compare derived features against our Edgar extraction.
"""
import warnings
warnings.filterwarnings('ignore')
import pandas as pd
import numpy as np
import os
import sys

sys.path.insert(0, r"D:\code\SEC_Fundamentals")
from FeaturePipeline import cook_unified_df, add_investment_measures_advanced

BASE_DIR = r"D:\code\SEC_Fundamentals"

# ============================================================
# 1) Load SimFin data
# ============================================================
print("Loading SimFin data...")

is_df = pd.read_csv(os.path.join(BASE_DIR, 'income_statement.csv'))
bs_df = pd.read_csv(os.path.join(BASE_DIR, 'balance_sheet.csv'))
cf_df = pd.read_csv(os.path.join(BASE_DIR, 'cashflow_statement.csv'))

# Drop index column
for df in [is_df, bs_df, cf_df]:
    if 'Unnamed: 0' in df.columns:
        df.drop(columns='Unnamed: 0', inplace=True)

# Remove corrupted rows (tuples in date column)
for df in [is_df, bs_df, cf_df]:
    bad = df['date'].str.contains(r'\(', na=False)
    if bad.any():
        df.drop(df[bad].index, inplace=True)

# cook_unified_df needs both 'filing_date' and 'date'
# (clean_and_sort checks for filing_date, manual_asof sorts by date)
for df in [is_df, bs_df, cf_df]:
    df['filing_date'] = df['date']

print(f"  IS: {is_df.shape} | {is_df['ticker'].nunique()} tickers")
print(f"  BS: {bs_df.shape} | {bs_df['ticker'].nunique()} tickers")
print(f"  CF: {cf_df.shape} | {cf_df['ticker'].nunique()} tickers")

# ============================================================
# 2) Create unified dataframe
# ============================================================
print("\nBuilding unified dataframe...")

df_unified = cook_unified_df(bs_df, is_df, cf_df)

print(f"  Unified shape: {df_unified.shape}")
print(f"  Tickers: {df_unified['ticker'].nunique()}")
print(f"  Date range: {df_unified['filing_date'].min()} to {df_unified['filing_date'].max()}")

# Check what columns we got
is_cols = [c for c in df_unified.columns if c.endswith('_is')]
bs_cols = [c for c in df_unified.columns if c.endswith('_bs')]
cs_cols = [c for c in df_unified.columns if c.endswith('_cs')]
print(f"  IS columns ({len(is_cols)}): {is_cols[:10]}")
print(f"  BS columns ({len(bs_cols)}): {bs_cols[:10]}")
print(f"  CS columns ({len(cs_cols)}): {cs_cols[:10]}")

# ============================================================
# 2b) Fix column mappings - pipeline expects certain columns
# ============================================================
# Depreciation is in CF for SimFin, but pipeline expects it in IS
if 'depreciationamortization_cs' in df_unified.columns and 'depreciationamortization_is' not in df_unified.columns:
    df_unified['depreciationamortization_is'] = df_unified['depreciationamortization_cs']

# Pipeline expects ebit_is - create from operatingincome if missing
if 'ebit_is' not in df_unified.columns and 'operatingincome_is' in df_unified.columns:
    df_unified['ebit_is'] = df_unified['operatingincome_is']

# ============================================================
# 3) Run through FeaturePipeline
# ============================================================
print("\nComputing derived features...")

try:
    df_features = add_investment_measures_advanced(df_unified)

    # Get all derived feature columns (ending with _xs or _ys)
    feat_cols = [c for c in df_features.columns if c.endswith('_xs') or c.endswith('_ys')]
    print(f"  Derived features ({len(feat_cols)}):")
    for c in feat_cols:
        non_nan = df_features[c].notna().sum()
        print(f"    {c:40s} {non_nan:5d} non-NaN ({non_nan/len(df_features)*100:.0f}%)")

    # Save
    out_path = os.path.join(BASE_DIR, 'simfin_unified_with_features.csv')
    df_features.to_csv(out_path, index=False)
    print(f"\nSaved to: {out_path}")

    # ============================================================
    # 4) Show sample for a few tickers
    # ============================================================
    print("\n" + "="*70)
    print("Sample derived features (last observation per ticker):")
    print("="*70)

    sample_tickers = ['AAPL', 'AMZN', 'GOOGL', 'MSFT', 'META']
    sample_tickers = [t for t in sample_tickers if t in df_features['ticker'].values]

    if sample_tickers:
        latest = df_features.sort_values('filing_date').groupby('ticker').last()
        show_feats = ['sgc_rate_xs', 'gross_prof_xs', 'op_prof_xs', 'leverage_xs',
                      'rev_mom_xs', 'capex_vol_base_xs', 'margin_stability_score_xs']
        show_feats = [f for f in show_feats if f in latest.columns]

        if show_feats:
            print(latest.loc[latest.index.isin(sample_tickers), show_feats].to_string())

except Exception as e:
    import traceback
    print(f"Error in feature pipeline: {e}")
    traceback.print_exc()
