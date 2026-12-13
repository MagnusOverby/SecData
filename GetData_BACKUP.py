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

# Base directory for saved data. Can be overridden with the
# SEC_FUNDAMENTALS_DIR environment variable.
BASE_DIR = os.environ.get('SEC_FUNDAMENTALS_DIR', r"D:\code\SEC_Fundamentals")

def saveAccountingData(df_dict,path):
    
    output_dir = f"{path}"
    os.makedirs(output_dir, exist_ok=True)
    
    
    for key,df in df_dict.items():
        if not df:
            continue
        file_path = os.path.join(output_dir, f"{key}.csv")
        #neet to concat them now
        df_out = pd.concat(df,axis=0,sort=False,keys=range(len(df)),ignore_index=True)
        df_out.to_csv(file_path)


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



def _pivot_statement(raw_df: pd.DataFrame,preferred_column=None) -> pd.DataFrame:
    """
    Convert a statement dataframe (rows=items, cols include date columns)
    into a single-row DataFrame (cols=item labels, values from the latest period).
    """
    # Identify date columns (YYYY-MM-DD format)
    date_cols = [c for c in raw_df.columns
                 if isinstance(c, str) and len(c) == 10 and c[4] == '-' and c[7] == '-']
    if not date_cols:
        return pd.DataFrame()
    
    
    latest_col = max(date_cols)
    
    if preferred_column and preferred_column in date_cols:
        latest_col = preferred_column
    else:
        latest_col = max(date_cols)
    # Pick the most recent date column only
    latest_col = max(date_cols)

    # Build column names from label (+ concept for duplicates)
    if 'label' in raw_df.columns:
        labels = raw_df['label'].astype(str).str.strip()
        concepts = raw_df['concept'].astype(str).str.strip() if 'concept' in raw_df.columns else None
        cols = labels.copy()
        if concepts is not None:
            dup = cols.duplicated(keep=False)
            cols[dup] = cols[dup] + " (" + concepts[dup] + ")"
        # Force uniqueness for any remaining duplicates
        seen = {}
        unique_cols = []
        for c in cols:
            if c in seen:
                seen[c] += 1
                unique_cols.append(f"{c}_{seen[c]}")
            else:
                seen[c] = 1
                unique_cols.append(c)
        cols = unique_cols
    else:
        cols = list(range(len(raw_df)))

    # Build single-row result: column names = item labels, values = latest period
    values = pd.to_numeric(raw_df[latest_col], errors='coerce').values
    result = pd.DataFrame([values], columns=cols)
    return result

"""
def _extract_annual_facts(df_facts, xb, stmt_type):
    """
    #Extract annual (FY) facts for a given statement type from a 10-K filing.
    #Layer 1: filter by fiscal_period == 'FY'  (works for newer filings)
    #Layer 2: filter by context_ref with duration > 300 days (fallback for older filings)
    #Returns a single-row wide DataFrame, or empty DataFrame if nothing found.
    """
    base_mask = (
        (df_facts['is_dimensioned'] == False) &
        (df_facts['statement_type'] == stmt_type)
    )
    
    def _dedup_max(df_subset):                                              
        return (df_subset[['label', 'numeric_value']]                       
                .dropna(subset=['numeric_value'])                            
                .sort_values('numeric_value',                               
                             key=lambda s: s.abs(), ascending=False)        
                .drop_duplicates('label'))

    
    # Layer 1: fiscal_period tag
    filtered = df_facts[base_mask & (df_facts['fiscal_period'] == 'FY')]
    filtered = _dedup_max(filtered)  

    if filtered.empty:
        # Layer 2: annual context IDs derived from period duration > 300 days
        annual_ctx_ids = set()
        for p in xb.reporting_periods:
            if p['type'] == 'duration' and p.get('days', 0) > 300:
                annual_ctx_ids.update(p.get('context_ids', []))

        if annual_ctx_ids:
            filtered = df_facts[base_mask & df_facts['context_ref'].isin(annual_ctx_ids)]
            filtered = filtered[['label', 'numeric_value']].drop_duplicates('label')

    if filtered.empty:
        return pd.DataFrame()

    return filtered.set_index('label').T.reset_index(drop=True)
"""


