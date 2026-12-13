# -*- coding: utf-8 -*-
"""
Convert YTD cumulative values to quarterly in raw IS.csv and CF.csv files.

Works directly on the per-ticker XBRL-extracted CSVs without any column mapping.
Identifies flow columns (to convert) vs per-share/count columns (to skip)
based on XBRL naming patterns.

Usage:
    python convert_ytd_to_quarterly.py          # process all tickers
    python convert_ytd_to_quarterly.py MSFT AAPL  # process specific tickers
"""
import pandas as pd
import numpy as np
import os
import sys

BASE_DIR = os.environ.get('SEC_FUNDAMENTALS_DIR', r"D:\code\SEC_Fundamentals")

# Patterns that identify columns to SKIP (not flow items)
SKIP_PATTERNS = [
    'per share', 'pershare', 'earningspershare', 'earnings per share',
    'weightedaverage', 'weighted average', 'shares outstanding',
    'sharesoutstanding', 'diluted (in', 'basic (in',
    'dividends per share', 'dividend per share', 'dividends declared per',
    'cash dividends declared per',
    '(in dollars per share)', '(in shares)', '(usd per share)',
    '(in us$ per share)',
]

# Metadata columns to never touch
META_COLS = {'filing_date', 'accession_no', 'form', 'ticker', 'date', 'unnamed: 0'}


def is_skip_column(col_name):
    """Return True if column is per-share, share count, or metadata."""
    cl = col_name.lower().strip()
    if cl in META_COLS:
        return True
    return any(pat in cl for pat in SKIP_PATTERNS)


def get_flow_columns(df):
    """Identify numeric flow columns that need YTD conversion."""
    flow_cols = []
    for col in df.columns:
        if is_skip_column(col):
            continue
        # Must be numeric (or convertible to numeric)
        vals = pd.to_numeric(df[col], errors='coerce')
        if vals.notna().sum() > 0:
            flow_cols.append(col)
    return flow_cols


def deduplicate_filings(df):
    """Remove duplicate rows from the same filing.

    Some tickers were extracted with older code that produced multiple rows
    per filing (one per date column in the XBRL). We keep the row with
    the most non-NaN numeric values for each (filing_date, accession_no) pair.
    """
    if 'accession_no' not in df.columns:
        # Fall back to filing_date only
        key = ['filing_date']
    else:
        key = ['filing_date', 'accession_no']

    # Count non-NaN numeric values per row
    numeric_cols = df.select_dtypes(include='number').columns
    df['_nnz'] = df[numeric_cols].notna().sum(axis=1)

    # Keep row with most data per filing
    df = df.sort_values('_nnz', ascending=False).drop_duplicates(subset=key, keep='first')
    df = df.drop(columns='_nnz').sort_values('filing_date').reset_index(drop=True)
    return df


