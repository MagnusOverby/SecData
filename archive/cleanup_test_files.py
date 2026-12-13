# -*- coding: utf-8 -*-
"""
Clean up test files created during debugging
Run this after confirming GetData.py works with the new library
"""

import os
import shutil
from pathlib import Path

BASE_DIR = Path(r"D:\code\SEC_Fundamentals")

# Files to delete
files_to_delete = [
    "test_edgar_simple.py",
    "test_msft_reextraction.py",
    "check_xbrl_tags.py",
    "investigate_revenue_issue.py",
    "debug_q4_fix.py",
    "debug_conversion_issue.py",
    "compare_specific_ticker.py",
    "check_good_tickers.py",
    "quality_check_after_q4_fix.py",
    "fix_revenue_sign_issue.py",
    "rebuild_summary_statement.py",
    "add_form_column.py",
    "fix_q4_annual_to_quarterly.py",
    "fix_q4_with_form_column.py",
]

# Directories to delete
dirs_to_delete = [
    "test_extraction",
]

print("="*80)
print("Cleanup Test Files")
print("="*80)

# Delete files
print("\nDeleting test files:")
for filename in files_to_delete:
    filepath = BASE_DIR / filename
    if filepath.exists():
        try:
            filepath.unlink()
            print(f"  [OK] Deleted: {filename}")
        except Exception as e:
            print(f"  [ERROR] Failed to delete {filename}: {e}")
    else:
        print(f"  [SKIP] Not found: {filename}")

# Delete directories
print("\nDeleting test directories:")
for dirname in dirs_to_delete:
    dirpath = BASE_DIR / dirname
    if dirpath.exists():
        try:
            shutil.rmtree(dirpath)
            print(f"  [OK] Deleted: {dirname}/")
        except Exception as e:
            print(f"  [ERROR] Failed to delete {dirname}: {e}")
    else:
        print(f"  [SKIP] Not found: {dirname}/")

print("\n" + "="*80)
print("Cleanup complete!")
print("\nKept files:")
print("  - GetData.py (UPDATED)")
print("  - EDGAR_LIBRARY_UPGRADE_NOTES.md (Documentation)")
print("  - summary_statement_with_features_FINAL.csv (Best corrected data)")
print("="*80)
