"""
Compare our EDGAR extraction against SimFin reference data.
Focus on 4 companies (JPM, XOM, AAPL, GOOGL) for 2020-2023.
"""
import pandas as pd
import numpy as np
import os

BASE_DIR = r"D:\code\SEC_Fundamentals"

# Companies to check
TICKERS = ['JPM', 'XOM', 'AAPL', 'GOOGL']

# Items to compare (one per statement)
# Format: {statement: (edgar_field, simfin_field)}
ITEMS = {
    'income': ('sale', 'Revenue'),
    'balance': ('totalassets', 'Total Assets'),
    'cashflow': ('netcashprovidedbyoperatingactivities', 'Net Cash from Operating Activities')
}

# Ticker mapping (EDGAR → SimFin)
TICKER_MAP = {
    'GOOGL': 'GOOG',  # SimFin uses GOOG not GOOGL
    # JPM should be the same, will check if exists
}

def load_edgar_data():
    """Load our standardized EDGAR data (test or full)."""
    # Try test output first (faster), then fall back to full
    full_path = os.path.join(BASE_DIR, 'summary_statement')

    
    print("  Using full output (all tickers)")
    income = pd.read_csv(os.path.join(full_path, 'income_statement.csv'))
    balance = pd.read_csv(os.path.join(full_path, 'balance_sheet.csv'))
    cashflow = pd.read_csv(os.path.join(full_path, 'cashflow_statement.csv'))

    # Standardize date columns - handle both 'date' and 'filing_date'
    dfs = {'income': income, 'balance': balance, 'cashflow': cashflow}
    for key, df in dfs.items():
        if df.index.name == 'filing_date':
            df = df.reset_index()

        # Debug: show available columns if date is missing
        if 'date' not in df.columns and 'filing_date' not in df.columns:
            print(f"  ⚠ Warning: No date column in EDGAR {key}")
            print(f"     Available columns: {list(df.columns[:10])}")

        if 'date' in df.columns:
            df['date'] = pd.to_datetime(df['date'], errors='coerce')
        elif 'filing_date' in df.columns:
            df['date'] = pd.to_datetime(df['filing_date'], errors='coerce')
        else:
            # Last resort: look for any column with 'date' in the name
            date_cols = [c for c in df.columns if 'date' in c.lower()]
            if date_cols:
                print(f"     Using column: {date_cols[0]}")
                df['date'] = pd.to_datetime(df[date_cols[0]], errors='coerce')

        dfs[key] = df

    return dfs

def load_simfin_data():
    """Load SimFin reference data."""
    try:
        income = pd.read_csv(os.path.join(BASE_DIR, 'simfin_data', 'simfin_income_statement_processed.csv'))
        balance = pd.read_csv(os.path.join(BASE_DIR, 'simfin_data', 'simfin_balance_sheet_processed.csv'))
        cashflow = pd.read_csv(os.path.join(BASE_DIR, 'simfin_data', 'simfin_cashflow_statement_processed.csv'))

        # Standardize date columns
        dfs = {'income': income, 'balance': balance, 'cashflow': cashflow}
        for key, df in dfs.items():
            # Handle various date column names
            date_found = False

            if 'Date' in df.columns:
                df['date'] = pd.to_datetime(df['Date'], errors='coerce')
                date_found = True
            elif 'date' in df.columns:
                df['date'] = pd.to_datetime(df['date'], errors='coerce')
                date_found = True
            elif 'filing_date' in df.columns:
                df['date'] = pd.to_datetime(df['filing_date'], errors='coerce')
                date_found = True
            elif 'Publish Date' in df.columns:
                df['date'] = pd.to_datetime(df['Publish Date'], errors='coerce')
                date_found = True
            elif 'Report Date' in df.columns:
                df['date'] = pd.to_datetime(df['Report Date'], errors='coerce')
                date_found = True

            if not date_found:
                # Debug: show available columns
                print(f"  ⚠ Warning: No date column in SimFin {key}")
                print(f"     Available columns: {list(df.columns[:10])}")
                # Last resort: look for any column with 'date' in the name
                date_cols = [c for c in df.columns if 'date' in c.lower()]
                if date_cols:
                    print(f"     Using column: {date_cols[0]}")
                    df['date'] = pd.to_datetime(df[date_cols[0]], errors='coerce')

            dfs[key] = df

        return dfs
    except FileNotFoundError:
        print("SimFin data not found, checking for unified file...")
        unified = pd.read_csv(os.path.join(BASE_DIR, 'simfin_unified_with_features.csv'))

        # Standardize date column for unified
        if 'Date' in unified.columns:
            unified['date'] = pd.to_datetime(unified['Date'], errors='coerce')
        elif 'date' not in unified.columns and 'filing_date' in unified.columns:
            unified['date'] = pd.to_datetime(unified['filing_date'], errors='coerce')
        else:
            unified['date'] = pd.to_datetime(unified['date'], errors='coerce')

        return {'unified': unified}

