# -*- coding: utf-8 -*-
"""
Regression tests for the pipeline bugs found on 2026-12-05.

Every test uses synthetic data (in-memory frames, or throw-away CSVs and a
throw-away DuckDB file in a temp dir). Nothing touches sec_fundamentals.duckdb
or the downloaded CSVs.

Run:
    python -m unittest discover -s tests -v
"""
import io
import os
import sys
import shutil
import tempfile
import unittest
import contextlib

import numpy as np
import pandas as pd

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

import duckdb  # noqa: E402
import OrderDataFrame as odf  # noqa: E402
import migrate_to_duckdb as mig  # noqa: E402

TICKER = "ZZTEST"


# ─────────────────────────────────────────────────────────────────────────────
# helpers
# ─────────────────────────────────────────────────────────────────────────────
def _aggregator(db_path=None):
    mappings = {
        "income": odf.IS_Hard_Mapping(),
        "balance": odf.BS_Hard_Mapping(),
        "cashflow": odf.CS_Hard_Mapping(),
    }
    return odf.SECDataAggregator(REPO, mappings, db_path=db_path)


def _frame(rows, cols):
    """
    rows: list of (filing_date, form, *values) -> frame indexed by filing_date,
    with period_date = filing_date - 35 days (a typical filing lag).
    """
    df = pd.DataFrame(rows, columns=["filing_date", "form"] + cols)
    df["filing_date"] = pd.to_datetime(df["filing_date"])
    df["period_date"] = df["filing_date"] - pd.Timedelta(days=35)
    return df.set_index("filing_date")


def _ytd_fiscal_year(cols_values, start_year=2023, prior_k=True):
    """
    One fiscal year of a YTD reporter (Oct FYE, like AAPL):
      [10-K prior FY], Q1, Q2 (6m YTD), Q3 (9m YTD), 10-K (12m).
    cols_values: {col: [Q1, Q2_ytd, Q3_ytd, FY]}
    """
    dates = [f"{start_year}-02-01", f"{start_year}-05-01",
             f"{start_year}-08-01", f"{start_year}-11-01"]
    forms = ["10-Q", "10-Q", "10-Q", "10-K"]
    rows = []
    if prior_k:
        rows.append([f"{start_year - 1}-11-01", "10-K"] +
                    [v[3] for v in cols_values.values()])
    for i, (d, f) in enumerate(zip(dates, forms)):
        rows.append([d, f] + [v[i] for v in cols_values.values()])
    return rows


def _quiet():
    """fuzzy_map_col prints diagnostics; silence them."""
    return contextlib.redirect_stdout(io.StringIO())


def _row(stmt, concept, label, value, filing_date="2024-11-01", form="10-K",
         period="2024-09-28", parent=None):
    return dict(ticker=TICKER, filing_date=filing_date, form=form,
                statement_type=stmt, concept=concept, label=label,
                period_date=period, value=float(value), parent_concept=parent)


class _TempDuckDB:
    """Temporary DuckDB with the raw_filings schema and the given rows."""

    def __init__(self, rows):
        self.rows = rows

    def __enter__(self):
        self.dir = tempfile.mkdtemp(prefix="secfund_test_")
        self.path = os.path.join(self.dir, "test.duckdb")
        con = duckdb.connect(self.path)
        mig.create_schema(con)
        cols = ["ticker", "filing_date", "form", "statement_type", "concept",
                "label", "standard_concept", "period_date", "value", "level",
                "abstract", "dimension", "is_breakdown", "balance", "weight",
                "preferred_sign", "parent_concept"]
        df = pd.DataFrame(self.rows)
        for c in cols:
            if c not in df.columns:
                df[c] = None
        df["abstract"] = df["abstract"].fillna("false")
        df["dimension"] = df["dimension"].fillna("false")
        df = df[cols]
        con.execute("INSERT INTO raw_filings SELECT * FROM df")
        con.close()
        return self.path

    def __exit__(self, *exc):
        shutil.rmtree(self.dir, ignore_errors=True)


def _collapse(rows, stmt="income"):
    """Run load -> map -> collapse (no filing selection, no YTD conversion)."""
    tag = {"income": "IS", "balance": "BS", "cashflow": "CF"}[stmt]
    with _TempDuckDB(rows) as db:
        long = odf.load_long_from_duckdb(db, tag, [TICKER])
    agg = _aggregator()
    long["filing_date"] = pd.to_datetime(long["filing_date"])
    long["period_date"] = pd.to_datetime(long["period_date"])
    return agg._collapse_to_fields(agg._map_long(long, stmt))


