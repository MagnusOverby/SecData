import pandas as pd
import numpy as np
import duckdb as db



"""

this is the startistics needed for the paper.
Factor migration in the years XX to 2026 as told by YYY



What i want to do is the following 

1) Compute bench marks for each period
2) Understand how every ticker scores every period
3) Do statistics of the migration across the data set.
4) present a "markov chain" of migrations. 
5) present a single case that migrated many times. and tell the story.



1) B
Profitability:  
A) margin=   average( Operating income / revenue,  net revenue / revenue )
B) margin: iability over the last 8 quaters -> margin[0]-margin[-8]
C) Margin stability margin over the last 8 quaters : rolling(window=8).std()

D)Accruals = (Net Income − OCF) / Assets 
E)Accruals drift over 8 quarters
F) Accruals stability = rolling(window=8).std(Accruals) 

-> Create a score here average of A-F -> then we rank it cross sectionally.

2) Leverage
A) Liability: (Long term + Short term debt)/Equity - is there a better measure ? 
B) interest cost/revenue  
C) Liability over the last 8 quaters: Liability[0]-Liability[-8]

-> Create a score here 1/3*A) +1/3*B + 1/3*C -> then we rank it cross sectionally.


3) Growth

A) Revenue growth over 8 quarters
B) Asset growth over 8 quarters
C) Stability of revenue growth (rolling std) — distinguishes real growers from lumpy ones

-> Create a score here 1/3*A) +1/3*B + 1/3*C -> then we rank it cross sectionally.
4) Investments

A) Capex / Assets — how aggressively deploying capital
B) Change in net operating assets (NOA) — captures all forms of investment including working capital
C) R&D / Revenue if available in your data

-> Create a score here 1/3*A) +1/3*B + 1/3*C -> then we rank it cross sectionally.

5) Earnings Quality



-> Create a score here 1/3*A) +1/3*B + 1/3*C -> then we rank it cross sectionally.

"""

# ── Column name glossary ────────────────────────────────────────────────────
# Suffix convention: _is = Income Statement, _bs = Balance Sheet, _cs = Cash Flow Statement
COLUMN_GLOSSARY = {
    # Income Statement (_is)
    "sale_is":    "Net Revenue / Total Sales",
    "oiadp_is":   "Operating Income After Depreciation (EBIT proxy)",
    "ni_is":      "Net Income",
    "xint_is":    "Interest Expense",
    "xrd_is":     "Research & Development Expense",
    "cogs_is":    "Cost of Goods Sold",
    "xsga_is":    "Selling, General & Administrative Expense",
    "dp_is":      "Depreciation & Amortization (Income Statement)",
    "txt_is":     "Income Tax Expense",
    "pi_is":      "Pre-tax Income",
    "epsfx_is":   "Earnings Per Share — Diluted",
    "epspx_is":   "Earnings Per Share — Basic",
    "csho_diluted_is": "Shares Outstanding — Diluted (weighted average)",
    "csho_basic_is":   "Shares Outstanding — Basic (weighted average)",

    # Balance Sheet (_bs)
    "at_bs":      "Total Assets",
    "che_bs":     "Cash & Cash Equivalents",
    "dltt_bs":    "Long-Term Debt",
    "dlc_bs":     "Short-Term Debt (current portion of long-term debt)",
    "seq_bs":     "Shareholders' Equity (book value)",
    "lt_bs":      "Total Liabilities",
    "lct_bs":     "Total Current Liabilities",
    "act_bs":     "Total Current Assets",
    "rect_bs":    "Accounts Receivable",
    "invt_bs":    "Inventories",
    "ppent_bs":   "Property, Plant & Equipment (net)",
    "gdwl_bs":    "Goodwill",
    "intan_bs":   "Intangible Assets (net)",
    "ap_bs":      "Accounts Payable",
    "ivst_bs":    "Short-Term Investments",
    "re_bs":      "Retained Earnings",
    "txdb_bs":    "Deferred Tax Liability",
    "txdba_bs":   "Deferred Tax Asset",

    # Cash Flow Statement (_cs)
    "oancf_cs":   "Operating Cash Flow (Net Cash from Operations)",
    "capx_cs":    "Capital Expenditures",
    "ivncf_cs":   "Net Cash from Investing Activities",
    "fincf_cs":   "Net Cash from Financing Activities",
    "dpc_cs":     "Depreciation & Amortization (Cash Flow Statement)",
    "dv_cs":      "Dividends Paid",
    "prstkc_cs":  "Stock Repurchases",
    "sstk_cs":    "Proceeds from Stock Issuance",
    "dltis_cs":   "Proceeds from Long-Term Debt Issuance",
    "dltr_cs":    "Repayments of Long-Term Debt",
}
# ────────────────────────────────────────────────────────────────────────────


