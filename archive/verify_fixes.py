"""
Verification script to check if the data quality fixes worked.
Run this AFTER running test_pipeline_4tickers.py
"""
import pandas as pd
import sys

print("=" * 80)
print("VERIFICATION: Checking if fixes resolved data quality issues")
print("=" * 80)

# Read the test output
try:
    df = pd.read_csv('test_output/income_statement_test.csv')
    print(f"✓ Loaded income_statement_test.csv ({len(df)} rows)")
except FileNotFoundError:
    print("✗ test_output/income_statement_test.csv not found!")
    print("  Please run: python test_pipeline_4tickers.py first")
    sys.exit(1)

# Convert date column
df['filing_date'] = pd.to_datetime(df['filing_date'], errors='coerce')

all_passed = True

# TEST 1: GOOGL YTD Conversion
print("\n" + "-" * 80)
print("TEST 1: GOOGL YTD Conversion")
print("-" * 80)

googl = df[df['ticker'] == 'GOOGL'].copy()
googl_2022_2023 = googl[(googl['filing_date'] >= '2022-01-01') & (googl['filing_date'] <= '2023-12-31')]

if len(googl_2022_2023) == 0:
    print("✗ No GOOGL 2022-2023 data found")
    all_passed = False
else:
    print("GOOGL 2022-2023 sale values:")
    for idx, row in googl_2022_2023.iterrows():
        date = row['filing_date'].strftime('%Y-%m-%d')
        sale = row['sale']
        sale_str = f"{sale/1e9:.2f}B" if pd.notna(sale) else "NaN"
        print(f"  {date}: {sale_str}")

    # Check Q2 2022 (should be ~69B, not 137B)
    q2_2022 = googl_2022_2023[googl_2022_2023['filing_date'] == '2022-07-27']
    if len(q2_2022) > 0:
        q2_sale = q2_2022.iloc[0]['sale']
        if pd.notna(q2_sale):
            q2_sale_b = q2_sale / 1e9
            if 65 <= q2_sale_b <= 75:
                print(f"  ✓ Q2 2022 (Jul 27): {q2_sale_b:.2f}B (expected ~69B)")
            else:
                print(f"  ✗ Q2 2022 (Jul 27): {q2_sale_b:.2f}B (should be ~69B, not 137B)")
                all_passed = False
        else:
            print(f"  ✗ Q2 2022 (Jul 27): NaN")
            all_passed = False
    else:
        print("  ⚠ Q2 2022 row not found")

    # Check Q3 2022 (should be ~69B, not 206B)
    q3_2022 = googl_2022_2023[googl_2022_2023['filing_date'] == '2022-10-26']
    if len(q3_2022) > 0:
        q3_sale = q3_2022.iloc[0]['sale']
        if pd.notna(q3_sale):
            q3_sale_b = q3_sale / 1e9
            if 65 <= q3_sale_b <= 75:
                print(f"  ✓ Q3 2022 (Oct 26): {q3_sale_b:.2f}B (expected ~69B)")
            else:
                print(f"  ✗ Q3 2022 (Oct 26): {q3_sale_b:.2f}B (should be ~69B, not 206B)")
                all_passed = False
        else:
            print(f"  ✗ Q3 2022 (Oct 26): NaN")
            all_passed = False
    else:
        print("  ⚠ Q3 2022 row not found")

    # Check 2023 10-K (should have value, not NaN)
    k_2023 = googl_2022_2023[googl_2022_2023['filing_date'] == '2023-02-03']
    if len(k_2023) > 0:
        k_sale = k_2023.iloc[0]['sale']
        if pd.notna(k_sale):
            k_sale_b = k_sale / 1e9
            print(f"  ✓ 2023 10-K (Feb 03): {k_sale_b:.2f}B (has value)")
        else:
            print(f"  ✗ 2023 10-K (Feb 03): NaN (should have annual revenue value)")
            all_passed = False
    else:
        print("  ⚠ 2023 10-K row not found")

# TEST 2: AAPL False Positive Check
print("\n" + "-" * 80)
print("TEST 2: AAPL False Positive YTD Conversion")
print("-" * 80)

aapl = df[df['ticker'] == 'AAPL'].copy()
aapl_2022 = aapl[(aapl['filing_date'] >= '2022-01-01') & (aapl['filing_date'] <= '2022-12-31')]

if len(aapl_2022) == 0:
    print("✗ No AAPL 2022 data found")
    all_passed = False
else:
    print("AAPL 2022 sale values:")
    for idx, row in aapl_2022.iterrows():
        date = row['filing_date'].strftime('%Y-%m-%d')
        sale = row['sale']
        sale_str = f"{sale/1e9:.2f}B" if pd.notna(sale) else "NaN"
        print(f"  {date}: {sale_str}")

    # Check for negative values
    aapl_negative = aapl_2022[aapl_2022['sale'] < 0]
    if len(aapl_negative) > 0:
        print(f"  ✗ Found {len(aapl_negative)} negative sale values:")
        for idx, row in aapl_negative.iterrows():
            date = row['filing_date'].strftime('%Y-%m-%d')
            sale_b = row['sale'] / 1e9
            print(f"    {date}: {sale_b:.2f}B (should be positive)")
        all_passed = False
    else:
        print(f"  ✓ No negative sale values (false positive fixed)")

    # Check Q2 2022 specifically (should be ~97B, not -26B)
    q2_2022 = aapl_2022[aapl_2022['filing_date'] == '2022-04-29']
    if len(q2_2022) > 0:
        q2_sale = q2_2022.iloc[0]['sale']
        if pd.notna(q2_sale):
            q2_sale_b = q2_sale / 1e9
            if q2_sale_b > 0 and 85 <= q2_sale_b <= 105:
                print(f"  ✓ Q2 2022 (Apr 29): {q2_sale_b:.2f}B (expected ~97B)")
            else:
                print(f"  ✗ Q2 2022 (Apr 29): {q2_sale_b:.2f}B (should be ~97B)")
                all_passed = False

# TEST 3: XOM Data Availability
print("\n" + "-" * 80)
print("TEST 3: XOM Data Availability")
print("-" * 80)

xom = df[df['ticker'] == 'XOM'].copy()
xom_recent = xom[(xom['filing_date'] >= '2020-01-01')]

if len(xom_recent) == 0:
    print("✗ No XOM 2020+ data found")
    all_passed = False
else:
    total_rows = len(xom_recent)
    rows_with_sale = xom_recent['sale'].notna().sum()
    rows_missing_sale = total_rows - rows_with_sale

    print(f"XOM 2020+ data:")
    print(f"  Total rows: {total_rows}")
    print(f"  Rows with sale: {rows_with_sale}")
    print(f"  Rows missing sale: {rows_missing_sale}")

    if rows_missing_sale == 0:
        print(f"  ✓ All rows have sale values")
    elif rows_missing_sale < total_rows * 0.2:  # Allow up to 20% missing
        print(f"  ⚠ Some rows missing sale ({rows_missing_sale}/{total_rows}), but acceptable")
    else:
        print(f"  ✗ Too many rows missing sale ({rows_missing_sale}/{total_rows})")
        all_passed = False

# SUMMARY
print("\n" + "=" * 80)
if all_passed:
    print("✓✓✓ ALL TESTS PASSED ✓✓✓")
    print("Data quality issues have been resolved!")
else:
    print("✗✗✗ SOME TESTS FAILED ✗✗✗")
    print("Please review the failures above.")
    sys.exit(1)
print("=" * 80)
