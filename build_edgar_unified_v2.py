# -*- coding: utf-8 -*-
"""
Two-step pipeline:
  1) OrderDataFrame  — loads DuckDB, concept-tag mapping, YTD conversion
  2) FeaturePipeline — merges IS/BS/CF, computes investment factors

Usage:
    python -u build_edgar_unified_v2.py
"""
import warnings
warnings.filterwarnings('ignore')
import sys, os, io, time
sys.path.insert(0, r"D:\code\SEC_Fundamentals")

import pandas as pd
import numpy as np
import duckdb

BASE_DIR = r"D:\code\SEC_Fundamentals"
DB_PATH  = os.path.join(BASE_DIR, "sec_fundamentals.duckdb")

# ── Step 0: init OrderDataFrame pipeline ─────────────────────────
from OrderDataFrame import (IS_Hard_Mapping, BS_Hard_Mapping,
                            CS_Hard_Mapping, SECDataAggregator)
from FeaturePipeline import cook_unified_df, add_investment_measures_advanced

_real_stdout = sys.stdout

mappings = {
    'income':   IS_Hard_Mapping(),
    'balance':  BS_Hard_Mapping(),
    'cashflow': CS_Hard_Mapping(),
}
agg = SECDataAggregator(BASE_DIR, mappings, db_path=DB_PATH)


# ── Column bridge: Compustat names → FeaturePipeline names ───────
# After cook_unified_df, IS cols get "_is", BS get "_bs", CF get "_cs".
# FeaturePipeline expects e.g. totalrevenue_is, capitalexpenditures_cs, etc.

IS_RENAME = {
    'sale':        'totalrevenue',
    'cogs':        'costofrevenue',
    'gp':          'grossprofit',
    'oiadp':       'operatingincome',
    'ni':          'netincome',
    'xrd':         'researchanddevelopment',
    'xsga':        'sga',
    'txt':         'incometaxexpense',
    'pi':          'pretaxincome',
    'xint':        'interestexpense',
    'idit':        'interestincome',
    'epspx':       'epsbasic',
    'epsfx':       'epsdiluted',
    'csho_diluted':'sharesoutstandingdiluted',
    'csho_basic':  'sharesoutstandingbasic',
    'dvpsx_f':     'dividendpershare',
}

BS_RENAME = {
    'at':    'totalassets',
    'act':   'totalcurrentassets',
    'lct':   'totalcurrentliabilities',
    'seq':   'totalequity',
    'lt':    'totalliabilities',
    'che':   'cashandcashequivalents',
    'rect':  'accountsreceivable',
    'invt':  'inventory',
    'gdwl':  'goodwill',
    'intan': 'intangibleassetsnet',
    'ppent': 'propertyplantequipmentnet',
    'dlc':   'shorttermdebt',
    'dltt':  'longtermdebt',
    'ap':    'accountspayable',
}

CF_RENAME = {
    'capx':   'capitalexpenditures',
    'oancf':  'netcashprovidedbyoperatingactivities',
    'ivncf':  'netcashprovidedbyinvestingactivities',
    'fincf':  'netcashprovidedbyfinancingactivities',
    'dpc':    'depreciationamortization',
    'stkco':  'stockbasedcompensation',
    'dv':     'dividendspaid',
    'prstkc': 'repurchaseofstock',
}


def bridge_rename(df, rename_map):
    """Rename Compustat cols → FeaturePipeline cols, merge duplicates."""
    df = df.rename(columns=rename_map)
    if df.columns.duplicated().any():
        df = df.T.groupby(level=0).first().T
    # FeaturePipeline.manual_asof needs 'date'
    if 'date' not in df.columns and 'filing_date' in df.columns:
        df['date'] = df['filing_date']
    return df


# ── Step 1: Load all tickers via OrderDataFrame ──────────────────
con = duckdb.connect(DB_PATH, read_only=True)
all_tickers = sorted(con.execute(
    'SELECT DISTINCT ticker FROM raw_filings').fetchdf()['ticker'].tolist())
