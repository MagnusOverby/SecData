"""
Debug why GOOGL 2022 Q2/Q3 aren't getting YTD-to-quarterly conversion.
"""
import pandas as pd
import numpy as np
import os

BASE_DIR = r"D:\code\SEC_Fundamentals"

# Read raw GOOGL income statement
df = pd.read_csv(os.path.join(BASE_DIR, 'GOOGL', 'IS.csv'))

# Convert filing_date to datetime
df['filing_date'] = pd.to_datetime(df['filing_date'], errors='coerce')

# Filter to 2022-2023 filings
df_2022_2023 = df[(df['filing_date'] >= '2022-01-01') & (df['filing_date'] <= '2023-12-31')].copy()

print("=" * 80)
print("GOOGL 2022-2023 FILINGS")
print("=" * 80)

# Show key columns
print("\nFilings and Forms:")
for idx, row in df_2022_2023.iterrows():
    date = row['filing_date']
    form = row['form']

    # Try to find revenue column - check first few columns
    revenue_val = None

    # Column 1 is usually the main "Revenues:" column
    if pd.notna(row.iloc[1]):
        revenue_val = row.iloc[1]

    # Also check for Google Inc specific columns
    for col in df.columns:
        if 'google inc.' in col.lower() and 'revenue' in col.lower():
            if pd.notna(row[col]):
                revenue_val = row[col]
                break

    revenue_str = f"{revenue_val/1e9:.2f}B" if pd.notna(revenue_val) else "MISSING"

    print(f"  {date.strftime('%Y-%m-%d')}  {form:6s}  Revenue: {revenue_str:>10s}")

print("\n" + "=" * 80)
print("YTD DETECTION SIMULATION")
print("=" * 80)

# Group by fiscal year
df_2022_2023['year'] = df_2022_2023['filing_date'].dt.year

for year in sorted(df_2022_2023['year'].unique()):
    year_df = df_2022_2023[df_2022_2023['year'] == year].sort_values('filing_date')

    print(f"\n{year} Fiscal Year:")
    print("-" * 60)

    # Find 10-K (annual)
    annual = year_df[year_df['form'] == '10-K']

    # Find 10-Q (quarterly)
    quarterly = year_df[year_df['form'] == '10-Q']

    if len(annual) > 0:
        annual_row = annual.iloc[0]
        annual_date = annual_row['filing_date']

        # Try to get annual revenue
        annual_rev = None
        if pd.notna(annual_row.iloc[1]):
            annual_rev = annual_row.iloc[1]

        print(f"  10-K: {annual_date.strftime('%Y-%m-%d')}  Revenue: {annual_rev/1e9 if pd.notna(annual_rev) else 'MISSING':.2f}B")
    else:
        print(f"  10-K: NOT FOUND")
        annual_rev = None

    if len(quarterly) > 0:
        print(f"  10-Q filings: {len(quarterly)}")

        for idx, q_row in quarterly.iterrows():
            q_date = q_row['filing_date']
            q_rev = q_row.iloc[1] if pd.notna(q_row.iloc[1]) else None

            # Calculate ratio if we have both values
            ratio = None
            if pd.notna(annual_rev) and pd.notna(q_rev) and annual_rev > 0:
                ratio = q_rev / annual_rev
                is_ytd = "✓ YTD!" if ratio > 0.5 else "✗ Not YTD"
            else:
                is_ytd = "? Cannot calculate ratio"

            ratio_str = f"{ratio:.2%}" if ratio else "N/A"

            print(f"    {q_date.strftime('%Y-%m-%d')}  Revenue: {q_rev/1e9 if pd.notna(q_rev) else 'MISSING':>8.2f}B  "
                  f"Ratio: {ratio_str:>7s}  {is_ytd}")
    else:
        print(f"  10-Q: NOT FOUND")

print("\n" + "=" * 80)
print("EXPECTED vs ACTUAL")
print("=" * 80)

print("\n2022 Expected Quarterly Revenue (from SimFin):")
print("  Q1: ~69B")
print("  Q2: ~69.69B")
print("  Q3: ~69.09B")
print("  Q4: ~69.09B")
print("  Total: ~277B")

print("\n2022 Actual Cumulative (YTD) from EDGAR:")
q1_2022 = df_2022_2023[(df_2022_2023['filing_date'] >= '2022-04-01') &
                        (df_2022_2023['filing_date'] <= '2022-04-30') &
                        (df_2022_2023['form'] == '10-Q')]
q2_2022 = df_2022_2023[(df_2022_2023['filing_date'] >= '2022-07-01') &
                        (df_2022_2023['filing_date'] <= '2022-07-31') &
                        (df_2022_2023['form'] == '10-Q')]
q3_2022 = df_2022_2023[(df_2022_2023['filing_date'] >= '2022-10-01') &
                        (df_2022_2023['filing_date'] <= '2022-10-31') &
                        (df_2022_2023['form'] == '10-Q')]

if len(q1_2022) > 0:
    val = q1_2022.iloc[0].iloc[1]
    print(f"  Q1: {val/1e9:.2f}B")
if len(q2_2022) > 0:
    val = q2_2022.iloc[0].iloc[1]
    print(f"  Q2: {val/1e9:.2f}B (cumulative Q1+Q2)")
if len(q3_2022) > 0:
    val = q3_2022.iloc[0].iloc[1]
    print(f"  Q3: {val/1e9:.2f}B (cumulative Q1+Q2+Q3)")

print("\n" + "=" * 80)
print("DIAGNOSIS")
print("=" * 80)

# Check if 10-K revenue field exists
k_2022 = df_2022_2023[(df_2022_2023['year'] == 2023) & (df_2022_2023['form'] == '10-K')]
if len(k_2022) > 0:
    k_row = k_2022.iloc[0]
    main_rev = k_row.iloc[1]

    print(f"\n2022 10-K (filed {k_row['filing_date'].strftime('%Y-%m-%d')}):")
    print(f"  Main 'Revenues:' column: {main_rev/1e9 if pd.notna(main_rev) else 'MISSING'}")

    # Check for alternate columns
    alt_cols = [col for col in df.columns if 'revenue' in col.lower() and 'google' in col.lower()]
    if alt_cols:
        print(f"  Alternate revenue columns found: {len(alt_cols)}")
        for col in alt_cols[:3]:  # Show first 3
            val = k_row[col]
            if pd.notna(val):
                print(f"    {col[:60]}: {val/1e9:.2f}B")

    if pd.isna(main_rev):
        print("\n⚠ ISSUE: 10-K doesn't have revenue in main 'Revenues:' column!")
        print("   This breaks the YTD detection ratio calculation.")
        print("   The _detect_and_convert_ytd method needs to handle alternate column names.")
else:
    print("\n⚠ ISSUE: No 2022 10-K found!")

print("\n" + "=" * 80)
