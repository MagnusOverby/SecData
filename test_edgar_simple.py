t# -*- coding: utf-8 -*-
"""
Simple test to see what the upgraded edgar library returns for MSFT
"""

from edgar import Company, set_identity
from edgar.xbrl import XBRLS
import pandas as pd

# Set identity
set_identity("magnus@pagnus.com")

print("="*80)
print("Simple Edgar Library Test - MSFT Latest Filing")
print("="*80)

try:
    # Get MSFT
    print("\nFetching MSFT filings...")
    c = Company("MSFT")

    # Get latest 10-Q filing
    filing = c.get_filings(form="10-Q").latest(1)

    if not filing:
        print("[ERROR] No filings found")
        exit(1)
    print(f"[OK] Found filing: {filing.filing_date} (Form: {filing.form})")

    # Extract XBRL
    print("\nExtracting XBRL data...")
    xbrl_data = filing.xbrl()

    if not xbrl_data:
        print("[ERROR] No XBRL data available")
        exit(1)

    # Get income statement
    print("Getting income statement...")
    is_df = xbrl_data.statements.income_statement().to_dataframe()

    print(f"[OK] Income statement shape: {is_df.shape}")
    print(f"\nColumns: {is_df.columns.tolist()}")

    # Check for Revenue
    revenue_rows = is_df[is_df['label'].str.contains('Revenue', case=False, na=False)]

    print(f"\nRevenue-related rows:")
    print(revenue_rows[['label', 'concept']])

    # Get the actual value
    if len(revenue_rows) > 0:
        # Find the revenue row
        rev_row = revenue_rows.iloc[0]
        label = rev_row['label']
        concept = rev_row['concept']

        # Get the value column (should be a date column like '2025-12-31')
        date_cols = [c for c in is_df.columns if '-' in str(c) and len(str(c)) == 10]
        if date_cols:
            value_col = date_cols[0]  # Most recent quarter
            rev_value = rev_row[value_col]

            print(f"\nRevenue details:")
            print(f"  Label: {label}")
            print(f"  Concept: {concept}")
            print(f"  Period: {value_col}")
            print(f"  Value: ${float(rev_value)/1e9:.2f}B")
            print(f"  Sign: {'POSITIVE' if rev_value > 0 else 'NEGATIVE'}")
        else:
            print("\n[ERROR] No date columns found")
            rev_value = None

            if rev_value < 0:
                print("\n[ERROR] Revenue is NEGATIVE - library upgrade did NOT fix the issue")
            else:
                print("\n[OK] Revenue is POSITIVE - library upgrade FIXED the issue!")

    # Also check the previous filing to see if the pattern is consistent
    print("\n" + "="*80)
    print("Checking earlier filing for comparison...")
    print("="*80)

    filing_old = c.get_filings(form="10-K").latest(1)
    if filing_old:
        print(f"\nOlder filing: {filing_old.filing_date} (Form: {filing_old.form})")

        xbrl_old = filing_old.xbrl()
        if xbrl_old:
            is_df_old = xbrl_old.statements.income_statement().to_dataframe()
        else:
            is_df_old = None

        if is_df_old is not None and not is_df_old.empty:
            revenue_rows_old = is_df_old[is_df_old['label'].str.contains('Revenue', case=False, na=False)]
        else:
            revenue_rows_old = []

        if len(revenue_rows_old) > 0:
            rev_row_old = revenue_rows_old.iloc[0]
            date_cols_old = [c for c in is_df_old.columns if '-' in str(c) and len(str(c)) == 10]
            if date_cols_old:
                value_col_old = date_cols_old[0]
                rev_value_old = rev_row_old[value_col_old]

                print(f"  Period: {value_col_old}")
                print(f"  Revenue: ${float(rev_value_old)/1e9:.2f}B")
                print(f"  Sign: {'POSITIVE' if rev_value_old > 0 else 'NEGATIVE'}")

except Exception as e:
    print(f"\n[ERROR] {e}")
    import traceback
    traceback.print_exc()

print("\n" + "="*80)
