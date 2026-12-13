"""
Simple check: What revenue columns exist in GOOGL 2022 10-K vs 10-Q?
"""
import pandas as pd

df = pd.read_csv(r"D:\code\SEC_Fundamentals\GOOGL\IS.csv")
df['filing_date'] = pd.to_datetime(df['filing_date'], errors='coerce')

# Get 2022 Q2, Q3, and 2023 10-K
q2_2022 = df[df['filing_date'] == '2022-07-27'].iloc[0] if len(df[df['filing_date'] == '2022-07-27']) > 0 else None
q3_2022 = df[df['filing_date'] == '2022-10-26'].iloc[0] if len(df[df['filing_date'] == '2022-10-26']) > 0 else None
k_2022 = df[df['filing_date'] == '2023-02-03'].iloc[0] if len(df[df['filing_date'] == '2023-02-03']) > 0 else None

print("=" * 80)
print("GOOGL 2022 REVENUE COLUMNS")
print("=" * 80)

# Find all columns with "revenue" in the name
revenue_cols = [c for c in df.columns if 'revenue' in c.lower()]
print(f"\nTotal columns with 'revenue' in name: {len(revenue_cols)}")

print("\n" + "-" * 80)
print("Q2 2022 (2022-07-27) - Should be ~69.69B quarterly")
print("-" * 80)
if q2_2022 is not None:
    for col in revenue_cols[:10]:  # Show first 10
        val = q2_2022[col]
        if pd.notna(val) and val != 0:
            print(f"  {col[:60]:60s}: {val/1e9:>10.2f}B")

print("\n" + "-" * 80)
print("Q3 2022 (2022-10-26) - Should be ~69.09B quarterly")
print("-" * 80)
if q3_2022 is not None:
    for col in revenue_cols[:10]:
        val = q3_2022[col]
        if pd.notna(val) and val != 0:
            print(f"  {col[:60]:60s}: {val/1e9:>10.2f}B")

print("\n" + "-" * 80)
print("10-K 2022 (2023-02-03) - Should be ~283B annual")
print("-" * 80)
if k_2022 is not None:
    found_any = False
    for col in revenue_cols:
        val = k_2022[col]
        if pd.notna(val) and val != 0:
            print(f"  {col[:60]:60s}: {val/1e9:>10.2f}B")
            found_any = True
    if not found_any:
        print("  ⚠ NO REVENUE DATA FOUND IN 10-K!")
        print("\n  Checking ALL numeric columns in 10-K with value > 100B:")
        for col in df.columns:
            if col.lower() not in ['filing_date', 'form', 'ticker', 'accession_no']:
                val = k_2022[col]
                if pd.notna(val) and val > 100e9:  # > 100B
                    print(f"    {col[:60]:60s}: {val/1e9:>10.2f}B")

print("\n" + "=" * 80)
