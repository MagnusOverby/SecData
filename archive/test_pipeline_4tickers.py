"""
Fast test of pipeline fixes on 4 representative tickers only.
Run this instead of the full OrderDataFrame.py for quick validation.
"""
import os
import sys
import pandas as pd
import time

# Import from OrderDataFrame
from OrderDataFrame import (
    SECDataAggregator, IS_Hard_Mapping, BS_Hard_Mapping, CS_Hard_Mapping
)

BASE_DIR = os.environ.get('SEC_FUNDAMENTALS_DIR', r"D:\code\SEC_Fundamentals")

# Only process these 4 tickers for testing
TEST_TICKERS = ['JPM', 'XOM', 'AAPL', 'GOOGL']

class FastTestAggregator(SECDataAggregator):
    """Modified aggregator that only processes test tickers."""

    def load_and_standardize(self, statement: str):
        """Override to only process test tickers."""
        data = []
        mapping = self.mappings[statement]

        file_name_map = {
            "income": "IS.csv",
            "balance": "BS.csv",
            "cashflow": "CF.csv"
        }

        file_name = file_name_map[statement]

        print(f"\nProcessing {statement} statement for test tickers...")

        for ticker in TEST_TICKERS:
            fpath = os.path.join(self.base_path, ticker, file_name)
            if not os.path.exists(fpath):
                print(f"  ⚠ {ticker}: {file_name} not found")
                continue

            print(f"  Processing {ticker}...", end='')
            start = time.time()

            try:
                # Read raw CSV
                df_raw = pd.read_csv(fpath)
                if 'Unnamed: 0' in df_raw.columns:
                    df_raw = df_raw.drop(columns='Unnamed: 0')

                # Prepare dataframe with metadata preserved
                df = (df_raw
                      .pipe(lambda d: d.loc[:, ~d.columns.duplicated()])
                      .assign(filing_date=lambda d: pd.to_datetime(d["filing_date"], errors='coerce'))
                      .set_index("filing_date"))
                df = df[~df.index.duplicated(keep="last")]

                # Drop junk index column if present
                if len(df.columns) > 0 and df.columns[0].lower().startswith('unnamed'):
                    df = df.iloc[:, 1:]

                # Separate metadata from financial columns
                metadata_cols = ['accession_no', 'form', 'ticker']
                metadata_present = [c for c in df.columns if c.lower() in [x.lower() for x in metadata_cols]]
                metadata_df = df[metadata_present].copy() if metadata_present else None

                # Get financial columns only
                financial_cols = [c for c in df.columns if c.lower() not in [x.lower() for x in metadata_cols]]
                df_financial = df[financial_cols].copy()

                # DEBUG for GOOGL - show raw columns before lowercasing
                if ticker == 'GOOGL' and statement == 'income':
                    revenue_cols = [c for c in df_financial.columns if 'revenue' in c.lower()]
                    print(f"\n  DEBUG {ticker}: Raw revenue columns found:")
                    for col in revenue_cols[:5]:
                        print(f"    - '{col}'")

                df_financial.columns = [x.lower() for x in df_financial.columns]

                df_financial = self.clean_numeric_data(df_financial)

                # Standardize column names (mapping)
                df_t = self._standardize_columns(df_financial, mapping)

                # DEBUG for GOOGL - check if 'sale' exists after mapping
                if ticker == 'GOOGL' and statement == 'income':
                    print(f"\n  DEBUG {ticker}: After mapping:")
                    print(f"    'sale' in columns? {'sale' in df_t.columns}")
                    if 'sale' in df_t.columns:
                        sale_nulls = df_t['sale'].isna().sum()
                        sale_non_nulls = df_t['sale'].notna().sum()
                        print(f"    sale values: {sale_non_nulls} non-null, {sale_nulls} null out of {len(df_t)} rows")

                # Max-abs pick to deduplicate
                df_t = df_t.T.groupby(level=0).apply(
                    lambda g: g.iloc[g.abs().sum(axis=1).argmax()]
                ).T

                # Recombine with metadata for YTD conversion
                if metadata_df is not None:
                    df_combined = pd.concat([metadata_df, df_t], axis=1)
                    if ticker == 'GOOGL':
                        print(f"\n  DEBUG {ticker}: After concat, columns = {list(df_combined.columns[:15])}")
                        print(f"  DEBUG {ticker}: 'form' in columns? {'form' in df_combined.columns}")
                        print(f"  DEBUG {ticker}: metadata_df shape = {metadata_df.shape}, df_t shape = {df_t.shape}, combined shape = {df_combined.shape}")
                else:
                    df_combined = df_t

                # NOW convert YTD to quarterly AFTER column mapping
                df_combined, was_converted = self._detect_and_convert_ytd(df_combined, statement)
                if ticker == 'GOOGL':
                    print(f"  DEBUG {ticker}: YTD converted? {was_converted}")

                # Drop metadata columns (don't need them anymore)
                df_final = df_combined.drop(columns=[c for c in metadata_present if c in df_combined.columns], errors='ignore')

                # Calculated fallbacks for Compustat identities
                if statement == 'income':
                    if 'gp' not in df_final.columns and 'sale' in df_final.columns and 'cogs' in df_final.columns:
                        df_final['gp'] = df_final['sale'] - df_final['cogs']
                    if 'oibdp' not in df_final.columns and 'oiadp' in df_final.columns and 'dp' in df_final.columns:
                        df_final['oibdp'] = df_final['oiadp'] + df_final['dp']

                df_final = df_final.reset_index()
                df_final['ticker'] = ticker
                df_final = self.detect_and_apply_scale(df_final, ticker)
                df_final = self.standardize_date_column(df_final)
                df_final["sector"] = self.get_sector_from_ticker(ticker)

                data.append(df_final)

                elapsed = time.time() - start
                ytd_flag = "YTD✓" if was_converted else "    "
                print(f" ✓ ({elapsed:.1f}s) {ytd_flag}")

            except Exception as e:
                import traceback
                print(f" ✗ ERROR: {e}")
                print("\nFull traceback:")
                traceback.print_exc()
                print()
                continue

        if data:
            result = pd.concat(data, ignore_index=True, axis=0, join="outer")
        else:
            result = pd.DataFrame()

        # Save result to appropriate attribute
        if statement == 'income':
            self.income_statements = result
        elif statement == 'balance':
            self.balance_sheets = result
        elif statement == 'cashflow':
            self.cash_flow_statements = result

        return result


