# -*- coding: utf-8 -*-
"""
Check what XBRL tags the edgar library is extracting for MSFT revenue
"""

from edgar import Company, set_identity
from edgar.xbrl import XBRLS
import pandas as pd

# Set identity for SEC API
set_identity("magnus@pagnus.com")

print("Fetching Microsoft recent filings...")
c = Company("MSFT")

# Get one recent filing
filings = list(c.get_filings(form="10-Q").latest(2))
if not filings:
    print("No filings found!")
    exit()

recent_filing = filings[0]
print(f"\nRecent filing: {recent_filing.filing_date} (Form: {recent_filing.form})")

try:
    xb_recent = XBRLS.from_filings([recent_filing])

    print("\n" + "="*80)
    print("Income Statement DataFrame (raw):")
    print("="*80)

    is_df = xb_recent.statements.income_statement().to_dataframe()

    print(f"\nColumns: {is_df.columns.tolist()}")
    print(f"\nShape: {is_df.shape}")

    # Show the data
    print("\n" + "="*80)
    print("Raw Income Statement Data:")
    print("="*80)
    print(is_df.head(20))

    # Check if there's a 'concept' column that shows XBRL tags
    if 'concept' in is_df.columns:
        print("\n" + "="*80)
        print("XBRL Concepts (tags):")
        print("="*80)
        for _, row in is_df.iterrows():
            if 'revenue' in str(row.get('label', '')).lower():
                print(f"  Label: {row.get('label', 'N/A')}")
                print(f"  Concept: {row.get('concept', 'N/A')}")
                print(f"  Value: {row.get('value', 'N/A')}")
                print()

    # Try to get the raw XBRL data
    print("\n" + "="*80)
    print("Looking for Revenue-related XBRL tags:")
    print("="*80)

    # Check all available data
    print(f"\nAvailable attributes: {dir(xb_recent)}")

except Exception as e:
    print(f"Error: {e}")
    import traceback
    traceback.print_exc()

print("\n" + "="*80)
print("RECOMMENDATION:")
print("="*80)
print("The edgar library might be using an older XBRL tag mapping.")
print("Consider:")
print("  1. Update edgar library: pip install --upgrade edgartools")
print("  2. Or manually specify which XBRL tags to extract")
print("  3. Or use a different library like 'sec-edgar-downloader' + manual parsing")
print("="*80)
