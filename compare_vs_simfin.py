# -*- coding: utf-8 -*-
"""
Compare our SEC pipeline output vs SimFin for AAPL, MSFT, XOM, GOOGL.
Displays side-by-side income statement and cashflow statement.

Usage:
    python compare_vs_simfin.py
"""
import sys, os, warnings
sys.path.insert(0, r"D:\code\SEC_Fundamentals")
warnings.filterwarnings('ignore')

import pandas as pd
import numpy as np

pd.set_option('display.float_format', lambda x: f'{x:,.0f}' if pd.notna(x) and abs(x) > 1000 else f'{x:.2f}')
pd.set_option('display.max_rows', 200)
pd.set_option('display.width', 250)
pd.set_option('display.max_columns', 30)

BASE_DIR = r"D:\code\SEC_Fundamentals"
DB_PATH  = os.path.join(BASE_DIR, "sec_fundamentals.duckdb")
TICKERS  = ['AAPL', 'MSFT', 'XOM', 'GOOGL']

# Ticker mapping: our pipeline ticker -> SimFin ticker
SIMFIN_TICKER_MAP = {'GOOGL': 'GOOG'}

# -- Load our pipeline --------------------------------------------------------
from OrderDataFrame import IS_Hard_Mapping, BS_Hard_Mapping, CS_Hard_Mapping, SECDataAggregator

mappings = {
    'income':   IS_Hard_Mapping(),
    'balance':  BS_Hard_Mapping(),
    'cashflow': CS_Hard_Mapping(),
}
agg = SECDataAggregator(BASE_DIR, mappings, db_path=DB_PATH)

print("Loading our pipeline...")
py_inc = agg.load_and_standardize('income', tickers=TICKERS)
py_cf  = agg.load_and_standardize('cashflow', tickers=TICKERS)
print(f"  Income:   {py_inc.shape}")
print(f"  Cashflow: {py_cf.shape}")

# -- Load SimFin --------------------------------------------------------------
sf_inc = pd.read_csv(os.path.join(BASE_DIR, 'simfin_data/simfin_income_statement_processed.csv'))
sf_cf  = pd.read_csv(os.path.join(BASE_DIR, 'simfin_data/simfin_cashflow_statement_processed.csv'))
# Map SimFin tickers to match our pipeline (e.g. GOOG -> GOOGL)
reverse_ticker_map = {v: k for k, v in SIMFIN_TICKER_MAP.items()}
sf_inc['ticker'] = sf_inc['ticker'].replace(reverse_ticker_map)
sf_cf['ticker']  = sf_cf['ticker'].replace(reverse_ticker_map)
sf_inc = sf_inc[sf_inc['ticker'].isin(TICKERS)].copy()
sf_cf  = sf_cf[sf_cf['ticker'].isin(TICKERS)].copy()

# -- Normalize dates ----------------------------------------------------------
for df in [py_inc, py_cf]:
    df['filing_date'] = pd.to_datetime(df['filing_date']).dt.strftime('%Y-%m-%d')
for df in [sf_inc, sf_cf]:
    df['filing_date'] = pd.to_datetime(df['filing_date']).dt.strftime('%Y-%m-%d')


def pct_diff(a, b):
    """Percentage difference using abs values (ignores sign convention).
    Returns NaN when both are NaN or denominator is 0."""
    a_abs = np.abs(np.asarray(a, dtype=float))
    b_abs = np.abs(np.asarray(b, dtype=float))
    with np.errstate(divide='ignore', invalid='ignore'):
        result = np.where(
            (np.isfinite(a_abs)) & (np.isfinite(b_abs)) & (b_abs != 0),
            (a_abs - b_abs) / b_abs * 100,
            np.nan
        )
    return result


# ═══════════════════════════════════════════════════════════════════════════════
# INCOME STATEMENT
# ═══════════════════════════════════════════════════════════════════════════════
print("\n" + "=" * 120)
print("INCOME STATEMENT COMPARISON: Our Pipeline (PY) vs SimFin (SF)")
print("=" * 120)

sf_inc_r = sf_inc.rename(columns={
    'Revenue': 'sale', 'Cost of Revenue': 'cogs', 'Gross Profit': 'gp',
    'Net Income': 'ni', 'Operating Income (Loss)': 'oiadp',
    'Pretax Income (Loss)': 'pi',
    'Income Tax (Expense) Benefit, Net': 'txt',
    'Selling, General & Administrative': 'xsga',
    'Research & Development': 'xrd',
    'Interest Expense, Net': 'xint',
    'Non-Operating Income (Loss)': 'nopi',
    'Fiscal Period': 'period',
})

IS_FIELDS = ['sale', 'cogs', 'gp', 'ni', 'oiadp', 'pi', 'txt', 'xsga', 'xrd']

