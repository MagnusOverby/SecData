# -*- coding: utf-8 -*-
"""
Quick test of YTD-to-quarterly conversion on known tickers.
MSFT = YTD cumulative, ADP = already quarterly.
"""
import pandas as pd
import numpy as np
import os
import sys

sys.path.insert(0, r"D:\code\SEC_Fundamentals")
from build_edgar_unified import (
    load_and_map_statement, detect_and_convert_ytd,
    IS_MAP, IS_FLOW_COLS
)

BASE_DIR = r"D:\code\SEC_Fundamentals"


def test_ticker(ticker):
    print(f"\n{'='*60}")
    print(f"  {ticker}")
    print(f"{'='*60}")

    is_df = load_and_map_statement(ticker, 'IS', IS_MAP)
    if is_df is None:
        print(f"  No IS.csv found for {ticker}")
        return

    # Show BEFORE conversion
    cols_show = ['filing_date', 'form', 'totalrevenue', 'netincome']
    cols_show = [c for c in cols_show if c in is_df.columns]

    print("\n  BEFORE conversion (first 15 rows):")
    print(is_df[cols_show].head(15).to_string(index=False))

    # Apply conversion
    is_converted = detect_and_convert_ytd(is_df, IS_FLOW_COLS)

    print("\n  AFTER conversion:")
    print(is_converted[cols_show].head(15).to_string(index=False))

    # Check: did anything change?
    if 'totalrevenue' in is_df.columns:
        changed = ~is_df['totalrevenue'].equals(is_converted['totalrevenue'])
        print(f"\n  Revenue values changed: {changed}")

        if changed:
            # Verify: within each fiscal year, quarterly values should sum to ~annual
            form_clean = is_converted['form'].astype(str).str.strip().str.upper()
            is_10k = form_clean.str.startswith('10-K')
            k_indices = is_converted.index[is_10k].tolist()

            for ki, k_idx in enumerate(k_indices[:3]):  # check first 3 fiscal years
                prev_k = k_indices[ki - 1] if ki > 0 else -1
                fy_mask = (is_converted.index > prev_k) & (is_converted.index <= k_idx)
                fy_data = is_converted.loc[fy_mask]

                annual = fy_data.loc[k_idx, 'totalrevenue']
                quarters = fy_data[fy_data.index != k_idx]['totalrevenue']
                q_sum = quarters.sum()

                print(f"\n  FY ending {is_converted.loc[k_idx, 'filing_date'].date()}:")
                print(f"    10-K annual revenue: {annual:,.0f}")
                print(f"    Sum of quarterly:    {q_sum:,.0f}")
                print(f"    Q4 (from 10-K row):  {annual:,.0f}")
                print(f"    Total (Q1+Q2+Q3+Q4): {q_sum + annual:,.0f}")
                # After conversion, the 10-K row itself IS Q4 (annual - Q3_ytd)
                # So sum of all rows in FY should equal the original annual
                orig_annual = is_df.loc[k_idx, 'totalrevenue']
                print(f"    Original annual:     {orig_annual:,.0f}")
                all_q_sum = fy_data['totalrevenue'].sum()
                print(f"    Sum all rows in FY:  {all_q_sum:,.0f}")


for ticker in ['MSFT', 'ADP', 'AAPL']:
    test_ticker(ticker)
