# -*- coding: utf-8 -*-
import pandas as pd
from model_migration_story import GetDataFrameFromDuckDb, CreateFactors

PATH = r"D:\code\SEC_Fundamentals\sec_fundamentals.duckdb"


def test_get_dataframe_from_duckdb(path):
    print("Loading merged DataFrame from DuckDB...")
    df = GetDataFrameFromDuckDb(path)

    print(f"  Rows:     {len(df):,}")
    print(f"  Columns:  {len(df.columns):,}")
    print(f"  Tickers:  {df['ticker'].nunique():,}")
    print(f"  Period:   {df['filing_date'].min().date()} to {df['filing_date'].max().date()}")

    is_cols = [c for c in df.columns if c.endswith("_is")]
    bs_cols = [c for c in df.columns if c.endswith("_bs")]
    cs_cols = [c for c in df.columns if c.endswith("_cs")]
    print(f"  _is cols: {len(is_cols)}  |  _bs cols: {len(bs_cols)}  |  _cs cols: {len(cs_cols)}")

    meta = {"ticker", "filing_date", "form", "sector"}
    bare = [c for c in df.columns if c not in meta and not any(c.endswith(s) for s in ("_is", "_bs", "_cs"))]
    if bare:
        print(f"  WARNING — unsuffixed columns found: {bare}")
    else:
        print("  No unsuffixed financial columns ✓")

    aapl = df[df["ticker"] == "AAPL"]
    if not aapl.empty:
        print(f"  AAPL rows: {len(aapl)}  |  sale_is non-null: {aapl['sale_is'].notna().sum()}")
    else:
        print("  AAPL not found in data")

    print("  PASS\n")
    return df


def test_factors(path):
    print("Testing all factors...")
    df  = GetDataFrameFromDuckDb(path)
    cf  = CreateFactors(df)
    out = cf.df_scoring.reset_index(drop=True)

    factor_groups = {
        "Quality":    ["quality_margin", "quality_margin_drift", "quality_margin_stab",
                       "quality_accruals", "quality_accruals_drift", "quality_accruals_stab",
                       "quality_score"],
        "Leverage":   ["leverage_netdebt_da", "leverage_cover", "leverage_da_drift", "leverage_score"],
        "Growth":     ["growth_rev_8q", "growth_asset_8q", "growth_stability", "growth_score"],
        "Investment": ["invest_capx", "invest_noa", "invest_rd", "invest_score"],
    }

    for group, cols in factor_groups.items():
        print(f"\n  {group}")
        for col in cols:
            n = out[col].notna().sum()
            print(f"    {col:<30s}: {n:,} non-null")

    score_cols = ["quality_score", "leverage_score", "growth_score", "invest_score"]
    aapl = out[out["ticker"] == "AAPL"][["filing_date"] + score_cols]
    print(f"\n  AAPL — last 4 quarters:")
    print(aapl.tail(4).to_string(index=False))
    print("\n  PASS\n")


def test_leverage_googl(path):
    """GOOGL is net-cash pre-2025: leverage_netdebt_da <= 0, leverage_score > 0."""
    print("Testing Leverage — GOOGL...")
    df  = GetDataFrameFromDuckDb(path)
    cf  = CreateFactors(df)
    out = cf.df_scoring.reset_index(drop=True)

    cols = ["filing_date", "che_bs", "dltt_bs", "dlc_bs", "oancf_cs",
            "leverage_netdebt_da", "leverage_cover", "leverage_da_drift", "leverage_score"]
    googl = out[out["ticker"] == "GOOGL"][cols].tail(6)

    if googl.empty:
        print("  FAIL — GOOGL not found in dataset")
        return

    pd.set_option("display.width", 200)
    pd.set_option("display.float_format", "{:.3f}".format)
    print(googl.to_string(index=False))

    all_googl = out[out["ticker"] == "GOOGL"][cols]
    ref = all_googl[all_googl["filing_date"] < "2025-01-01"].tail(1)
    if ref.empty:
        print("  SKIP — no pre-2025 rows found")
        return

    r = ref.iloc[0]
    dlc = 0 if pd.isna(r["dlc_bs"]) else r["dlc_bs"]
    net_debt = r["dltt_bs"] + dlc - r["che_bs"]
    print(f"\n  Reference period:        {r['filing_date'].date()}")
    print(f"  Cash:                    {r['che_bs']:,.0f}")
    print(f"  Long-term debt:          {r['dltt_bs']:,.0f}")
    print(f"  Net Debt:                {net_debt:,.0f}  (expect < 0 for net-cash)")
    print(f"  Net Debt / OCF:          {r['leverage_netdebt_da']:.3f}  (expect <= 0)")
    print(f"  Leverage score:          {r['leverage_score']:.3f}  (expect > 0)")

    assert r["leverage_netdebt_da"] <= 0, \
        f"FAIL: GOOGL should have net cash in {r['filing_date'].date()}, got {r['leverage_netdebt_da']:.3f}"
    assert r["leverage_score"] > 0, \
        f"FAIL: GOOGL leverage score should be positive in {r['filing_date'].date()}, got {r['leverage_score']:.3f}"

    print("  PASS\n")


