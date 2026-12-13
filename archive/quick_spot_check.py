"""
Quick spot check of EDGAR data quality.
Reads our standardized data and shows key metrics for test tickers.
"""
import pandas as pd
import os

BASE_DIR = r"D:\code\SEC_Fundamentals"

# Test tickers
TICKERS = ['JPM', 'XOM', 'AAPL', 'GOOGL']

print("="*80)
print("QUICK DATA SPOT CHECK")
print("="*80)

# Load income statement
print("\nLoading income statement...")
try:
    income_path = os.path.join(BASE_DIR, 'summary_statement', 'income_statement.csv')
    df = pd.read_csv(income_path)
    print(f"✓ Loaded: {len(df)} rows, {len(df.columns)} columns")
    print(f"\nColumns (first 20): {list(df.columns[:20])}")

    if 'ticker' in df.columns:
        print(f"\nTickers in data: {df['ticker'].nunique()} unique")
        print(f"Tickers we want: {[t for t in TICKERS if t in df['ticker'].values]}")
    else:
        print("\n⚠ No 'ticker' column found!")

    # Check for key Compustat fields
    compustat_fields = ['sale', 'cogs', 'gp', 'oiadp', 'pi', 'txt', 'ni', 'epspx', 'epsfx']
    found_fields = [f for f in compustat_fields if f in df.columns]
    missing_fields = [f for f in compustat_fields if f not in df.columns]

    print(f"\nCompustat fields found: {found_fields}")
    if missing_fields:
        print(f"Compustat fields MISSING: {missing_fields}")

    # Show sample data for each ticker
    for ticker in TICKERS:
        if ticker in df['ticker'].values:
            ticker_data = df[df['ticker'] == ticker].copy()

            if 'date' in ticker_data.columns:
                ticker_data['date'] = pd.to_datetime(ticker_data['date'], errors='coerce')
                # Filter 2020-2023
                ticker_data = ticker_data[
                    (ticker_data['date'] >= '2020-01-01') &
                    (ticker_data['date'] <= '2023-12-31')
                ].sort_values('date')

            print(f"\n{ticker}: {len(ticker_data)} periods")

            if len(ticker_data) > 0:
                # Show revenue if it exists
                rev_cols = [c for c in ticker_data.columns if c in ['sale', 'totalrevenue', 'revenue']]
                if rev_cols:
                    recent = ticker_data.tail(4)  # Last 4 quarters
                    for _, row in recent.iterrows():
                        date_str = str(row.get('date', 'N/A'))[:10]
                        rev_val = row[rev_cols[0]]
                        if pd.notna(rev_val):
                            print(f"  {date_str}  {rev_cols[0].upper()}: ${rev_val/1e9:>6.2f}B")
                        else:
                            print(f"  {date_str}  {rev_cols[0].upper()}: NaN")

                # Check for NaN vs 0
                numeric_cols = ticker_data.select_dtypes(include='number').columns
                if len(numeric_cols) > 0:
                    nan_pct = (ticker_data[numeric_cols].isna().sum().sum() /
                               (len(ticker_data) * len(numeric_cols))) * 100
                    zero_pct = ((ticker_data[numeric_cols] == 0).sum().sum() /
                                (len(ticker_data) * len(numeric_cols))) * 100
                    print(f"  Data quality: {nan_pct:.1f}% NaN, {zero_pct:.1f}% zeros")

        else:
            print(f"\n{ticker}: NOT FOUND")

except FileNotFoundError:
    print(f"✗ File not found: {income_path}")
    print("\nRun OrderDataFrame.py first to generate standardized data.")
except Exception as e:
    print(f"✗ Error: {e}")
    import traceback
    traceback.print_exc()

print("\n" + "="*80)
print("To generate fresh data with all fixes, run:")
print("  python OrderDataFrame.py")
print("\nThen run this script again to verify the output.")
print("="*80)