def _extract_annual_facts(df_facts, xb, stmt_type):
    """
    Extract annual (FY) facts for a given statement type from a 10-K filing.
    Layer 1a: fiscal_period=='FY' AND entity-level annual context (strictest)
    Layer 1b: fiscal_period=='FY' only (broader fallback)
    Layer 2:  duration > 300 days context (fallback for older filings)
    """
    base_mask = (
        (df_facts['is_dimensioned'] == False) &
        (df_facts['statement_type'] == stmt_type)
    )

    # Compute entity-level annual context IDs upfront (reused in all layers)
    annual_ctx_ids = set()
    for p in xb.reporting_periods:
        if p['type'] == 'duration' and p.get('days', 0) > 300:
            annual_ctx_ids.update(p.get('context_ids', []))

    def _to_wide(filtered):
        filtered = (filtered[['label', 'numeric_value']]
                    .dropna(subset=['label', 'numeric_value'])
                    .drop_duplicates('label'))
        if filtered.empty:
            return pd.DataFrame()
        return filtered.set_index('label').T.reset_index(drop=True)

    # Layer 1a: strictest — requires both FY tag AND entity-level annual context
    # This excludes segment/note facts that share an FY label but live in a
    # different (longer, dimension-qualified) context_ref.
    if annual_ctx_ids:
        filtered = df_facts[base_mask
                            & (df_facts['fiscal_period'] == 'FY')
                            & df_facts['context_ref'].isin(annual_ctx_ids)]
        result = _to_wide(filtered)
        if not result.empty:
            return result

    # Layer 1b: FY tag only (broader, no context filter)
    filtered = df_facts[base_mask & (df_facts['fiscal_period'] == 'FY')]
    result = _to_wide(filtered)
    if not result.empty:
        return result

    # Layer 2: duration > 300 days context (fallback for older filings)
    if annual_ctx_ids:
        filtered = df_facts[base_mask & df_facts['context_ref'].isin(annual_ctx_ids)]
        result = _to_wide(filtered)
        if not result.empty:
            return result

    return pd.DataFrame()


def GetAccountingData_Redux(ticker: str, howFarBack: int, base_dir: Optional[str] = None):
    """
    Pull last `howFarBack` 10-Q and 10-K filings, parse XBRL, and save one CSV per filing:
      <BASE_DIR>/<TICKER>/{IS|CF|BS}.csv
    For 10-K: uses _extract_annual_facts (FY mask + duration fallback) for IS and CF.
    For 10-Q: uses statement.to_dataframe() + _pivot_statement.
    """
    base_dir = base_dir or BASE_DIR
    base_path = os.path.join(base_dir, ticker)
    os.makedirs(base_path, exist_ok=True)

    for stmt in ("IS", "CF", "BS"):
        old_file = os.path.join(base_path, f"{stmt}.csv")
        if os.path.exists(old_file):
            os.remove(old_file)

    c = Company(ticker)

    output = {"IS": [], "BS": [], "CF": []}

    def _add_metadata(wide, f):
        wide["filing_date"] = pd.to_datetime(getattr(f, "filing_date", None))
        wide["accession_no"] = getattr(f, "accession_no", None)
        wide["form"]         = getattr(f, "form", None)
        return wide

    filings_q = list(c.get_filings(form="10-Q").latest(howFarBack))
    filings_k = list(c.get_filings(form="10-K").latest(howFarBack))
    filings = sorted(
        {f.accession_no: f for f in filings_q + filings_k}.values(),
        key=lambda f: f.filing_date
    )

    for f in filings:
        try:
            xb = f.xbrl()
            if not xb:
                continue

            stmts = []

            if f.form == '10-K':
                df_facts = xb.facts.to_dataframe()

                for tag, stmt_type in [("IS", "IncomeStatement"), ("CF", "CashFlowStatement")]:
                    try:
                        wide = _extract_annual_facts(df_facts, xb, stmt_type)
                        if wide.shape[0] > 0:
                            wide = _add_metadata(wide, f)
                            output[tag].append(wide)
                            stmts.append(tag)
                    except Exception:
                        continue

                try:
                    df = xb.statements.balance_sheet().to_dataframe()
                    if df is not None and not df.empty:
                        wide = _pivot_statement(df)
                        if wide.shape[0] > 0:
                            wide = _add_metadata(wide, f)
                            output["BS"].append(wide)
                            stmts.append("BS")
                except Exception:
                    pass

            else:  # 10-Q
                for tag, getter in [
                    ("IS", xb.statements.income_statement),
                    ("CF", xb.statements.cashflow_statement),
                    ("BS", xb.statements.balance_sheet),
                ]:
                    try:
                        df = getter().to_dataframe()
                        if df is None or df.empty:
                            continue
                        wide = _pivot_statement(df)
                        if wide.shape[0] > 0:
                            wide = _add_metadata(wide, f)
                            output[tag].append(wide)
                            stmts.append(tag)
                    except Exception:
                        continue

            if not stmts:
                continue

        except Exception:
            continue

    saveAccountingData(output, base_path)
    print(f"Saved {ticker} to {base_path}")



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
    tickers= ["AAPL"]
    for ticker in tickers:
        
        try:
            GetAccountingData_Redux(ticker, 50, base_dir)
        except:
            print(f"Error fetching {ticker}")

if __name__ == "__main__":
    #Main_Multi()
    main()