# ─────────────────────────────────────────────────────────────────────────────
# Point 2 — loader: per-row mapping, double counting, filing selection
# ─────────────────────────────────────────────────────────────────────────────
class TestLoaderDoubleCounting(unittest.TestCase):

    def test_sga_total_not_added_to_its_components(self):
        """Total SG&A + its G&A and S&M children was summed (2x). 248 filings, e.g. AGYS."""
        sga = "us-gaap_SellingGeneralAndAdministrativeExpense"
        rows = [
            _row("IS", "us-gaap_Revenues", "Total revenues", 1000),
            _row("IS", "us-gaap_SellingAndMarketingExpense", "Sales and marketing", 60, parent=sga),
            _row("IS", "us-gaap_GeneralAndAdministrativeExpense", "General and administrative", 40, parent=sga),
            _row("IS", sga, "Total selling, general and administrative", 100),
        ]
        out = _collapse(rows)
        self.assertAlmostEqual(out["xsga"].iloc[0], 100.0)

    def test_total_detected_without_parent_link(self):
        """A row equal to the sum of the other rows is their total, even without parent_concept."""
        rows = [
            _row("IS", "us-gaap_Revenues", "Total revenues", 1000),
            _row("IS", "us-gaap_SellingAndMarketingExpense", "Sales and marketing", 60),
            _row("IS", "us-gaap_GeneralAndAdministrativeExpense", "General and administrative", 40),
            _row("IS", "us-gaap_SellingGeneralAndAdministrativeExpense", "Total SG&A", 100),
        ]
        out = _collapse(rows)
        self.assertAlmostEqual(out["xsga"].iloc[0], 100.0)

    def test_sga_components_alone_are_still_summed(self):
        """Guard: S&M + G&A with no total must still sum."""
        rows = [
            _row("IS", "us-gaap_Revenues", "Total revenues", 1000),
            _row("IS", "us-gaap_SellingAndMarketingExpense", "Sales and marketing", 60),
            _row("IS", "us-gaap_GeneralAndAdministrativeExpense", "General and administrative", 40),
        ]
        out = _collapse(rows)
        self.assertAlmostEqual(out["xsga"].iloc[0], 100.0)

    def test_sga_plus_sibling_labor_expense_still_summed(self):
        """Guard: SG&A and 'Salaries and benefits' as sibling lines (EEFT, ICE) are additive."""
        rows = [
            _row("IS", "us-gaap_Revenues", "Total revenues", 1000),
            _row("IS", "us-gaap_SellingGeneralAndAdministrativeExpense", "Selling, general and administrative", 80,
                 parent="us-gaap_CostsAndExpenses"),
            _row("IS", "us-gaap_LaborAndRelatedExpense", "Salaries and benefits", 124,
                 parent="us-gaap_CostsAndExpenses"),
        ]
        out = _collapse(rows)
        self.assertAlmostEqual(out["xsga"].iloc[0], 204.0)

    def test_percent_concept_never_mapped_to_an_amount(self):
        """LOW 10-K: low_NetIncomeLossAttributableToParentPercent labelled 'Net earnings' became ni = 0.0877."""
        rows = [
            _row("IS", "us-gaap_Revenues", "Net sales", 1000),
            _row("IS", "low_NetIncomeLossAttributableToParentPercent", "Net earnings", 0.0877),
            _row("IS", "us-gaap_EarningsPerShareBasic", "Basic earnings per share", 12.07),
        ]
        out = _collapse(rows)
        self.assertTrue("ni" not in out.columns or out["ni"].isna().all())
        self.assertAlmostEqual(out["epspx"].iloc[0], 12.07)

    def test_repeated_identical_row_not_double_counted(self):
        """Same concept and value presented twice (LH, IESC, RF ...) was summed for txt/xint/dp/capx."""
        rows = [
            _row("IS", "us-gaap_Revenues", "Total revenues", 1000),
            _row("IS", "us-gaap_IncomeTaxExpenseBenefit", "Provision for income taxes", 30),
            _row("IS", "us-gaap_IncomeTaxExpenseBenefit", "Provision for income taxes", 30),
        ]
        out = _collapse(rows)
        self.assertAlmostEqual(out["txt"].iloc[0], 30.0)

    def test_label_reused_for_different_concepts_across_filings(self):
        """
        Columns were keyed by label with one label->concept map for all filings.
        ALKS 'Basic and diluted' = shares in one filing and EPS in another put
        158,685,000 into epspx. Mapping per row keeps them apart.
        """
        rows = [
            _row("IS", "us-gaap_Revenues", "Revenues", 1000, "2020-02-01", "10-K", "2019-12-31"),
            _row("IS", "us-gaap_WeightedAverageNumberOfShareOutstandingBasicAndDiluted",
                 "Basic and diluted", 1.5e8, "2020-02-01", "10-K", "2019-12-31"),
            _row("IS", "us-gaap_Revenues", "Revenues", 1100, "2021-02-01", "10-K", "2020-12-31"),
            _row("IS", "us-gaap_EarningsPerShareBasicAndDiluted",
                 "Basic and diluted", -0.43, "2021-02-01", "10-K", "2020-12-31"),
            _row("IS", "us-gaap_WeightedAverageNumberOfShareOutstandingBasicAndDiluted",
                 "Weighted shares (in shares)", 1.6e8, "2021-02-01", "10-K", "2020-12-31"),
        ]
        out = _collapse(rows).set_index("filing_date")
        self.assertLess(out["epspx"].abs().max(), 100, out["epspx"].tolist())
        self.assertAlmostEqual(out.loc["2020-02-01", "csho_basic"], 1.5e8)
        self.assertAlmostEqual(out.loc["2021-02-01", "epspx"], -0.43)

    def test_concept_map_order_decides_between_alternatives(self):
        """Non-additive fields pick by concept-map priority (total OCF over continuing-ops OCF)."""
        rows = [
            _row("CF", "us-gaap_NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
                 "Operating cash flow, continuing", 90),
            _row("CF", "us-gaap_NetCashProvidedByUsedInOperatingActivities", "Net cash from operations", 80),
        ]
        out = _collapse(rows, "cashflow")
        self.assertAlmostEqual(out["oancf"].iloc[0], 80.0)


