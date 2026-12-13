# -*- coding: utf-8 -*-
"""
Compare our SEC pipeline vs SimFin for ALL overlapping tickers.
Produces a CSV summary with match rates per ticker per field.

Usage:
    python compare_all_tickers.py
"""
import sys, os, warnings, time, io
sys.path.insert(0, r"D:\code\SEC_Fundamentals")
warnings.filterwarnings('ignore')

import pandas as pd
import numpy as np

# Suppress fuzzy_map_col debug prints during batch run
_real_stdout = sys.stdout

BASE_DIR = r"D:\code\SEC_Fundamentals"
DB_PATH = os.path.join(BASE_DIR, "sec_fundamentals.duckdb")

from OrderDataFrame import IS_Hard_Mapping, BS_Hard_Mapping, CS_Hard_Mapping, SECDataAggregator

mappings = {
    'income': IS_Hard_Mapping(),
    'balance': BS_Hard_Mapping(),
    'cashflow': CS_Hard_Mapping(),
}
agg = SECDataAggregator(BASE_DIR, mappings, db_path=DB_PATH)

SIMFIN_TICKER_MAP = {'GOOGL': 'GOOG'}
REVERSE_TICKER_MAP = {v: k for k, v in SIMFIN_TICKER_MAP.items()}

# ---------- SimFin loaders ----------
def load_sf_is(sf_type):
    fmap = {
        'general': 'simfin_data/us-income-quarterly.csv',
        'bank': 'simfin_data/us-income-banks-quarterly.csv',
        'insurance': 'simfin_data/us-income-insurance-quarterly.csv',
    }
    df = pd.read_csv(os.path.join(BASE_DIR, fmap[sf_type]), sep=';')
    df['Ticker'] = df['Ticker'].replace(REVERSE_TICKER_MAP)
    df['filing_date'] = pd.to_datetime(df['Publish Date']).dt.strftime('%Y-%m-%d')
    return df

def load_sf_cf(sf_type):
    fmap = {
        'general': 'simfin_data/us-cashflow-quarterly.csv',
        'bank': 'simfin_data/us-cashflow-banks-quarterly.csv',
        'insurance': 'simfin_data/us-cashflow-insurance-quarterly.csv',
    }
    df = pd.read_csv(os.path.join(BASE_DIR, fmap[sf_type]), sep=';')
    df['Ticker'] = df['Ticker'].replace(REVERSE_TICKER_MAP)
    df['filing_date'] = pd.to_datetime(df['Publish Date']).dt.strftime('%Y-%m-%d')
    return df

# ---------- Field mappings ----------
IS_SF_MAP_GENERAL = {
    'Revenue': 'sale', 'Cost of Revenue': 'cogs', 'Gross Profit': 'gp',
    'Net Income': 'ni', 'Operating Income (Loss)': 'oiadp',
    'Pretax Income (Loss)': 'pi', 'Income Tax (Expense) Benefit, Net': 'txt',
    'Selling, General & Administrative': 'xsga', 'Research & Development': 'xrd',
}
IS_SF_MAP_BANK = {
    'Revenue': 'sale', 'Pretax Income (Loss)': 'pi',
    'Income Tax (Expense) Benefit, Net': 'txt', 'Net Income': 'ni',
}
IS_SF_MAP_INSURANCE = {
    'Revenue': 'sale', 'Pretax Income (Loss)': 'pi',
    'Income Tax (Expense) Benefit, Net': 'txt', 'Net Income': 'ni',
    'Operating Income (Loss)': 'oiadp',
}

IS_FIELDS_GENERAL = ['sale', 'cogs', 'gp', 'ni', 'oiadp', 'pi', 'txt', 'xsga', 'xrd']
IS_FIELDS_BANK = ['sale', 'pi', 'txt', 'ni']
IS_FIELDS_INSURANCE = ['sale', 'pi', 'txt', 'ni', 'oiadp']

