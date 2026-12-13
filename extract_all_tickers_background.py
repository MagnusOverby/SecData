# -*- coding: utf-8 -*-
"""
Background extraction script for all tickers.
Runs in background, logs progress, can be resumed if interrupted.
"""

import os
import sys
import time
import logging
from datetime import datetime
from pathlib import Path
import pandas as pd

# Prevent Windows from sleeping during execution
import ctypes

# Add current directory to path
sys.path.insert(0, r"D:\code\SEC_Fundamentals")
from GetData import GetAccountingData_Redux, set_identity, GetAllTickers

# ============================================================================
# Configuration
# ============================================================================
BASE_DIR = os.environ.get("SEC_FUNDAMENTALS_DIR", r"D:\code\SEC_Fundamentals")
LOG_FILE = os.path.join(BASE_DIR, "extraction_log.txt")
PROGRESS_FILE = os.path.join(BASE_DIR, "extraction_progress.csv")
MAX_TICKERS = 2000  # Number of tickers to process
DELAY_BETWEEN_TICKERS = 10  # Seconds between tickers (SEC rate limiting)

# ============================================================================
# Setup Logging
# ============================================================================
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(LOG_FILE, encoding='utf-8'),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

# ============================================================================
# Prevent Windows Sleep
# ============================================================================
class PreventSleep:
    """Prevent Windows from sleeping during execution"""
    ES_CONTINUOUS = 0x80000000
    ES_SYSTEM_REQUIRED = 0x00000001
    ES_DISPLAY_REQUIRED = 0x00000002

    def __enter__(self):
        logger.info("Preventing Windows sleep mode...")
        ctypes.windll.kernel32.SetThreadExecutionState(
            self.ES_CONTINUOUS | self.ES_SYSTEM_REQUIRED
        )
        return self

    def __exit__(self, *args):
        logger.info("Re-enabling Windows sleep mode...")
        ctypes.windll.kernel32.SetThreadExecutionState(self.ES_CONTINUOUS)

# ============================================================================
# Progress Tracking
# ============================================================================
def load_progress():
    """Load progress from CSV to resume if interrupted"""
    if os.path.exists(PROGRESS_FILE):
        df = pd.read_csv(PROGRESS_FILE)
        return set(df[df['status'] == 'completed']['ticker'].tolist())
    return set()

def save_progress(ticker, status, error_msg=None):
    """Save progress to CSV"""
    entry = {
        'ticker': ticker,
        'status': status,
        'timestamp': datetime.now().isoformat(),
        'error': error_msg or ''
    }

    if os.path.exists(PROGRESS_FILE):
        df = pd.read_csv(PROGRESS_FILE)
        # Remove old entry for this ticker if exists
        df = df[df['ticker'] != ticker]
        df = pd.concat([df, pd.DataFrame([entry])], ignore_index=True)
    else:
        df = pd.DataFrame([entry])

    df.to_csv(PROGRESS_FILE, index=False)

# ============================================================================
# Main Extraction Function
# ============================================================================
def extract_all_tickers():
    """Extract data for all tickers with progress tracking"""

    logger.info("="*80)
    logger.info("Starting Background Ticker Extraction")
    logger.info("="*80)

    # Set SEC identity
    set_identity("magnus@pagnus.com")

    # Load tickers
    logger.info("Loading ticker list...")
    df_tickers = GetAllTickers(BASE_DIR)
    tickers = df_tickers["ticker"][:MAX_TICKERS].tolist()
    logger.info(f"Loaded {len(tickers)} tickers to process")

    # Load progress
    completed = load_progress()
    remaining = [t for t in tickers if t not in completed]

    logger.info(f"Already completed: {len(completed)}")
    logger.info(f"Remaining: {len(remaining)}")

    if not remaining:
        logger.info("All tickers already processed!")
        return

    # Start extraction
    start_time = time.time()
    success_count = 0
    error_count = 0

    for i, ticker in enumerate(remaining, 1):
        try:
            logger.info(f"\n[{i}/{len(remaining)}] Processing {ticker}...")

            # Extract data
            GetAccountingData_Redux(ticker, howFarBack=50, base_dir=BASE_DIR)

            # Mark as completed
            save_progress(ticker, 'completed')
            success_count += 1

            logger.info(f"[{ticker}] SUCCESS - {success_count} completed, {error_count} errors")

            # Progress stats
            if i % 10 == 0:
                elapsed = time.time() - start_time
                rate = i / elapsed
                eta_seconds = (len(remaining) - i) / rate
                eta_hours = eta_seconds / 3600

                logger.info(f"\nPROGRESS STATS:")
                logger.info(f"  Completed: {i}/{len(remaining)} ({i/len(remaining)*100:.1f}%)")
                logger.info(f"  Success: {success_count}, Errors: {error_count}")
                logger.info(f"  Rate: {rate*3600:.1f} tickers/hour")
                logger.info(f"  ETA: {eta_hours:.1f} hours")

            # Delay to respect SEC rate limits
            time.sleep(DELAY_BETWEEN_TICKERS)

        except Exception as e:
            error_msg = str(e)
            logger.error(f"[{ticker}] ERROR: {error_msg}")
            save_progress(ticker, 'error', error_msg)
            error_count += 1

            # Continue with next ticker
            continue

    # Final summary
    elapsed = time.time() - start_time
    logger.info("\n" + "="*80)
    logger.info("EXTRACTION COMPLETE")
    logger.info("="*80)
    logger.info(f"Total time: {elapsed/3600:.2f} hours")
    logger.info(f"Successful: {success_count}")
    logger.info(f"Errors: {error_count}")
    logger.info(f"Total processed: {len(completed) + success_count}")
    logger.info("="*80)

# ============================================================================
# Entry Point
# ============================================================================
if __name__ == "__main__":
    try:
        # Prevent sleep during execution
        with PreventSleep():
            extract_all_tickers()

    except KeyboardInterrupt:
        logger.info("\n\nExtraction interrupted by user. Progress saved.")
        logger.info("Run this script again to resume from where you left off.")

    except Exception as e:
        logger.error(f"\n\nFATAL ERROR: {e}")
        import traceback
        logger.error(traceback.format_exc())

    logger.info("\nScript finished. Check extraction_log.txt for details.")