def detect_and_convert_ytd_raw(df):
    """
    Detect and convert YTD-to-quarterly on a raw statement DataFrame.

    Returns (converted_df, was_converted_bool, stats_dict).
    """
    if df is None or df.empty or 'form' not in df.columns:
        return df, False, {}

    df = df.copy()
    df['filing_date'] = pd.to_datetime(df['filing_date'], format='mixed')

    # Deduplicate before converting
    rows_before = len(df)
    df = deduplicate_filings(df)
    rows_removed = rows_before - len(df)

    df = df.sort_values('filing_date').reset_index(drop=True)

    flow_cols = get_flow_columns(df)
    if not flow_cols:
        return df, False, {'reason': 'no_flow_cols', 'rows_deduped': rows_removed}

    # Identify 10-K (exact) and 10-Q rows
    form_clean = df['form'].astype(str).str.strip().str.upper()
    is_10k = form_clean.isin(['10-K'])
    is_10q = form_clean.str.startswith('10-Q')

    k_indices = df.index[is_10k].tolist()
    if not k_indices:
        return df, False, {'reason': 'no_10k', 'rows_deduped': rows_removed}

    converted = df.copy()
    fy_converted = 0
    fy_skipped = 0
    fy_quarterly = 0

    for ki, k_idx in enumerate(k_indices):
        prev_k_idx = k_indices[ki - 1] if ki > 0 else -1

        fy_q_mask = (df.index > prev_k_idx) & (df.index < k_idx) & is_10q
        q_indices = df.index[fy_q_mask].tolist()

        if not q_indices:
            continue

        # Find a reliable indicator column (largest absolute value in 10-K row)
        indicator_col = None
        best_val = 0
        for c in flow_cols:
            v = pd.to_numeric(df.loc[k_idx, c], errors='coerce')
            if pd.notna(v) and abs(v) > best_val:
                best_val = abs(v)
                indicator_col = c

        if indicator_col is None or best_val < 1000:
            fy_skipped += 1
            continue

        annual_val = abs(pd.to_numeric(df.loc[k_idx, indicator_col], errors='coerce'))
        last_q_val = abs(pd.to_numeric(
            df.loc[q_indices[-1], indicator_col], errors='coerce'))

        if annual_val == 0 or pd.isna(last_q_val):
            fy_skipped += 1
            continue

        # Sanity: annual must be >= last 10-Q for YTD
        raw_annual = pd.to_numeric(df.loc[k_idx, indicator_col], errors='coerce')
        raw_last_q = pd.to_numeric(df.loc[q_indices[-1], indicator_col], errors='coerce')
        if pd.notna(raw_annual) and pd.notna(raw_last_q):
            if abs(raw_annual) < abs(raw_last_q):
                fy_skipped += 1
                continue

        ratio = last_q_val / annual_val

        if ratio > 0.5:
            # YTD detected — convert by differencing (backwards to avoid overwriting)
            all_fy = sorted(q_indices + [k_idx])
            for i in range(len(all_fy) - 1, 0, -1):
                curr_idx = all_fy[i]
                prev_idx = all_fy[i - 1]
                for col in flow_cols:
                    curr_val = pd.to_numeric(df.loc[curr_idx, col], errors='coerce')
                    prev_val = pd.to_numeric(df.loc[prev_idx, col], errors='coerce')
                    if pd.notna(curr_val) and pd.notna(prev_val):
                        converted.loc[curr_idx, col] = curr_val - prev_val
            fy_converted += 1
        else:
            fy_quarterly += 1

    was_converted = fy_converted > 0
    stats = {
        'flow_cols': len(flow_cols),
        'fiscal_years': len(k_indices),
        'fy_converted': fy_converted,
        'fy_quarterly': fy_quarterly,
        'fy_skipped': fy_skipped,
        'rows_deduped': rows_removed,
    }
    return converted, was_converted, stats


def process_ticker(ticker, save=True, verbose=False):
    """Process a single ticker's IS and CF files."""
    results = {}

    for stmt, label in [('IS', 'Income Statement'), ('CF', 'Cash Flow')]:
        path = os.path.join(BASE_DIR, ticker, f'{stmt}.csv')
        if not os.path.exists(path):
            results[stmt] = {'status': 'no_file'}
            continue

        df = pd.read_csv(path)
        if 'Unnamed: 0' in df.columns:
            df = df.drop(columns='Unnamed: 0')

        converted_df, was_converted, stats = detect_and_convert_ytd_raw(df)

        needs_save = was_converted or stats.get('rows_deduped', 0) > 0
        if save and needs_save:
            converted_df.to_csv(path, index=False)

        stats['was_converted'] = was_converted
        results[stmt] = stats

        if verbose:
            status = 'CONVERTED' if was_converted else 'unchanged'
            print(f"  {ticker} {stmt}: {status} "
                  f"(FYs: {stats.get('fy_converted',0)} converted, "
                  f"{stats.get('fy_quarterly',0)} quarterly, "
                  f"{stats.get('fy_skipped',0)} skipped)")

    return results


