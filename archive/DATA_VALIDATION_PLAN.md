# Data Quality Validation Plan

## Status

Your standardized data files exist from **Dec 15** (before the recent fixes). You need to regenerate them with the new pipeline that includes:

1. ✅ **Max-abs pick** (prevents double-counting of segmented revenue)
2. ✅ **Disaggregation filter** (XBRL/segment columns → "other" before mapping)
3. ✅ **YTD-to-quarterly conversion** (integrated into the pipeline)
4. ✅ **Proper NaN handling** (NaN = "doesn't apply", not zero)

## Step-by-Step Process

### Step 1: Regenerate Standardized Data

Run the pipeline with all fixes:

```bash
python OrderDataFrame.py
```

This will create/overwrite:
- `summary_statement/income_statement.csv`
- `summary_statement/balance_sheet.csv`
- `summary_statement/cashflow_statement.csv`

Expected time: ~5-10 minutes for all tickers

### Step 2: Quick Spot Check

Run a quick validation to ensure the data looks reasonable:

```bash
python quick_spot_check.py
```

This will show:
- Column structure (Compustat field names: SALE, COGS, GP, etc.)
- Sample data for JPM, XOM, AAPL, GOOGL (2020-2023)
- NaN vs zero percentages (NaN should be higher now!)

### Step 3: Full Comparison Against SimFin

Compare our data against SimFin reference:

```bash
python compare_data_quality.py
```

This will show for each ticker and statement:
- Side-by-side values (EDGAR vs SimFin)
- Percentage differences
- Match rates (how many periods are within 1% tolerance)

**OR** run both steps automatically:

```bash
run_pipeline_and_compare.bat
```

## What to Look For

### Expected Outcomes (After Fixes)

| Issue | Before Fixes | After Fixes |
|-------|-------------|-------------|
| **Segmented revenue** | 2-3x too high | ✓ Matches SimFin |
| **XBRL duplicates** | Doubled | ✓ Single value |
| **YTD cumulative** | Q3 shows YTD, Q4 = annual | ✓ All quarterly |
| **Missing fields** | 0.0 everywhere | ✓ NaN for non-applicable |
| **Financial sector** | Wrong mapping | ✓ (Need financial mapping next) |

### Red Flags

❌ **Revenue still 2x SimFin** → Max-abs pick didn't work, check groupby logic
❌ **All NaN = 0.0** → fillna removal didn't work
❌ **Q3 > Q4 revenue** → YTD conversion didn't run
❌ **Banks have COGS = 0** → Need financial sector mapping (next phase)

### Good Signs

✓ Revenue matches SimFin within 1-5%
✓ Quarterly values sum to annual (±2%)
✓ NaN appears for sector-specific fields (NIINT for industrials, COGS for banks)
✓ No obvious duplicates or segment breakdowns

## Comparison Metrics

For each company, the comparison will check:

### Income Statement: Total Revenue (SALE)
- **JPM**: Should be ~$120-130B annually, quarterly ~$30-35B
- **XOM**: Should be $200-300B annually (varies with oil prices)
- **AAPL**: Should be $250-400B annually
- **GOOGL**: Should be $180-280B annually

### Balance Sheet: Total Assets
- **JPM**: Should be $2.5-3.5 trillion (bank)
- **XOM**: Should be $300-400B
- **AAPL**: Should be $300-350B
- **GOOGL**: Should be $300-400B

### Cash Flow: Operating Cash Flow
- **JPM**: May not be reported in standard format (bank!)
- **XOM**: Should be $30-60B annually
- **AAPL**: Should be $90-120B annually
- **GOOGL**: Should be $60-90B annually

## Known Limitations (Current Phase)

1. **Financial sector mapping**: Banks like JPM won't have proper revenue/COGS mapping yet - needs sector-specific map
2. **Preferred dividends**: NI ≠ NI available to common, affects EPS check
3. **Discontinued operations**: Can break PI → NI identity
4. **Foreign currency**: Translation gains/losses in "other" bucket

## Next Steps After Validation

Based on comparison results:

1. **If <5% diff on industrials** → Proceed to financial sector mapping
2. **If >10% diff** → Debug the specific failures (likely double-counting or YTD)
3. **If NaN = 0 everywhere** → fillna fix didn't apply, check _standardize_columns
4. **If banks fail completely** → Expected, need financial mapping next

## Files Created

- `compare_data_quality.py` - Full EDGAR vs SimFin comparison
- `quick_spot_check.py` - Fast sanity check
- `run_pipeline_and_compare.bat` - One-click runner

Run `quick_spot_check.py` first to verify the pipeline ran correctly before doing the full comparison.