def GetDataFrameFromDuckDb(path):
    """
    Load cleaned_income, cleaned_balance, cleaned_cashflow from DuckDB and
    merge them into a single wide DataFrame.

    Financial columns are suffixed with _is / _bs / _cs to avoid collisions.
    Shared metadata columns (ticker, filing_date, form, sector) are kept once.
    """
    META = {"ticker", "filing_date", "form", "sector", "unnamed: 0"}

    conn = db.connect(path, read_only=True)
    try:
        df_is = conn.execute("SELECT * FROM cleaned_income").df()
        df_bs = conn.execute("SELECT * FROM cleaned_balance").df()
        df_cs = conn.execute("SELECT * FROM cleaned_cashflow").df()
    finally:
        conn.close()

    def _suffix(df, suffix):
        rename = {c: f"{c}_{suffix}" for c in df.columns if c.lower() not in META}
        return df.rename(columns=rename)

    df_is = _suffix(df_is, "is")
    df_bs = _suffix(df_bs, "bs")
    df_cs = _suffix(df_cs, "cs")

    # Keep one copy of metadata from income statement; drop from others before merge
    bs_drop =[c for c in ["form", "sector"] if c in df_bs.columns]
    cs_drop = [c for c in ["form", "sector"] if c in df_cs.columns]

    df = (df_is
          .drop(columns=[c for c in df_is.columns if c.lower() == "unnamed: 0"], errors="ignore")
          .merge(
              df_bs.drop(columns=bs_drop + [c for c in df_bs.columns if c.lower() == "unnamed: 0"], errors="ignore"),
              on=["ticker", "filing_date"], how="outer")
          .merge(
              df_cs.drop(columns=cs_drop + [c for c in df_cs.columns if c.lower() == "unnamed: 0"], errors="ignore"),
              on=["ticker", "filing_date"], how="outer"))

    df["filing_date"] = pd.to_datetime(df["filing_date"], errors="coerce")
    df = df.sort_values(["ticker", "filing_date"]).reset_index(drop=True)
    return df