class TestFilingSelection(unittest.TestCase):

    def _select(self, rows):
        df = pd.DataFrame(rows, columns=["filing_date", "form", "period_date", "sale"])
        df["filing_date"] = pd.to_datetime(df["filing_date"])
        df["period_date"] = pd.to_datetime(df["period_date"])
        df["ticker"] = TICKER
        return odf.SECDataAggregator._select_filings(df)

    def test_amendment_replaced_by_original(self):
        out = self._select([
            ["2024-02-20", "10-K", "2023-12-31", 400],
            ["2024-04-01", "10-K-A", "2023-12-31", 401],
        ])
        self.assertEqual(out["form"].tolist(), ["10-K"])

    def test_amendment_used_when_original_missing(self):
        out = self._select([["2024-05-20", "10-Q-A", "2024-03-31", 100]])
        self.assertEqual(out["form"].tolist(), ["10-Q-A"])

    def test_10k_kept_when_other_form_filed_same_day(self):
        """
        Old: index.duplicated(keep='last') on filing_date kept the alphabetically
        last form, so a 10-K filed with a 10-Q-A was dropped (23 ticker/dates).
        """
        out = self._select([
            ["2024-02-20", "10-K", "2023-12-31", 400],
            ["2024-02-20", "10-Q-A", "2023-09-30", 300],
        ])
        self.assertEqual(sorted(out["form"]), ["10-K", "10-Q-A"])

    def test_row_filed_after_a_later_period_is_dropped(self):
        """
        CORT: the CSV of the FY2011 10-K (filed 2012-03-13) holds only its 2009
        column. Keyed to 2009 with the 2012 filing date, it sat after the 2011
        10-Qs in filing-date order, i.e. it looked like the newest statement.
        """
        out = self._select([
            ["2011-08-09", "10-Q", "2011-06-30", 20],
            ["2011-11-08", "10-Q", "2011-09-30", 30],
            ["2012-03-13", "10-K", "2009-12-31", 29],
            ["2012-05-10", "10-Q", "2012-03-31", 12],
        ])
        self.assertEqual(out["period_date"].dt.strftime("%Y-%m-%d").tolist(),
                         ["2011-06-30", "2011-09-30", "2012-03-31"])
        self.assertTrue(out["filing_date"].is_monotonic_increasing)

    def test_late_amendment_for_old_period_is_dropped(self):
        """An amendment filling a missing original is used only while it is the newest statement."""
        out = self._select([
            ["2024-02-20", "10-K", "2023-12-31", 400],
            ["2024-05-01", "10-Q", "2024-03-31", 110],
            ["2024-06-15", "10-Q-A", "2023-09-30", 300],
        ])
        self.assertEqual(out["form"].tolist(), ["10-K", "10-Q"])

    def test_statement_behind_its_filing_is_dropped(self):
        """
        SYNA 10-Q filed 2015-02-05: the IS CSV holds only the prior-year column
        (2013-12-31) while the BS of the same filing is at 2014-12-27. The IS of
        that filing is dropped; the IS of a complete filing is kept.
        """
        rows = [
            _row("IS", "us-gaap_Revenues", "Revenue", 428, "2015-02-05", "10-Q", "2013-12-31"),
            _row("BS", "us-gaap_Assets", "Total assets", 2000, "2015-02-05", "10-Q", "2014-12-27"),
            _row("BS", "us-gaap_Assets", "Total assets", 1900, "2015-02-05", "10-Q", "2014-06-28"),
            _row("IS", "us-gaap_Revenues", "Revenue", 450, "2015-05-01", "10-Q", "2015-03-28"),
            _row("IS", "us-gaap_Revenues", "Revenue", 400, "2015-05-01", "10-Q", "2014-03-29"),
            _row("BS", "us-gaap_Assets", "Total assets", 2100, "2015-05-01", "10-Q", "2015-03-28"),
        ]
        with _TempDuckDB(rows) as db:
            is_ = odf.load_long_from_duckdb(db, "IS", [TICKER])
            bs = odf.load_long_from_duckdb(db, "BS", [TICKER])
        self.assertEqual(is_["period_date"].tolist(), ["2015-03-28"])
        self.assertEqual(sorted(bs["period_date"]), ["2014-12-27", "2015-03-28"])

    def test_delinquent_filer_catching_up_in_order_is_kept(self):
        """SVMB/SMCI: late filings, but each was the newest statement when filed."""
        out = self._select([
            ["2019-05-17", "10-K", "2018-06-30", 3300],
            ["2019-12-19", "10-Q", "2018-09-30", 800],
            ["2019-12-19", "10-K", "2019-06-30", 3500],
            ["2020-01-10", "10-Q", "2019-09-30", 870],
        ])
        self.assertEqual(len(out), 4)
        self.assertTrue(out["filing_date"].is_monotonic_increasing)

    def test_csv_and_duckdb_paths_agree(self):
        """The CSV fallback goes through the same mapping code as DuckDB."""
        tmp = tempfile.mkdtemp(prefix="secfund_csv_")
        try:
            os.makedirs(os.path.join(tmp, TICKER))
            shutil.copy(os.path.join(REPO, "sector_map.csv"), tmp)
            for fdate, form, per, rev, tax in [("2024-02-01", "10-K", "2023-12-31", 400, 40),
                                                ("2024-05-01", "10-Q", "2024-03-31", 110, 11),
                                                ("2024-08-01", "10-Q", "2024-06-30", 230, 23)]:
                pd.DataFrame({
                    "concept": ["us-gaap_Revenues", "us-gaap_IncomeTaxExpenseBenefit",
                                "us-gaap_IncomeTaxExpenseBenefit", "us-gaap_Revenues"],
                    "label": ["Revenues", "Income taxes", "Income taxes", "US"],
                    per: [rev, tax, tax, rev / 2],
                    "abstract": [False] * 4,
                    "dimension": [False, False, False, True],
                    "parent_concept": [None] * 4,
                }).to_csv(os.path.join(tmp, TICKER, f"IS_{fdate}_{form}.csv"), index=False)
            mappings = {"income": odf.IS_Hard_Mapping(), "balance": odf.BS_Hard_Mapping(),
                        "cashflow": odf.CS_Hard_Mapping()}
            with _quiet():
                via_csv = odf.SECDataAggregator(tmp, mappings).load_and_standardize("income", [TICKER])
            old = mig.BASE_DIR
            mig.BASE_DIR = tmp
            try:
                con = duckdb.connect(os.path.join(tmp, "x.duckdb"))
                mig.create_schema(con)
                mig.migrate_ticker(con, TICKER)
                con.close()
            finally:
                mig.BASE_DIR = old
            with _quiet():
                via_db = odf.SECDataAggregator(tmp, mappings, db_path=os.path.join(tmp, "x.duckdb")) \
                    .load_and_standardize("income", [TICKER])
            pd.testing.assert_frame_equal(via_csv, via_db, check_dtype=False)
            self.assertEqual(via_db["sale"].tolist()[1:], [110, 120])
            self.assertEqual(via_db["txt"].tolist()[1:], [11, 12])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