def test_googl_all_factors(path):
    """
    Sanity-check all four factors for GOOGL using a pre-2025 reference period.

    Known facts about GOOGL (Alphabet) used as assertions:
      Quality:    High operating margins (>20%), low accruals (OCF >> NI)
      Leverage:   Net cash position (debt < cash) → negative Net Debt/OCF
      Growth:     Consistent revenue and asset growth over 8 quarters
      Investment: High capex intensity + significant R&D spend
    """
    print("Testing all factors — GOOGL...")

    df  = GetDataFrameFromDuckDb(path)
    cf  = CreateFactors(df)
    out = cf.df_scoring.reset_index(drop=True)

    pd.set_option("display.width", 200)
    pd.set_option("display.float_format", "{:.3f}".format)

    googl_all = out[out["ticker"] == "GOOGL"]
    ref = googl_all[googl_all["filing_date"] < "2025-01-01"].tail(1)

    if ref.empty:
        print("  SKIP — no pre-2025 GOOGL rows found")
        return

    r = ref.iloc[0]
    print(f"\n  Reference period: {r['filing_date'].date()}")

    # ── Quality ──────────────────────────────────────────────────────────────
    print(f"\n  Quality")
    print(f"    quality_margin:         {r['quality_margin']:.3f}  (expect > 0.20)")
    print(f"    quality_accruals:       {r['quality_accruals']:.3f}  (expect < 0: OCF > NI)")
    print(f"    quality_score:          {r['quality_score']:.3f}  (expect > 0)")

    assert r["quality_margin"] > 0.20, \
        f"FAIL: GOOGL operating margin should exceed 20%, got {r['quality_margin']:.3f}"
    assert r["quality_accruals"] < 0, \
        f"FAIL: GOOGL accruals should be negative (OCF > NI), got {r['quality_accruals']:.3f}"

    # ── Leverage ─────────────────────────────────────────────────────────────
    print(f"\n  Leverage")
    dlc = 0 if pd.isna(r["dlc_bs"]) else r["dlc_bs"]
    net_debt = r["dltt_bs"] + dlc - r["che_bs"]
    print(f"    Net Debt:               {net_debt:,.0f}  (expect < 0)")
    print(f"    leverage_netdebt_da:    {r['leverage_netdebt_da']:.3f}  (expect <= 0)")
    print(f"    leverage_score:         {r['leverage_score']:.3f}  (expect > 0)")

    assert r["leverage_netdebt_da"] <= 0, \
        f"FAIL: GOOGL Net Debt/OCF should be <= 0, got {r['leverage_netdebt_da']:.3f}"
    assert r["leverage_score"] > 0, \
        f"FAIL: GOOGL leverage score should be positive, got {r['leverage_score']:.3f}"

    # ── Growth ───────────────────────────────────────────────────────────────
    print(f"\n  Growth")
    print(f"    growth_rev_8q:          {r['growth_rev_8q']:.3f}  (expect > 0)")
    print(f"    growth_asset_8q:        {r['growth_asset_8q']:.3f}  (expect > 0)")
    print(f"    growth_score:           {r['growth_score']:.3f}")

    assert r["growth_rev_8q"] > 0, \
        f"FAIL: GOOGL revenue should be higher than 8 quarters ago, got {r['growth_rev_8q']:.3f}"
    assert r["growth_asset_8q"] > 0, \
        f"FAIL: GOOGL assets should be higher than 8 quarters ago, got {r['growth_asset_8q']:.3f}"

    # ── Investment ───────────────────────────────────────────────────────────
    print(f"\n  Investment")
    print(f"    invest_capx:            {r['invest_capx']:.3f}  (expect > 0.02: heavy capex vs large asset base)")
    print(f"    invest_rd:              {r['invest_rd']:.3f}  (expect > 0.10: heavy R&D)")
    print(f"    invest_score:           {r['invest_score']:.3f}  (expect > 0)")

    assert r["invest_capx"] > 0.02, \
        f"FAIL: GOOGL capex/assets should exceed 2%, got {r['invest_capx']:.3f}"
    assert r["invest_rd"] > 0.10, \
        f"FAIL: GOOGL R&D/revenue should exceed 10%, got {r['invest_rd']:.3f}"

    print("\n  PASS\n")


if __name__ == "__main__":
    test_get_dataframe_from_duckdb(PATH)
    test_factors(PATH)
    test_leverage_googl(PATH)
    test_googl_all_factors(PATH)