class CreateFactors:

    def __init__(self,df_raw):

        self._df_raw = df_raw
        self.df_scoring= self.run_per_ticker_analysis()


    def run_per_ticker_analysis(self):


        df = self._df_raw.sort_values(["ticker", "filing_date"]).copy()
        return df.groupby("ticker", group_keys=False)[df.columns].apply(self._per_firm)
        
    def _per_firm(self, row):
        row = CreateFactors.Quality(row)
        row = CreateFactors.Leverage(row)
        row = CreateFactors.Growth(row)
        row = CreateFactors.Investment(row)
        return row

    @staticmethod
    def Quality(row):
        """
        A) Operating margin level:          oiadp / sale
        B) Margin change over 8 quarters:   margin[t] - margin[t-8]
        C) Margin stability:                -rolling(8).std(margin)
        D) Accruals:                        (ni - oancf) / assets, winsorized 1/99
        E) Accruals drift over 8 quarters:  accruals[t] - accruals[t-8]
        F) Accruals stability:              -rolling(8).std(accruals)

        Composite = mean(A..F) — higher = better quality
        """
        sale   = row["sale_is"].replace(0, float("nan"))
        oiadp  = row["oiadp_is"]
        ni     = row["ni_is"]
        oancf  = row["oancf_cs"]
        at     = row["at_bs"].replace(0, float("nan"))

        margin   = (oiadp / sale).replace([float("inf"), float("-inf")], float("nan"))
        accruals = ((ni - oancf) / at).clip(
            lower=((ni - oancf) / at).quantile(0.01),
            upper=((ni - oancf) / at).quantile(0.99)
        )

        margin_level  = margin
        margin_drift  = margin - margin.shift(8)
        margin_stab   = -margin.rolling(8).std()

        accruals_level = accruals
        accruals_drift = accruals - accruals.shift(8)
        accruals_stab  = -accruals.rolling(8).std()

        composite = pd.concat(
            [margin_level, margin_drift, margin_stab,
             accruals_level, accruals_drift, accruals_stab], axis=1
        ).mean(axis=1, skipna=False)

        row = row.copy()
        row["quality_margin"]        = margin_level
        row["quality_margin_drift"]  = margin_drift
        row["quality_margin_stab"]   = margin_stab
        row["quality_accruals"]      = accruals_level
        row["quality_accruals_drift"]= accruals_drift
        row["quality_accruals_stab"] = accruals_stab
        row["quality_score"]         = composite
        return row

    @staticmethod
    def Leverage(row):
        """
        A) Net Debt / OCF:                   (dltt + dlc - che) / oancf  (lower = better, negated)
        B) Interest coverage:                xint / oiadp  (higher = worse, negated)
        C) Change in Net Debt/OCF over 8q:   drift (higher = worse, negated)

        Composite = mean(-A, -B, -C) — higher score = less levered = better
        """
        che   = row["che_bs"].fillna(0)
        at    = row["at_bs"].replace(0, float("nan"))
        dltt  = row["dltt_bs"].fillna(0)
        dlc   = row["dlc_bs"].fillna(0)
        xint  = row["xint_is"].fillna(0)
        oiadp = row["oiadp_is"].replace(0, float("nan"))
        oancf = row["oancf_cs"].replace(0, float("nan"))

        Netdebt_ocf = (dltt+dlc-che)/(oancf).replace([float("inf"), float("-inf")], float("nan"))
       
        interest_cover = (xint / oiadp.abs()).replace([float("inf"), float("-inf")], float("nan")).clip(0, 5)
        Netdebt_ocf_drift = Netdebt_ocf - Netdebt_ocf.shift(8)

        composite = pd.concat([-Netdebt_ocf, -interest_cover, -Netdebt_ocf_drift], axis=1).mean(axis=1, skipna=False)

        row = row.copy()
        row["leverage_netdebt_da"]        = Netdebt_ocf
        row["leverage_cover"]     = interest_cover
        row["leverage_da_drift"]  = Netdebt_ocf_drift
        row["leverage_score"]     = composite
        return row
    @staticmethod
    def Growth(row):
        """
        A) Revenue growth over 8 quarters:   (sale_t / sale_{t-8}) - 1
        B) Asset growth over 8 quarters:     (at_t   / at_{t-8})   - 1
        C) Revenue growth stability:         -rolling(8).std(sale QoQ growth)
           negated so that stable growers score higher

        Composite = mean(A, B, C) — cross-sectional rank applied by caller
        """
        sale = row["sale_is"].replace(0, float("nan"))
        at   = row["at_bs"].replace(0, float("nan"))

        rev_8q      = (sale / sale.shift(8) - 1).clip(-5, 5)
        asset_8q    = (at   / at.shift(8)   - 1).clip(-5, 5)
        qoq_growth  = sale.pct_change().replace([float("inf"), float("-inf")], float("nan"))
        rev_stab    = -qoq_growth.rolling(8).std()   # negate: lower vol = higher score

        composite = pd.concat([rev_8q, asset_8q, rev_stab], axis=1).mean(axis=1, skipna=False)

        row = row.copy()
        row["growth_rev_8q"]   = rev_8q
        row["growth_asset_8q"] = asset_8q
        row["growth_stability"] = rev_stab
        row["growth_score"]    = composite
        return row
    
    @staticmethod
    def Investment(row):
        """
        A) Capex / Assets:                  capx / at
        B) Change in NOA over 8 quarters:   NOA = (at - che) - (lt - dltt - dlc)
                                            noa_change = NOA[t] - NOA[t-8]  (scaled by at)
        C) R&D / Revenue:                   xrd / sale  (NaN for non-R&D firms → excluded from mean)

        Composite = mean(A, B, C, skipna=True) — higher = more investment activity
        """
        at   = row["at_bs"].replace(0, float("nan"))
        capx = row["capx_cs"].abs()
        che  = row["che_bs"].fillna(0)
        lt   = row["lt_bs"].fillna(0)
        dltt = row["dltt_bs"].fillna(0)
        dlc  = row["dlc_bs"].fillna(0)
        xrd  = row["xrd_is"]
        sale = row["sale_is"].replace(0, float("nan"))

        capx_intensity = (capx / at).replace([float("inf"), float("-inf")], float("nan")).clip(0, 1)

        noa = ((at - che) - (lt - dltt - dlc)) / at
        noa_change = (noa - noa.shift(8)).clip(-2, 2)

        rd_intensity = (xrd / sale).replace([float("inf"), float("-inf")], float("nan")).clip(0, 1)

        composite = pd.concat([capx_intensity, noa_change, rd_intensity], axis=1).mean(axis=1, skipna=True)

        row = row.copy()
        row["invest_capx"]     = capx_intensity
        row["invest_noa"]      = noa_change
        row["invest_rd"]       = rd_intensity
        row["invest_score"]    = composite
        return row

