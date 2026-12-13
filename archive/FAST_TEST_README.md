# Fast Pipeline Test (4 Tickers Only)

## Problem

Running `OrderDataFrame.py` on all ~700 tickers takes ~1 hour. Too slow for testing fixes.

## Solution

`test_pipeline_4tickers.py` - Only processes 4 representative tickers:
- **JPM** (Bank/Financials) - Tests financial sector edge cases
- **XOM** (Energy) - Tests commodity/industrial sector
- **AAPL** (Product/Tech) - Tests standard industrial accounting
- **GOOGL** (Tech) - Tests service/software revenue model

**Expected runtime: 30-60 seconds** ⚡

## Quick Start

**Option 1** - One-click test:
```bash
run_fast_test.bat
```

**Option 2** - Manual:
```bash
# 1. Run fast test pipeline
python test_pipeline_4tickers.py

# 2. Run comparison
python compare_data_quality.py
```

## What It Tests

All recent fixes are included:
- ✅ Max-abs deduplication (no segment double-counting)
- ✅ Disaggregation filter (XBRL tags → "other")
- ✅ YTD-to-quarterly conversion (integrated)
- ✅ Proper NaN handling (NaN ≠ zero)

## Output

Creates `test_output/` directory with:
- `income_statement_test.csv` - 4 tickers × ~20 quarters each
- `balance_sheet_test.csv`
- `cashflow_statement_test.csv`

The comparison script auto-detects and uses test data if available.

## Expected Results

### AAPL (Should Pass)
```
INCOME - SALE:
  2023-09-30  EDGAR:   89.50B  SimFin:   89.50B  Diff:  0.0%  ✓
  2023-06-30  EDGAR:   81.80B  SimFin:   81.80B  Diff:  0.0%  ✓
  Summary: 8/8 exact matches (<1% diff)
```

### XOM (Should Pass)
```
INCOME - SALE:
  2023-09-30  EDGAR:   90.76B  SimFin:   90.75B  Diff:  0.01%  ✓
  Summary: 8/8 exact matches (<1% diff)
```

### GOOGL (Should Pass)
```
INCOME - SALE:
  2023-09-30  EDGAR:   76.69B  SimFin:   76.69B  Diff:  0.0%  ✓
  Summary: 8/8 exact matches (<1% diff)
```

### JPM (Expected to Partially Fail)
```
INCOME - SALE:
  2023-09-30  EDGAR:   missing  SimFin:   39.87B
  ⚠ SALE not found in EDGAR income
```

**Why?** Banks don't report "Revenue" in the standard way - they have:
- Net Interest Income
- Noninterest Income
- Total Revenue = sum of above

This is expected and shows we need the financial sector mapping next.

## Success Criteria

✅ **AAPL, XOM, GOOGL** match SimFin within 1-5%
✅ **NaN% > 5%** (means fillna fix worked)
✅ **No Q3 > Q4 revenue** (means YTD conversion worked)
✅ **Revenue not 2x SimFin** (means max-abs pick worked)

❌ **JPM revenue missing** - Expected! Need financial mapping (next phase)

## Red Flags

If you see these, something is broken:

| Issue | Likely Cause | Check |
|-------|--------------|-------|
| Revenue 2x SimFin | Max-abs didn't work | Line 827-829 in OrderDataFrame.py |
| Q3 > Q4 revenue | YTD conversion skipped | Check _detect_and_convert_ytd output |
| All NaN = 0 | fillna fix didn't apply | Line 714 in OrderDataFrame.py |
| Revenue off by 5-10% | Segment breakdown leaked | Check disaggregation filter |

## After Validation

If test results look good:

1. **Proceed to financial sector mapping** (banks, insurers)
2. **OR run full pipeline** if you need all ~700 tickers:
   ```bash
   python OrderDataFrame.py  # ~1 hour runtime
   ```

## Why This is Faster

| Step | Full Pipeline | Fast Test |
|------|--------------|-----------|
| Tickers | ~700 | 4 |
| YTD conversion | 700× | 4× |
| Column mapping | 700× | 4× |
| Max-abs groupby | 700× | 4× |
| **Total time** | ~60 min | ~30-60 sec |

The fast test validates all the logic without waiting an hour. Once validated, you can run the full pipeline with confidence.

## Files

- `test_pipeline_4tickers.py` - Fast test runner
- `run_fast_test.bat` - One-click launcher
- `compare_data_quality.py` - Auto-detects test vs full data
- `test_output/` - Output directory (created automatically)
