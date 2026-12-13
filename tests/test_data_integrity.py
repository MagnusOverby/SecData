# -*- coding: utf-8 -*-
"""
Data-integrity checks on the cleaned_* tables in sec_fundamentals.duckdb.

These read the OUTPUT of the last pipeline run (cleaned_income / cleaned_balance /
cleaned_cashflow) plus raw_filings for a baseline. They are read-only.
After fixing the pipeline, regenerate the cleaned tables and rerun:

    python -m unittest tests.test_data_integrity -v

Docstring numbers: before the 2026-12-05 fix pass -> after it.
"""
import os
import unittest

import numpy as np
import pandas as pd

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.environ.get("SEC_FUNDAMENTALS_DB", os.path.join(REPO, "sec_fundamentals.duckdb"))


def _pass_rate(lhs, rhs, tol):
    v = lhs.notna() & rhs.notna() & ((lhs != 0) | (rhs != 0))
    rel = ((lhs - rhs).abs() / rhs.abs().clip(lower=1))[v]
    return (rel < tol).mean(), int(v.sum())


def _col(df, name):
    return df[name] if name in df.columns else pd.Series(np.nan, index=df.index)


@unittest.skipUnless(os.path.exists(DB_PATH), f"DuckDB not found at {DB_PATH}")
class TestCleanedData(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        import duckdb
        con = duckdb.connect(DB_PATH, read_only=True)
        try:
            cls.inc = con.execute("SELECT * FROM cleaned_income").df()
            cls.bs = con.execute("SELECT * FROM cleaned_balance").df()
            cls.cf = con.execute("SELECT * FROM cleaned_cashflow").df()
            cls.raw_cf_pass = cls._raw_cf_identity(con)
        finally:
            con.close()
        for d in (cls.inc, cls.bs, cls.cf):
            d["filing_date"] = pd.to_datetime(d["filing_date"])
            d.sort_values(["ticker", "filing_date"], inplace=True)
            d.reset_index(drop=True, inplace=True)

    @staticmethod
    def _raw_cf_identity(con):
        """Baseline: CF identity on raw (unconverted YTD) filings."""
        m = {
            "us-gaap_NetCashProvidedByUsedInOperatingActivities": "oancf",
            "us-gaap_NetCashProvidedByUsedInInvestingActivities": "ivncf",
            "us-gaap_NetCashProvidedByUsedInFinancingActivities": "fincf",
            "us-gaap_EffectOfExchangeRateOnCashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents": "exre",
            "us-gaap_EffectOfExchangeRateOnCashAndCashEquivalents": "exre",
            "us-gaap_CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalentsPeriodIncreaseDecreaseIncludingExchangeRateEffect": "chech",
            "us-gaap_CashAndCashEquivalentsPeriodIncreaseDecrease": "chech",
        }
        cm = pd.DataFrame({"concept": list(m), "f": list(m.values())})
        con.register("cm", cm)
        d = con.execute("""
            WITH lp AS (SELECT ticker, filing_date, form, MAX(period_date) pd FROM raw_filings
                        WHERE statement_type='CF' AND dimension='false' GROUP BY ALL)
            SELECT r.ticker, r.filing_date, r.form, cm.f, MAX(r.value) AS v
            FROM raw_filings r JOIN lp USING (ticker, filing_date, form) JOIN cm USING (concept)
            WHERE r.statement_type='CF' AND r.dimension='false' AND r.period_date = lp.pd
            GROUP BY ALL""").df()
        con.unregister("cm")
        w = d.pivot_table(index=["ticker", "filing_date", "form"], columns="f",
                          values="v", aggfunc="first")
        lhs = w["oancf"] + w["ivncf"] + w["fincf"] + w["exre"].fillna(0)
        rate, _ = _pass_rate(lhs, w["chech"], 0.01)
        return rate

    # ── scaling ──────────────────────────────────────────────────────────────
    def test_no_negative_share_counts(self):
        """14,202 -> 0 negative csho_basic rows (share counts were YTD-differenced)."""
        for c in ("csho_basic", "csho_diluted"):
            n = int((_col(self.inc, c) < 0).sum())
            self.assertEqual(n, 0, f"{n} negative {c} values")

    def _implied_eps(self):
        inc = self.inc
        ni = _col(inc, "ni_common").fillna(_col(inc, "ni"))
        return ni / _col(inc, "csho_basic").where(lambda s: s > 0)

    def test_eps_consistent_with_ni_over_shares(self):
        """NI to common / basic shares ~ basic EPS (within 5%): 47.4% -> 97.1%."""
        rate, n = _pass_rate(self._implied_eps(), _col(self.inc, "epspx"), 0.05)
        self.assertGreaterEqual(rate, 0.85, f"NI/CSHO~EPSPX pass rate {rate:.1%} (n={n})")

    def test_no_eps_scale_errors(self):
        """
        |EPS| > 1000 that NI / shares does not confirm. Causes: filer XBRL
        scale errors (BBWI EPS tagged as 1,600,000), share counts mapped to
        epspx via label reuse (ALKS), swapped tags (STRL), shell entities with
        100 shares (RH, VTRS). Large EPS that NI/shares confirms (BRK-B class A
        equivalents) is fine. 273 -> 0 rows.
        """
        eps = _col(self.inc, "epspx")
        implied = self._implied_eps()
        confirmed = ((eps - implied).abs() <= 0.1 * eps.abs())
        bad = self.inc[(eps.abs() > 1000) & ~confirmed]
        self.assertEqual(len(bad), 0,
                         f"{len(bad)} rows with |EPS|>1000, e.g. "
                         f"{bad[['ticker', 'filing_date', 'epspx']].head(3).to_dict('records')}")

    def test_no_1000x_jumps_in_total_assets(self):
        """A value 1000x / 1e6x off BOTH neighbours is a units error (KMB, IESC, FUL...)."""
        at = _col(self.bs, "at")
        g = self.bs.assign(at=at).groupby("ticker")["at"]
        prev, nxt = g.shift(1), g.shift(-1)
        r1, r2 = (at / prev).abs(), (at / nxt).abs()
        sandwich = ((r1 > 300) & (r2 > 300)) | ((r1 < 1 / 300) & (r2 < 1 / 300))
        bad = self.bs[sandwich]
        self.assertEqual(len(bad), 0,
                         f"{len(bad)} isolated scale spikes, e.g. "
                         f"{bad[['ticker', 'filing_date', 'form']].head(5).to_dict('records')}")

    # ── YTD conversion ───────────────────────────────────────────────────────
    def test_quarterly_sales_have_few_spikes(self):
        """
        Rows whose 'sale' is >1.7x the centred 5-row median are annual/YTD
        leftovers (trailing 10-Qs, 10-K-A, ...). 3.0% -> 1.0% of rows.
        Seasonal businesses produce some legitimate spikes, hence the 1% budget.
        """
        s = _col(self.inc, "sale")
        med = s.groupby(self.inc["ticker"]).transform(
            lambda x: x.rolling(5, center=True, min_periods=3).median())
        spikes = (s / med) > 1.7
        rate = spikes.sum() / s.notna().sum()
        self.assertLess(rate, 0.01, f"{rate:.1%} of rows are >1.7x neighbours; by form: "
                                    f"{self.inc.loc[spikes, 'form'].value_counts().to_dict()}")

    def test_trailing_quarters_converted(self):
        """
        10-Qs after a ticker's last 10-K have no closing 10-K and were left as
        YTD (MSFT latest 10-Q showed 158.9B sale, 6 months). A trailing Q2/Q3
        that jumps >1.6x over the previous quarter AND still equals a value in
        its own raw filing was never converted. Seasonal jumps are converted
        values, so they do not match the raw filing. 761 -> 0 rows.
        """
        import duckdb
        inc = self.inc
        last_k = inc[inc["form"].str.startswith("10-K")].groupby("ticker")["filing_date"].max()
        trail = inc[inc["form"].str.startswith("10-Q")
                    & (inc["filing_date"] > inc["ticker"].map(last_k))].copy()
        g = trail.groupby("ticker")
        trail["prev"] = g["sale"].shift(1)
        # consecutive quarters only: not across a data gap (RSG 2014 -> 2023) or
        # a fiscal-year change (GEF 2025: Jul 31 -> Dec 31 is a new Q1)
        gap = (pd.to_datetime(trail["period_date"]) - pd.to_datetime(g["period_date"].shift(1))).dt.days
        cand = trail[(trail["prev"] > 0) & (trail["sale"] > 1.6 * trail["prev"]) & (gap <= 100)]
        if cand.empty:
            return
        keys = cand[["ticker", "filing_date", "sale"]].assign(
            filing_date=cand["filing_date"].dt.strftime("%Y-%m-%d"))
        con = duckdb.connect(DB_PATH, read_only=True)
        try:
            con.register("cand", keys)
            hit = con.execute("""
                WITH lp AS (SELECT ticker, filing_date, MAX(period_date) AS pd FROM raw_filings
                            WHERE statement_type = 'IS' GROUP BY ALL)
                SELECT DISTINCT c.ticker, c.filing_date, c.sale
                FROM cand c JOIN lp USING (ticker, filing_date)
                JOIN raw_filings r ON r.ticker = c.ticker AND r.filing_date = c.filing_date
                 AND r.statement_type = 'IS' AND r.period_date = lp.pd AND r.dimension = 'false'
                WHERE abs(r.value - c.sale) <= 1e-6 * abs(c.sale)""").df()
        finally:
            con.close()
        self.assertEqual(len(hit), 0, f"{len(hit)} trailing 10-Q rows still YTD, e.g. "
                                      f"{hit.head(5).to_dict('records')}")

    def test_financials_without_sale_are_converted(self):
        """
        Banks/REITs have no 'sale' so the IS is never converted (AXP, CMA, ...).
        For a converted series the 10-K row (=Q4) is about the size of a 10-Q row;
        unconverted it is ~2x the average YTD 10-Q.
        """
        inc = self.inc
        has_sale = inc.groupby("ticker")["sale"].apply(lambda s: s.notna().mean() >= 0.2)
        fin = inc[inc["ticker"].map(~has_sale)]
        if fin.empty:
            self.skipTest("no tickers without sale")
        k = fin[fin["form"] == "10-K"].groupby("ticker")["pi"].median().abs()
        q = fin[fin["form"] == "10-Q"].groupby("ticker")["pi"].median().abs()
        ratio = (k / q).replace([np.inf, -np.inf], np.nan).dropna()
        self.assertLess(ratio.median(), 1.5,
                        f"median 10-K/10-Q pretax ratio {ratio.median():.2f} over {len(ratio)} tickers")

    def test_cf_identity_not_broken_by_pipeline(self):
        """Raw (YTD) filings pass 93.1%; cleaned rows 86.6% -> 94.1%."""
        cf = self.cf
        lhs = _col(cf, "oancf") + _col(cf, "ivncf") + _col(cf, "fincf") + _col(cf, "exre").fillna(0)
        rate, n = _pass_rate(lhs, _col(cf, "chech"), 0.01)
        self.assertGreaterEqual(rate, self.raw_cf_pass - 0.01,
                                f"cleaned {rate:.1%} vs raw {self.raw_cf_pass:.1%} (n={n})")

    # ── balance sheet ────────────────────────────────────────────────────────
    def test_bs_assets_equal_liabilities_plus_equity_total(self):
        """Guard: AT == LSEQ (100% before and after)."""
        rate, n = _pass_rate(_col(self.bs, "at"), _col(self.bs, "lseq"), 0.01)
        self.assertGreaterEqual(rate, 0.99, f"AT=LSEQ {rate:.1%} (n={n})")

    def test_bs_lt_plus_equity(self):
        """
        Guard: LT + TEQ (or SEQ+MIB) [+ mezzanine: TEMPEQ and/or RNCI] == AT.
        Without mezzanine 93.3% -> 93.7%; with it (mapped since the fix) 98.7%.
        """
        bs = self.bs
        teq = _col(bs, "teq").fillna(_col(bs, "seq") + _col(bs, "mib").fillna(0))
        base = _col(bs, "lt") + teq
        tempeq, rnci = _col(bs, "tempeq").fillna(0), _col(bs, "rnci").fillna(0)
        at = _col(bs, "at")
        valid = base.notna() & at.notna()
        ok = pd.Series(False, index=bs.index)
        for lhs in (base, base + tempeq, base + rnci, base + tempeq + rnci):
            ok |= (lhs - at).abs() / at.abs().clip(lower=1) < 0.01
        rate = ok[valid].mean()
        self.assertGreaterEqual(rate, 0.98, f"LT+equity(+mezzanine)=AT {rate:.1%} (n={int(valid.sum())})")

    # ── naming ───────────────────────────────────────────────────────────────
    def test_no_legacy_column_names(self):
        """Before: cleaned_balance had both 'at' and 'totalassets', cleaned_cashflow both 'capx' and 'capitalexpenditures'."""
        legacy_bs = {"totalassets", "cashandcashequivalents", "accountspayable", "longtermdebt",
                     "inventory", "goodwill", "totalliabilities", "totalequity"}
        legacy_cf = {"capitalexpenditures", "netcashprovidedbyoperatingactivities",
                     "netcashprovidedbyinvestingactivities", "netcashprovidedbyfinancingactivities",
                     "depreciationamortization", "dividendspaid"}
        self.assertFalse(legacy_bs & set(self.bs.columns), sorted(legacy_bs & set(self.bs.columns)))
        self.assertFalse(legacy_cf & set(self.cf.columns), sorted(legacy_cf & set(self.cf.columns)))

    # ── point in time ────────────────────────────────────────────────────────
    def test_no_row_filed_after_a_later_period(self):
        """
        In filing-date order the newest period must come last: a row filed after
        a later period was already filed is an old column passed off as the
        current statement (CORT FY2011 10-K -> 2009 data on 2012-03-13).
        Before the as-filed fix: 42 / 14 / 33 rows (IS / BS / CF) -> 0.
        """
        for name, d in (("income", self.inc), ("balance", self.bs), ("cashflow", self.cf)):
            d = d.assign(period_date=pd.to_datetime(d["period_date"]))
            d = d.sort_values(["ticker", "period_date", "filing_date"])
            first_later = (d.iloc[::-1].groupby("ticker")["filing_date"].cummin()
                           .iloc[::-1].groupby(d["ticker"]).shift(-1))
            bad = d[d["filing_date"] > first_later]
            self.assertEqual(len(bad), 0,
                             f"{name}: {len(bad)} stale rows, e.g. "
                             f"{bad[['ticker', 'filing_date', 'period_date']].head(3).to_dict('records')}")

    def test_no_period_reported_before_it_ends(self):
        """A filing cannot report a period that has not ended yet (0 before and after)."""
        for name, d in (("income", self.inc), ("balance", self.bs), ("cashflow", self.cf)):
            n = int((d["filing_date"] < pd.to_datetime(d["period_date"])).sum())
            self.assertEqual(n, 0, f"{name}: {n} rows filed before their period ended")


if __name__ == "__main__":
    unittest.main(verbosity=2)