for tkr in TICKERS:
    py_t = py_inc[py_inc['ticker'] == tkr][['filing_date', 'form'] + IS_FIELDS].copy()
    sf_t = sf_inc_r[sf_inc_r['ticker'] == tkr][['filing_date', 'period'] + IS_FIELDS].copy()

    merged = py_t.merge(sf_t, on='filing_date', suffixes=('_PY', '_SF'), how='outer', indicator=True)
    n_both = (merged['_merge'] == 'both').sum()
    n_py   = (merged['_merge'] == 'left_only').sum()
    n_sf   = (merged['_merge'] == 'right_only').sum()

    print(f"\n{'-' * 100}")
    print(f"  {tkr}: matched={n_both}, PY-only={n_py}, SF-only={n_sf}")
    print(f"{'-' * 100}")

    both = merged[merged['_merge'] == 'both'].sort_values('filing_date').copy()
    if both.empty:
        print("  No overlapping filings!")
        continue

    # Build display table
    display = pd.DataFrame({'date': both['filing_date'], 'form': both['form']})
    for f in IS_FIELDS:
        py_col = f'{f}_PY' if f'{f}_PY' in both.columns else f
        sf_col = f'{f}_SF' if f'{f}_SF' in both.columns else f
        if py_col in both.columns and sf_col in both.columns:
            display[f'{f}_PY'] = both[py_col].values
            display[f'{f}_SF'] = both[sf_col].values
            display[f'{f}_%'] = pct_diff(both[py_col].values, both[sf_col].values)

    print(display.to_string(index=False))

    # Summary stats
    print(f"\n  Match rates (within 1%):")
    for f in IS_FIELDS:
        pct_col = f'{f}_%'
        if pct_col in display.columns:
            vals = display[pct_col].dropna()
            if len(vals) > 0:
                n_close = (vals.abs() < 1).sum()
                n_exact = (vals.abs() < 0.01).sum()
                print(f"    {f:8s}: {n_exact:2d}/{len(vals)} exact, {n_close:2d}/{len(vals)} <1%")


# ═══════════════════════════════════════════════════════════════════════════════
# CASHFLOW STATEMENT
# ═══════════════════════════════════════════════════════════════════════════════
print("\n" + "=" * 120)
print("CASHFLOW STATEMENT COMPARISON: Our Pipeline (PY) vs SimFin (SF)")
print("=" * 120)

# Map SimFin CF columns to our names
CF_MAP = {
    'Net Cash from Operating Activities': 'opcf',
    'Change in Fixed Assets & Intangibles': 'capex',
    'Depreciation & Amortization': 'da',
    'Net Cash from Investing Activities': 'inv_cf',
    'Net Cash from Financing Activities': 'fin_cf',
    'Dividends Paid': 'div_paid',
    'Net Change in Cash': 'net_cash',
}
PY_CF_MAP = {
    # New concept-tag-based Compustat names
    'oancf': 'opcf',
    'capx': 'capex',
    'dpc': 'da',
    'ivncf': 'inv_cf',
    'fincf': 'fin_cf',
    'dv': 'div_paid',
    'stkco': 'sbc',
    # Legacy label-based names (fallback for filings without concept tags)
    'netcashprovidedbyoperatingactivities': 'opcf',
    'capitalexpenditures': 'capex',
    'depreciationamortization': 'da',
    'netcashprovidedbyinvestingactivities': 'inv_cf',
    'netcashprovidedbyfinancingactivities': 'fin_cf',
    'dividendspaid': 'div_paid',
    'stockbasedcompensation': 'sbc',
}

def _merge_cf_dupes(df, rename_map):
    """Rename columns via rename_map, then merge any duplicates (e.g. capx + capitalexpenditures -> capex)."""
    df = df.rename(columns=rename_map)
    # Group duplicate columns: sum non-NaN, prefer the one with data
    if df.columns.duplicated().any():
        df = df.T.groupby(level=0).first().T
    return df

CF_FIELDS = ['opcf', 'capex', 'da', 'inv_cf', 'fin_cf']

sf_cf_r = sf_cf.rename(columns=CF_MAP)
py_cf_r = _merge_cf_dupes(py_cf, PY_CF_MAP)

for tkr in TICKERS:
    py_t = py_cf_r[py_cf_r['ticker'] == tkr][['filing_date', 'form'] + [c for c in CF_FIELDS if c in py_cf_r.columns]].copy()
    sf_t = sf_cf_r[sf_cf_r['ticker'] == tkr][['filing_date'] + [c for c in CF_FIELDS if c in sf_cf_r.columns]].copy()

    merged = py_t.merge(sf_t, on='filing_date', suffixes=('_PY', '_SF'), how='outer', indicator=True)
    n_both = (merged['_merge'] == 'both').sum()
    n_py   = (merged['_merge'] == 'left_only').sum()
    n_sf   = (merged['_merge'] == 'right_only').sum()

    print(f"\n{'-' * 100}")
    print(f"  {tkr}: matched={n_both}, PY-only={n_py}, SF-only={n_sf}")
    print(f"{'-' * 100}")

    both = merged[merged['_merge'] == 'both'].sort_values('filing_date').copy()
    if both.empty:
        print("  No overlapping filings!")
        continue

    display = pd.DataFrame({'date': both['filing_date'], 'form': both['form']})
    for f in CF_FIELDS:
        py_col = f'{f}_PY' if f'{f}_PY' in both.columns else f
        sf_col = f'{f}_SF' if f'{f}_SF' in both.columns else f
        if py_col in both.columns and sf_col in both.columns:
            display[f'{f}_PY'] = both[py_col].values
            display[f'{f}_SF'] = both[sf_col].values
            display[f'{f}_%'] = pct_diff(both[py_col].values, both[sf_col].values)

    print(display.to_string(index=False))

    print(f"\n  Match rates (within 1%):")
    for f in CF_FIELDS:
        pct_col = f'{f}_%'
        if pct_col in display.columns:
            vals = display[pct_col].dropna()
            if len(vals) > 0:
                n_close = (vals.abs() < 1).sum()
                n_exact = (vals.abs() < 0.01).sum()
                print(f"    {f:8s}: {n_exact:2d}/{len(vals)} exact, {n_close:2d}/{len(vals)} <1%")

print("\n" + "=" * 120)
print("DONE")
print("=" * 120)