def rank_and_bucket(df, score_cols=None, lower_cut=0.5, upper_cut=0.5):
    """
    Cross-sectionally rank each score column within each filing_date and assign:
      +1  above upper_cut percentile
      -1  at or below lower_cut percentile
       0  in between (only when lower_cut != upper_cut)
      NaN  score was NaN

    Defaults: lower_cut=upper_cut=0.5 → binary median split, no middle bucket.
    To reintroduce a middle: lower_cut=0.2, upper_cut=0.8.
    """
    if score_cols is None:
        score_cols = ["quality_score", "leverage_score", "growth_score", "invest_score"]

    def _to_signal(series):
        r = series.rank(pct=True, na_option="keep")
        signal = pd.Series(0.0, index=series.index)
        signal[r > upper_cut]  =  1.0
        signal[r <= lower_cut] = -1.0
        signal[r.isna()]       =  np.nan
        return signal

    result = df.copy()
    q_cols = []
    for col in score_cols:
        q_col = col.replace("_score", "_q")
        result[q_col] = (
            result.groupby("filing_date", group_keys=False)[col]
            .transform(_to_signal)
        )
        q_cols.append(q_col)

    # Composite: mean of individual signals, re-signalled cross-sectionally
    result["_composite_raw"] = result[q_cols].mean(axis=1, skipna=True)
    result["composite_q"] = (
        result.groupby("filing_date", group_keys=False)["_composite_raw"]
        .transform(_to_signal)
    )
    result = result.drop(columns=["_composite_raw"])

    return result

def build_score_card(db_path, out_path):
    """
    Run all four factors for every ticker across the full history, rank them
    cross-sectionally into quintile buckets, and write the results to a CSV.
    """
    import os

    METADATA = ["ticker", "filing_date", "form", "sector"]
    FACTOR_COLS = [
        # Quality
        "quality_margin", "quality_margin_drift", "quality_margin_stab",
        "quality_accruals", "quality_accruals_drift", "quality_accruals_stab",
        "quality_score",
        # Leverage
        "leverage_netdebt_da", "leverage_cover", "leverage_da_drift", "leverage_score",
        # Growth
        "growth_rev_8q", "growth_asset_8q", "growth_stability", "growth_score",
        # Investment
        "invest_capx", "invest_noa", "invest_rd", "invest_score",
    ]
    print("Loading data from DuckDB...")
    df = GetDataFrameFromDuckDb(db_path)
    print(f"  {len(df):,} rows, {df['ticker'].nunique():,} tickers")

    print("Computing factors...")
    cf = CreateFactors(df)
    scored = cf.df_scoring.reset_index(drop=True)

    keep = [c for c in METADATA if c in scored.columns] + FACTOR_COLS
    scored = scored[keep].sort_values(["ticker", "filing_date"]).reset_index(drop=True)

    print("Ranking and bucketing...")
    out = rank_and_bucket(scored, lower_cut=0.2, upper_cut=0.8)

    out.to_csv(out_path, index=False)
    print(f"Saved {len(out):,} rows × {len(out.columns)} columns → {os.path.basename(out_path)}")
    print(f"  Non-null quality_score:   {out['quality_score'].notna().sum():,}")
    print(f"  Non-null leverage_score:  {out['leverage_score'].notna().sum():,}")
    print(f"  Non-null growth_score:    {out['growth_score'].notna().sum():,}")
    print(f"  Non-null invest_score:    {out['invest_score'].notna().sum():,}")
    print(f"  Non-null composite_q:     {out['composite_q'].notna().sum():,}")
    return out