# ─────────────────────────────────────────────────────────────────────────────
# Point 3 — naming: label fallback lands in the same columns as the concept map
# ─────────────────────────────────────────────────────────────────────────────
class TestNamingConsistency(unittest.TestCase):

    def test_bs_label_fallback_uses_compustat_names(self):
        """cleaned_balance had both 'at' and 'totalassets', 'che' and 'cashandcashequivalents' ..."""
        rows = [_row("BS", "zz_CustomTotalAssets", "Total assets", 500),
                _row("BS", "us-gaap_Liabilities", "Total liabilities", 300)]
        out = _collapse(rows, "balance")
        self.assertIn("at", out.columns, list(out.columns))
        self.assertNotIn("totalassets", out.columns)

    def test_cf_label_fallback_uses_compustat_names(self):
        rows = [_row("CF", "zz_CustomOCF", "Net cash provided by operating activities", 77)]
        out = _collapse(rows, "cashflow")
        self.assertIn("oancf", out.columns, list(out.columns))

    def test_no_legacy_keys_in_hard_mappings(self):
        compustat_like = lambda k: k == k.upper() or k in ("date", "other")
        for name, m in [("BS", odf.BS_Hard_Mapping()), ("CF", odf.CS_Hard_Mapping()),
                        ("IS", odf.IS_Hard_Mapping())]:
            bad = [k for k in m if not compustat_like(k)]
            self.assertFalse(bad, f"{name} mapping keys not in Compustat form: {bad}")


