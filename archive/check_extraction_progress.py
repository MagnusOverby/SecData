# -*- coding: utf-8 -*-
"""
Check extraction progress without interrupting the background process
"""

import os
import pandas as pd
from datetime import datetime

BASE_DIR = r"D:\code\SEC_Fundamentals"
PROGRESS_FILE = os.path.join(BASE_DIR, "extraction_progress.csv")
LOG_FILE = os.path.join(BASE_DIR, "extraction_log.txt")

print("="*80)
print("Extraction Progress Check")
print("="*80)

# Check if extraction is running
if not os.path.exists(PROGRESS_FILE):
    print("\nNo extraction in progress or not started yet.")
    print("Run start_extraction.bat to begin.")
    exit()

# Load progress
df = pd.read_csv(PROGRESS_FILE)
total = len(df)
completed = len(df[df['status'] == 'completed'])
errors = len(df[df['status'] == 'error'])

print(f"\nOverall Progress:")
print(f"  Total processed: {total:,}")
print(f"  Completed: {completed:,} ({completed/total*100:.1f}%)")
print(f"  Errors: {errors:,} ({errors/total*100:.1f}%)")

# Recent activity
print(f"\nRecent Activity (last 10):")
print("-"*80)
recent = df.sort_values('timestamp', ascending=False).head(10)
for _, row in recent.iterrows():
    status_icon = "[OK]" if row['status'] == 'completed' else "[ERR]"
    print(f"{status_icon} {row['ticker']:6} - {row['timestamp']}")

# Errors
if errors > 0:
    print(f"\nRecent Errors:")
    print("-"*80)
    error_df = df[df['status'] == 'error'].tail(5)
    for _, row in error_df.iterrows():
        print(f"  {row['ticker']:6} - {row['error']}")

# Check log file for latest activity
if os.path.exists(LOG_FILE):
    print(f"\nLatest Log Entries:")
    print("-"*80)
    with open(LOG_FILE, 'r', encoding='utf-8') as f:
        lines = f.readlines()
        for line in lines[-10:]:
            print(line.rstrip())

print("\n" + "="*80)
print("TIP: Run this script anytime to check progress")
print("="*80)
