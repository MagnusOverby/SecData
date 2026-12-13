"""
Quick test to verify the fuzzy matching fix works for normalized XBRL columns.
"""
import sys
import importlib

# Force reload to get latest code
if 'OrderDataFrame' in sys.modules:
    importlib.reload(sys.modules['OrderDataFrame'])

import OrderDataFrame

print("=" * 80)
print("TESTING FUZZY MATCHING FIX FOR NORMALIZED XBRL COLUMNS")
print("=" * 80)

# Test case: GOOGL revenue column
test_column = "Revenues (us-gaap_RevenueFromContractWithCustomerExcludingAssessedTax)"

print(f"\nTest Column: '{test_column}'")

# Create a simple reverse_map with revenue aliases
reverse_map = {
    'revenues': 'SALE',
    'revenue': 'SALE',
    'sales': 'SALE',
    'sale': 'SALE',
}

print(f"\nReverse Map (aliases -> SALE):")
for alias in reverse_map.keys():
    print(f"  '{alias}'")

# Test the fuzzy matching
result = OrderDataFrame.fuzzy_map_col(test_column, reverse_map)

print(f"\n" + "-" * 80)
print(f"RESULT: '{result}'")
print("-" * 80)

if result == 'SALE':
    print("\n✓ SUCCESS! Column correctly mapped to SALE")
    print("\nThe fix is working - normalized XBRL columns can now match short aliases")
else:
    print(f"\n✗ FAILED! Expected 'SALE', got '{result}'")
    print("\nThe fix is not working - check if code was reloaded properly")

# Show the normalization steps
print(f"\n" + "=" * 80)
print("NORMALIZATION PROCESS:")
print("=" * 80)
col_lower = test_column.lower()
col_normalized = OrderDataFrame._normalize_xbrl_column_name(col_lower)

print(f"\n1. Original column:")
print(f"   '{test_column}'")
print(f"\n2. Lowercased:")
print(f"   '{col_lower}'")
print(f"\n3. Normalized:")
print(f"   '{col_normalized}'")
print(f"\n4. Length: {len(col_normalized)} chars")
print(f"\n5. Contains 'revenues'? {('revenues' in col_normalized)}")

print("\n" + "=" * 80)
print("TEST COMPLETE")
print("=" * 80)
