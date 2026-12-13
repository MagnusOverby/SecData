# -*- coding: utf-8 -*-
"""Compare our pipeline vs SimFin for insurance and utility tickers."""
import sys, os, warnings
import pandas as pd, numpy as np
sys.path.insert(0, r"D:\code\SEC_Fundamentals")
warnings.filterwarnings('ignore')
from OrderDataFrame import IS_Hard_Mapping, BS_Hard_Mapping, CS_Hard_Mapping, SECDataAggregator

BASE_DIR = r"D:\code\SEC_Fundamentals"
DB_PATH = os.path.join(BASE_DIR, "sec_fundamentals.duckdb")
mappings = {'income': IS_Hard_Mapping(), 'balance': BS_Hard_Mapping(), 'cashflow': CS_Hard_Mapping()}
agg = SECDataAggregator(BASE_DIR, mappings, db_path=DB_PATH)


def pct_diff(a, b):
    a_abs = np.abs(np.asarray(a, dtype=float))
    b_abs = np.abs(np.asarray(b, dtype=float))
    with np.errstate(divide='ignore', invalid='ignore'):
        return np.where(
            (np.isfinite(a_abs)) & (np.isfinite(b_abs)) & (b_abs != 0),
            (a_abs - b_abs) / b_abs * 100, np.nan)


