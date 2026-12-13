# -*- coding: utf-8 -*-
"""
Background re-extraction and reprocessing of all tickers.
RESUMABLE: skips tickers that already have new-format CSVs.

Phase 1: Re-download raw XBRL filings → per-filing CSVs (IS_date_form.csv)
Phase 2: Reprocess through SECDataAggregator → summary_statement/

Usage:
    python reprocess_all_tickers.py                   # both phases
    python reprocess_all_tickers.py --phase extract    # download only
    python reprocess_all_tickers.py --phase process    # reprocess only (skip download)
    python reprocess_all_tickers.py --force            # re-download even if new-format exists

Interrupt with Ctrl+C at any time. Rerun the same command to resume.
Progress is logged to reprocess_log.txt:
    tail -f reprocess_log.txt
"""

import os
import sys
import time
import argparse
import logging
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

sys.path.insert(0, r"D:\code\SEC_Fundamentals")

BASE_DIR = r"D:\code\SEC_Fundamentals"
LOG_FILE = os.path.join(BASE_DIR, "reprocess_log.txt")
PROGRESS_FILE = os.path.join(BASE_DIR, "reprocess_progress.csv")

# ── Logging setup ──────────────────────────────────────────────────────────
# Use a dedicated logger so edgar's root-level noise doesn't pollute our output.
log = logging.getLogger("reprocess")
log.setLevel(logging.INFO)
log.propagate = False  # don't bubble up to root

_fmt = logging.Formatter("%(asctime)s  %(message)s", datefmt="%H:%M:%S")
_fh = logging.FileHandler(LOG_FILE, mode="a", encoding="utf-8")
_fh.setFormatter(_fmt)
_fh.addFilter(lambda r: r.name == "reprocess")  # only our messages
log.addHandler(_fh)

_sh = logging.StreamHandler(sys.stdout)
_sh.setFormatter(_fmt)
log.addHandler(_sh)


def get_tickers():
    """Get all ticker directories that exist (from prior extraction)."""
    tickers = []
    for d in sorted(os.listdir(BASE_DIR)):
        dp = os.path.join(BASE_DIR, d)
        if os.path.isdir(dp) and (d.isupper() or "-" in d) and not d.startswith("."):
            tickers.append(d)
    return tickers


def has_new_format(ticker):
    """Check if ticker already has new per-filing CSVs (IS_date_form.csv)."""
    dp = os.path.join(BASE_DIR, ticker)
    if not os.path.isdir(dp):
        return False
    return any(f.startswith("IS_") and f.endswith(".csv") for f in os.listdir(dp))


def fetch_one(tkr, base_dir, howfar=50):
    """Download one ticker's XBRL filings. Returns (ticker, status, elapsed)."""
    t0 = time.time()
    try:
        from GetData import GetAccountingData_Redux
        GetAccountingData_Redux(tkr, howfar, base_dir)
        return (tkr, "ok", time.time() - t0)
    except Exception as e:
        return (tkr, f"err: {e}", time.time() - t0)


# ═══════════════════════════════════════════════════════════════════════════
# Phase 1: Extract (download from EDGAR) — resumable
# ═══════════════════════════════════════════════════════════════════════════
def phase_extract(tickers, max_workers=4, howfar=50, force=False):
    """Re-download tickers using threaded EDGAR extraction. Skips already-done."""
    from edgar import set_identity
    set_identity("magnus@pagnus.com")

    # Filter out tickers that already have new-format CSVs (unless --force)
    if not force:
        todo = [t for t in tickers if not has_new_format(t)]
        skipped = len(tickers) - len(todo)
        if skipped > 0:
            log.info(f"Skipping {skipped} tickers already extracted (use --force to redo)")
    else:
        todo = tickers

    total = len(todo)
    if total == 0:
        log.info("PHASE 1: Nothing to extract — all tickers already have new-format CSVs")
        return []

    log.info(f"PHASE 1: Extracting {total} tickers (workers={max_workers}, filings={howfar})")

    # Load existing progress if resuming
    results = []
    if os.path.exists(PROGRESS_FILE):
        import pandas as pd
        prev = pd.read_csv(PROGRESS_FILE)
        results = prev.to_dict("records")
        log.info(f"  Loaded {len(results)} previous results from {PROGRESS_FILE}")

    done = 0
    errors = 0
    t_start = time.time()

    try:
        with ThreadPoolExecutor(max_workers=max_workers) as ex:
            futures = {ex.submit(fetch_one, t, BASE_DIR, howfar): t for t in todo}

            for fut in as_completed(futures):
                tkr, status, elapsed = fut.result()
                done += 1
                if status != "ok":
                    errors += 1
                    log.warning(f"  [{done}/{total}] {tkr}: {status} ({elapsed:.1f}s)")
                else:
                    if done % 25 == 0 or done == total or done <= 5:
                        rate = done / (time.time() - t_start) * 3600
                        eta_hrs = (total - done) / rate if rate > 0 else 0
                        log.info(
                            f"  [{done}/{total}] {tkr} ok ({elapsed:.1f}s) "
                            f"| {rate:.0f}/hr | ETA {eta_hrs:.1f}h | errors={errors}"
                        )

                results.append({"ticker": tkr, "status": status, "seconds": round(elapsed, 1)})

                # Save progress every 25 tickers
                if done % 25 == 0 or done == total:
                    import pandas as pd
                    pd.DataFrame(results).to_csv(PROGRESS_FILE, index=False)

    except KeyboardInterrupt:
        log.info(f"\n*** INTERRUPTED after {done}/{total} tickers. Saving progress... ***")
        import pandas as pd
        pd.DataFrame(results).to_csv(PROGRESS_FILE, index=False)
        log.info(f"Progress saved. Rerun the same command to resume.")
        sys.exit(0)

    elapsed_total = time.time() - t_start
    log.info(
        f"PHASE 1 COMPLETE: {done} tickers in {elapsed_total/3600:.1f}h "
        f"({errors} errors)"
    )
    return results