def main():
    print("="*80)
    print("FAST PIPELINE TEST - 4 Tickers Only")
    print("="*80)
    print(f"\nTickers: {', '.join(TEST_TICKERS)}")
    print(f"Base directory: {BASE_DIR}")
    print(f"\nThis will test all recent fixes:")
    print("  ✓ Max-abs deduplication (no double-counting)")
    print("  ✓ Disaggregation filtering")
    print("  ✓ YTD-to-quarterly conversion")
    print("  ✓ Proper NaN handling")

    start_time = time.time()

    # Setup mappings
    mappings = {
        'income': IS_Hard_Mapping(),
        'balance': BS_Hard_Mapping(),
        'cashflow': CS_Hard_Mapping()
    }

    # Create aggregator
    aggregator = FastTestAggregator(BASE_DIR, mappings)

    # Process each statement type
    print("\n" + "="*80)
    df_income = aggregator.load_and_standardize('income')
    print(f"  Result: {len(df_income)} rows, {len(df_income.columns)} columns")

    print("\n" + "="*80)
    df_balance = aggregator.load_and_standardize('balance')
    print(f"  Result: {len(df_balance)} rows, {len(df_balance.columns)} columns")

    print("\n" + "="*80)
    df_cash = aggregator.load_and_standardize('cashflow')
    print(f"  Result: {len(df_cash)} rows, {len(df_cash.columns)} columns")

    # Save to test directory
    test_path = os.path.join(BASE_DIR, "test_output")
    os.makedirs(test_path, exist_ok=True)

    print("\n" + "="*80)
    print("Saving test results...")
    df_income.to_csv(os.path.join(test_path, "income_statement_test.csv"), index=False)
    df_balance.to_csv(os.path.join(test_path, "balance_sheet_test.csv"), index=False)
    df_cash.to_csv(os.path.join(test_path, "cashflow_statement_test.csv"), index=False)
    print(f"  ✓ Saved to {test_path}/")

    elapsed = time.time() - start_time
    print("\n" + "="*80)
    print(f"DONE in {elapsed:.1f} seconds!")
    print("="*80)

    # Quick quality checks
    print("\nQUICK QUALITY CHECKS:")
    print("-"*80)

    # Check for key Compustat fields
    if 'sale' in df_income.columns:
        print("✓ Income: 'sale' field found (Compustat naming)")
        # Check for NaN vs zeros
        sale_data = df_income['sale'].dropna()
        if len(sale_data) > 0:
            print(f"  Sample SALE values: min={sale_data.min()/1e9:.2f}B, "
                  f"max={sale_data.max()/1e9:.2f}B")
    else:
        print("✗ Income: 'sale' field MISSING!")

    if 'totalassets' in df_balance.columns or 'at' in df_balance.columns:
        print("✓ Balance: Total assets field found")
    else:
        print("⚠ Balance: Total assets field might be missing")

    # Check NaN handling
    income_numeric = df_income.select_dtypes(include='number')
    if len(income_numeric.columns) > 0:
        nan_pct = (income_numeric.isna().sum().sum() /
                   (len(income_numeric) * len(income_numeric.columns))) * 100
        zero_pct = ((income_numeric == 0).sum().sum() /
                    (len(income_numeric) * len(income_numeric.columns))) * 100
        print(f"✓ NaN handling: {nan_pct:.1f}% NaN, {zero_pct:.1f}% zeros")
        if nan_pct > 5:
            print("  Good! NaN values preserved (not converted to 0)")

    print("\n" + "="*80)
    print("Next steps:")
    print("  1. Run: python quick_spot_check.py test_output/income_statement_test.csv")
    print("  2. Run: python compare_data_quality.py (will auto-detect test files)")
    print("  3. If results look good, run full pipeline: python OrderDataFrame.py")
    print("="*80)


if __name__ == '__main__':
    main()