SIGNAL_COLS = ["quality_q", "leverage_q", "growth_q", "invest_q"]

# key order: (quality_q, leverage_q, growth_q, invest_q)
# leverage +1 = low leverage (good), -1 = high leverage (bad)
STATE_NAMES = {
    ( 1.0,  1.0,  1.0,  1.0): "Compounder",       # top on all four
    ( 1.0,  1.0,  1.0, -1.0): "Mature",            # all good, harvesting capex
    ( 1.0,  1.0, -1.0,  1.0): "Reinvestor",        # quality + fortress, investing, not yet growing
    ( 1.0,  1.0, -1.0, -1.0): "Cash Cow",          # quality + fortress, no growth or investment
    ( 1.0, -1.0,  1.0,  1.0): "Leveraged Grower",  # quality + growth + investing, but levered
    ( 1.0, -1.0,  1.0, -1.0): "Leveraged Quality", # quality + growth, levered, not investing
    ( 1.0, -1.0, -1.0,  1.0): "Turnaround",        # quality + investing, levered, not growing
    ( 1.0, -1.0, -1.0, -1.0): "Challenged",        # only quality positive
    (-1.0,  1.0,  1.0,  1.0): "Expanding",         # growing + investing + clean BS, low quality
    (-1.0,  1.0,  1.0, -1.0): "Efficient Grower",  # growing + clean BS, low quality, not investing
    (-1.0,  1.0, -1.0,  1.0): "Fortress Investor", # strong BS + investing, low quality, not growing
    (-1.0,  1.0, -1.0, -1.0): "Fortress",          # only balance sheet strength
    (-1.0, -1.0,  1.0,  1.0): "Aggressive",        # growing + investing, levered, low quality
    (-1.0, -1.0,  1.0, -1.0): "Speculative",       # growing, levered, low quality, not investing
    (-1.0, -1.0, -1.0,  1.0): "Deteriorating",     # investing, but weak on everything else
    (-1.0, -1.0, -1.0, -1.0): "Distressed",        # bottom on all four
}


def _migration_matrix(df, lag, names):
    ordered = df.sort_values(["ticker", "filing_date"])
    from_   = ordered["state_name"]
    to_     = ordered.groupby("ticker")["state_name"].shift(-lag)
    pairs   = pd.DataFrame({"from": from_, "to": to_}).dropna()
    return (pairs.groupby(["from", "to"]).size()
                 .unstack(fill_value=0)
                 .reindex(index=names, columns=names, fill_value=0))


def build_migration_matrices(df, state_names=None, lags=(1, 2, 4)):
    """
    Assign named states to df and build one migration matrix per lag.
    Unmatched non-null rows are labelled "No Man's Land".
    Returns (df_with_state_name, {lag: DataFrame matrix}).
    """
    if state_names is None:
        state_names = STATE_NAMES
    df       = df.copy()
    key      = df[SIGNAL_COLS].apply(tuple, axis=1)
    has_data = df[SIGNAL_COLS].notna().all(axis=1)
    df["state_name"] = key.map(state_names)
    df.loc[has_data & df["state_name"].isna(), "state_name"] = "No Man's Land"
    names = list(state_names.values()) + ["No Man's Land"]
    return df, {lag: _migration_matrix(df, lag, names) for lag in lags}