# ═══════════════════════════════════════════════════════════════════════════
# Phase 2: Reprocess (run SECDataAggregator on all tickers)
# ═══════════════════════════════════════════════════════════════════════════
def phase_process(tickers):
    """Reprocess all tickers through the mapping + YTD pipeline."""
    from OrderDataFrame import IS_Hard_Mapping, BS_Hard_Mapping, CS_Hard_Mapping, SECDataAggregator
    import pandas as pd

    log.info(f"PHASE 2: Processing {len(tickers)} tickers through SECDataAggregator")
    t0 = time.time()

    mappings = {
        "income": IS_Hard_Mapping(),
        "balance": BS_Hard_Mapping(),
        "cashflow": CS_Hard_Mapping(),
    }
    agg = SECDataAggregator(BASE_DIR, mappings)

    df_income = agg.load_and_standardize("income", tickers=tickers)
    log.info(f"  Income:   {df_income.shape}  tickers={df_income['ticker'].nunique()}")

    df_balance = agg.load_and_standardize("balance", tickers=tickers)
    log.info(f"  Balance:  {df_balance.shape}  tickers={df_balance['ticker'].nunique()}")

    df_cash = agg.load_and_standardize("cashflow", tickers=tickers)
    log.info(f"  Cashflow: {df_cash.shape}  tickers={df_cash['ticker'].nunique()}")

    # Save
    out = os.path.join(BASE_DIR, "summary_statement")
    os.makedirs(out, exist_ok=True)
    df_income.to_csv(os.path.join(out, "income_statement.csv"), index=False)
    df_balance.to_csv(os.path.join(out, "balance_sheet.csv"), index=False)
    df_cash.to_csv(os.path.join(out, "cashflow_statement.csv"), index=False)

    elapsed = time.time() - t0
    log.info(f"PHASE 2 COMPLETE in {elapsed/60:.1f}m. Saved to {out}/")


# ═══════════════════════════════════════════════════════════════════════════
# Main
# ═══════════════════════════════════════════════════════════════════════════
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Re-extract and reprocess all tickers")
    parser.add_argument("--phase", choices=["extract", "process", "both"], default="both",
                        help="Which phase to run (default: both)")
    parser.add_argument("--workers", type=int, default=4,
                        help="Thread pool size for extraction (default: 4)")
    parser.add_argument("--filings", type=int, default=50,
                        help="How many filings per ticker to fetch (default: 50)")
    parser.add_argument("--force", action="store_true",
                        help="Re-download even if new-format CSVs already exist")
    parser.add_argument("--test", action="store_true",
                        help="Test mode: only process first 10 tickers")
    args = parser.parse_args()

    tickers = get_tickers()
    if args.test:
        tickers = tickers[:10]
        log.info(f"TEST MODE: using {len(tickers)} tickers")

    log.info(f"{'='*60}")
    log.info(f"Started at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    log.info(f"Total ticker dirs: {len(tickers)}")
    log.info(f"Already extracted: {sum(1 for t in tickers if has_new_format(t))}")
    log.info(f"Remaining: {sum(1 for t in tickers if not has_new_format(t))}")

    if args.phase in ("extract", "both"):
        phase_extract(tickers, max_workers=args.workers, howfar=args.filings, force=args.force)

    if args.phase in ("process", "both"):
        # Scan for tickers that have new-format CSVs
        new_tickers = [t for t in get_tickers() if has_new_format(t)]
        log.info(f"Tickers with new-format CSVs: {len(new_tickers)}")
        if new_tickers:
            phase_process(new_tickers)
        else:
            log.info("No tickers with new-format CSVs found. Run --phase extract first.")

    log.info(f"ALL DONE at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
