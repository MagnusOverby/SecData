"""
Quick diagnostic to verify that the code fixes are being loaded.
"""
import sys
import importlib

print("=" * 80)
print("DIAGNOSTIC: Checking if fixes are loaded in OrderDataFrame module")
print("=" * 80)

# Force reimport of OrderDataFrame
if 'OrderDataFrame' in sys.modules:
    print("\nOrderDataFrame already imported, forcing reload...")
    importlib.reload(sys.modules['OrderDataFrame'])
else:
    print("\nImporting OrderDataFrame for first time...")

import OrderDataFrame
import inspect

print("\n" + "-" * 80)
print("CHECK 1: _normalize_xbrl_column_name function exists?")
print("-" * 80)

if hasattr(OrderDataFrame, '_normalize_xbrl_column_name'):
    print("✓ _normalize_xbrl_column_name function EXISTS")

    # Test it
    test_col = "google inc. (us-gaap_revenues)"
    result = OrderDataFrame._normalize_xbrl_column_name(test_col)
    print(f"\nTest normalization:")
    print(f"  Input:  '{test_col}'")
    print(f"  Output: '{result}'")

    if result == "revenues":
        print(f"  ✓ CORRECT - normalized to 'revenues'")
    else:
        print(f"  ✗ WRONG - expected 'revenues', got '{result}'")
else:
    print("✗ _normalize_xbrl_column_name function MISSING!")
    print("  The fix was not loaded. Python may be using cached .pyc files.")

print("\n" + "-" * 80)
print("CHECK 2: _detect_and_convert_ytd has 0.70 threshold?")
print("-" * 80)

# Get the source code of the method directly from the class
method_source = inspect.getsource(OrderDataFrame.SECDataAggregator._detect_and_convert_ytd)

if 'ratio > 0.70' in method_source:
    print("✓ Threshold is 0.70 (correct)")
elif 'ratio > 0.5' in method_source:
    print("✗ Threshold is still 0.5 (OLD VERSION - not updated)")
    print("  Python is using cached code!")
elif 'ratio > 0.85' in method_source:
    print("⚠ Threshold is 0.85 (intermediate version)")
else:
    print("⚠ Threshold not found in expected format")

# Show relevant line
for line in method_source.split('\n'):
    if 'ratio >' in line and 'if' in line:
        print(f"\n  Code line: {line.strip()}")
        break

print("\n" + "-" * 80)
print("CHECK 3: fuzzy_map_col calls normalization?")
print("-" * 80)

fuzzy_source = inspect.getsource(OrderDataFrame.fuzzy_map_col)

if '_normalize_xbrl_column_name' in fuzzy_source:
    print("✓ fuzzy_map_col DOES call _normalize_xbrl_column_name")
else:
    print("✗ fuzzy_map_col DOES NOT call _normalize_xbrl_column_name")
    print("  The fix was not loaded!")

print("\n" + "=" * 80)
print("DIAGNOSTIC COMPLETE")
print("=" * 80)
print("\nIf any checks failed, run: clear_cache_and_test.bat")
print("This will clear Python cache and force reimport.")
print("=" * 80)
