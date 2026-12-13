"""
Debug script to trace exactly what happens to GOOGL revenue column in the pipeline.
"""
import pandas as pd
import sys
import importlib

# Force reload
if 'OrderDataFrame' in sys.modules:
    importlib.reload(sys.modules['OrderDataFrame'])

import OrderDataFrame
from FrequencyDict_mapping import income_map

print("=" * 80)
print("DEBUGGING GOOGL PIPELINE")
print("=" * 80)

# Step 1: Check the reverse_map
print("\n" + "-" * 80)
print("STEP 1: What aliases does SALE have in income_map?")
print("-" * 80)

sale_aliases = income_map.get('SALE', [])
print(f"\nSALE aliases ({len(sale_aliases)} total):")
for alias in sale_aliases[:20]:  # Show first 20
    print(f"  - '{alias}'")

# Check if 'revenue' or 'revenues' is in there
has_revenue = 'revenue' in [a.lower() for a in sale_aliases]
has_revenues = 'revenues' in [a.lower() for a in sale_aliases]
print(f"\n'revenue' in aliases? {has_revenue}")
print(f"'revenues' in aliases? {has_revenues}")

# Step 2: Load raw GOOGL data
print("\n" + "-" * 80)
print("STEP 2: What revenue columns exist in raw GOOGL income statement?")
print("-" * 80)

try:
    df_raw = pd.read_csv('GOOGL/IS.csv')
    print(f"\nRaw GOOGL data: {len(df_raw)} rows, {len(df_raw.columns)} columns")

    # Find revenue columns
    revenue_cols = [c for c in df_raw.columns if 'revenue' in c.lower() and 'cost' not in c.lower()]
    print(f"\nRevenue-related columns ({len(revenue_cols)} total):")
    for col in revenue_cols[:10]:
        print(f"  - '{col}'")

    # Check 2023-02-03 row specifically
    row_2023 = df_raw[df_raw['filing_date'] == '2023-02-03']
    if len(row_2023) > 0:
        print(f"\n2023-02-03 (10-K) row - checking which revenue column has data:")
        for col in revenue_cols:
            val = row_2023.iloc[0].get(col, None)
            if pd.notna(val) and str(val).strip():
                print(f"  ✓ '{col}': {val}")

                # Test normalization on this column
                col_lower = col.lower()
                col_normalized = OrderDataFrame._normalize_xbrl_column_name(col_lower)
                print(f"\n  Normalization:")
                print(f"    Original: '{col}'")
                print(f"    Lowercased: '{col_lower}'")
                print(f"    Normalized: '{col_normalized}'")

                # Test fuzzy matching
                reverse_map = OrderDataFrame.ReverseMap(income_map)
                result = OrderDataFrame.fuzzy_map_col(col, reverse_map)
                print(f"\n  Fuzzy matching result: '{result}'")

                if result == 'SALE':
                    print(f"  ✓ SUCCESS - Column maps to SALE")
                else:
                    print(f"  ✗ FAILED - Column maps to '{result}' instead of SALE")

                    # Debug why it failed
                    print(f"\n  Checking if normalized name contains sale aliases:")
                    for alias in ['revenue', 'revenues', 'sales', 'sale']:
                        if alias in col_normalized:
                            print(f"    '{alias}' in '{col_normalized}'? YES")
                        else:
                            print(f"    '{alias}' in '{col_normalized}'? NO")

except FileNotFoundError:
    print("\n✗ ERROR: GOOGL/IS.csv not found")

# Step 3: Check if the mapping is being applied in load_and_standardize
print("\n" + "-" * 80)
print("STEP 3: Run load_and_standardize on GOOGL income statement")
print("-" * 80)

try:
    agg = OrderDataFrame.SECDataAggregator('GOOGL', None, None)
    df_result = agg.load_and_standardize('income')

    print(f"\nResult: {len(df_result)} rows, {len(df_result.columns)} columns")
    print(f"\n'sale' in columns? {'sale' in df_result.columns}")

    if 'sale' in df_result.columns:
        # Check the 2023-02-03 value
        if '2023-02-03' in df_result.index:
            sale_val = df_result.loc['2023-02-03', 'sale']
            print(f"\n2023-02-03 sale value: {sale_val}")
            if pd.notna(sale_val):
                print(f"  ✓ Has value: {sale_val / 1e9:.2f}B")
            else:
                print(f"  ✗ Value is NaN")

        # Check 2022 Q2/Q3 values
        print(f"\n2022 quarters:")
        for date in ['2022-07-27', '2022-10-26']:
            if date in df_result.index:
                sale_val = df_result.loc[date, 'sale']
                if pd.notna(sale_val):
                    print(f"  {date}: {sale_val / 1e9:.2f}B")
                else:
                    print(f"  {date}: NaN")
    else:
        print(f"\n✗ 'sale' column NOT FOUND in result")
        print(f"\nColumns in result:")
        for col in df_result.columns[:20]:
            print(f"  - '{col}'")

except Exception as e:
    print(f"\n✗ ERROR running load_and_standardize: {e}")
    import traceback
    traceback.print_exc()

print("\n" + "=" * 80)
print("DEBUG COMPLETE")
print("=" * 80)
