# -*- coding: utf-8 -*-
import os
import pandas as pd
from OrderDataFrame import write_cleaned_to_duckdb, test_duckdb_roundtrip

BASE_DIR = os.environ.get("SEC_FUNDAMENTALS_DIR", r"D:\code\SEC_Fundamentals")
DB_PATH  = os.path.join(BASE_DIR, "sec_fundamentals.duckdb")
SUMMARY  = os.path.join(BASE_DIR, "summary_statement")


def run():
    print("Loading CSVs...")
    df_income  = pd.read_csv(os.path.join(SUMMARY, "income_statement.csv"))
    df_balance = pd.read_csv(os.path.join(SUMMARY, "balance_sheet.csv"))
    df_cash    = pd.read_csv(os.path.join(SUMMARY, "cashflow_statement.csv"))
    print(f"  income:   {len(df_income):,} rows")
    print(f"  balance:  {len(df_balance):,} rows")
    print(f"  cashflow: {len(df_cash):,} rows")

    print("\nWriting to DuckDB...")
    write_cleaned_to_duckdb(df_income, df_balance, df_cash, DB_PATH)

    print("\nRunning roundtrip test...")
    test_duckdb_roundtrip(DB_PATH, SUMMARY)


if __name__ == "__main__":
    run()