if __name__=="__main__":
    
    PATH_db = r"D:\code\SEC_Fundamentals\sec_fundamentals.duckdb"
    PATH_out = r"D:\code\SEC_Fundamentals\score_card.csv"
    
    df = build_score_card(PATH_db,PATH_out)
    
    score_col = [c for c in df.columns if "_q" in c]+["ticker","filing_date"]
    
    score_df = df.loc[:,score_col] 
    
    calc_col = [c for c in score_col if "_q" in c and "composite" not in c]
    
    score_df["state"] = score_df[calc_col].apply(tuple,axis=1)
    
    score_df_clean = score_df.dropna()
    
    score_freq = score_df_clean.groupby("state").size().reset_index(name="count").sort_values("count",ascending=False)
    
    print(score_freq)
    
    # Karl Jung would be proud:
        
    state_names = {
    ( 0.0,  0.0,  0.0,  0.0): "Mediocre",
    ( 1.0,  1.0,  1.0,  1.0): "Compounder",
    (-1.0, -1.0, -1.0, -1.0): "Distressed",
    ( 1.0,  0.0,  0.0,  0.0): "Quality",
    ( 0.0,  1.0,  0.0,  0.0): "Fortress",
    ( 0.0, -1.0,  0.0,  0.0): "Leveraged",
    ( 0.0,  0.0,  1.0,  0.0): "Grower",
    ( 0.0,  0.0,  1.0,  1.0): "Expander",
    ( 1.0,  0.0,  1.0,  0.0): "Quality Grower",
    ( 0.0,  0.0,  0.0,  1.0): "Deployer",
    ( 0.0,  0.0,  0.0, -1.0): "Harvester",
    }

    
    
    # Now that i have my score over time 
    
    # Now i want to translate this df to sometihng nicer
    """
    quality_q  leverage_q  growth_q  ...  composite_q  ticker filing_date
0            NaN         NaN       NaN  ...          0.0       A  2021-12-17
1            NaN         NaN       NaN  ...          0.0       A  2022-12-21
2            NaN         NaN       NaN  ...          1.0       A  2023-12-20
3            NaN         NaN       NaN  ...          0.0       A  2024-06-03
4            NaN         NaN       NaN  ...          0.0       A  2024-08-30
         ...         ...       ...  ...          ...     ...         ...
76971        1.0         0.0       0.0  ...          0.0     ZWS  2025-02-10
76972        0.0         1.0       0.0  ...          0.0     ZWS  2025-04-22
76973        0.0         0.0      -1.0  ...         -1.0     ZWS  2025-07-29
76974        0.0         0.0      -1.0  ...         -1.0     ZWS  2025-10-28
76975        1.0         0.0       0.0  ...          0.0     ZWS  2026-02-09
    
    
    this is what i have, now i want to check the prevalence of any number if any field.
    
    now lets do it like this.
    
    For every column containing _q 
        
        # in athat column
        COL = df.loc[:,COL]
        dict = {1:0,0:0,-1:0,np.Nan:0}
        
        for v in COL
         
            dict[v]+=1
            
        
        
    
    
    """
    

# We have now defined the following.

"""
growth
StateCountCandidate NameRationale(1,1,1,1)507CompounderExcellent on all four(0,0,0,0)5752MediocreMiddle of everything(-1,-1,-1,-1)113DistressedPoor on all four(1,0,0,0)2150QualityHigh quality, nothing else stands out(0,1,0,0)1630FortressFinancially healthy, conservative(0,-1,0,0)1459LeveragedDebt-laden, nothing else(0,0,1,0)1175GrowerPure growth story(0,0,1,1)935ExpanderGrowing and investing simultaneously(1,0,1,0)698Quality GrowerQuality firm that is also growing(0,0,0,1)1450DeployerInvesting heavily, nothing else yet(0,0,0,-1)1525HarvesterNot investing, extracting returns


"""