def compare_ticker_item(ticker, statement, item_pair, edgar_data, simfin_data):
    """Compare a specific item for a ticker across EDGAR and SimFin."""

    # Unpack item pair (edgar_field, simfin_field)
    edgar_field, simfin_field = item_pair

    # Map ticker if needed
    simfin_ticker = TICKER_MAP.get(ticker, ticker)

    # Filter EDGAR data
    edgar_df = edgar_data[statement]
    edgar_ticker_data = edgar_df[edgar_df['ticker'] == ticker].copy()

    if edgar_ticker_data.empty:
        return None, f"{ticker} not found in EDGAR {statement}"

    # Filter for 2020-2023
    edgar_ticker_data = edgar_ticker_data[
        (edgar_ticker_data['date'] >= '2020-01-01') &
        (edgar_ticker_data['date'] <= '2023-12-31')
    ].sort_values('date')

    # Check if item exists
    edgar_field_lower = edgar_field.lower()
    edgar_cols = [c for c in edgar_ticker_data.columns if c.lower() == edgar_field_lower]

    if not edgar_cols:
        return None, f"{edgar_field} not found in EDGAR {statement}"

    edgar_item = edgar_ticker_data[['date', edgar_cols[0], 'ticker']].copy()
    edgar_item.columns = ['date', 'edgar_value', 'ticker']

    # Try to find in SimFin (use mapped ticker)
    if 'unified' in simfin_data:
        simfin_df = simfin_data['unified']
        simfin_ticker_data = simfin_df[simfin_df['ticker'] == simfin_ticker].copy()
    else:
        simfin_df = simfin_data.get(statement)
        if simfin_df is None:
            return edgar_item, "SimFin data not available"

        # Try common ticker column names
        ticker_col = None
        for col in ['ticker', 'Ticker', 'Symbol']:
            if col in simfin_df.columns:
                ticker_col = col
                break

        if ticker_col is None:
            return edgar_item, "No ticker column in SimFin"

        simfin_ticker_data = simfin_df[simfin_df[ticker_col] == simfin_ticker].copy()

    if simfin_ticker_data.empty:
        return edgar_item, f"{simfin_ticker} not found in SimFin"

    # Filter for 2020-2023
    simfin_ticker_data = simfin_ticker_data[
        (simfin_ticker_data['date'] >= '2020-01-01') &
        (simfin_ticker_data['date'] <= '2023-12-31')
    ].sort_values('date')

    # Find matching column in SimFin using exact field name
    simfin_cols = [c for c in simfin_ticker_data.columns if c == simfin_field or c.lower() == simfin_field.lower()]

    if not simfin_cols:
        return edgar_item, f"{simfin_field} not found in SimFin {statement}"

    simfin_item = simfin_ticker_data[['date', simfin_cols[0]]].copy()
    simfin_item.columns = ['date', 'simfin_value']

    # Merge
    comparison = pd.merge(edgar_item, simfin_item, on='date', how='outer', suffixes=('_edgar', '_simfin'))
    comparison = comparison.sort_values('date')

    # Calculate difference
    comparison['diff'] = comparison['edgar_value'] - comparison['simfin_value']
    comparison['pct_diff'] = (comparison['diff'] / comparison['simfin_value'].abs()) * 100

    return comparison, None

