# -*- coding: utf-8 -*-
"""
Inspect the structure of newly extracted data
"""

import pandas as pd
from pathlib import Path

BASE_DIR = Path(r"D:\code\SEC_Fundamentals")

print("="*80)
print("Inspecting New Data Structure")
print("="*80)

# Check AAPL as example
ticker = "AAPL"
print(f"\nInspecting {ticker}...")

for file_type in ["IS", "BS", "CF"]:
    file_path = BASE_DIR / ticker / f"{file_type}.csv"

    if file_path.exists():
        print(f"\n{'-'*80}")
        print(f"{file_type}.csv")
        print(f"{'-'*80}")

        df = pd.read_csv(file_path)

        print(f"Shape: {df.shape}")
        print(f"\nFirst 10 columns:")
        for i, col in enumerate(df.columns[:10], 1):
            print(f"  {i}. {col}")

        print(f"\nAll columns ({len(df.columns)} total):")
        print(df.columns.tolist())

        print(f"\nFirst row (sample data):")
        print(df.iloc[0].to_dict())

        # Check if it has the new library structure
        if 'label' in df.columns and 'concept' in df.columns:
            print(f"\n[INFO] This appears to be NEW library format (has 'label' and 'concept' columns)")

            # Show revenue-related rows
            if 'label' in df.columns:
                revenue_rows = df[df['label'].str.contains('revenue', case=False, na=False)]
                if len(revenue_rows) > 0:
                    print(f"\nRevenue-related rows found: {len(revenue_rows)}")
                    print(revenue_rows[['label', 'concept']].head())
        else:
            print(f"\n[INFO] This appears to be OLD library format")

        break  # Just check IS.csv

print("\n" + "="*80)
