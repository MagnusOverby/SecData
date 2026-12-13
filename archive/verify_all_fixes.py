"""
Comprehensive verification script to check all data quality fixes.

Expected fixes:
1. GOOGL Q2/Q3 2022 should show ~69B revenue (not 137B/206B cumulative)
2. GOOGL 2023 10-K should have sale value (not NaN)
3. AAPL 2022 should have positive values (not negative from false YTD conversion)
4. XOM should have more non-NaN sale values
"""
import pandas as pd
import sys

print("=" * 80)
print("COMPREHENSIVE DATA QUALITY VERIFICATION")
print("=" * 80)

# Load the test output
try:
    df = pd.read_csv('test_output/income_statement_test.csv')
    print(f"\nLoaded {len(df)} rows from test_output/income_statement_test.csv")
except FileNotFoundError:
    print("\n✗ ERROR: test_output/income_statement_test.csv not found")
    print("  Please run test_pipeline_4tickers.py first")
    sys.exit(1)

all_tests_passed = True

# TEST 1: GOOGL YTD Conversion
print("\n" + "-" * 80)
print("TEST 1: GOOGL YTD Conversion (Q2/Q3 2022 should be ~69B quarterly)")
print("-" * 80)

googl_2022 = df[(df['ticker'] == 'GOOGL') & (df['filing_date'] >= '2022-01-01') & (df['filing_date'] < '2023-01-01')]
if len(googl_2022) > 0:
    print("\nGOOGL 2022 quarters:")
    for _, row in googl_2022.iterrows():
        sale_val = row['sale'] / 1e9  # Convert to billions
        print(f"  {row['filing_date']}: sale = {sale_val:>10.2f}B")

    # Check Q2/Q3 specifically
    q2_row = googl_2022[googl_2022['filing_date'] == '2022-07-27']
    q3_row = googl_2022[googl_2022['filing_date'] == '2022-10-26']

    if len(q2_row) > 0:
        q2_sale = q2_row.iloc[0]['sale'] / 1e9  # Convert to billions
        if 65 <= q2_sale <= 73:  # ~69B with some tolerance
            print(f"\n  ✓ Q2 2022-07-27: {q2_sale:.2f}B is in expected range [65-73]B")
        else:
            print(f"\n  ✗ Q2 2022-07-27: {q2_sale:.2f}B is OUTSIDE expected range [65-73]B")
            if q2_sale > 130:
                print(f"     (Looks like cumulative YTD - expected quarterly value)")
            all_tests_passed = False

    if len(q3_row) > 0:
        q3_sale = q3_row.iloc[0]['sale'] / 1e9  # Convert to billions
        if 65 <= q3_sale <= 73:  # ~69B with some tolerance
            print(f"  ✓ Q3 2022-10-26: {q3_sale:.2f}B is in expected range [65-73]B")
        else:
            print(f"  ✗ Q3 2022-10-26: {q3_sale:.2f}B is OUTSIDE expected range [65-73]B")
            if q3_sale > 200:
                print(f"     (Looks like cumulative YTD - expected quarterly value)")
            all_tests_passed = False
else:
    print("\n✗ No GOOGL 2022 data found")
    all_tests_passed = False

# TEST 2: GOOGL 2023 10-K should have sale value
print("\n" + "-" * 80)
print("TEST 2: GOOGL 2023 10-K (2023-02-03) should have sale value")
print("-" * 80)

googl_2023_10k = df[(df['ticker'] == 'GOOGL') & (df['filing_date'] == '2023-02-03')]
if len(googl_2023_10k) > 0:
    sale_val_raw = googl_2023_10k.iloc[0]['sale']
    print(f"\nGOOGL 2023-02-03 (10-K): sale = {sale_val_raw}")

    if pd.notna(sale_val_raw) and sale_val_raw > 0:
        sale_val = sale_val_raw / 1e9  # Convert to billions
        print(f"  ✓ sale has a valid value: {sale_val:.2f}B")
        if 280 <= sale_val <= 285:
            print(f"     (In expected range for annual revenue ~283B)")
    else:
        print(f"  ✗ sale is NaN or invalid (expected ~283B annual revenue)")
        all_tests_passed = False
else:
    print("\n✗ GOOGL 2023-02-03 row not found")
    all_tests_passed = False

# TEST 3: AAPL should not have negative values
print("\n" + "-" * 80)
print("TEST 3: AAPL should not have negative sale values")
print("-" * 80)

aapl_data = df[df['ticker'] == 'AAPL']
if len(aapl_data) > 0:
    negative_sales = aapl_data[aapl_data['sale'] < 0]
    if len(negative_sales) == 0:
        print(f"\n  ✓ No negative sale values found in AAPL data ({len(aapl_data)} rows)")
    else:
        print(f"\n  ✗ Found {len(negative_sales)} rows with negative sale:")
        for _, row in negative_sales.head(5).iterrows():
            print(f"     {row['filing_date']}: sale = {row['sale']/1e9:.2f}B")
        all_tests_passed = False

    # Show sample of AAPL data
    print(f"\n  Sample AAPL data (first 5 rows):")
    for _, row in aapl_data.head(5).iterrows():
        print(f"    {row['filing_date']}: sale = {row['sale']/1e9:>8.2f}B")
else:
    print("\n✗ No AAPL data found")
    all_tests_passed = False

# TEST 4: XOM should have more non-NaN sale values
print("\n" + "-" * 80)
print("TEST 4: XOM should have good coverage of sale values")
print("-" * 80)

xom_data = df[df['ticker'] == 'XOM']
if len(xom_data) > 0:
    total_rows = len(xom_data)
    non_nan_sales = xom_data['sale'].notna().sum()
    coverage_pct = (non_nan_sales / total_rows) * 100

    print(f"\nXOM sale coverage: {non_nan_sales}/{total_rows} rows ({coverage_pct:.1f}%)")

    if coverage_pct >= 80:
        print(f"  ✓ Good coverage (>= 80%)")
    elif coverage_pct >= 50:
        print(f"  ⚠ Moderate coverage (>= 50%)")
    else:
        print(f"  ✗ Poor coverage (< 50%)")
        all_tests_passed = False

    # Show sample
    print(f"\n  Sample XOM data (first 8 rows):")
    for _, row in xom_data.head(8).iterrows():
        sale_str = f"{row['sale']/1e9:.2f}B" if pd.notna(row['sale']) else "NaN"
        print(f"    {row['filing_date']}: sale = {sale_str:>10}")
else:
    print("\n✗ No XOM data found")
    all_tests_passed = False

# SUMMARY
print("\n" + "=" * 80)
if all_tests_passed:
    print("✓ ALL TESTS PASSED - Data quality fixes are working!")
    print("=" * 80)
    sys.exit(0)
else:
    print("✗ SOME TESTS FAILED - Issues remain")
    print("=" * 80)
    print("\nTo debug:")
    print("  1. Run: python test_fuzzy_fix.py (to check fuzzy matching)")
    print("  2. Run: python check_fixes_loaded.py (to verify code is loaded)")
    print("  3. Check: test_output/income_statement_test.csv (raw output)")
    sys.exit(1)