# ─────────────────────────────────────────────────────────────────────────────
# Point 4 — YTD -> quarterly conversion
# ─────────────────────────────────────────────────────────────────────────────
class TestYtdConversion(unittest.TestCase):

    def setUp(self):
        self.agg = _aggregator()

    def _convert(self, rows, cols, stmt="income"):
        out, _ = self.agg._detect_and_convert_ytd(_frame(rows, cols), stmt)
        return out

    def test_share_counts_are_not_differenced(self):
        """Shares were differenced after renaming to 'csho_basic' (14,202 negative rows)."""
        out = self._convert(_ytd_fiscal_year({"sale": [100, 200, 300, 400],
                                              "csho_basic": [1000] * 4}), ["sale", "csho_basic"])
        self.assertEqual(out["sale"].iloc[1:].tolist(), [100, 100, 100, 100])
        self.assertTrue((out["csho_basic"] == 1000).all(), out["csho_basic"].tolist())

    def test_eps_and_dividends_per_share_are_differenced(self):
        """EPS and DPS are YTD in 10-Qs (AAPL DPS 2.65, 5.30, 8.35, 11.40) and must be differenced."""
        out = self._convert(_ytd_fiscal_year({"sale": [100, 200, 300, 400],
                                              "epspx": [1.0, 2.1, 3.3, 4.6],
                                              "dvpsx_f": [2.65, 5.30, 8.35, 11.40]}),
                            ["sale", "epspx", "dvpsx_f"])
        np.testing.assert_allclose(out["dvpsx_f"].iloc[1:], [2.65, 2.65, 3.05, 3.05])
        np.testing.assert_allclose(out["epspx"].iloc[1:], [1.0, 1.1, 1.2, 1.3])

    def test_cash_balance_on_cf_is_not_differenced(self):
        out = self._convert(_ytd_fiscal_year({"oancf": [10, 20, 30, 40],
                                              "che_end": [500, 520, 540, 560]}),
                            ["oancf", "che_end"], "cashflow")
        self.assertEqual(out["oancf"].iloc[1:].tolist(), [10, 10, 10, 10])
        self.assertEqual(out["che_end"].iloc[1:].tolist(), [500, 520, 540, 560])

    def test_trailing_quarters_after_last_10k_are_converted(self):
        """MSFT 2026-01-28 10-Q showed 158.9B (6-month YTD). 2,340 trailing rows."""
        rows = _ytd_fiscal_year({"sale": [100, 200, 300, 400]})
        rows += [["2024-02-01", "10-Q", 110], ["2024-05-01", "10-Q", 230]]
        out = self._convert(rows, ["sale"])
        self.assertEqual(out.loc["2024-02-01", "sale"], 110)
        self.assertEqual(out.loc["2024-05-01", "sale"], 120)

    def test_ytd_detected_without_sale_column(self):
        """Banks/REITs without 'sale' were never converted (AXP, CMA, ~100 tickers)."""
        out = self._convert(_ytd_fiscal_year({"niint": [50, 100, 150, 200],
                                              "ni": [10, 20, 30, 40]}), ["niint", "ni"])
        self.assertEqual(out["ni"].iloc[1:].tolist(), [10, 10, 10, 10])
        self.assertEqual(out["niint"].iloc[1:].tolist(), [50, 50, 50, 50])

    def test_missing_prior_quarter_gives_nan_not_ytd(self):
        out = self._convert(_ytd_fiscal_year({"sale": [100, 200, 300, 400],
                                              "xsga": [np.nan, 20, 30, 40]}), ["sale", "xsga"])
        self.assertTrue(pd.isna(out.loc["2023-05-01", "xsga"]))
        self.assertEqual(out.loc["2023-08-01", "xsga"], 10)

    def test_missing_10q_gives_nan_not_two_quarters(self):
        """With Q2 missing, Q3 must not become YTD_Q3 - YTD_Q1 (two quarters)."""
        rows = [r for r in _ytd_fiscal_year({"sale": [100, 200, 300, 400]}) if r[0] != "2023-05-01"]
        out = self._convert(rows, ["sale"])
        self.assertTrue(pd.isna(out.loc["2023-08-01", "sale"]))
        self.assertEqual(out.loc["2023-11-01", "sale"], 100)

    def test_seasonal_retailer_detected_as_ytd(self):
        """BBWI FY2012: Q3 YTD profit < 50% of annual (holiday Q4) must not flip the year to standalone."""
        out = self._convert(_ytd_fiscal_year({
            "sale": [2154, 4553, 6603, 10459], "cogs": [1252, 2709, 3934, 6073],
            "ni": [125, 268, 342, 753], "pi": [213, 442, 570, 1281], "txt": [88, 174, 228, 528],
        }), ["sale", "cogs", "ni", "pi", "txt"])
        self.assertEqual(out["sale"].iloc[1:].tolist(), [2154, 2399, 2050, 3856])
        self.assertEqual(out["ni"].iloc[1:].tolist(), [125, 143, 74, 411])

    def test_standalone_quarter_reporter_gets_q4(self):
        rows = _ytd_fiscal_year({"sale": [100, 100, 100, 400]})
        out = self._convert(rows, ["sale"])
        self.assertEqual(out["sale"].iloc[1:].tolist(), [100, 100, 100, 100])

    def test_mixed_durations_within_one_year(self):
        """
        PFGC FY2025: Q1 and Q3 10-Qs carry 3-month values, the Q2 10-Q a 6-month
        YTD value. A per-year decision left Q2 at 31.05B and made Q4 1.52B (or
        Q3 -15.4B in FY2024). Each 10-Q is classified on its own.
        """
        out = self._convert(_ytd_fiscal_year({
            "sale": [15.42, 31.05, 15.31, 63.30], "cogs": [13.65, 27.46, 13.48, 55.88],
        }), ["sale", "cogs"])
        np.testing.assert_allclose(out["sale"].iloc[1:], [15.42, 15.63, 15.31, 16.94], atol=1e-9)
        np.testing.assert_allclose(out["cogs"].iloc[1:], [13.65, 13.81, 13.48, 14.94], atol=1e-9)

    def test_restated_year_keeps_year_level_conversion(self):
        """
        DD 2019: Q1 on the old basis (before the Dow spin-off), later YTD values
        restated. Per-row classification against the running total gave Q4 = -25B;
        the year-level chain confines the damage to Q2.
        """
        out = self._convert(_ytd_fiscal_year({
            "sale": [100, 130, 195, 260], "cogs": [60, 78, 117, 156],
        }), ["sale", "cogs"])
        self.assertEqual(out["sale"].iloc[1:].tolist(), [100, 30, 65, 65])

    def test_lumpy_revenue_alone_does_not_flip_a_row(self):
        """Biotech: a $100M milestone in Q1 makes YTD Q2 revenue look standalone; R&D-free
        rows with only one revenue-like series keep the fiscal year's YTD decision."""
        out = self._convert(_ytd_fiscal_year({"sale": [100, 105, 110, 120]}), ["sale"])
        self.assertEqual(out["sale"].iloc[1:].tolist(), [100, 5, 5, 10])

    def test_standalone_reporter_missing_quarter_gives_nan_q4(self):
        """Old code left the annual value when a quarter was missing."""
        rows = [r for r in _ytd_fiscal_year({"sale": [100, 100, 100, 400]}) if r[0] != "2023-05-01"]
        rows += [["2024-02-01", "10-Q", 100], ["2024-05-01", "10-Q", 100],
                 ["2024-08-01", "10-Q", 100], ["2024-11-01", "10-K", 400]]
        out = self._convert(rows, ["sale"])
        self.assertTrue(pd.isna(out.loc["2023-11-01", "sale"]))
        self.assertEqual(out.loc["2024-11-01", "sale"], 100)

    def test_missing_10k_year_keeps_quarter_numbers(self):
        """A missing 10-K must not merge two fiscal years into one YTD chain."""
        rows = _ytd_fiscal_year({"sale": [100, 200, 300, 400]})
        rows = [r for r in rows if r[0] != "2023-11-01"]          # FY2023 10-K missing
        rows += [r for r in _ytd_fiscal_year({"sale": [110, 220, 330, 440]}, 2024, prior_k=False)]
        out = self._convert(rows, ["sale"])
        self.assertEqual(out.loc["2024-02-01", "sale"], 110)       # Q1, not 110 - 300
        self.assertEqual(out.loc["2024-11-01", "sale"], 110)

    def test_amendments_do_not_break_the_series(self):
        """10-K-A kept annual values (178 of 236 rows spiked); 10-Q-A became an extra zero quarter."""
        rows = _ytd_fiscal_year({"sale": [100, 200, 300, 400]})
        rows += [["2023-05-20", "10-Q-A", 200], ["2023-12-15", "10-K-A", 400]]
        df = _frame(rows, ["sale"]).sort_index()
        df["period_date"] = df.index - pd.Timedelta(days=35)
        df.loc["2023-05-20", "period_date"] = df.loc["2023-05-01", "period_date"]
        df.loc["2023-12-15", "period_date"] = df.loc["2023-11-01", "period_date"]
        df = df.reset_index()
        df["ticker"] = TICKER
        sel = odf.SECDataAggregator._select_filings(df)
        out, _ = self.agg._detect_and_convert_ytd(sel, "income")
        self.assertNotIn("10-K-A", out["form"].tolist())
        self.assertNotIn("10-Q-A", out["form"].tolist())
        self.assertEqual(out["sale"].iloc[1:].tolist(), [100, 100, 100, 100])

    def test_per_share_not_differenced_across_stock_split(self):
        """AAPL 7:1 split inside FY2014 gave Q3 EPS = 5.30 - 26.55 = -21.25."""
        out = self._convert(_ytd_fiscal_year({"sale": [100, 200, 300, 400],
                                              "epspx": [14.0, 26.55, 5.30, 6.70],
                                              "csho_basic": [890e6, 885e6, 6136e6, 6086e6]}),
                            ["sale", "epspx", "csho_basic"])
        self.assertTrue(pd.isna(out.loc["2023-08-01", "epspx"]))
        self.assertAlmostEqual(out.loc["2023-11-01", "epspx"], 1.40)
        self.assertAlmostEqual(out.loc["2023-05-01", "epspx"], 12.55)

    def test_lone_10k_is_not_left_as_annual(self):
        """A 10-K with no quarters in its year cannot become Q4: NaN, not an annual spike."""
        out = self._convert([["2023-11-01", "10-K", 400]], ["sale"])
        self.assertTrue(pd.isna(out["sale"].iloc[0]))