def compare(tkr, sf_type='general'):
    """sf_type: 'general', 'bank', or 'insurance'"""
    print(f'\n{"="*80}')
    print(f'  {tkr} ({sf_type})')
    print(f'{"="*80}')

    # --- IS ---
    py_inc = agg.load_and_standardize('income', tickers=[tkr])
    py_inc['filing_date'] = pd.to_datetime(py_inc['filing_date']).dt.strftime('%Y-%m-%d')

    if sf_type == 'insurance':
        sf_inc = pd.read_csv(os.path.join(BASE_DIR, 'simfin_data/us-income-insurance-quarterly.csv'), sep=';')
        sf_inc = sf_inc[sf_inc['Ticker'] == tkr].copy()
        sf_inc['filing_date'] = pd.to_datetime(sf_inc['Publish Date']).dt.strftime('%Y-%m-%d')
        sf_map = {'Revenue': 'sale', 'Pretax Income (Loss)': 'pi',
                  'Income Tax (Expense) Benefit, Net': 'txt', 'Net Income': 'ni',
                  'Operating Income (Loss)': 'oiadp'}
        is_fields = ['sale', 'pi', 'txt', 'ni', 'oiadp']
    elif sf_type == 'bank':
        sf_inc = pd.read_csv(os.path.join(BASE_DIR, 'simfin_data/us-income-banks-quarterly.csv'), sep=';')
        sf_inc = sf_inc[sf_inc['Ticker'] == tkr].copy()
        sf_inc['filing_date'] = pd.to_datetime(sf_inc['Publish Date']).dt.strftime('%Y-%m-%d')
        sf_map = {'Revenue': 'sale', 'Pretax Income (Loss)': 'pi',
                  'Income Tax (Expense) Benefit, Net': 'txt', 'Net Income': 'ni'}
        is_fields = ['sale', 'pi', 'txt', 'ni']
    else:
        sf_inc = pd.read_csv(os.path.join(BASE_DIR, 'simfin_data/us-income-quarterly.csv'), sep=';')
        sf_inc = sf_inc[sf_inc['Ticker'] == tkr].copy()
        sf_inc['filing_date'] = pd.to_datetime(sf_inc['Publish Date']).dt.strftime('%Y-%m-%d')
        sf_map = {'Revenue': 'sale', 'Cost of Revenue': 'cogs', 'Gross Profit': 'gp',
                  'Net Income': 'ni', 'Operating Income (Loss)': 'oiadp',
                  'Pretax Income (Loss)': 'pi', 'Income Tax (Expense) Benefit, Net': 'txt',
                  'Selling, General & Administrative': 'xsga', 'Research & Development': 'xrd'}
        is_fields = ['sale', 'cogs', 'gp', 'ni', 'oiadp', 'pi', 'txt', 'xsga', 'xrd']

    sf_r = sf_inc.rename(columns=sf_map)
    py_t = py_inc[['filing_date'] + [c for c in is_fields if c in py_inc.columns]].copy()
    sf_t = sf_r[['filing_date'] + [c for c in is_fields if c in sf_r.columns]].copy()
    merged = py_t.merge(sf_t, on='filing_date', suffixes=('_PY', '_SF'))

    print(f'  IS ({len(merged)} matched):')
    for f in is_fields:
        py_col, sf_col = f'{f}_PY', f'{f}_SF'
        if py_col in merged.columns and sf_col in merged.columns:
            vals = pd.Series(pct_diff(merged[py_col].values, merged[sf_col].values)).dropna()
            if len(vals) > 0:
                n_exact = (vals.abs() < 0.01).sum()
                n_close = (vals.abs() < 1).sum()
                print(f'    {f:8s}: {n_exact:2d}/{len(vals)} exact, {n_close:2d}/{len(vals)} <1%')
            else:
                print(f'    {f:8s}: all NaN')
        else:
            missing = []
            if py_col not in merged.columns:
                missing.append('PY')
            if sf_col not in merged.columns:
                missing.append('SF')
            print(f'    {f:8s}: missing in {" & ".join(missing)}')

    # --- CF ---
    py_cf = agg.load_and_standardize('cashflow', tickers=[tkr])
    py_cf['filing_date'] = pd.to_datetime(py_cf['filing_date']).dt.strftime('%Y-%m-%d')

    if sf_type == 'bank':
        sf_cf = pd.read_csv(os.path.join(BASE_DIR, 'simfin_data/us-cashflow-banks-quarterly.csv'), sep=';')
    elif sf_type == 'insurance':
        sf_cf = pd.read_csv(os.path.join(BASE_DIR, 'simfin_data/us-cashflow-insurance-quarterly.csv'), sep=';')
    else:
        sf_cf = pd.read_csv(os.path.join(BASE_DIR, 'simfin_data/us-cashflow-quarterly.csv'), sep=';')
    sf_cf = sf_cf[sf_cf['Ticker'] == tkr].copy()
    sf_cf['filing_date'] = pd.to_datetime(sf_cf['Publish Date']).dt.strftime('%Y-%m-%d')

    cf_sf_map = {'Net Cash from Operating Activities': 'opcf',
                 'Net Cash from Investing Activities': 'inv_cf',
                 'Net Cash from Financing Activities': 'fin_cf',
                 'Depreciation & Amortization': 'da',
                 'Change in Fixed Assets & Intangibles': 'capex'}
    py_rename = {'oancf': 'opcf', 'ivncf': 'inv_cf', 'fincf': 'fin_cf',
                 'dpc': 'da', 'capx': 'capex',
                 'netcashprovidedbyoperatingactivities': 'opcf',
                 'capitalexpenditures': 'capex',
                 'depreciationamortization': 'da',
                 'netcashprovidedbyinvestingactivities': 'inv_cf',
                 'netcashprovidedbyfinancingactivities': 'fin_cf'}
    sf_r2 = sf_cf.rename(columns=cf_sf_map)
    py_r2 = py_cf.rename(columns=py_rename)
    if py_r2.columns.duplicated().any():
        py_r2 = py_r2.T.groupby(level=0).first().T

    cf_fields = ['opcf', 'capex', 'da', 'inv_cf', 'fin_cf']
    py_t2 = py_r2[['filing_date'] + [c for c in cf_fields if c in py_r2.columns]].copy()
    sf_t2 = sf_r2[['filing_date'] + [c for c in cf_fields if c in sf_r2.columns]].copy()
    merged2 = py_t2.merge(sf_t2, on='filing_date', suffixes=('_PY', '_SF'))

    print(f'  CF ({len(merged2)} matched):')
    for f in cf_fields:
        py_col, sf_col = f'{f}_PY', f'{f}_SF'
        if py_col in merged2.columns and sf_col in merged2.columns:
            vals = pd.Series(pct_diff(merged2[py_col].values, merged2[sf_col].values)).dropna()
            if len(vals) > 0:
                n_exact = (vals.abs() < 0.01).sum()
                n_close = (vals.abs() < 1).sum()
                print(f'    {f:8s}: {n_exact:2d}/{len(vals)} exact, {n_close:2d}/{len(vals)} <1%')
            else:
                print(f'    {f:8s}: all NaN')
        else:
            missing = []
            if py_col not in merged2.columns:
                missing.append('PY')
            if sf_col not in merged2.columns:
                missing.append('SF')
            print(f'    {f:8s}: missing in {" & ".join(missing)}')


# Insurance
print("\n" + "#" * 80)
print("# INSURANCE")
print("#" * 80)
for tkr in ['ALL', 'MET', 'AIG', 'TRV', 'AFL', 'CB']:
    compare(tkr, 'insurance')

# Utilities
print("\n" + "#" * 80)
print("# UTILITIES")
print("#" * 80)
for tkr in ['NEE', 'DUK', 'SO', 'D', 'AEP', 'EXC']:
    compare(tkr, 'general')

print('\nDONE')