con.close()
print(f"Total tickers in DuckDB: {len(all_tickers)}", flush=True)

BATCH = 50
is_dfs, bs_dfs, cf_dfs = [], [], []
failures = []          # (statement, ticker, error) — reported, never silently dropped
t0 = time.time()


def _load_batch(stmt, rmap, batch):
    """Load one batch; if it fails, retry ticker by ticker so one bad ticker
    does not drop the other 49."""
    try:
        return [bridge_rename(agg.load_and_standardize(stmt, tickers=batch), rmap)]
    except Exception:
        out = []
        for t in batch:
            try:
                df = agg.load_and_standardize(stmt, tickers=[t])
                if not df.empty:
                    out.append(bridge_rename(df, rmap))
            except Exception as e:
                failures.append((stmt, t, repr(e)))
        return out


for i in range(0, len(all_tickers), BATCH):
    batch = all_tickers[i:i+BATCH]

    # Suppress fuzzy_map_col debug prints
    sys.stdout = io.StringIO()
    try:
        for stmt, rmap, store in [('income',   IS_RENAME, is_dfs),
                                   ('balance',  BS_RENAME, bs_dfs),
                                   ('cashflow', CF_RENAME, cf_dfs)]:
            store.extend(_load_batch(stmt, rmap, batch))
    finally:
        sys.stdout = _real_stdout

    done = min(i + BATCH, len(all_tickers))
    if done % 100 == 0 or done == len(all_tickers):
        elapsed = time.time() - t0
        print(f"  {done}/{len(all_tickers)} tickers loaded ({elapsed:.0f}s)",
              flush=True)

edgar_is = pd.concat(is_dfs, ignore_index=True) if is_dfs else pd.DataFrame()
edgar_bs = pd.concat(bs_dfs, ignore_index=True) if bs_dfs else pd.DataFrame()
edgar_cf = pd.concat(cf_dfs, ignore_index=True) if cf_dfs else pd.DataFrame()

if failures:
    print(f"\n  WARNING: {len(failures)} ticker/statement loads failed and are missing:")
    for stmt, t, err in failures[:20]:
        print(f"    {stmt:9s} {t:8s} {err[:120]}")

print(f"\n  IS: {edgar_is.shape} | {edgar_is['ticker'].nunique()} tickers")
print(f"  BS: {edgar_bs.shape} | {edgar_bs['ticker'].nunique()} tickers")
print(f"  CF: {edgar_cf.shape} | {edgar_cf['ticker'].nunique()} tickers",
      flush=True)


# ── Step 2: FeaturePipeline ──────────────────────────────────────
print("\nBuilding unified dataframe (cook_unified_df)...", flush=True)
edgar_unified = cook_unified_df(edgar_bs, edgar_is, edgar_cf)
print(f"  Shape: {edgar_unified.shape}, "
      f"Tickers: {edgar_unified['ticker'].nunique()}", flush=True)

# Aliases that FeaturePipeline may need
if 'depreciationamortization_cs' in edgar_unified.columns \
   and 'depreciationamortization_is' not in edgar_unified.columns:
    edgar_unified['depreciationamortization_is'] = \
        edgar_unified['depreciationamortization_cs']

if 'ebit_is' not in edgar_unified.columns \
   and 'operatingincome_is' in edgar_unified.columns:
    edgar_unified['ebit_is'] = edgar_unified['operatingincome_is']

print("Computing features (add_investment_measures_advanced)...", flush=True)
edgar_features = add_investment_measures_advanced(edgar_unified)

# ── Step 3: Post-processing targets (from FeaturePipeline __main__) ──
print("Adding target variables...", flush=True)
edgar_features = edgar_features.sort_values(
    ["ticker", "filing_date"], ascending=[True, True]).copy()

# NI growth target
ni_next = edgar_features.groupby("ticker")["netincome_is"].shift(-1)
edgar_features["ni_growth_next_ys"] = (
    (ni_next / edgar_features["netincome_is"]) - 1).clip(-5, 5)