CF_SF_MAP = {
    'Net Cash from Operating Activities': 'opcf',
    'Change in Fixed Assets & Intangibles': 'capex',
    'Depreciation & Amortization': 'da',
    'Net Cash from Investing Activities': 'inv_cf',
    'Net Cash from Financing Activities': 'fin_cf',
}
PY_CF_MAP = {
    'oancf': 'opcf', 'capx': 'capex', 'dpc': 'da',
    'ivncf': 'inv_cf', 'fincf': 'fin_cf',
    'netcashprovidedbyoperatingactivities': 'opcf',
    'capitalexpenditures': 'capex', 'depreciationamortization': 'da',
    'netcashprovidedbyinvestingactivities': 'inv_cf',
    'netcashprovidedbyfinancingactivities': 'fin_cf',
}
CF_FIELDS = ['opcf', 'capex', 'da', 'inv_cf', 'fin_cf']


def pct_diff(a, b):
    a_abs = np.abs(np.asarray(a, dtype=float))
    b_abs = np.abs(np.asarray(b, dtype=float))
    with np.errstate(divide='ignore', invalid='ignore'):
        return np.where(
            (np.isfinite(a_abs)) & (np.isfinite(b_abs)) & (b_abs != 0),
            (a_abs - b_abs) / b_abs * 100, np.nan)


def merge_cf_dupes(df):
    df = df.rename(columns=PY_CF_MAP)
    if df.columns.duplicated().any():
        df = df.T.groupby(level=0).first().T
    return df


def score_fields(merged, fields, suffix_py='_PY', suffix_sf='_SF'):
    """Return dict of {field: (n_matched, n_exact, n_close)} for each field."""
    results = {}
    for f in fields:
        py_col = f'{f}{suffix_py}'
        sf_col = f'{f}{suffix_sf}'
        if py_col in merged.columns and sf_col in merged.columns:
            vals = pd.Series(pct_diff(merged[py_col].values, merged[sf_col].values)).dropna()
            if len(vals) > 0:
                results[f] = (len(vals), int((vals.abs() < 0.01).sum()), int((vals.abs() < 1).sum()))
            else:
                results[f] = (0, 0, 0)
        else:
            results[f] = (0, 0, 0)
    return results


def compare_ticker(tkr, sf_type, sf_is_data, sf_cf_data):
    """Compare one ticker. Returns dict with match stats."""
    row = {'ticker': tkr, 'type': sf_type, 'is_matched': 0, 'cf_matched': 0}

    # Suppress debug prints from fuzzy_map_col
    sys.stdout = io.StringIO()
    try:
        return _compare_ticker_inner(tkr, sf_type, sf_is_data, sf_cf_data, row)
    finally:
        sys.stdout = _real_stdout


def _compare_ticker_inner(tkr, sf_type, sf_is_data, sf_cf_data, row):
    # --- IS ---
    try:
        py_inc = agg.load_and_standardize('income', tickers=[tkr])
        py_inc['filing_date'] = pd.to_datetime(py_inc['filing_date']).dt.strftime('%Y-%m-%d')
    except Exception:
        return row

    if sf_type == 'general':
        sf_map, is_fields = IS_SF_MAP_GENERAL, IS_FIELDS_GENERAL
    elif sf_type == 'bank':
        sf_map, is_fields = IS_SF_MAP_BANK, IS_FIELDS_BANK
    else:
        sf_map, is_fields = IS_SF_MAP_INSURANCE, IS_FIELDS_INSURANCE

    sf_is_tkr = sf_is_data[sf_is_data['Ticker'] == tkr].rename(columns=sf_map)
    py_t = py_inc[['filing_date'] + [c for c in is_fields if c in py_inc.columns]].copy()
    sf_t = sf_is_tkr[['filing_date'] + [c for c in is_fields if c in sf_is_tkr.columns]].copy()
    merged_is = py_t.merge(sf_t, on='filing_date', suffixes=('_PY', '_SF'))
    row['is_matched'] = len(merged_is)

    if len(merged_is) > 0:
        scores = score_fields(merged_is, is_fields)
        for f, (n, exact, close) in scores.items():
            row[f'is_{f}_n'] = n
            row[f'is_{f}_exact'] = exact
            row[f'is_{f}_close'] = close

    # --- CF ---
    try:
        py_cf = agg.load_and_standardize('cashflow', tickers=[tkr])
        py_cf['filing_date'] = pd.to_datetime(py_cf['filing_date']).dt.strftime('%Y-%m-%d')
        py_cf = merge_cf_dupes(py_cf)
    except Exception:
        return row

    sf_cf_tkr = sf_cf_data[sf_cf_data['Ticker'] == tkr].rename(columns=CF_SF_MAP)
    py_t2 = py_cf[['filing_date'] + [c for c in CF_FIELDS if c in py_cf.columns]].copy()
    sf_t2 = sf_cf_tkr[['filing_date'] + [c for c in CF_FIELDS if c in sf_cf_tkr.columns]].copy()
    merged_cf = py_t2.merge(sf_t2, on='filing_date', suffixes=('_PY', '_SF'))
    row['cf_matched'] = len(merged_cf)

    if len(merged_cf) > 0:
        scores = score_fields(merged_cf, CF_FIELDS)
        for f, (n, exact, close) in scores.items():
            row[f'cf_{f}_n'] = n
            row[f'cf_{f}_exact'] = exact
            row[f'cf_{f}_close'] = close

    return row


