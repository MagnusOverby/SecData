# -*- coding: utf-8 -*-
"""
4-ticker rapid test pipeline.
Run this after any changes to GetData or OrderDataFrame to verify
AAPL, GOOGL, XOM, JPM produce sensible output before touching all tickers.

Step 1 (extraction) is commented out by default — uncomment when GetData changes.
Step 2 (pipeline) always runs.
"""

if __name__ == "__main__":

    import os
    import sys
    sys.path.insert(0, r"D:\code\SEC_Fundamentals")

    from edgar import set_identity
    from GetData import GetAccountingData_Redux
    from OrderDataFrame import (
        IS_Hard_Mapping, BS_Hard_Mapping, CS_Hard_Mapping,
        SECDataAggregator, validate_compustat_identities
    )
    import pandas as pd

    BASE_DIR = r"D:\code\SEC_Fundamentals"
    TICKERS  = ["AAPL", "GOOGL", "XOM", "JPM"]

    # ── Step 1: Re-extract (uncomment when GetData.py changes) ───────────────
    # set_identity("magnus@pagnus.com")
    # for tkr in TICKERS:
    #     print(f"Extracting {tkr}...")
    #     GetAccountingData_Redux(tkr, 20, BASE_DIR)

    # ── Step 2: Run mapping + YTD pipeline ───────────────────────────────────
    mappings = {
        "income":   IS_Hard_Mapping(),
        "balance":  BS_Hard_Mapping(),
        "cashflow": CS_Hard_Mapping(),
    }
    agg = SECDataAggregator(BASE_DIR, mappings)

    df_income  = agg.load_and_standardize("income",   tickers=TICKERS)
    df_balance = agg.load_and_standardize("balance",  tickers=TICKERS)
    df_cash    = agg.load_and_standardize("cashflow", tickers=TICKERS)

    # ── Step 3: Save to summary_statement ────────────────────────────────────
    out = os.path.join(BASE_DIR, "summary_statement")
    os.makedirs(out, exist_ok=True)
    df_income.to_csv(os.path.join(out, "income_statement.csv"),   index=False)
    df_balance.to_csv(os.path.join(out, "balance_sheet.csv"),     index=False)
    df_cash.to_csv(os.path.join(out, "cashflow_statement.csv"),   index=False)
    print("Saved to summary_statement/")

    # ── Step 4: Quick sanity check ────────────────────────────────────────────
    # 10-K rows are converted to Q4 standalone values (annual - Q1 - Q2 - Q3).
    # AAPL Q4 revenue: ~90B for FY2022, ~89B for FY2023 (matches SimFin).
    aapl = df_income[df_income["ticker"] == "AAPL"].copy()
    aapl["filing_date"] = pd.to_datetime(aapl["filing_date"])
    aapl_sorted = aapl.sort_values("filing_date")
    print("\nAAPL all rows — form + revenue (10-K = Q4 standalone ~90-124B):")
    print(aapl_sorted[["filing_date", "form", "sale"]].tail(8).to_string(index=False))

    # ── Step 5: Compustat identity checks ────────────────────────────────────
    print("\n" + "="*60)
    print("COMPUSTAT IDENTITY CHECKS (income statement)")
    print("="*60)
    for tkr in TICKERS:
        sub = df_income[df_income["ticker"] == tkr].copy()
        if sub.empty:
            print(f"\n[{tkr}] no data")
            continue
        validate_compustat_identities(sub, ticker=tkr)
