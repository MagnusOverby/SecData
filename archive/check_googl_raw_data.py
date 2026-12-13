"""Check what revenue columns exist in raw GOOGL data"""
import pandas as pd

df = pd.read_csv('GOOGL/IS.csv')

print("=" * 80)
print("GOOGL Raw Data Analysis")
print("=" * 80)

# Find the 2023-02-03 row
df_2023_10k = df[df['filing_date'] == '2023-02-03']

if len(df_2023_10k) > 0:
    print(f"\nFound 2023-02-03 row at index: {df_2023_10k.index[0]}")
    row = df_2023_10k.iloc[0]
    print(f"Form: {row['form']}")
    print(f"Filing date: {row['filing_date']}")

    # Find all revenue columns
    revenue_cols = [c for c in df.columns if 'revenue' in c.lower() and 'cost' not in c.lower()]

    print(f"\n\nRevenue columns with VALUES in this row:")
    has_revenue = False
    for col in revenue_cols:
        val = row.get(col, None)
        if pd.notna(val) and str(val).strip():
            print(f"  {col}: {val}")
            has_revenue = True

    if not has_revenue:
        print("  NO REVENUE VALUES FOUND!")

    # Check for Google Inc. columns
    print(f"\n\nGoogle Inc. (us-gaap_...) columns with VALUES:")
    google_cols = [c for c in df.columns if 'google inc.' in c.lower() and 'us-gaap' in c.lower()]
    for col in google_cols[:10]:
        val = row.get(col, None)
        if pd.notna(val) and str(val).strip():
            print(f"  {col}: {val}")
else:
    print("\nERROR: Could not find row with filing_date == 2023-02-03")

    # Show all filing dates to debug
    print("\nAll filing dates in data:")
    print(df['filing_date'].unique())