# ---------- Main ----------
import duckdb
con = duckdb.connect(DB_PATH, read_only=True)
our_tickers = set(con.execute('SELECT DISTINCT ticker FROM raw_filings').fetchdf()['ticker'].tolist())
con.close()

# Load all SimFin data upfront
print("Loading SimFin data...")
sf_is_gen = load_sf_is('general')
sf_cf_gen = load_sf_cf('general')
sf_is_bank = load_sf_is('bank')
sf_cf_bank = load_sf_cf('bank')
sf_is_ins = load_sf_is('insurance')
sf_cf_ins = load_sf_cf('insurance')

# Build ticker lists
gen_tickers = sorted(our_tickers & set(sf_is_gen['Ticker'].unique()))
bank_tickers = sorted(our_tickers & set(sf_is_bank['Ticker'].unique()))
ins_tickers = sorted(our_tickers & set(sf_is_ins['Ticker'].unique()))

# Remove bank/insurance tickers from general list to avoid double-counting
bank_set = set(bank_tickers)
ins_set = set(ins_tickers)
gen_only = [t for t in gen_tickers if t not in bank_set and t not in ins_set]

total = len(gen_only) + len(bank_tickers) + len(ins_tickers)
print(f"Tickers to compare: {len(gen_only)} general + {len(bank_tickers)} bank + {len(ins_tickers)} insurance = {total}")

results = []
t0 = time.time()
done = 0

for label, tickers, sf_type, sf_is, sf_cf in [
    ('General', gen_only, 'general', sf_is_gen, sf_cf_gen),
    ('Bank', bank_tickers, 'bank', sf_is_bank, sf_cf_bank),
    ('Insurance', ins_tickers, 'insurance', sf_is_ins, sf_cf_ins),
]:
    print(f"\n--- {label} ({len(tickers)} tickers) ---")
    for i, tkr in enumerate(tickers):
        row = compare_ticker(tkr, sf_type, sf_is, sf_cf)
        results.append(row)
        done += 1
        if (i + 1) % 50 == 0 or i == len(tickers) - 1:
            elapsed = time.time() - t0
            rate = done / elapsed if elapsed > 0 else 0
            eta = (total - done) / rate if rate > 0 else 0
            print(f"  {done}/{total} done ({elapsed:.0f}s elapsed, ~{eta:.0f}s remaining)", flush=True)

df = pd.DataFrame(results)
out_path = os.path.join(BASE_DIR, 'comparison_all_tickers.csv')
df.to_csv(out_path, index=False)

# ---------- Summary ----------
elapsed = time.time() - t0
print(f"\n{'='*80}")
print(f"COMPLETED: {total} tickers in {elapsed:.0f}s")
print(f"Results saved to: {out_path}")
print(f"{'='*80}")

# Tickers with matches
has_is = df[df['is_matched'] > 0]
has_cf = df[df['cf_matched'] > 0]
no_match = df[(df['is_matched'] == 0) & (df['cf_matched'] == 0)]
print(f"\nTickers with IS matches: {len(has_is)}/{total}")
print(f"Tickers with CF matches: {len(has_cf)}/{total}")
print(f"Tickers with ZERO matches: {len(no_match)}/{total}")

