"""
Diagnostic script to trace why YTD conversion is not working.
"""
import pandas as pd
import sys

# Read raw GOOGL income statement
print("=" * 80)
print("STEP 1: Read raw GOOGL IS.csv")
print("=" * 80)

df = pd.read_csv('GOOGL/IS.csv')
print(f"Total columns: {len(df.columns)}")
print(f"Total rows: {len(df)}")

# Check if form column exists
if 'form' in df.columns:
    print(f"✓ 'form' column exists")
    print(f"  Form values: {df['form'].value_counts().to_dict()}")
else:
    print(f"✗ 'form' column missing!")
    sys.exit(1)

# Check if filing_date exists
if 'filing_date' in df.columns:
    print(f"✓ 'filing_date' column exists")
else:
    print(f"✗ 'filing_date' column missing!")
    sys.exit(1)

# Filter to 2022-2023 data
df['filing_date'] = pd.to_datetime(df['filing_date'], errors='coerce')
df = df.set_index('filing_date')
df_2022_2023 = df[(df.index >= '2022-01-01') & (df.index <= '2023-12-31')]

print(f"\nFiltered to 2022-2023: {len(df_2022_2023)} rows")
print(f"Forms in this period: {df_2022_2023['form'].value_counts().to_dict()}")

# Check revenue columns
revenue_cols = [c for c in df_2022_2023.columns if 'revenue' in c.lower() and not c.lower().startswith('cost')]
print(f"\nRevenue columns found: {len(revenue_cols)}")
for col in revenue_cols[:5]:  # Show first 5
    print(f"  - {col}")

# Separate metadata from financial columns
print("\n" + "=" * 80)
print("STEP 2: Separate metadata from financial columns")
print("=" * 80)

metadata_cols = ['accession_no', 'form', 'ticker']
metadata_present = [c for c in df_2022_2023.columns if c.lower() in [x.lower() for x in metadata_cols]]
print(f"Metadata columns present: {metadata_present}")

metadata_df = df_2022_2023[metadata_present].copy()
print(f"Metadata df shape: {metadata_df.shape}")
print(f"Metadata df columns: {list(metadata_df.columns)}")
print(f"\nMetadata df (2022-2023):")
print(metadata_df)

# Get financial columns
financial_cols = [c for c in df_2022_2023.columns if c.lower() not in [x.lower() for x in metadata_cols]]
df_financial = df_2022_2023[financial_cols].copy()
print(f"\nFinancial df shape: {df_financial.shape}")
print(f"Financial columns: {len(list(df_financial.columns))}")

# Check for revenue in financial df
revenue_in_financial = [c for c in df_financial.columns if 'revenue' in c.lower() and not c.lower().startswith('cost')]
print(f"Revenue columns in financial df: {len(revenue_in_financial)}")
for col in revenue_in_financial[:5]:
    print(f"  - {col}: {df_financial[col].notna().sum()} non-null values")
    print(f"    Values: {df_financial[col].dropna().tolist()}")

# Simulate column mapping
print("\n" + "=" * 80)
print("STEP 3: Simulate column mapping to 'sale'")
print("=" * 80)

# Find the main revenue column
main_revenue_col = None
for col in revenue_in_financial:
    if df_financial[col].notna().sum() >= 4:  # Should have at least 4 quarters + 1 annual
        main_revenue_col = col
        break

if main_revenue_col:
    print(f"Main revenue column: {main_revenue_col}")
    df_mapped = pd.DataFrame(index=df_financial.index)
    df_mapped['sale'] = df_financial[main_revenue_col]
    print(f"Mapped 'sale' column:")
    print(df_mapped['sale'])
else:
    print("✗ No suitable revenue column found!")
    sys.exit(1)

# Concat with metadata
print("\n" + "=" * 80)
print("STEP 4: Concat metadata with mapped financial data")
print("=" * 80)

df_combined = pd.concat([metadata_df, df_mapped], axis=1)
print(f"Combined df shape: {df_combined.shape}")
print(f"Combined df columns: {list(df_combined.columns)}")
print(f"'form' in columns? {'form' in df_combined.columns}")
print(f"'sale' in columns? {'sale' in df_combined.columns}")
print(f"\nCombined df (2022-2023):")
print(df_combined)

# Check YTD detection logic
print("\n" + "=" * 80)
print("STEP 5: YTD Detection Logic")
print("=" * 80)

if 'form' not in df_combined.columns:
    print("✗ PROBLEM: 'form' column missing from combined df!")
    sys.exit(1)

if 'sale' not in df_combined.columns:
    print("✗ PROBLEM: 'sale' column missing from combined df!")
    sys.exit(1)

# Identify 10-K and 10-Q rows
form_clean = df_combined['form'].astype(str).str.strip().str.upper()
is_10k = form_clean.isin(['10-K'])
is_10q = form_clean.str.startswith('10-Q')

print(f"10-K rows: {is_10k.sum()}")
print(f"10-Q rows: {is_10q.sum()}")

k_indices = df_combined.index[is_10k].tolist()
print(f"\n10-K dates: {k_indices}")

# Check each fiscal year
for ki, k_idx in enumerate(k_indices):
    print(f"\n--- Fiscal Year ending {k_idx} ---")

    # Find previous 10-K
    prev_k_idx = k_indices[ki - 1] if ki > 0 else None

    # Find 10-Q filings between previous 10-K and current 10-K
    if prev_k_idx is not None:
        fy_q_mask = (df_combined.index > prev_k_idx) & (df_combined.index < k_idx) & is_10q
    else:
        fy_q_mask = (df_combined.index < k_idx) & is_10q

    q_indices = df_combined.index[fy_q_mask].tolist()
    print(f"10-Q dates in this FY: {q_indices}")

    if not q_indices:
        print("  No quarters found, skipping")
        continue

    # Get indicator values
    annual_val = pd.to_numeric(df_combined.loc[k_idx, 'sale'], errors='coerce')
    last_q_val = pd.to_numeric(df_combined.loc[q_indices[-1], 'sale'], errors='coerce')

    print(f"  Annual value (10-K): {annual_val}")
    print(f"  Last Q value: {last_q_val}")

    if pd.isna(annual_val):
        print("  ✗ Annual value is NaN - cannot detect YTD")
        continue

    if pd.isna(last_q_val):
        print("  ✗ Last Q value is NaN - cannot detect YTD")
        continue

    if annual_val == 0:
        print("  ✗ Annual value is 0 - cannot detect YTD")
        continue

    # Calculate ratio
    ratio = abs(last_q_val) / abs(annual_val)
    print(f"  Ratio: {ratio:.2%}")

    if ratio > 0.5:
        print(f"  ✓ YTD DETECTED (ratio > 50%)")
        print(f"    Should convert quarters by differencing")
    else:
        print(f"  ✗ Not YTD (ratio <= 50%)")

print("\n" + "=" * 80)
print("DIAGNOSTIC COMPLETE")
print("=" * 80)
