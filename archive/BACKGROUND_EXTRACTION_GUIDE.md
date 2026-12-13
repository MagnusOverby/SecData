# Background Extraction Guide

## Quick Start

### Option 1: Simple Double-Click (Recommended for Most Users)

1. **Start extraction:**
   - Double-click `start_extraction.bat`
   - A window will open and begin extraction
   - Minimize the window (don't close it!)
   - Continue working normally

2. **Check progress:**
   - Run `python check_extraction_progress.py` anytime
   - Or open `extraction_log.txt` in a text editor

3. **Resume after interruption:**
   - Just double-click `start_extraction.bat` again
   - It will automatically resume from where it stopped

---

## What the Background Script Does

✅ **Prevents Sleep**: Keeps PC awake during extraction
✅ **Progress Tracking**: Saves progress after each ticker
✅ **Resumable**: Can stop and restart without losing progress
✅ **Logging**: Detailed logs in `extraction_log.txt`
✅ **Error Handling**: Continues even if some tickers fail
✅ **Rate Limiting**: 10-second delay between tickers (respects SEC limits)

---

## Files Created

- **extraction_log.txt** - Detailed log of all activity
- **extraction_progress.csv** - Progress tracking (for resume)
- **Ticker folders** - Data saved as extraction progresses

---

## Monitoring Progress

### Method 1: Check Progress Script
```bash
python check_extraction_progress.py
```

Shows:
- Total completed vs remaining
- Success/error rates
- Recent activity
- Latest errors
- ETA for completion

### Method 2: View Log File
Open `extraction_log.txt` in any text editor to see real-time progress

### Method 3: Check Ticker Folders
Count folders in `D:\code\SEC_Fundamentals\` - each folder = 1 ticker extracted

---

## Expected Timeline

With SEC rate limiting (10 seconds/ticker):
- **100 tickers**: ~17 minutes
- **500 tickers**: ~1.4 hours
- **1000 tickers**: ~2.8 hours
- **2000 tickers**: ~5.6 hours

**Note**: This assumes no errors. Real time may be longer due to:
- Network delays
- SEC rate limiting may vary
- Some tickers may take longer

---

## Preventing Sleep

The script automatically prevents Windows sleep. But to be extra safe:

### Additional Sleep Prevention Options:

**Option A: Windows Power Settings (Recommended)**
1. Search for "Power & sleep settings"
2. Set "Screen" to: Turn off after 30 minutes
3. Set "Sleep" to: Never (while plugged in)
4. Remember to change back when done!

**Option B: Keep Display On**
1. Set "Screen" to: Never
2. Run extraction overnight
3. Screen stays on but computer keeps working

**Option C: Caffeine Utility**
1. Download free app like "Caffeine" or "NoSleep"
2. Enable it before starting extraction
3. Prevents sleep with a simple toggle

---

## Advanced Options

### Option 2: Windows Task Scheduler (Run When PC is Idle)

**Setup:**
1. Open Task Scheduler
2. Create Basic Task
3. Name: "SEC Data Extraction"
4. Trigger: "When I log on" or "Daily at specific time"
5. Action: "Start a program"
6. Program: `C:\ProgramData\Anaconda3\python.exe`
7. Arguments: `extract_all_tickers_background.py`
8. Start in: `D:\code\SEC_Fundamentals`
9. Settings:
   - ✓ Run whether user is logged on or not
   - ✓ Run with highest privileges
   - ✓ If task fails, restart every: 1 hour

**Benefits:**
- Runs automatically
- Can run when you're not logged in
- Can schedule for nights/weekends
- Auto-restarts if interrupted

---

### Option 3: Screen/Tmux Alternative for Windows

**Using PowerShell Background Jobs:**
```powershell
Start-Job -FilePath "D:\code\SEC_Fundamentals\extract_all_tickers_background.py"
```

**Check job status:**
```powershell
Get-Job
Receive-Job -Id 1  # View output
```

---

## Stopping the Extraction

### Safe Stop:
- Close the command window running the extraction
- Progress is automatically saved
- Resume later by running `start_extraction.bat` again

### Force Stop (Emergency):
- Press Ctrl+C in the command window
- Wait for "Progress saved" message
- Or use Task Manager to kill Python process (progress still saved)

---

## Troubleshooting

### Issue: Extraction stops overnight
**Cause**: PC went to sleep despite prevention
**Solution**:
- Change Windows power settings to "Never sleep"
- Use Task Scheduler with "Run whether user is logged in"

### Issue: Too many errors
**Cause**: SEC rate limiting too aggressive
**Solution**:
- Edit `extract_all_tickers_background.py`
- Change `DELAY_BETWEEN_TICKERS = 10` to `15` or `20`

### Issue: Want to pause and resume
**Solution**:
- Just close the window
- Progress is saved after each ticker
- Resume anytime by running `start_extraction.bat`

### Issue: Progress file corrupted
**Solution**:
- Rename `extraction_progress.csv` to `extraction_progress_old.csv`
- Run `start_extraction.bat` - it will start fresh
- Already extracted tickers will be skipped (data exists in folders)

---

## Configuration

Edit `extract_all_tickers_background.py` to customize:

```python
MAX_TICKERS = 2000              # How many tickers to process
DELAY_BETWEEN_TICKERS = 10      # Seconds between tickers
```

---

## Best Practices

✅ **Start Small**: Test with 10-20 tickers first
✅ **Run Overnight**: Start before bed, check in morning
✅ **Monitor First Hour**: Watch for errors in first hour
✅ **Keep PC Plugged In**: Don't run on battery
✅ **Stable Internet**: Use wired connection if possible
✅ **Check Progress**: Run progress checker once a day

---

## After Extraction Completes

1. Check the log file for summary
2. Run consolidation script (if needed)
3. Apply scaling and Q4 fixes
4. Run quality checks against SimFin
5. Clean up temp files

---

## Example Session

```bash
# Day 1 - 6 PM
> start_extraction.bat
[Started extraction... minimize window]

# Day 1 - 10 PM (check progress)
> python check_extraction_progress.py
Completed: 150/2000 (7.5%)
ETA: 4.5 hours

# Day 2 - 8 AM (check progress)
> python check_extraction_progress.py
Completed: 850/2000 (42.5%)
ETA: 2.8 hours

# Day 2 - 12 PM (complete!)
> python check_extraction_progress.py
Completed: 2000/2000 (100%)
SUCCESS!
```

---

## Questions?

- Check `extraction_log.txt` for detailed logs
- Run `check_extraction_progress.py` for current status
- See `EDGAR_LIBRARY_UPGRADE_NOTES.md` for library details