# ─────────────────────────────────────────────────────────────────────────────
# Point 5 — scale guard for filer tagging errors
# ─────────────────────────────────────────────────────────────────────────────
class TestScaleGuard(unittest.TestCase):

    def setUp(self):
        self.agg = _aggregator()

    def test_balance_sheet_row_off_by_1e6_is_rescaled(self):
        """KMB 10-Q 2010-05-07 tagged the whole balance sheet in millions."""
        df = pd.DataFrame({"at": [1.92e10, 1.8997e4, 1.87e10], "che": [7e8, 6.69e2, 7.1e8],
                           "csho": [4.1e8, 4.1e8, 4.1e8]})
        out = self.agg._apply_scale_guard(df, "balance")
        np.testing.assert_allclose(out["at"], [1.92e10, 1.8997e10, 1.87e10])
        np.testing.assert_allclose(out["che"], [7e8, 6.69e8, 7.1e8])
        np.testing.assert_allclose(out["csho"], [4.1e8] * 3)   # share counts untouched

    def test_run_of_two_filings_in_millions_is_rescaled(self):
        """LUV 10-Qs 2011-08-05 and 2011-10-25 tagged everything in millions (revenue 7238, NI 166, shares 764)."""
        df = pd.DataFrame({"sale": [3.1e9, 7.238e3, 1.1e4, 1.5e10],
                           "ni": [5.0e6, 166.0, 26.0, 1.78e8],
                           "csho_basic": [7.5e8, 764.0, 773.0, 7.6e8],
                           "epspx": [0.01, 0.22, 0.03, 0.23]})
        out = self.agg._apply_scale_guard(df, "income")
        np.testing.assert_allclose(out["sale"], [3.1e9, 7.238e9, 1.1e10, 1.5e10])
        np.testing.assert_allclose(out["ni"], [5.0e6, 1.66e8, 2.6e7, 1.78e8])
        np.testing.assert_allclose(out["csho_basic"], [7.5e8, 7.64e8, 7.73e8, 7.6e8])
        np.testing.assert_allclose(out["epspx"], [0.01, 0.22, 0.03, 0.23])

    def test_one_off_revenue_is_not_rescaled(self):
        """CRSP 2019: a $212M collaboration payment next to ~$0.3M quarters; R&D and G&A do not jump."""
        df = pd.DataFrame({"sale": [3.0e5, 2.126e8, 2.896e8, 2.5e5],
                           "xrd": [8.0e7, 8.5e7, 9.0e7, 9.5e7],
                           "xsga": [2.0e7, 2.1e7, 2.2e7, 2.3e7],
                           "ni": [-1.0e8, 3.6e7, 6.7e7, -1.2e8]})
        out = self.agg._apply_scale_guard(df, "income")
        np.testing.assert_allclose(out["sale"], df["sale"])

    def test_real_step_change_is_not_rescaled(self):
        """A SPAC merger (ACHR) jumps 1000x and stays: not an isolated error."""
        df = pd.DataFrame({"at": [3.8e5, 5.0e8, 5.1e8, 5.2e8]})
        out = self.agg._apply_scale_guard(df, "balance")
        np.testing.assert_allclose(out["at"], df["at"])

    def test_eps_tagged_1e6_is_rescaled(self):
        """BBWI EPS 1,600,000 with NI 491M and 300M shares."""
        df = pd.DataFrame({"ni": [4.91e8], "csho_basic": [3.0e8], "epspx": [1.6e6]})
        out = self.agg._apply_scale_guard(df, "income")
        self.assertAlmostEqual(out["epspx"].iloc[0], 1.6)

    def test_per_share_scale_error_without_share_counts(self):
        """
        BBWI reports no share count on the IS; EPS and DPS were tagged x1e6 in
        11 filings. The ticker's typical NI/EPS ratio serves as the reference.
        """
        df = pd.DataFrame({
            "ni":      [2.0e8, 2.3e8, 4.9e8, 3.6e8, 1.25e8, 2.68e8],
            "epspx":   [0.70, 0.80, 1.6e6, 1.25, 4.3e5, 0.92],
            "dvpsx_f": [0.20, 0.20, 1.6e6, 0.25, 2.5e5, 0.50],
        })
        out = self.agg._apply_scale_guard(df, "income")
        np.testing.assert_allclose(out["epspx"], [0.70, 0.80, 1.6, 1.25, 0.43, 0.92])
        np.testing.assert_allclose(out["dvpsx_f"], [0.20, 0.20, 1.6, 0.25, 0.25, 0.50])

    def test_shares_tagged_in_thousands_are_scaled_up(self):
        """ACHC weighted shares 18,757 (thousands) with EPS consistent with 18.757M shares."""
        df = pd.DataFrame({"ni": [3.0e7], "csho_basic": [18757.0], "epspx": [1.60]})
        out = self.agg._apply_scale_guard(df, "income")
        self.assertAlmostEqual(out["csho_basic"].iloc[0], 18757000.0)

    def test_shares_tagged_1000x_too_large_fix_shares_not_eps(self):
        """SHW 10-K 2010-02-24: 113,514,400,000 weighted shares, EPS 3.84 correct, DPS 1.42 correct."""
        df = pd.DataFrame({"ni": [4.358e8, 1.1e8, 1.2e8, 1.3e8],
                           "csho_basic": [1.135e11, 1.12e8, 1.11e8, 1.10e8],
                           "epspx": [3.84, 0.98, 1.08, 1.18],
                           "dvpsx_f": [1.42, 0.355, 0.355, 0.355]})
        out = self.agg._apply_scale_guard(df, "income")
        np.testing.assert_allclose(out["epspx"], df["epspx"])
        np.testing.assert_allclose(out["dvpsx_f"], df["dvpsx_f"])
        self.assertAlmostEqual(out["csho_basic"].iloc[0], 1.135e8)

    def test_ni_in_thousands_leaves_correct_eps_alone(self):
        """BKU 10-Q 2012-05-10: NI tagged 50,272 (thousands), EPS 0.49 correct."""
        df = pd.DataFrame({"ni": [5.0272e4, 4.0e7, 4.5e7, 5.0e7],
                           "csho_basic": [1.03e8, 1.03e8, 1.04e8, 1.05e8],
                           "epspx": [0.49, 0.39, 0.43, 0.48]})
        out = self.agg._apply_scale_guard(df, "income")
        np.testing.assert_allclose(out["epspx"], df["epspx"])

    def test_large_genuine_eps_untouched(self):
        """Class-A style EPS in the tens of thousands is fine when consistent with NI/shares."""
        df = pd.DataFrame({"ni": [9.0e10], "csho_basic": [1.5e6], "epspx": [60000.0]})
        out = self.agg._apply_scale_guard(df, "income")
        self.assertAlmostEqual(out["epspx"].iloc[0], 60000.0)

    def test_swapped_eps_and_share_tags_are_swapped_back(self):
        """STRL 10-Q 2012-08-08: shares tagged -0.29, EPS tagged 16,341,037."""
        df = pd.DataFrame({"ni": [-4.215e6, 2.0e6, 3.0e6, 4.0e6],
                           "csho_basic": [-0.29, 16.4e6, 16.4e6, 16.5e6],
                           "epspx": [16341037.0, 0.12, 0.18, 0.24]})
        out = self.agg._apply_scale_guard(df, "income")
        self.assertAlmostEqual(out["csho_basic"].iloc[0], 16341037.0)
        self.assertAlmostEqual(out["epspx"].iloc[0], -0.29)

    def test_shell_entity_share_counts_are_dropped(self):
        """RH / VTRS before listing: 100 shares, EPS -34,660 (consistent with NI, not comparable)."""
        df = pd.DataFrame({"ni": [-3.466e6, 1.76e7, 3.0e7, 3.5e7],
                           "csho_basic": [100.0, 1000.0, 3.8e7, 3.9e7],
                           "epspx": [-34660.0, 17616.0, 0.79, 0.90]})
        out = self.agg._apply_scale_guard(df, "income")
        self.assertTrue(out[["csho_basic", "epspx"]].iloc[:2].isna().all().all())
        np.testing.assert_allclose(out["epspx"].iloc[2:], [0.79, 0.90])

    def test_impossible_pair_is_dropped(self):
        """
        ICE 2016-05-04: diluted EPS tagged 120,000,000 (a share count), diluted
        shares 0. Checked against the ticker's typical share count instead.
        """
        df = pd.DataFrame({"ni": [3.69e8, 3.15e8, 3.4e8, 3.6e8],
                           "csho_diluted": [0.0, 1.12e8, 1.13e8, 1.14e8],
                           "epsfx": [1.2e8, 2.81, 3.0, 3.16]})
        out = self.agg._apply_scale_guard(df, "income")
        self.assertTrue(out[["epsfx", "csho_diluted"]].iloc[0].isna().all())
        np.testing.assert_allclose(out["epsfx"].iloc[1:], [2.81, 3.0, 3.16])

    def test_zero_share_count_is_missing_not_impossible(self):
        """WGS / HTZ tag diluted shares 0 next to a valid diluted EPS: keep the EPS."""
        df = pd.DataFrame({"ni": [-2.05e8], "csho_basic": [6.31e7], "csho_diluted": [0.0],
                           "epspx": [-3.25], "epsfx": [-3.25]})
        out = self.agg._apply_scale_guard(df, "income")
        self.assertAlmostEqual(out["epsfx"].iloc[0], -3.25)
        self.assertTrue(np.isnan(out["csho_diluted"].iloc[0]))

    def test_shares_in_millions_fixed_before_pair_check(self):
        """LEU 2013: shares tagged 4.9 (millions) with EPS -8.76: units, not an impossible pair."""
        df = pd.DataFrame({"ni": [-4.29e7], "csho_basic": [4.9], "epspx": [-8.76]})
        out = self.agg._apply_scale_guard(df, "income")
        self.assertAlmostEqual(out["epspx"].iloc[0], -8.76)
        self.assertAlmostEqual(out["csho_basic"].iloc[0], 4.9e6)

    def test_growing_company_eps_kept_without_share_count(self):
        """PECO 2011: early-stage REIT with ~1% of its later share count, no shares tagged."""
        df = pd.DataFrame({"ni": [-1.293e6, 2.0e7, 3.0e7, 4.0e7, 5.0e7],
                           "epspx": [-1.05, 0.10, 0.12, 0.15, 0.17]})
        out = self.agg._apply_scale_guard(df, "income")
        self.assertAlmostEqual(out["epspx"].iloc[0], -1.05)

    def test_other_fact_under_eps_tag_is_dropped(self):
        """ORA 2015-05-07: EarningsPerShareBasic holds net income in thousands (10,267)."""
        df = pd.DataFrame({"ni": [1.0032e7], "csho_basic": [4.7244e7], "epspx": [10267.0]})
        out = self.agg._apply_scale_guard(df, "income")
        self.assertTrue(np.isnan(out["epspx"].iloc[0]))

    def test_scale_error_in_one_eps_column_leaves_the_rest(self):
        """
        RITM 10-Q 2023-11-01: diluted EPS 1,280 (x1000), basic EPS 1.29 correct.
        Only NI to common is reported. DPS must not be rescaled.
        """
        df = pd.DataFrame({"ni_common": [6.202e8], "csho_basic": [4.815e8],
                           "csho_diluted": [4.835e8], "epspx": [1.29],
                           "epsfx": [1280.0], "dvpsx_f": [0.75]})
        out = self.agg._apply_scale_guard(df, "income")
        self.assertAlmostEqual(out["epsfx"].iloc[0], 1.28)
        self.assertAlmostEqual(out["epspx"].iloc[0], 1.29)
        self.assertAlmostEqual(out["dvpsx_f"].iloc[0], 0.75)

    def test_eps_checked_against_profit_loss_when_ni_missing(self):
        """COHR reports only ProfitLoss (ni_total) and no share counts; EPS -1,430 is x1000."""
        df = pd.DataFrame({"ni_total": [-1.182e8, 3.0e7, 2.6e7, 3.3e7],
                           "epspx": [-1430.0, 0.33, 0.29, 0.36]})
        out = self.agg._apply_scale_guard(df, "income")
        np.testing.assert_allclose(out["epspx"], [-1.43, 0.33, 0.29, 0.36])


