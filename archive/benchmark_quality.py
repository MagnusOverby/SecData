# -*- coding: utf-8 -*-
"""
Benchmark newly extracted Edgar data vs SimFin reference data.
Compares 10-Q revenue only (skips 10-K annual totals).
"""
import warnings
warnings.filterwarnings('ignore')
import pandas as pd
import os

BASE_DIR = r"D:\code\SEC_Fundamentals"

# Load SimFin benchmark, skip corrupted rows
simfin = pd.read_csv(os.path.join(BASE_DIR, 'income_statement.csv'))
simfin = simfin[~simfin['date'].str.contains(r'\(', na=False)]
simfin['date'] = pd.to_datetime(simfin['date'])

test_tickers = ['MSFT', 'NVDA', 'AAPL', 'GOOGL', 'META', 'TSLA']

total_matches = 0
total_good = 0

for ticker in test_tickers:
    is_path = os.path.join(BASE_DIR, ticker, 'IS.csv')
    if not os.path.exists(is_path):
        print(f'{ticker}: No IS.csv')
        continue

    df = pd.read_csv(is_path)
    df['filing_date'] = pd.to_datetime(df['filing_date'], format='mixed')

    # Find revenue column
    rev_col = None
    for c in df.columns:
        if c.strip().lower() == 'revenue':
            rev_col = c
            break
    if not rev_col:
        for c in df.columns:
            if 'revenue' in c.lower() and 'cost' not in c.lower() and len(c) < 30:
                rev_col = c
                break
    if not rev_col:
        print(f'{ticker}: No revenue column found')
        continue

    df[rev_col] = pd.to_numeric(df[rev_col], errors='coerce')

    sim = simfin[simfin['ticker'] == ticker][['date', 'totalrevenue']].dropna().copy()

    # Only compare 10-Q to avoid annual vs quarterly mismatch
    df_q = df[df['form'] == '10-Q'].copy() if 'form' in df.columns else df.copy()

    print(f'{"-"*65}')
    print(f'{ticker}: {len(df)} filings ({len(df_q)} 10-Q, {len(df)-len(df_q)} 10-K)')

    matches = 0
    good = 0
    for _, row in df_q.iterrows():
        rev_ours = row[rev_col]
        if pd.isna(rev_ours) or rev_ours == 0:
            continue
        fd = row['filing_date']

        diffs = (sim['date'] - fd).abs()
        if len(diffs) == 0:
            continue
        idx = diffs.idxmin()
        if diffs[idx].days > 45:
            continue

        rev_sim = sim.loc[idx, 'totalrevenue']
        if pd.isna(rev_sim) or rev_sim == 0:
            continue

        pct_diff = (rev_ours - rev_sim) / abs(rev_sim) * 100
        matches += 1
        ok = abs(pct_diff) < 10
        if ok:
            good += 1

        marker = 'OK' if ok else 'MISS'
        sign = '+' if pct_diff > 0 else ''
        print(f'  {fd.strftime("%Y-%m-%d")} | Ours: {rev_ours/1e9:8.2f}B | SimFin: {rev_sim/1e9:8.2f}B | {sign}{pct_diff:6.1f}% {marker}')

    if matches > 0:
        print(f'  >> {good}/{matches} within 10% ({good/matches*100:.0f}%)')
    else:
        print(f'  >> No matching periods found')

    total_matches += matches
    total_good += good

    neg = (df[rev_col].dropna() < 0).sum()
    if neg > 0:
        print(f'  >> WARNING: {neg} negative revenue values!')

print(f'\n{"="*65}')
if total_matches > 0:
    print(f'OVERALL: {total_good}/{total_matches} within 10% ({total_good/total_matches*100:.0f}%)')
print('Done')