def main():
    print("="*80)
    print("DATA QUALITY COMPARISON: EDGAR vs SimFin")
    print("Period: 2020-2023")
    print("Tickers: JPM (Bank), XOM (Energy), AAPL (Product), GOOGL (Tech)")
    print("="*80)

    # Load data
    print("\nLoading EDGAR data...")
    try:
        edgar_data = load_edgar_data()
        print("EDGAR data loaded")
        # Show EDGAR structure
        for stmt, df in edgar_data.items():
            print(f"  {stmt}: {len(df)} rows, columns: {list(df.columns[:15])}")
    except FileNotFoundError as e:
        print(f"✗ EDGAR data not found: {e}")
        print("\nRun OrderDataFrame.py first to generate standardized data.")
        return

    print("\nLoading SimFin reference data...")
    try:
        simfin_data = load_simfin_data()
        print("✓ SimFin data loaded")
        # Show SimFin structure
        if 'unified' in simfin_data:
            df = simfin_data['unified']
            print(f"  unified: {len(df)} rows")
            print(f"  Sample columns: {list(df.columns[:20])}")
            if 'ticker' in df.columns:
                tickers = df['ticker'].unique()[:10]
                print(f"  Sample tickers: {list(tickers)}")
        else:
            for stmt, df in simfin_data.items():
                print(f"  {stmt}: {len(df)} rows, columns: {list(df.columns[:15])}")
    except FileNotFoundError as e:
        print(f"✗ SimFin data not found: {e}")
        return

    # Compare each ticker
    for ticker in TICKERS:
        print(f"\n{'='*80}")
        print(f"TICKER: {ticker}")
        print(f"{'='*80}")

        for statement, item_pair in ITEMS.items():
            edgar_field, simfin_field = item_pair
            print(f"\n{statement.upper()} - {edgar_field.upper()} vs {simfin_field}:")
            print("-" * 60)

            comparison, error = compare_ticker_item(ticker, statement, item_pair, edgar_data, simfin_data)

            if error:
                print(f"  ⚠ {error}")
                continue

            if comparison is None:
                print(f"  ⚠ No comparison data available")
                continue

            # Print recent quarters
            recent = comparison.tail(8)  # Last 2 years of quarterly data

            for _, row in recent.iterrows():
                date_str = str(row['date'])[:10]
                edgar_val = row['edgar_value']
                simfin_val = row['simfin_value']

                if pd.notna(edgar_val) and pd.notna(simfin_val):
                    diff_pct = row['pct_diff']
                    match = "✓" if abs(diff_pct) < 1.0 else ("~" if abs(diff_pct) < 5.0 else "✗")
                    print(f"  {date_str}  EDGAR: {edgar_val/1e9:>8.2f}B  SimFin: {simfin_val/1e9:>8.2f}B  "
                          f"Diff: {diff_pct:>6.1f}%  {match}")
                elif pd.notna(edgar_val):
                    print(f"  {date_str}  EDGAR: {edgar_val/1e9:>8.2f}B  SimFin: missing")
                elif pd.notna(simfin_val):
                    print(f"  {date_str}  EDGAR: missing      SimFin: {simfin_val/1e9:>8.2f}B")

            # Summary statistics
            valid_comparisons = comparison.dropna(subset=['edgar_value', 'simfin_value'])
            if len(valid_comparisons) > 0:
                mean_diff = valid_comparisons['pct_diff'].abs().mean()
                max_diff = valid_comparisons['pct_diff'].abs().max()
                matches = (valid_comparisons['pct_diff'].abs() < 1.0).sum()
                total = len(valid_comparisons)

                print(f"\n  Summary: {matches}/{total} exact matches (<1% diff)")
                print(f"  Mean abs % diff: {mean_diff:.2f}%")
                print(f"  Max abs % diff: {max_diff:.2f}%")

if __name__ == '__main__':
    main()
