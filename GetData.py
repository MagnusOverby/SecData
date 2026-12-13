# -*- coding: utf-8 -*-
"""
Created on Sat Jun  7 17:40:51 2025

@author: lambe
"""

"""
The idea here is to get all the data from edgar.
We then save it in flat text files.
Basically we create a folder stucture like follows:
/Company/IS_[Date].csv
/Company/CS_[Date].csv
/Company/BS_[Date].csv
I can then at a later statge make them look nicer.
"""



from edgar import *
from edgar.xbrl import *
import pandas as pd
from typing import Optional
import numpy as np
import os
import glob

# Base directory for saved data. Can be overridden with the
# SEC_FUNDAMENTALS_DIR environment variable.
BASE_DIR = os.environ.get('SEC_FUNDAMENTALS_DIR', r"D:\code\SEC_Fundamentals")



def GetAccountingDict(filings):
    """
    UPDATED: Process filings list with new library syntax.
    Now iterates through individual filings and extracts XBRL from each.
    """
    data = {
        "incomeStatement": [],
        "cashflowStatement": [],
        "balanceSheet": []
    }

    for filing in filings:
        try:
            xb = filing.xbrl()
            if not xb:
                continue

            for stmt_name, stmt_func in [
                ("incomeStatement", xb.statements.income_statement),
                ("cashflowStatement", xb.statements.cashflow_statement),
                ("balanceSheet", xb.statements.balance_sheet)
            ]:
                try:
                    df = stmt_func().to_dataframe()
                    if df is not None and not df.empty:
                        # Pivot so index is date, columns are features
                        df_pivot = df.set_index("label").T
                        data[stmt_name].append(df_pivot)
                except Exception:
                    continue
        except Exception:
            continue

    return data






STMT_GETTERS = {
    "IS": lambda xb: xb.statements.income_statement(),
    "CF": lambda xb: xb.statements.cashflow_statement(),
    "BS": lambda xb: xb.statements.balance_sheet(),
}

def _write_csv_atomic(df: pd.DataFrame, path: str) -> None:
    """Write to a temporary file, then swap it in: a crash never leaves a half file."""
    tmp = path + ".part"
    df.to_csv(tmp, index=False)
    os.replace(tmp, path)


def GetAccountingData_Redux(ticker: str, howFarBack: int, base_dir: Optional[str] = None):
    """
    Pull last `howFarBack` 10-Q and 10-K filings, parse XBRL, and save one raw CSV
    per filing per statement:
      <BASE_DIR>/<TICKER>/IS_2023-02-02_10-K.csv
      <BASE_DIR>/<TICKER>/CF_2023-05-04_10-Q.csv
      ...
    No pivoting or column selection — that is OrderDataFrame's job.

    Existing CSVs are never deleted: each statement is written to a temporary
    file and swapped in only when complete. If EDGAR fails part-way, the data
    already on disk stays (a full re-download takes ~9 hours).

    Returns {'saved': int, 'failed': [(filing_date, form, what, error), ...]}.
    """
    base_dir = base_dir or BASE_DIR
    base_path = os.path.join(base_dir, ticker)
    os.makedirs(base_path, exist_ok=True)

    c = Company(ticker)

    filings_q = list(c.get_filings(form="10-Q").latest(howFarBack))
    filings_k = list(c.get_filings(form="10-K").latest(howFarBack))
    filings = sorted(
        {f.accession_no: f for f in filings_q + filings_k}.values(),
        key=lambda f: f.filing_date
    )

    saved, failed = 0, []
    for f in filings:
        try:
            xb = f.xbrl()
        except Exception as e:
            failed.append((str(f.filing_date), str(f.form), "xbrl", repr(e)))
            continue
        if not xb:
            continue  # pre-XBRL filing: nothing to extract

        form_safe = str(f.form).replace("/", "-")   # 10-K/A → 10-K-A

        for tag, getter in STMT_GETTERS.items():
            try:
                raw_df = getter(xb).to_dataframe()
            except Exception as e:
                failed.append((str(f.filing_date), str(f.form), tag, repr(e)))
                continue
            if raw_df is None or raw_df.empty:
                continue
            fname = f"{tag}_{f.filing_date}_{form_safe}.csv"
            _write_csv_atomic(raw_df, os.path.join(base_path, fname))
            saved += 1

    print(f"Saved {ticker}: {saved} statement files to {base_path}, {len(failed)} failures")
    for fd, form, what, err in failed[:5]:
        print(f"  failed {fd} {form} {what}: {err}")
    return {"saved": saved, "failed": failed}



from concurrent.futures import ThreadPoolExecutor, as_completed
import time

def Main_Multi():
    email = "magnus@pagnus.com"
    set_identity(email)
    base_dir =BASE_DIR
    #tickers = GetAllTickers(base_dir)
    #tickers = tickers["ticker"][:10]
    tickers= ["AAPL"]
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=6) as ex:
        futures = {ex.submit(fetch_one, t,base_dir): t for t in tickers}
        done = 0
        for fut in as_completed(futures):
            tkr, status = fut.result()
            done += 1
            if status != "ok":
                print(f"Error fetching {tkr}: {status}")
            if done % 50 == 0:
                print(f"{done}/{len(tickers)} completed")

    print(f"Elapsed: {time.time()-t0:.1f}s")
    

def fetch_one(tkr,base_dir):
    
    try:
        GetAccountingData_Redux(tkr, 50,base_dir)
        return (tkr,"ok")
    except Exception as e:
        return (tkr,f"err: {e}")





def GetAllTickers(base_dir: Optional[str] = None):

    base_dir = base_dir or BASE_DIR
    path = os.path.join(base_dir, "allTickers.csv")
    df_ticker = pd.read_csv(path)
    return df_ticker

def main():
    
    email = "magnus@pagnus.com"
    set_identity(email)
    base_dir = BASE_DIR
    #tickers = GetAllTickers(base_dir)
    #tickers = tickers["ticker"]
    #tickers = tickers[:2225]
    tickers= ["AAPL", "GOOGL", "XOM", "JPM"]
    for ticker in tickers:
        
        try:
            GetAccountingData_Redux(ticker, 50, base_dir)
        except:
            print(f"Error fetching {ticker}")

if __name__ == "__main__":
    #Main_Multi()
    main()