# ─────────────────────────────────────────────────────────────────────────────
# Point 6 — migrate_to_duckdb is idempotent
# ─────────────────────────────────────────────────────────────────────────────
class TestMigrationIdempotent(unittest.TestCase):

    def test_migrating_a_ticker_twice_does_not_duplicate_rows(self):
        tmp = tempfile.mkdtemp(prefix="secfund_mig_")
        try:
            os.makedirs(os.path.join(tmp, TICKER))
            pd.DataFrame({
                "concept": ["us-gaap_Revenues"], "label": ["Revenues"],
                "standard_concept": ["Revenue"], "2024-09-28": [1000.0],
                "level": [1], "abstract": [False], "dimension": [False],
            }).to_csv(os.path.join(tmp, TICKER, "IS_2024-11-01_10-K.csv"), index=False)

            old = mig.BASE_DIR
            mig.BASE_DIR = tmp
            try:
                con = duckdb.connect(os.path.join(tmp, "m.duckdb"))
                mig.create_schema(con)
                mig.migrate_ticker(con, TICKER)
                mig.migrate_ticker(con, TICKER)
                n = con.execute("SELECT COUNT(*) FROM raw_filings").fetchone()[0]
                con.close()
            finally:
                mig.BASE_DIR = old
            self.assertEqual(n, 1, f"{n} rows after migrating the same file twice")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