def verify_ticker(ticker):
    """Verify conversion for a ticker by checking quarterly sums vs annual."""
    path = os.path.join(BASE_DIR, ticker, 'IS.csv')
    if not os.path.exists(path):
        print(f"  {ticker}: no IS.csv")
        return

    df = pd.read_csv(path)
    if 'Unnamed: 0' in df.columns:
        df = df.drop(columns='Unnamed: 0')

    df['filing_date'] = pd.to_datetime(df['filing_date'], format='mixed')
    df = df.sort_values('filing_date').reset_index(drop=True)

    form_clean = df['form'].astype(str).str.strip().str.upper()
    is_10k = form_clean.isin(['10-K'])
    is_10q = form_clean.str.startswith('10-Q')
    k_indices = df.index[is_10k].tolist()

    # Find a revenue-like column
    rev_col = None
    for c in df.columns:
        cl = c.lower()
        if any(kw in cl for kw in ['revenue', 'net sales', 'total revenue']):
            if not is_skip_column(c):
                vals = pd.to_numeric(df[c], errors='coerce')
                if vals.notna().sum() > 5:
                    rev_col = c
                    break

    if rev_col is None:
        print(f"  {ticker}: no revenue column found")
        return

    print(f"\n  {ticker} using column: '{rev_col}'")
    print(f"  {'filing_date':>12s}  {'form':>6s}  {'value':>15s}  {'note':>20s}")

    for ki, k_idx in enumerate(k_indices[:5]):
        prev_k = k_indices[ki - 1] if ki > 0 else -1
        fy_mask = (df.index > prev_k) & (df.index <= k_idx)
        fy = df.loc[fy_mask].copy()

        q_mask = fy['form'].astype(str).str.strip().str.upper().str.startswith('10-Q')
        q_rows = fy[q_mask]
        k_row = fy.loc[k_idx]

        annual_val = pd.to_numeric(k_row[rev_col], errors='coerce')
        q_sum = pd.to_numeric(q_rows[rev_col], errors='coerce').sum()

        for _, row in fy.iterrows():
            val = pd.to_numeric(row[rev_col], errors='coerce')
            note = ''
            if row.name == k_idx:
                note = f'Q sum={q_sum/1e9:.1f}B'
            print(f"  {str(row['filing_date'])[:10]:>12s}  {str(row['form']):>6s}  "
                  f"{val/1e9:>12.2f}B  {note:>20s}")

        if pd.notna(annual_val) and q_sum > 0:
            total = q_sum + annual_val
            print(f"  {'':>12s}  {'':>6s}  {'':>12s}   "
                  f"total={total/1e9:.1f}B")


def main():
    tickers = sys.argv[1:] if len(sys.argv) > 1 else None

    if tickers is None:
        # Process all tickers
        tickers = sorted([
            d for d in os.listdir(BASE_DIR)
            if os.path.isdir(os.path.join(BASE_DIR, d))
            and os.path.exists(os.path.join(BASE_DIR, d, 'IS.csv'))
            and (d.isupper() or '-' in d)
        ])

    print(f"Processing {len(tickers)} tickers...")
    print(f"  (This will OVERWRITE IS.csv and CF.csv with quarterly values)\n")

    converted_is = 0
    converted_cf = 0
    errors = []

    for i, ticker in enumerate(tickers):
        try:
            results = process_ticker(ticker, save=True, verbose=False)
            if results.get('IS', {}).get('was_converted'):
                converted_is += 1
            if results.get('CF', {}).get('was_converted'):
                converted_cf += 1
        except Exception as e:
            errors.append((ticker, str(e)))

        if (i + 1) % 100 == 0:
            print(f"  {i+1}/{len(tickers)} processed...")

    print(f"\nDone!")
    print(f"  IS converted: {converted_is}/{len(tickers)}")
    print(f"  CF converted: {converted_cf}/{len(tickers)}")
    if errors:
        print(f"  Errors: {len(errors)}")
        for t, e in errors[:10]:
            print(f"    {t}: {e}")

    # Verify a few known tickers
    print(f"\n{'='*60}")
    print("Verification (post-conversion quarterly values):")
    print(f"{'='*60}")
    for t in ['MSFT', 'AAPL', 'JPM', 'XOM']:
        if t in tickers or tickers is None:
            verify_ticker(t)


if __name__ == '__main__':
    main()
