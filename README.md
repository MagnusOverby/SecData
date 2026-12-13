# SecData

Downloads 10-Q and 10-K financial statements from SEC EDGAR, stores them in DuckDB and maps them to standardized, Compustat-style fields. Every row is kept as the company filed it (point in time).

## Setup

```bash
pip install -r requirements.txt
```

All scripts read and write in one data folder: the `SEC_FUNDAMENTALS_DIR` environment variable, default `D:\code\SEC_Fundamentals`. That folder holds the per-ticker CSVs, `sec_fundamentals.duckdb`, and `sector_map.csv` (from this repo). In a fresh clone, point `SEC_FUNDAMENTALS_DIR` at the clone or at the folder that has the data.

The data itself is not in git (see `.gitignore`): the ticker folders, the database and the generated CSVs.

## Pipeline

Run from the repository root, in this order:

| Step | Command | Reads | Writes |
|---|---|---|---|
| 0. Fetch (about 9 hours for all tickers) | `python extract_all_tickers_background.py` (uses `GetData.py`) | `allTickers.csv` (made by `GetSPX_tickers.py`) | `<TICKER>/IS_<date>_<form>.csv`, `BS_...`, `CF_...` |
| 1. Load raw filings | `python migrate_to_duckdb.py` (options: `--resume`, `--test N`) | the ticker folders | table `raw_filings` in `sec_fundamentals.duckdb` |
| 2. Clean | `python OrderDataFrame.py` | `raw_filings`, `sector_map.csv` | `summary_statement/income_statement.csv`, `balance_sheet.csv`, `cashflow_statement.csv` |
| 3. Store cleaned tables | `python test_DuckDbSummaryStatementWrite.py` | `summary_statement/*.csv` | tables `cleaned_income`, `cleaned_balance`, `cleaned_cashflow` (and a round-trip check) |
| 4. Check | `python -m unittest tests.test_pipeline_bugs tests.test_data_integrity` | the database | - |

Optional: `python build_edgar_unified_v2.py` builds the model features (`FeaturePipeline.py`) into `edgar_unified_with_features.csv`.

`GetData.py` run on its own (`main()`) fetches only a short test list of tickers. The SEC identity (email) used for EDGAR requests is set in the fetch scripts.