# ─────────────────────────────────────────────────────────────────────────────
# Point 7 — GetData never deletes data before a download succeeds
# ─────────────────────────────────────────────────────────────────────────────
class _FakeStatement:
    def __init__(self, df):
        self._df = df

    def to_dataframe(self):
        if isinstance(self._df, Exception):
            raise self._df
        return self._df


class _FakeXbrl:
    def __init__(self, frames):
        f = frames

        class _S:
            income_statement = staticmethod(lambda: _FakeStatement(f["IS"]))
            cashflow_statement = staticmethod(lambda: _FakeStatement(f["CF"]))
            balance_sheet = staticmethod(lambda: _FakeStatement(f["BS"]))
        self.statements = _S()


class _FakeFiling:
    def __init__(self, accession, filing_date, form, frames):
        self.accession_no, self.filing_date, self.form = accession, filing_date, form
        self._frames = frames

    def xbrl(self):
        if isinstance(self._frames, Exception):
            raise self._frames
        return _FakeXbrl(self._frames)


class TestGetDataSafeWrites(unittest.TestCase):

    def test_failed_download_keeps_existing_files(self):
        try:
            import GetData
        except Exception as e:  # edgar package not installed
            self.skipTest(f"GetData not importable: {e}")

        tmp = tempfile.mkdtemp(prefix="secfund_dl_")
        try:
            folder = os.path.join(tmp, TICKER)
            os.makedirs(folder)
            old_file = os.path.join(folder, "IS_2020-01-01_10-K.csv")
            pd.DataFrame({"a": [1]}).to_csv(old_file, index=False)

            ok = pd.DataFrame({"concept": ["us-gaap_Revenues"], "2024-03-31": [5.0]})
            filings = [
                _FakeFiling("1", "2024-05-01", "10-Q", {"IS": ok, "CF": ok, "BS": RuntimeError("boom")}),
                _FakeFiling("2", "2024-08-01", "10-Q", ConnectionError("EDGAR down")),
            ]

            class _FakeCompany:
                def __init__(self, ticker):
                    pass

                def get_filings(self, form):
                    class _L:
                        def latest(self, n):
                            return [f for f in filings if f.form == form]
                    return _L()

            orig = GetData.Company
            GetData.Company = _FakeCompany
            try:
                with _quiet():
                    report = GetData.GetAccountingData_Redux(TICKER, 50, tmp)
            finally:
                GetData.Company = orig

            files = sorted(os.listdir(folder))
            self.assertIn("IS_2020-01-01_10-K.csv", files, "existing data was deleted")
            self.assertIn("IS_2024-05-01_10-Q.csv", files)
            self.assertIn("CF_2024-05-01_10-Q.csv", files)
            self.assertFalse([f for f in files if not f.endswith(".csv")], f"temp files left: {files}")
            self.assertEqual(report["saved"], 2)
            self.assertEqual(len(report["failed"]), 2)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


# ─────────────────────────────────────────────────────────────────────────────
# Point 9 — identity checks
# ─────────────────────────────────────────────────────────────────────────────
class TestIdentityChecks(unittest.TestCase):

    def test_consistent_income_statement_passes(self):
        df = pd.DataFrame({
            "sale": [1000.0], "cogs": [600.0], "gp": [400.0], "xsga": [150.0], "xrd": [50.0],
            "oiadp": [200.0], "nopi": [10.0], "xint": [20.0], "pi": [190.0], "txt": [40.0],
            "ni": [140.0], "ni_total": [150.0], "csho_basic": [100.0], "epspx": [1.40],
        })
        with _quiet():
            res = odf.validate_compustat_identities(df)
        self.assertTrue(all(v == 1.0 for v in res.values() if v is not None), res)

    def test_balance_sheet_with_mezzanine_equity_passes(self):
        df = pd.DataFrame({"at": [1000.0], "lseq": [1000.0], "lt": [600.0], "seq": [350.0],
                           "mib": [0.0], "tempeq": [50.0]})
        with _quiet():
            res = odf.validate_bs_identities(df)
        self.assertTrue(all(v == 1.0 for v in res.values() if v is not None), res)

    def test_cash_flow_identity(self):
        df = pd.DataFrame({"oancf": [100.0], "ivncf": [-40.0], "fincf": [-50.0],
                           "exre": [-2.0], "chech": [8.0]})
        with _quiet():
            res = odf.validate_cf_identities(df)
        self.assertEqual(res["OANCF+IVNCF+FINCF+EXRE=CHECH"], 1.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