# Key IS fields summary
print(f"\n--- Income Statement (tickers with >=5 matched filings) ---")
has_is5 = has_is[has_is['is_matched'] >= 5]
for f in ['sale', 'ni', 'pi', 'txt', 'oiadp', 'cogs', 'gp', 'xsga', 'xrd']:
    n_col = f'is_{f}_n'
    exact_col = f'is_{f}_exact'
    close_col = f'is_{f}_close'
    if n_col in has_is5.columns:
        subset = has_is5[has_is5[n_col] > 0]
        if len(subset) > 0:
            total_n = int(subset[n_col].sum())
            total_exact = int(subset[exact_col].sum())
            total_close = int(subset[close_col].sum())
            pct_exact = total_exact / total_n * 100
            pct_close = total_close / total_n * 100
            # Tickers where >80% are close
            good = (subset[close_col] / subset[n_col] > 0.8).sum()
            print(f"  {f:8s}: {total_exact:5d}/{total_n:5d} exact ({pct_exact:5.1f}%), "
                  f"{total_close:5d}/{total_n:5d} <1% ({pct_close:5.1f}%), "
                  f"{good:4d}/{len(subset)} tickers >80% close")

print(f"\n--- Cashflow Statement (tickers with >=5 matched filings) ---")
has_cf5 = has_cf[has_cf['cf_matched'] >= 5]
for f in CF_FIELDS:
    n_col = f'cf_{f}_n'
    exact_col = f'cf_{f}_exact'
    close_col = f'cf_{f}_close'
    if n_col in has_cf5.columns:
        subset = has_cf5[has_cf5[n_col] > 0]
        if len(subset) > 0:
            total_n = int(subset[n_col].sum())
            total_exact = int(subset[exact_col].sum())
            total_close = int(subset[close_col].sum())
            pct_exact = total_exact / total_n * 100
            pct_close = total_close / total_n * 100
            good = (subset[close_col] / subset[n_col] > 0.8).sum()
            print(f"  {f:8s}: {total_exact:5d}/{total_n:5d} exact ({pct_exact:5.1f}%), "
                  f"{total_close:5d}/{total_n:5d} <1% ({pct_close:5.1f}%), "
                  f"{good:4d}/{len(subset)} tickers >80% close")

# Worst tickers
print(f"\n--- Worst tickers (IS sale <50% close, >=5 matches) ---")
if 'is_sale_n' in has_is5.columns:
    sale_sub = has_is5[has_is5['is_sale_n'] > 0].copy()
    sale_sub['sale_pct'] = sale_sub['is_sale_close'] / sale_sub['is_sale_n'] * 100
    worst = sale_sub[sale_sub['sale_pct'] < 50].sort_values('sale_pct')
    if len(worst) > 0:
        for _, r in worst.head(30).iterrows():
            print(f"  {r['ticker']:8s} ({r['type']:9s}): sale {r['is_sale_close']:.0f}/{r['is_sale_n']:.0f} close ({r['sale_pct']:.0f}%), matched={r['is_matched']}")
    else:
        print("  None!")

print(f"\n--- Worst tickers (CF opcf <50% close, >=5 matches) ---")
if 'cf_opcf_n' in has_cf5.columns:
    opcf_sub = has_cf5[has_cf5['cf_opcf_n'] > 0].copy()
    opcf_sub['opcf_pct'] = opcf_sub['cf_opcf_close'] / opcf_sub['cf_opcf_n'] * 100
    worst_cf = opcf_sub[opcf_sub['opcf_pct'] < 50].sort_values('opcf_pct')
    if len(worst_cf) > 0:
        for _, r in worst_cf.head(30).iterrows():
            print(f"  {r['ticker']:8s} ({r['type']:9s}): opcf {r['cf_opcf_close']:.0f}/{r['cf_opcf_n']:.0f} close ({r['opcf_pct']:.0f}%), matched={r['cf_matched']}")
    else:
        print("  None!")

print("\nDONE")
