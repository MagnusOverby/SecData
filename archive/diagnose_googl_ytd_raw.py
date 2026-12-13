"""
Diagnose why GOOGL 2022 YTD conversion fails.
Simulate the _detect_and_convert_ytd logic on raw GOOGL data.
"""
import pandas as pd
import numpy as np

# Read raw GOOGL income statement
df = pd.read_csv(r"D:\code\SEC_Fundamentals\GOOGL\IS.csv")

print("=" * 80)
print("GOOGL YTD CONVERSION DIAGNOSIS")
print("=" * 80)

# Convert filing_date
df['filing_date'] = pd.to_datetime(df['filing_date'], errors='coerce')

# Filter to 2022-2023
df_2022 = df[(df['filing_date'] >= '2022-01-01') & (df['filing_date'] <= '2023-12-31')].copy()

print(f"\nTotal 2022-2023 filings: {len(df_2022)}")

# Simulate skip patterns
SKIP_PATTERNS = [
    'per share', 'pershare', 'earningspershare', 'earnings per share',
    'weightedaverage', 'weighted average', 'shares outstanding',
    '(in dollars per share)', '(in shares)', '(usd per share)',
]
META_COLS = {'filing_date', 'accession_no', 'form', 'ticker', 'date', 'unnamed: 0'}

def is_skip_column(col_name):
    """Return True if column is per-share, share count, or metadata."""
    cl = col_name.lower().strip()
    if cl in META_COLS:
        return True
    return any(pat in cl for pat in SKIP_PATTERNS)

def get_flow_columns(df):
    """Identify numeric flow columns that need YTD conversion."""
    flow_cols = []
    for col in df.columns:
        if is_skip_column(col):
            continue
        # Must be numeric (or convertible to numeric)
        vals = pd.to_numeric(df[col], errors='coerce')
        if vals.notna().sum() > 0:
            flow_cols.append(col)
    return flow_cols

# Get flow columns
flow_cols = get_flow_columns(df_2022)
print(f"\nFlow columns found: {len(flow_cols)}")
if len(flow_cols) <= 10:
    print(f"  Columns: {flow_cols[:10]}")
else:
    print(f"  First 10: {flow_cols[:10]}")

# Find 10-K and 10-Q
form_clean = df_2022['form'].astype(str).str.strip().str.upper()
is_10k = form_clean.isin(['10-K'])
is_10q = form_clean.str.startswith('10-Q')

k_indices = df_2022.index[is_10k].tolist()
q_indices = df_2022.index[is_10q].tolist()

print(f"\n10-K filings: {len(k_indices)}")
print(f"10-Q filings: {len(q_indices)}")

# Show filings
print("\nFilings:")
for idx in sorted(k_indices + q_indices):
    row = df_2022.loc[idx]
    date = row['filing_date']
    form = row['form']
    print(f"  [{idx}] {date.strftime('%Y-%m-%d')}  {form:6s}")

# Simulate YTD detection for FY2022
print("\n" + "=" * 80)
print("SIMULATING YTD DETECTION FOR FY2022")
print("=" * 80)

# Assuming index structure: [Q1, Q2, Q3, 10-K] or similar
# Find the 10-K for FY2022 (filed in early 2023)
fy2022_k = None
for idx in k_indices:
    row = df_2022.loc[idx]
    if row['filing_date'].year == 2023:  # FY2022 10-K filed in 2023
        fy2022_k = idx
        break

if fy2022_k is None:
    print("\n⚠ Could not find FY2022 10-K (expected in early 2023)")
else:
    k_row = df_2022.loc[fy2022_k]
    print(f"\nFY2022 10-K: {k_row['filing_date'].strftime('%Y-%m-%d')}")

    # Find preceding 10-Q filings
    prev_qs = [idx for idx in q_indices if idx < fy2022_k]

    # Filter to only FY2022 quarters (between previous 10-K and this 10-K)
    prev_k = None
    for idx in k_indices:
        if idx < fy2022_k:
            prev_k = idx

    if prev_k is not None:
        fy2022_qs = [idx for idx in prev_qs if idx > prev_k]
    else:
        fy2022_qs = prev_qs  # Use all

    print(f"FY2022 10-Q filings before 10-K: {len(fy2022_qs)}")
    for idx in fy2022_qs:
        q_row = df_2022.loc[idx]
        print(f"  [{idx}] {q_row['filing_date'].strftime('%Y-%m-%d')}")

    # Find indicator column (largest absolute value in 10-K)
    print("\nSearching for indicator column in 10-K...")
    indicator_col = None
    best_val = 0
    top_5 = []

    for c in flow_cols:
        v = pd.to_numeric(df_2022.loc[fy2022_k, c], errors='coerce')
        if pd.notna(v) and abs(v) > 0:
            top_5.append((c, abs(v)))
            if abs(v) > best_val:
                best_val = abs(v)
                indicator_col = c

    top_5.sort(key=lambda x: x[1], reverse=True)

    print(f"\nTop 5 columns by absolute value in 10-K:")
    for col, val in top_5[:5]:
        marker = " ← SELECTED" if col == indicator_col else ""
        print(f"  {col[:60]:60s}  {val/1e9:>10.2f}B{marker}")

    if indicator_col is None:
        print("\n✗ ISSUE: No indicator column found!")
    elif best_val < 1000:
        print(f"\n✗ ISSUE: Best value too small ({best_val:.2f} < 1000)")
    else:
        print(f"\n✓ Indicator column: {indicator_col}")
        print(f"  Value in 10-K: {best_val/1e9:.2f}B")

        # Check last 10-Q
        if len(fy2022_qs) > 0:
            last_q_idx = fy2022_qs[-1]
            last_q_val = pd.to_numeric(df_2022.loc[last_q_idx, indicator_col], errors='coerce')

            print(f"\nLast 10-Q ({df_2022.loc[last_q_idx, 'filing_date'].strftime('%Y-%m-%d')}):")
            print(f"  Value in {indicator_col[:40]}: {last_q_val/1e9 if pd.notna(last_q_val) else 'NaN':.2f}B")

            if pd.notna(last_q_val) and best_val > 0:
                ratio = abs(last_q_val) / best_val
                print(f"\nRatio calculation:")
                print(f"  last_q_val / annual_val = {abs(last_q_val)/1e9:.2f}B / {best_val/1e9:.2f}B = {ratio:.2%}")

                if ratio > 0.5:
                    print(f"\n✓ RATIO > 0.5 → YTD DETECTED!")
                    print("   Conversion should trigger.")
                else:
                    print(f"\n✗ RATIO <= 0.5 → NOT YTD")
                    print("   Conversion will NOT trigger.")
            else:
                print("\n✗ ISSUE: Cannot calculate ratio (NaN or zero values)")
        else:
            print("\n✗ ISSUE: No 10-Q filings found for this fiscal year")

print("\n" + "=" * 80)
