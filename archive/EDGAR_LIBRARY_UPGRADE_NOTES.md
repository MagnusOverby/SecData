# Edgar Library Upgrade Notes

## Library Upgraded
- **Old**: `edgartools` (unknown version)
- **New**: `edgartools` (latest version as of Feb 2026)
- **Upgrade command**: `pip install --upgrade edgartools`

## Key Benefits
✅ **Fixed revenue sign issue** - Revenue now correctly returns positive values
✅ Better XBRL parsing and statement extraction
✅ More reliable data extraction

## Syntax Changes Required

### 1. Getting Filings
**OLD:**
```python
filings_q = c.get_filings(form="10-Q").latest(howFarBack)
filings_k = c.get_filings(form="10-K").latest(howFarBack)
filings = sorted(
    {f.accession_no: f for f in list(filings_q) + list(filings_k)}.values(),
    key=lambda f: f.filing_date
)
```

**NEW:**
```python
filings_q = list(c.get_filings(form="10-Q").latest(howFarBack))
filings_k = list(c.get_filings(form="10-K").latest(howFarBack))
filings = sorted(
    {f.accession_no: f for f in filings_q + filings_k}.values(),
    key=lambda f: f.filing_date
)
```

**Change**: `.latest()` now returns objects that need explicit `list()` conversion

---

### 2. Extracting XBRL Data
**OLD:**
```python
from edgar.xbrl import XBRLS

xb = XBRLS.from_filings([filing])
```

**NEW:**
```python
# Direct method on filing object
xb = filing.xbrl()

# Check if XBRL data exists
if not xb:
    continue  # No XBRL available
```

**Change**: Use `filing.xbrl()` method instead of `XBRLS.from_filings()`

---

### 3. Statement Extraction (Unchanged)
```python
# These work the same way in both versions
is_df = xb.statements.income_statement().to_dataframe()
bs_df = xb.statements.balance_sheet().to_dataframe()
cf_df = xb.statements.cashflow_statement().to_dataframe()
```

---

### 4. Data Structure Changes
**NEW DataFrame Structure:**
- More columns: `concept`, `label`, `standard_concept`, `level`, `abstract`, etc.
- Date columns format: `YYYY-MM-DD` (e.g., "2025-12-31")
- Revenue concept: `us-gaap_RevenueFromContractWithCustomerExcludingAssessedTax`

**Finding Values:**
```python
# Get date columns (where actual values are)
date_cols = [c for c in df.columns if '-' in str(c) and len(str(c)) == 10]
value_col = date_cols[0]  # Most recent period

# Get revenue value
revenue_row = df[df['label'] == 'Revenue'].iloc[0]
revenue_value = revenue_row[value_col]
```

---

## Files Updated

### GetData.py
**Updated functions:**
1. `GetAccountingData_Redux()` - Lines 97-113
   - Convert `.latest()` to list
   - Use `f.xbrl()` instead of `XBRLS.from_filings()`

2. `GetAccountingData()` - Line 173-174
   - Convert `.latest()` to list

3. `GetAccountingDict()` - Lines 44-59
   - Completely refactored to iterate filings
   - Use `filing.xbrl()` for each filing

---

## Testing Results

**Microsoft Revenue Test:**
- Latest 10-Q (2026-01-28): **$158.95B - POSITIVE** ✅
- Previous 10-K (2025-07-30): **$281.72B - POSITIVE** ✅

**Conclusion:** Library upgrade successfully fixed the revenue sign issue!

---

## Migration Strategy

### For New Extractions
✅ Use the updated `GetData.py` - will extract correct data

### For Existing Data
✅ Already fixed with sign-flip script (`fix_revenue_sign_issue.py`)
- Fixed 268 tickers with negative revenue
- Data is ready to use

### When to Re-extract
- When SEC throttling allows (may take days/weeks)
- New library will provide cleaner, more reliable data
- No urgent need - current data is corrected

---

## Quick Reference

```python
# Complete example with new syntax
from edgar import Company, set_identity

set_identity("your.email@example.com")
c = Company("MSFT")

# Get latest filing
filing = c.get_filings(form="10-Q").latest(1)

# Extract XBRL
xbrl = filing.xbrl()
if xbrl:
    is_df = xbrl.statements.income_statement().to_dataframe()

    # Find revenue
    rev_row = is_df[is_df['label'] == 'Revenue'].iloc[0]
    date_col = [c for c in is_df.columns if '-' in str(c)][0]
    revenue = rev_row[date_col]

    print(f"Revenue: ${float(revenue)/1e9:.2f}B")
```

---

## Common Issues & Solutions

### Issue: `'EntityFiling' object is not iterable`
**Solution:** Use `list()` around `.latest()` calls

### Issue: `'list' object has no attribute 'filter'`
**Solution:** Don't use `XBRLS.from_filings([filing])`, use `filing.xbrl()`

### Issue: No XBRL data returned
**Solution:** Check `if xbrl:` before accessing statements

---

## Files to Delete (Test Files)
After confirming everything works, you can safely delete:
- test_edgar_simple.py
- test_msft_reextraction.py
- check_xbrl_tags.py
- test_extraction/ (folder)