# Revenue growth target
if "totalrevenue_is" in edgar_features.columns:
    rev_next = edgar_features.groupby("ticker")["totalrevenue_is"].shift(-1)
    edgar_features["rev_growth_next_ys"] = (
        (rev_next / edgar_features["totalrevenue_is"]) - 1).clip(-5, 5)

# Shareholder return proxy target
if "shareholder_return_proxy_xs" in edgar_features.columns:
    shr_next = edgar_features.groupby("ticker")[
        "shareholder_return_proxy_xs"].shift(-1)
    edgar_features["shareholder_return_proxy_next_ys"] = (
        (shr_next / edgar_features["shareholder_return_proxy_xs"]) - 1
    ).clip(-5, 5)
    edgar_features["shareholder_return_proxy_lag_xs"] = (
        edgar_features.groupby("ticker")[
            "shareholder_return_proxy_xs"].shift(1))

# Sector mapping
try:
    sector_map = pd.read_csv(os.path.join(BASE_DIR, 'sector_map.csv'))
    sector_dict = sector_map.set_index('ticker')['sector'].to_dict()
    edgar_features['sector'] = edgar_features['ticker'].map(sector_dict)
    n_mapped = edgar_features['sector'].notna().sum()
    print(f"  Sectors mapped: {n_mapped}/{len(edgar_features)} rows", flush=True)
except Exception as e:
    print(f"  Sector mapping skipped: {e}", flush=True)

feat_cols = sorted(c for c in edgar_features.columns
                   if c.endswith('_xs') or c.endswith('_ys'))
print(f"  Derived features: {len(feat_cols)}", flush=True)

out_path = os.path.join(BASE_DIR, 'edgar_unified_with_features.csv')
edgar_features.to_csv(out_path, index=False)

# ── Summary ──────────────────────────────────────────────────────
elapsed = time.time() - t0
print(f"\n{'='*70}")
print(f"DONE in {elapsed:.0f}s")
print(f"  Output: {out_path}")
print(f"  Shape:  {edgar_features.shape}")
print(f"  Tickers: {edgar_features['ticker'].nunique()}")
print(f"{'='*70}")

print("\nFeature coverage (% non-null):")
for f in feat_cols:
    pct = edgar_features[f].notna().mean() * 100
    print(f"  {f:40s}: {pct:5.1f}%")

# Compare with SimFin if available
simfin_path = os.path.join(BASE_DIR, 'simfin_unified_with_features.csv')
if os.path.exists(simfin_path):
    print(f"\n{'='*70}")
    print("COMPARISON vs SimFin features")
    print(f"{'='*70}")

    sf = pd.read_csv(simfin_path)
    sf['filing_date'] = pd.to_datetime(sf['filing_date'])
    edgar_features['filing_date'] = pd.to_datetime(edgar_features['filing_date'])

    key_feats = ['sgc_rate_xs', 'gross_prof_xs', 'op_prof_xs', 'leverage_xs',
                 'rev_mom_xs', 'capex_vol_base_xs', 'asset_growth_xs',
                 'accruals_bs_ratio_xs']
    key_feats = [f for f in key_feats
                 if f in edgar_features.columns and f in sf.columns]

    common = set(edgar_features['ticker'].unique()) & set(sf['ticker'].unique())
    print(f"Common tickers: {len(common)}")

    for feat in key_feats:
        e_latest = edgar_features.sort_values('filing_date').groupby('ticker')[feat].last()
        s_latest = sf.sort_values('filing_date').groupby('ticker')[feat].last()
        both = pd.DataFrame({'edgar': e_latest, 'simfin': s_latest}).dropna()
        both = both[both.index.isin(common)]
        if len(both) == 0:
            continue
        corr = both['edgar'].corr(both['simfin'])
        mae = (both['edgar'] - both['simfin']).abs().mean()
        print(f"  {feat:30s}: corr={corr:.3f}  MAE={mae:.4f}  n={len(both)}")

print("\nDone!")
