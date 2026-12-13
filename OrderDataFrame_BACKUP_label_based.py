import os
import glob
import pandas as pd
from collections import Counter
import numpy as np
import matplotlib.pyplot as plt
import yfinance as yf
# Base directory for CSV files. Override with SEC_FUNDAMENTALS_DIR
BASE_DIR = os.environ.get('SEC_FUNDAMENTALS_DIR',  r"D:\code\SEC_Fundamentals")

def GetDataFromFiles(base_path: str | None = None):
        base_path = base_path or BASE_DIR
        tickers = [name for name in os.listdir(base_path) if os.path.isdir(os.path.join(base_path, name))]
        # Dictionary: {ticker: {'balanceSheet': df, ...}}
        data = {}
    
        # Counters to collect column frequencies
        incomeStatement_columns = Counter()
        balanceSheet_columns = Counter()
        cashflowStatement_columns = Counter()
    
        for ticker in tickers:
            folder = os.path.join(base_path, ticker)
            data[ticker] = {}
            for statement in ["BS", "CF", "IS"]:
                fpath = os.path.join(folder, f"{statement}.csv")
                if os.path.exists(fpath):
                    df = pd.read_csv(fpath)
                    data[ticker][statement] = df
                    # Count column frequencies
                    if statement == "IncomeStatement":
                        incomeStatement_columns.update(df.columns)
                    elif statement == "balanceSheet":
                        balanceSheet_columns.update(df.columns)
                    elif statement == "cashflowStatement":
                        cashflowStatement_columns.update(df.columns)
    
        # Print or save column frequency dicts
        
        return data,[incomeStatement_columns,balanceSheet_columns,cashflowStatement_columns]



def _is_disaggregation_col(col_lower):
    """
    Detect segment/geographic/subsidiary disaggregation columns that would
    cause double-counting if summed with consolidated totals.
    """
    import re
    # 1. Parenthetical XBRL concept tags: "(us-gaap_X)", "(xom_X)", "(msft_X)", etc.
    if re.search(r'\(\w+_\w+\)', col_lower):
        return True
    # 2. "Reconciling amounts" or "reconciling items" — segment reconciliation
    if 'reconciling' in col_lower:
        return True
    # 3. Geographic/segment breakdowns with " - " separator
    #    e.g. "Sales and other operating revenue - United States"
    #    but NOT simple items like "Income (loss) before income taxes"
    if ' - ' in col_lower:
        return True
    # 4. Prefixes indicating subsidiary/segment: "Operating segments", "Reportable segments"
    if col_lower.startswith(('operating segments', 'reportable segments',
                             'corporate and other', 'corporate and financing')):
        return True
    # 5. "Previously reported" or "restatement" — not current period data
    if 'previously reported' in col_lower or 'restatement' in col_lower:
        return True

  
    return False

  

def _normalize_xbrl_column_name(col_lower):
    """
    Normalize SEC XBRL column names by stripping common prefixes.

    Examples:
    - "Google Inc. (us-gaap_Revenues)" → "revenues"
    - "Company Name (us-gaap_CostOfRevenue)" → "cost of revenue"
    - "Google (us-gaap_OperatingIncomeLoss)" → "operating income loss"
    - "us-gaap_NetIncomeLoss" → "net income loss"

    This handles the common pattern where 10-K filings use prefixed XBRL column names
    while 10-Q filings use simpler names.
    """
    import re

    # Pattern 1: "Company Name (us-gaap_FieldName)" → "FieldName"
    # Extract content in parentheses if it starts with us-gaap_
    match = re.search(r'\(us-gaap_([^)]+)\)', col_lower)
    if match:
        field_name = match.group(1)
        # Convert CamelCase to space-separated: "NetIncomeLoss" → "net income loss"
        # Insert space before uppercase letters
        field_name = re.sub(r'([a-z])([A-Z])', r'\1 \2', field_name)
        return field_name.lower()

    # Pattern 2: Just "us-gaap_FieldName" without parentheses
    if 'us-gaap_' in col_lower:
        # Extract everything after us-gaap_
        field_name = col_lower.split('us-gaap_')[-1]
        # Convert CamelCase to space-separated
        field_name = re.sub(r'([a-z])([A-Z])', r'\1 \2', field_name)
        return field_name.lower()

    # No normalization needed
    return col_lower


def fuzzy_map_col(col, reverse_map):

    percent_match = 0.7
    col_lower = col.lower()

    # DIAGNOSTIC: Trace revenue column processing
    is_revenue_col = 'revenue' in col_lower and 'cost' not in col_lower
    if is_revenue_col and 'us-gaap' in col_lower:
        print(f"\n[FUZZY] Processing revenue column:")
        print(f"  Original: '{col}'")
        print(f"  Lowercased: '{col_lower}'")

    # 1. Skip disaggregation columns FIRST (before any matching)
    if _is_disaggregation_col(col_lower):
        return "other"

    # 2. NEW: Handle XBRL-tagged columns: "PREFIX (namespace_Field)"
    #    Match using PREFIX only - prevents segment columns from matching
    #    e.g. "revenues (us-gaap_...)"  → prefix "revenues" → SALE
    #    e.g. "google services (us-gaap_...)" → prefix "google services" → no match → other
    import re
    xbrl_match = re.search(r'^(.+?)\s*\([\w][\w-]*_\w+\)(_\d+)?$', col_lower)
    if xbrl_match:
        prefix = xbrl_match.group(1).strip()
        if prefix in reverse_map:
            return reverse_map[prefix]
        for alias, std_key in reverse_map.items():
            if alias in prefix and (len(prefix) < len(alias) * 1.5
                                    and len(alias) > len(prefix) * 0.5):
                return std_key
        return 'other'

    # 3. Try exact match with normalized XBRL name
    col_normalized = _normalize_xbrl_column_name(col_lower)
    if is_revenue_col and 'us-gaap' in col_lower:
        print(f"  Normalized: '{col_normalized}'")
    if col_normalized != col_lower and col_normalized in reverse_map:
        if is_revenue_col and 'us-gaap' in col_lower:
            print(f"  ✓ Normalized exact match: '{reverse_map[col_normalized]}'")
        return reverse_map[col_normalized]

    # 3b. Try exact match with original lowered name
    if col_lower in reverse_map:
        return reverse_map[col_lower]

    # 3c. Strip accounting qualifiers like (loss), (benefit), (including ...)
    #     and company-specific suffixes like "attributable to CompanyName"
    import re
    col_stripped = re.sub(r'\s*\([^)]*\)\s*', ' ', col_lower).strip()
    col_stripped = re.sub(r'\s+', ' ', col_stripped)
    # Skip NCI lines before stripping "attributable to" suffix
    if 'noncontrolling' not in col_stripped and 'minority' not in col_stripped:
        col_stripped = re.sub(r'\s+attributable to\s+\w+.*$', '', col_stripped)
    if col_stripped != col_lower and col_stripped in reverse_map:
        return reverse_map[col_stripped]

    # 4. Try fuzzy/substring match with BOTH original and normalized names
    for col_to_match in [col_lower, col_normalized]:
        # Track if we're matching against a normalized XBRL column
        is_normalized = (col_to_match == col_normalized and col_normalized != col_lower)

        for alias, std_key in reverse_map.items():
            # Prefix match: alias prefix must cover at least 60% of column name
            # (prevents "sales" matching "sales-based taxes")
            prefix_len = max(10, int(len(alias) * percent_match))
            if col_to_match.startswith(alias[:prefix_len]):
                if len(alias) >= len(col_to_match) * 0.6:
                    return std_key

            # Substring match: alias must appear in col
            # For normalized XBRL columns: just check if alias is in the column
            #   (normalized XBRL names are long/descriptive by design, e.g.
            #   "revenue from contract with customer excluding assessed tax")
            # For original columns: require length constraints to prevent bad matches
            #   (e.g., "total cost of revenue" should not match "revenue" -> SALE)
            if alias in col_to_match:
                if is_normalized:
                    if is_revenue_col and 'us-gaap' in col_lower:
                        print(f"  ✓ Fuzzy match (normalized): alias='{alias}' --> '{std_key}'")
                    return std_key
                elif (len(col_to_match) < len(alias) * 1.5
                      and len(alias) > len(col_to_match) * 0.5):
                    if is_revenue_col and 'us-gaap' in col_lower:
                        print(f"  ✓ Fuzzy match (original): alias='{alias}' --> '{std_key}'")
                    return std_key

    if is_revenue_col and 'us-gaap' in col_lower:
        print(f"  ✗ NO MATCH - returning 'other'")
    return "other"  # if no match we need to return other.
    
def ReverseMap(statementMap):
    reverse_map = {}
    for std_key, aliases in statementMap.items():
        for alias in aliases:
            reverse_map[alias.lower()] = std_key
    
    return reverse_map
        
def IS_Hard_Mapping_legacy():
    INCOME_STATEMENT_HEADER_MAP = {
    "date":["date"],
    "TotalRevenue": [
        "Revenue", 
        "Total revenue", 
        "Net sales", 
        "Total revenues", 
        "Net revenues", 
        "Sales", 
        "Total net sales",
        "Sales and other operating revenue"
    ],
    "CostOfRevenue": [
        "Cost of revenue", 
        "Cost of sales", 
        "Cost of goods sold", 
        "Cost of products sold",
        "Cost of sales, exclusive of depreciation and amortization",
        "Total operating expenses"
    ],
    "GrossProfit": [
        "Gross profit", 
        "Gross margin", 
        "Gross profit, total"
    ],
    "OperatingIncome": [
        "Operating income", 
        "Income from operations", 
        "Operating profit", 
        "Operating earnings", 
        "Income before interest and taxes", 
        "Earnings from operations"
    ],
    "NetIncome": [
        "Net income", 
        "Net earnings", 
        "Net income attributable to shareholders", 
        "Net income attributable to common stockholders", 
        "Net earnings attributable to common shareholders", 
        "Net profit"
    ],
    "EBIT": [
        "Earnings before interest and taxes", 
        "EBIT", 
        "Income before interest and income taxes"
    ],
    "EBITDA": [
        "EBITDA", 
        "Earnings before interest, taxes, depreciation and amortization"
    ],
    "InterestExpense": [
        "Interest expense", 
        "Interest and debt expense", 
        "Interest expense, net", 
        "Interest and other financial charges"
    ],
    "InterestIncome": [
        "Interest income", 
        "Interest and dividend income"
    ],
    "ResearchAndDevelopment": [
        "Research and development", 
        "R&D expense", 
        "Research, development and engineering", 
        "Research and development expense"
    ],
    "SGA": [
        "Selling, general and administrative", 
        "General and administrative", 
        "Selling and administrative expense", 
        "Sales and marketing", 
        "Marketing, general and administrative", 
        "General, administrative and other"
    ],
    "IncomeTaxExpense": [
        "Income tax expense", 
        "Provision for income taxes", 
        "Income tax provision", 
        "Provision for taxes on income", 
        "Taxes on income"
    ],
    "EPSBasic": [
        "Earnings per share—basic", 
        "Basic earnings per share", 
        "Net income per share—basic", 
        "Basic (in dollars per share)"
    ],
    "EPSDiluted": [
        "Earnings per share—diluted", 
        "Diluted earnings per share", 
        "Net income per share—diluted", 
        "Diluted (in dollars per share)"
    ],
    "SharesOutstandingBasic": [
        "Weighted average shares outstanding—basic", 
        "Basic (in shares)", 
        "Weighted-average basic shares outstanding (in shares)"
    ],
    "SharesOutstandingDiluted": [
        "Weighted average shares outstanding—diluted", 
        "Diluted (in shares)", 
        "Weighted-average diluted shares outstanding (in shares)"
    ],
    "DepreciationAmortization": [
            "Depreciation and amortization",
            "Depreciation, depletion and amortization",
            "Depreciation",
            "Amortization of intangible assets"
        ],
        "NonRecurringItems": [
            "Restructuring charges",
            "Asset impairment charges",
            "Gain (loss) on disposal of assets",
            "Other income (expense), net"
        ],
        "TaxBenefit": [
            "Income tax benefit",
            "Benefit from income taxes"
        ],
        "MinorityInterest": [
            "Net income attributable to noncontrolling interests",
            "Minority interest in net income"
        ],
        # Handle negative values properly
        "TaxExpenseCredit": [  # More comprehensive than just expense
            "Income tax expense",
            "Provision for income taxes",
            "Provision for (benefit from) income taxes",
            "Income tax provision",
            "Income tax benefit",
            "Benefit from income taxes"
        ]
    # Add more as you need for your KPIs
}
    return INCOME_STATEMENT_HEADER_MAP

#COMPUSTAT
def IS_Hard_Mapping():

    INCOME_STATEMENT_HEADER_MAP = {

        # --------------------------
        # Revenue (SALE)
        # --------------------------
        "SALE": [
            "Revenue",
            "Revenues",
            "Total revenue",
            "Total revenues",
            "Net sales",
            "Total net sales",
            "Net revenues",
            "Sales",
            "Sales and other operating revenue",
            "operating revenue"
            
        ],

        # --------------------------
        # Cost of Goods Sold (COGS)
        # --------------------------
        "COGS": [
            "Cost of revenue",
            "Cost of revenues",
            "Cost of sales",
            "Cost of goods sold",
            "Cost of goods and services sold",
            "Cost of products sold",
            "Cost of sales, exclusive of depreciation and amortization",
            "Total cost of revenue",
        ],

        # --------------------------
        # Gross Profit (GP)
        # --------------------------
        "GP": [
            "Gross profit",
            "Gross profit, total",
            "Gross margin",
        ],

        # --------------------------
        # Research & Development (XRD)
        # --------------------------
        "XRD": [
            "Research and development",
            "Research and development expense",
            "R&D expense",
            "Research, development and engineering",
            "Product development"
        ],

        # --------------------------
        # SG&A (XSGA)
        # Compustat aggregates S&M, G&A, Ops support, etc.
        # --------------------------
        "XSGA": [
            "Selling, general and administrative",
            "Selling, general and administrative expense",
            "General and administrative",
            "General and administrative expense",
            "Sales and marketing",
            "Marketing and sales",
            "Selling and marketing",
            "Selling and administrative expense",
            "Marketing, general and administrative",
            "General, administrative and other",
            "Operations and support",
            "Other operating expenses"
        ],

        # --------------------------
        # Total Operating Expenses
        # (used for reconciliation only)
        # --------------------------
        "OPEX_TOTAL": [
            "Operating expenses",
            "Total operating expenses",
            "Total operating expense",
            "Total costs and expenses"
        ],

        # --------------------------
        # Operating Income After Depreciation (OIADP)
        # --------------------------
        "OIADP": [
            "Operating income",
            "Income from operations",
            "Operating profit",
            "Operating earnings",
            "Loss from operations",
            "Income (loss) from operations"
        ],

        # --------------------------
        # Depreciation & Amortization (DP)
        # --------------------------
        "DP": [
            "Depreciation and amortization",
            "Depreciation, depletion and amortization",
            "Depreciation",
            "Amortization of intangible assets"
        ],

        # --------------------------
        # Interest Expense (XINT)
        # --------------------------
        "XINT": [
            "Interest expense",
            "Interest expense, net",
            "Interest and debt expense",
            "Interest and other financial charges"
        ],

        # --------------------------
        # Interest Income (INTINC)
        # --------------------------
        "INTINC": [
            "Interest income",
            "Interest and dividend income",
            "Investment income"
        ],

        # --------------------------
        # Non-Operating Income/Expense (NOPI)
        # --------------------------
        "NOPI": [
            "Other income/(expense), net",
            "Other income (expense), net",
            "Non-operating income (expense)",
            "Non-Operating Income (Expense)",
            "Other, net",
            "Other income and (expense)",
            "Total other income (expense)",
            "Total other income/(expense), net",
            "Other income, net",
        ],

        # --------------------------
        # Pretax Income (PI)
        # --------------------------
        "PI": [
            "Income before provision for income taxes",
            "Income before income taxes",
            "Income (loss) before income taxes",
            "Loss before income taxes",
            "Earnings before income taxes"
        ],

        # --------------------------
        # Income Taxes (TXT)
        # --------------------------
        "TXT": [
            "Provision for income taxes",
            "Provision for (benefit from) income taxes",
            "Income tax expense",
            "Income tax benefit",
            "Income tax provision",
            "Benefit from income taxes",
            "Taxes on income",
            "Income taxes",
            "Total income taxes",
            "Income taxes expense (benefit)"
        ],

        # --------------------------
        # Net Income (NI)
        # --------------------------
        "NI": [
            "Net income",
            "Net earnings",
            "Net profit",
            "Net income (loss)",
            "Net loss","Net income attributable to XXXXX"
        ],

        # --------------------------
        # EPS Basic (EPSPX)
        # --------------------------
        "EPSPX": [
            "Earnings per share—basic",
            "Basic earnings per share",
            "Net income per share—basic",
            "Basic (in dollars per share)",
            "Net income (loss) per share attributable to Class A and Class B common stockholders, basic (in USD per share)"
        ],

        # --------------------------
        # EPS Diluted (EPSFX)
        # --------------------------
        "EPSFX": [
            "Earnings per share—diluted",
            "Diluted earnings per share",
            "Net income per share—diluted",
            "Diluted (in dollars per share)",
            "Net income (loss) per share attributable to Class A and Class B common stockholders, diluted (in USD per share)"
        ],

        # --------------------------
        # Shares Basic (CSHO proxy)
        # --------------------------
        "CSHO_BASIC": [
            "Weighted average shares outstanding—basic",
            "Weighted average shares outstanding - basic",
            "Basic (in shares)",
            "Weighted-average shares used in computing net income (loss) per share attributable to Class A and Class B common stockholders, basic (in shares)"
        ],

        # --------------------------
        # Shares Diluted
        # --------------------------
        "CSHO_DILUTED": [
            "Weighted average shares outstanding—diluted",
            "Weighted average shares outstanding - diluted",
            "Diluted (in shares)",
            "Weighted-average shares used in computing net income (loss) per share attributable to Class A and Class B common stockholders, diluted (in shares)"
        ],

    }

    return INCOME_STATEMENT_HEADER_MAP

def BS_Hard_Mapping():
    balance_sheet_mapping = {
    # General Name      # Possible SEC/XBRL/column names (hard mapping)
    "date":["date"],
    "CashAndCashEquivalents": [
        "Cash and cash equivalents", "Cash and Cash Equivalents",
        "Cash", "Cash equivalents"
    ],
    "ShortTermInvestments": [
        "Short-term investments", "Short Term Investments", "Marketable securities, current"
    ],
    "AccountsReceivable": [
        "Accounts receivable, net", "Accounts Receivable", "Receivables, net"
    ],
    "Inventory": [
        "Inventories", "Inventory", "Total inventories"
    ],
    "PrepaidExpenses": [
        "Prepaid expenses", "Prepaid Expenses and Other Current Assets", "Prepaid expenses and other assets"
    ],
    "OtherCurrentAssets": [
        "Other current assets", "Other Current Assets"
    ],
    "TotalCurrentAssets": [
        "Total current assets", "Current Assets"
    ],
    "PropertyPlantEquipmentNet": [
        "Property, plant and equipment, net", "Property, plant and equipment—net",
        "Property and equipment, net", "Property and Equipment, net"
    ],
    "Goodwill": [
        "Goodwill"
    ],
    "IntangibleAssetsNet": [
        "Intangible assets, net", "Intangible Assets, net"
    ],
    "OtherNoncurrentAssets": [
        "Other noncurrent assets", "Other Noncurrent Assets", "Other assets"
    ],
    "TotalAssets": [
        "Total assets", "Assets"
    ],
    "AccountsPayable": [
        "Accounts payable", "Accounts Payable", "Payables"
    ],
    "AccruedExpenses": [
        "Accrued expenses", "Accrued Expenses and Other Current Liabilities", "Accrued liabilities"
    ],
    "ShortTermDebt": [
        "Short-term debt", "Short Term Debt", "Current portion of long-term debt"
    ],
    "OtherCurrentLiabilities": [
        "Other current liabilities", "Other Current Liabilities"
    ],
    "TotalCurrentLiabilities": [
        "Total current liabilities", "Current Liabilities"
    ],
    "LongTermDebt": [
        "Long-term debt", "Long Term Debt", "Long-term borrowings"
    ],
    "DeferredIncomeTaxes": [
        "Deferred income taxes", "Deferred Income Taxes", "Deferred tax liabilities"
    ],
    "OtherNoncurrentLiabilities": [
        "Other noncurrent liabilities", "Other Noncurrent Liabilities"
    ],
    "TotalLiabilities": [
        "Total liabilities", "Liabilities"
    ],
    "CommonStock": [
        "Common stock", "Common Stock", "Common shares"
    ],
    "AdditionalPaidInCapital": [
        "Additional paid-in capital", "Paid-in capital"
    ],
    "RetainedEarnings": [
        "Retained earnings", "Retained Earnings"
    ],
    "AccumulatedOtherComprehensiveIncome": [
        "Accumulated other comprehensive income (loss)", "Accumulated Other Comprehensive Income (Loss)"
    ],
    "TreasuryStock": [
        "Treasury stock", "Treasury Stock"
    ],
    "TotalEquity": [
        "Total stockholders’ equity", "Total shareholders’ equity", "Stockholders’ equity", "Shareholders’ equity", "Total equity"
    ],
    "TotalLiabilitiesAndEquity": [
        "Total liabilities and stockholders’ equity", "Total liabilities and shareholders’ equity", "Total liabilities and equity"
    ],
    "LongTermInvestments": [
            "Long-term investments",
            "Investments in equity method investees",
            "Available-for-sale securities, noncurrent"
        ],
        "DeferredTaxAssetsNoncurrent": [
            "Deferred tax assets, noncurrent",
            "Deferred income tax assets"
        ],
        "NoncontrollingInterest": [
            "Noncontrolling interests",
            "Minority interest"
        ],
        "PreferredStock": [
            "Preferred stock",
            "Preferred shares"
        ],
        "ShareBasedCompensation": [
            "Share-based compensation",
            "Stock compensation"
        ]
    
    }
    return balance_sheet_mapping

def CS_Hard_Mapping():
    cashflow_statement_mapping = {
    "date":["date"],
    "NetCashProvidedByOperatingActivities": [
        "Net cash provided by operating activities",
        "Net cash used in operating activities",
        "Net cash provided by (used in) operating activities",
        "Net cash from operating activities",
        "Cash generated by operating activities","Net cash from operations",
        
    ],
    "NetCashProvidedByInvestingActivities": [
        "Net cash provided by investing activities",
        "Net cash used in investing activities",
        "Net cash provided by (used in) investing activities",
        "Net cash from investing activities",
        "Net cash used in investing",
        "Cash generated by investing activities",
        "Cash generated by/(used in) investing activities",
        "Cash used in investing activities",
        "Net cash from (used in) investing"
    ],
    "NetCashProvidedByFinancingActivities": [
        "Net cash provided by financing activities",
        "Net cash used in financing activities",
        "Net cash provided by (used in) financing activities",
        "Net cash from financing activities",
        "Net cash used in financing",
        "Cash generated by financing activities",
        "Cash generated by/(used in) financing activities",
        "Cash (used in)/generated by financing activities",
        "Cash used in financing activities",
        "Net cash from (used in) financing"
    ],
    "DepreciationAmortization": [
        "Depreciation and amortization",
        "Depreciation", "Amortization",
        "Depreciation, amortization, and other",
        "Depreciation, amortization, and other noncash items",
        "Depreciation and depletion",
        "Depreciation, depletion and amortization"
    ],
    "StockBasedCompensation": [
        "Stock-based compensation", "Share-based compensation"
    ],
    "DeferredIncomeTaxes": [
        "Deferred income taxes", "Deferred tax (benefit) provision", "Deferred tax expense"
    ],
    "ChangeInAccountsReceivable": [
        "Accounts receivable", "Change in accounts receivable", "Decrease (increase) in accounts receivable"
    ],
    "ChangeInInventory": [
        "Inventories", "Change in inventories", "Decrease (increase) in inventories"
    ],
    "ChangeInAccountsPayable": [
        "Accounts payable", "Change in accounts payable", "Increase (decrease) in accounts payable"
    ],
    "ChangeInAccruedExpenses": [
        "Accrued expenses", "Change in accrued expenses", "Increase (decrease) in accrued expenses"
    ],
    "CapitalExpenditures": [
        "Purchases of property and equipment",
        "Capital expenditures", "Additions to property, plant and equipment",
        "Payments for acquisition of property, plant and equipment",
        "Payment for acquisition of property, plant and equipment",
        "Additions to property and equipment"
    ],
    "ProceedsFromIssuanceOfDebt": [
        "Proceeds from issuance of long-term debt", "Proceeds from issuance of debt"
    ],
    "RepaymentsOfDebt": [
        "Repayments of long-term debt", "Repayment of debt", "Payments of long-term debt"
    ],
    "ProceedsFromIssuanceOfStock": [
        "Proceeds from issuance of common stock", "Proceeds from issuance of stock"
    ],
    "RepurchaseOfStock": [
        "Repurchase of common stock", "Repurchase of stock", "Purchase of treasury stock"
    ],
    "DividendsPaid": [
        "Dividends paid", "Dividends paid to shareholders", "Dividends paid to stockholders"
    ],
    "EffectOfExchangeRateChangesOnCash": [
        "Effect of exchange rate changes on cash and cash equivalents",
        "Effect of exchange rates on cash", "Effect of exchange rate changes on cash"
    ],
    "NetIncreaseDecreaseInCash": [
        "Net increase (decrease) in cash and cash equivalents",
        "Net increase in cash and cash equivalents",
        "Net decrease in cash and cash equivalents"
    ],
    "CashAndCashEquivalentsAtBeginningOfPeriod": [
        "Cash and cash equivalents at beginning of period", "Cash and cash equivalents, beginning of period"
    ],
    "CashAndCashEquivalentsAtEndOfPeriod": [
        "Cash and cash equivalents at end of period", "Cash and cash equivalents, end of period"
    ]
    }
    return cashflow_statement_mapping

# YTD-to-quarterly conversion patterns
SKIP_PATTERNS = [
    'per share', 'pershare', 'earningspershare', 'earnings per share',
    'weightedaverage', 'weighted average', 'shares outstanding',
    'sharesoutstanding', 'diluted (in', 'basic (in',
    'dividends per share', 'dividend per share', 'dividends declared per',
    'cash dividends declared per',
    '(in dollars per share)', '(in shares)', '(usd per share)',
    '(in us$ per share)',
]

META_COLS = {'filing_date', 'accession_no', 'form', 'ticker', 'date', 'unnamed: 0'}


def load_from_duckdb(db_path, statement_type, tickers=None):
    """
    Load raw filing data from DuckDB and pivot to the same wide format
    that _read_filing + CSV scanning produces.

    Returns dict: {ticker: DataFrame} where each DataFrame has:
        - index = filing_date (datetime)
        - columns = 'form' + one column per line-item label
        - values  = financial values for the latest period per filing

    Parameters:
        db_path:        path to sec_fundamentals.duckdb
        statement_type: 'IS', 'BS', or 'CF'
        tickers:        list of tickers (None = all)
    """
    import duckdb
    con = duckdb.connect(db_path, read_only=True)

    # Build query — filter non-dimensional, non-abstract rows
    ticker_filter = ""
    if tickers:
        quoted = ", ".join(f"'{t}'" for t in tickers)
        ticker_filter = f"AND ticker IN ({quoted})"

    query = f"""
        SELECT ticker, filing_date, form, label, concept, period_date, value
        FROM raw_filings
        WHERE statement_type = '{statement_type}'
          AND dimension = 'false'
          AND (abstract = 'false' OR abstract IS NULL)
          {ticker_filter}
        ORDER BY ticker, filing_date, label
    """
    raw = con.sql(query).df()
    con.close()

    if raw.empty:
        return {}

    result = {}
    for ticker, tdf in raw.groupby("ticker"):
        rows = []
        for (fdate, form), filing_df in tdf.groupby(["filing_date", "form"]):
            # Pick only the latest period_date per filing (same as _read_filing)
            latest_period = filing_df["period_date"].max()
            latest = filing_df[filing_df["period_date"] == latest_period].copy()

            # Build unique column names: append concept for duplicate labels
            labels = latest["label"].astype(str).str.strip()
            if "concept" in latest.columns:
                concepts = latest["concept"].astype(str).str.strip()
                dup = labels.duplicated(keep=False)
                labels = labels.copy()
                labels.loc[dup] = labels.loc[dup] + " (" + concepts.loc[dup] + ")"

            # Handle any remaining duplicates with numeric suffix
            seen = {}
            unique_cols = []
            for c in labels:
                if c in seen:
                    seen[c] += 1
                    unique_cols.append(f"{c}_{seen[c]}")
                else:
                    seen[c] = 1
                    unique_cols.append(c)

            values = latest["value"].values
            wide = pd.DataFrame([values], columns=unique_cols)
            wide["filing_date"] = fdate
            wide["form"] = form
            rows.append(wide)

        if not rows:
            continue

        df = (pd.concat(rows, ignore_index=True)
                .assign(filing_date=lambda d: pd.to_datetime(d["filing_date"], errors="coerce"))
                .set_index("filing_date"))
        df = df[~df.index.duplicated(keep="last")]
        result[ticker] = df

    return result


class SECDataAggregator:
    def __init__(self, base_path, mappings, db_path=None):
        self.base_path = base_path
        self.mappings = mappings
        self.db_path = db_path  # path to sec_fundamentals.duckdb (None = use CSVs)
        self.balance_sheets = None
        self.income_statements = None
        self.cash_flow_statements = None
        self.sector_mapping = None
        self._load_sector_mapping()
        
    
    def _load_sector_mapping(self):
        
        df = pd.read_csv(self.base_path+"\\sector_map.csv")
        df = df.set_index("ticker")
        df = df["sector"]
        self.sector_mapping = df.to_dict()
        
        
    
    def _standardize_columns(self, df, mapping):

        df = df.iloc[:,:].copy()
        reverse_map = ReverseMap(mapping)
        all_col = list([x.lower() for x in df.columns])
        if all_col[0] =="unnamed: 0":
            all_col[0] = "date"
        df.columns =all_col

        # DIAGNOSTIC: Show revenue columns before mapping
        revenue_cols_before = [c for c in df.columns if 'revenue' in c.lower()]
        if revenue_cols_before and len(revenue_cols_before) > 0:
            print(f"\n[DIAGNOSTIC] Found {len(revenue_cols_before)} revenue columns BEFORE mapping:")
            for rc in revenue_cols_before[:3]:
                print(f"  - '{rc}'")

        #=========== SET EVERYTHING TO NUMBERS ================ #
        df.iloc[:,:] = df.iloc[:,:].apply(lambda col: pd.to_numeric(col, errors='coerce'))
        # Keep NaN values - they represent "field doesn't apply" not "zero"
        # Important for sector-specific fields (e.g., NIINT for financials, COGS for industrials)
        #========================================================#

        new_cols = [fuzzy_map_col(col, reverse_map).lower() for col in df.columns]

        # DIAGNOSTIC: Check what revenue columns mapped to
        if revenue_cols_before:
            print(f"[DIAGNOSTIC] Revenue column mapping results:")
            for i, orig_col in enumerate(df.columns):
                if 'revenue' in orig_col.lower():
                    mapped_to = new_cols[i]
                    print(f"  '{orig_col}' --> '{mapped_to}'")

        adj_cols = list(new_cols)
        df.columns = adj_cols

        return df
    
    def standardize_date_column(self, df):
        """Standardize date formats commonly found in SEC filings"""
        if 'date' in df.columns:
            
            df['date'] = pd.to_datetime(df['date'], errors='coerce')
        return df
    
    
    def clean_numeric_data(self, df):
        """Clean numeric columns to handle SEC formatting quirks"""
        
        cols = df.shape[1]
        
        
        
        for i in range(0,cols):
            
            
            col = df.columns[i]
            
            if col not in ('date', 'ticker', 'filing_date', 'form'):
                # Remove parentheses and convert to negative
                temp = df.iloc[:,i].astype(str).str.replace(r'\((.*?)\)', r'-\1', regex=True)
                # Remove commas and dollar signs
                temp = temp.str.replace(',', '').str.replace('$', '').str.replace('—', '0')
                # Convert to numeric
                df[df.columns[i]] = pd.to_numeric(temp, errors='coerce')
        return df
    
    
    def detect_and_apply_scale(self, df, ticker):
        """Detect if numbers are in thousands/millions and normalize to actual values"""
        # DISABLED: XBRL data from SEC filings is already in actual dollars
        # The metadata specifies the scale, but we're extracting the actual values
        # Applying heuristic scaling causes 1,000,000x errors
        # TODO: If needed, extract and use the actual scale from XBRL metadata
        return df
    
    
    
    def get_sector_from_ticker(self,ticker):
        try:
            return self.sector_mapping[ticker]
        except:
            return "N/A"

    def _is_skip_column(self, col_name):
        """Return True if column is per-share, share count, or metadata."""
        cl = col_name.lower().strip()
        if cl in META_COLS:
            return True
        return any(pat in cl for pat in SKIP_PATTERNS)

    def _get_flow_columns(self, df):
        """Identify numeric flow columns that need YTD conversion."""
        flow_cols = []
        for col in df.columns:
            if self._is_skip_column(col):
                continue
            # Must be numeric (or convertible to numeric)
            vals = pd.to_numeric(df[col], errors='coerce')
            if vals.notna().sum() > 0:
                flow_cols.append(col)
        return flow_cols

    def _deduplicate_filings(self, df):
        """Remove duplicate rows from the same filing.

        Some tickers were extracted with older code that produced multiple rows
        per filing (one per date column in the XBRL). We keep the row with
        the most non-NaN numeric values for each (filing_date, accession_no) pair.
        """
        if 'accession_no' not in df.columns:
            # Fall back to filing_date only
            key = ['filing_date']
        else:
            key = ['filing_date', 'accession_no']

        # Count non-NaN numeric values per row
        numeric_cols = df.select_dtypes(include='number').columns
        df['_nnz'] = df[numeric_cols].notna().sum(axis=1)

        # Keep row with most data per filing
        df = df.sort_values('_nnz', ascending=False).drop_duplicates(subset=key, keep='first')
        df = df.drop(columns='_nnz').sort_values('filing_date').reset_index(drop=True)
        return df

    def _detect_and_convert_ytd(self, df, statement_type):
        """
        Detect and convert YTD-to-quarterly on a standardized statement DataFrame.
        Only applies to income and cashflow statements.

        This method now works AFTER column mapping, so it uses standardized
        column names (e.g., 'sale', 'oancf') instead of raw column names.

        Returns (converted_df, was_converted_bool).
        """
        # Skip YTD conversion for balance sheet (stock data, not flow)
        if statement_type == 'balance':
            return df, False

        if df is None or df.empty or 'form' not in df.columns:
            return df, False

        df = df.copy()

        # Note: filing_date is the index (already datetime from earlier processing)

        # Choose indicator column based on statement type (standardized names)
        if statement_type == 'income':
            indicator_col = 'sale'  # Revenue is always mapped to 'sale'
        elif statement_type == 'cashflow':
            # Try multiple columns in order of preference
            for col in ['oancf', 'ncf', 'netcashprovidedbyoperatingactivities']:
                if col in df.columns:
                    indicator_col = col
                    break
            else:
                indicator_col = None
        else:
            indicator_col = None

        # If indicator column doesn't exist, can't detect YTD
        if indicator_col is None or indicator_col not in df.columns:
            return df, False

        # Get all flow columns (exclude metadata and per-share)
        flow_cols = []
        for col in df.columns:
            if self._is_skip_column(col):
                continue
            # Must be numeric
            vals = pd.to_numeric(df[col], errors='coerce')
            if vals.notna().sum() > 0:
                flow_cols.append(col)

        if not flow_cols:
            return df, False

        # Identify 10-K and 10-Q rows
        form_clean = df['form'].astype(str).str.strip().str.upper()
        is_10k = form_clean.isin(['10-K'])
        is_10q = form_clean.str.startswith('10-Q')

        k_indices = df.index[is_10k].tolist()
        if not k_indices:
            return df, False

        converted = df.copy()
        fy_converted = 0

        for ki, k_idx in enumerate(k_indices):
            # Find previous 10-K index
            prev_k_idx = k_indices[ki - 1] if ki > 0 else None

            # Find 10-Q filings between previous 10-K and current 10-K
            if prev_k_idx is not None:
                fy_q_mask = (df.index > prev_k_idx) & (df.index < k_idx) & is_10q
            else:
                fy_q_mask = (df.index < k_idx) & is_10q

            q_indices = df.index[fy_q_mask].tolist()

            if not q_indices:
                continue

            # Get indicator values from standardized column
            annual_val = pd.to_numeric(df.loc[k_idx, indicator_col], errors='coerce')
            last_q_val = pd.to_numeric(df.loc[q_indices[-1], indicator_col], errors='coerce')

            # Must have valid values
            if pd.isna(annual_val) or pd.isna(last_q_val) or annual_val == 0:
                continue

            # Sanity check: annual should be >= last quarter for YTD
            if abs(annual_val) < abs(last_q_val):
                continue

            # Calculate ratio
            ratio = abs(last_q_val) / abs(annual_val)

            # If ratio > 0.50, quarterly 10-Q values are likely cumulative YTD.
            #   YTD reporters: Q3_ytd/annual ≈ 0.60–0.75 (3 of 4 quarters)
            # If ratio <= 0.50, quarterly 10-Q values are already standalone quarterly.
            #   Quarterly reporters: last_Q/annual ≈ 0.20–0.35 (1 of 4 quarters)
            # The gap between 0.35 and 0.60 makes 0.50 a safe dividing line.
            if ratio > 0.50:
                # YTD reporter: difference backwards to convert 10-Q rows to quarterly,
                # and convert the 10-K row to Q4 = annual − Q3_ytd.
                all_fy = sorted(q_indices + [k_idx])
                for i in range(len(all_fy) - 1, 0, -1):
                    curr_idx = all_fy[i]
                    prev_idx = all_fy[i - 1]
                    for col in flow_cols:
                        curr_val = pd.to_numeric(df.loc[curr_idx, col], errors='coerce')
                        prev_val = pd.to_numeric(df.loc[prev_idx, col], errors='coerce')
                        if pd.notna(curr_val) and pd.notna(prev_val):
                            converted.loc[curr_idx, col] = curr_val - prev_val

                fy_converted += 1

            elif len(q_indices) >= 3:
                # Quarterly reporter: 10-Q values are already standalone.
                # Compute Q4 = annual − Q1 − Q2 − Q3 for the 10-K row.
                for col in flow_cols:
                    annual_col_val = pd.to_numeric(df.loc[k_idx, col], errors='coerce')
                    if pd.isna(annual_col_val):
                        continue
                    q_vals = [pd.to_numeric(df.loc[qi, col], errors='coerce')
                              for qi in q_indices]
                    if all(pd.notna(v) for v in q_vals):
                        converted.loc[k_idx, col] = annual_col_val - sum(q_vals)

                fy_converted += 1

        was_converted = fy_converted > 0
        return converted, was_converted

    def _read_filing(self, fpath):
        """
        Read one raw tall statement CSV (rows=line items, cols=period dates)
        and pivot to a single wide row (cols=labels, value=most recent period).
        This is the logic that used to live in GetData._pivot_statement.
        """
        raw_df = pd.read_csv(fpath)

        date_cols = [c for c in raw_df.columns
                     if isinstance(c, str) and len(c) == 10 and c[4] == '-' and c[7] == '-']
        if not date_cols or 'label' not in raw_df.columns:
            return None

        latest_col = max(date_cols)   # current quarter for 10-Q, current FY for 10-K

        # ── Row-level filters to prevent double-counting ───────────────────────
        # 1. Drop abstract header rows (section titles, no values).
        if 'abstract' in raw_df.columns:
            raw_df = raw_df[raw_df['abstract'].astype(str).str.lower() != 'true']

        # 2. Drop ALL dimensional rows — this single flag covers every sub-item type:
        #    - Geographic breakdowns  (dimension=True, is_breakdown=True)
        #    - Product/service splits (dimension=True, is_breakdown=False)  ← AAPL
        #    - Segment breakdowns     (dimension=True, is_breakdown=True)
        #    Only non-dimensional consolidated line items remain, which are safe to SUM.
        if 'dimension' in raw_df.columns:
            raw_df = raw_df[raw_df['dimension'].astype(str).str.lower() != 'true']

        if raw_df.empty:
            return None

        # ── Build unique column names: append concept for duplicate labels ─────
        labels = raw_df['label'].astype(str).str.strip()
        if 'concept' in raw_df.columns:
            concepts = raw_df['concept'].astype(str).str.strip()
            dup = labels.duplicated(keep=False)
            labels = labels.copy()
            labels[dup] = labels[dup] + " (" + concepts[dup] + ")"

        seen = {}
        unique_cols = []
        for c in labels:
            if c in seen:
                seen[c] += 1
                unique_cols.append(f"{c}_{seen[c]}")
            else:
                seen[c] = 1
                unique_cols.append(c)

        values = pd.to_numeric(raw_df[latest_col], errors='coerce').values
        return pd.DataFrame([values], columns=unique_cols)

    def _load_tickers_from_csv(self, stmt_tag, tickers):
        """Load raw wide DataFrames from per-filing CSVs. Returns {ticker: df}."""
        result = {}
        for ticker in tickers:
            folder = os.path.join(self.base_path, ticker)
            files  = sorted(glob.glob(os.path.join(folder, f"{stmt_tag}_*.csv")))

            if not files:
                continue

            rows = []
            for fpath in files:
                parts = os.path.basename(fpath).replace('.csv', '').split('_', 2)
                if len(parts) < 3:
                    continue
                filing_date = parts[1]
                form        = parts[2]

                wide = self._read_filing(fpath)
                if wide is None or wide.empty:
                    continue
                wide['filing_date'] = filing_date
                wide['form']        = form
                rows.append(wide)

            if not rows:
                continue

            df = (pd.concat(rows, ignore_index=True)
                    .assign(filing_date=lambda d: pd.to_datetime(d['filing_date'], errors='coerce'))
                    .set_index('filing_date'))
            df = df[~df.index.duplicated(keep='last')]
            result[ticker] = df
        return result

    def load_and_standardize(self, statement: str, tickers=None):
        """
        Loads and remaps all tickers for the specified statement type.
        statement: 'income', 'balance', or 'cashflow'
        Returns the combined standardized DataFrame with a 'ticker' column.

        Data source: DuckDB (if self.db_path is set) or per-filing CSVs (fallback).
        """
        stmt_tag = {"income": "IS", "balance": "BS", "cashflow": "CF"}[statement]
        mapping  = self.mappings[statement]

        if tickers is None:
            tickers = [name for name in os.listdir(self.base_path)
                       if os.path.isdir(os.path.join(self.base_path, name))]

        # ── Load raw wide DataFrames: DuckDB or CSV ────────────────────────
        if self.db_path and os.path.exists(self.db_path):
            ticker_dfs = load_from_duckdb(self.db_path, stmt_tag, tickers)
        else:
            ticker_dfs = self._load_tickers_from_csv(stmt_tag, tickers)

        data = []
        for ticker, df in ticker_dfs.items():

            # Separate form metadata from financial columns
            metadata_df  = df[['form']].copy()
            df_financial = df.drop(columns=['form']).copy()

            df_financial = self.clean_numeric_data(df_financial)

            # Standardize column names (mapping)
            df_t = self._standardize_columns(df_financial, mapping)

            # Expense fields are additive components (S&M + G&A = XSGA).
            # Summary/total fields are alternative labels for the same value (max-pick).
            _SUM_FIELDS = {'xsga', 'xrd', 'dp', 'capx', 'sbc', 'txt', 'xint'}

            def combine_dupes(g):
                if len(g) == 1:
                    return g.iloc[0]
                if g.name in _SUM_FIELDS:
                    # Sum genuine cost/expense components (e.g. S&M + G&A → XSGA)
                    return g.sum(min_count=1)
                # Max-abs pick for summary totals (revenue, income, etc.)
                best_idx = g.abs().sum(axis=1).argmax()
                combined = g.iloc[best_idx].copy()
                for i in range(len(g)):
                    if i != best_idx:
                        combined = combined.fillna(g.iloc[i])
                return combined

            # Aggregate duplicate mapped columns (sum for expenses, pick for totals)
            df_t = df_t.T.groupby(level=0).apply(combine_dupes).T

            # Recombine with form metadata for YTD conversion
            df_combined = pd.concat([metadata_df, df_t], axis=1)

            # Convert YTD to quarterly AFTER column mapping
            df_combined, _ = self._detect_and_convert_ytd(df_combined, statement)

            # Keep form in output — useful downstream for distinguishing 10-K vs 10-Q
            df_final = df_combined

            # Calculated fallbacks for Compustat identities
            if 'gp' not in df_final.columns and 'sale' in df_final.columns and 'cogs' in df_final.columns:
                df_final['gp'] = df_final['sale'] - df_final['cogs']
            if 'oibdp' not in df_final.columns and 'oiadp' in df_final.columns and 'dp' in df_final.columns:
                df_final['oibdp'] = df_final['oiadp'] + df_final['dp']

            df_final = df_final.reset_index()
            df_final['ticker'] = ticker
            df_final = self.detect_and_apply_scale(df_final, ticker)
            df_final = self.standardize_date_column(df_final)
            df_final["sector"] = self.get_sector_from_ticker(ticker)
            data.append(df_final)
        if data:
            result = pd.concat(data, ignore_index=True,axis=0,join="outer")
        else:
            result = pd.DataFrame()
        
        # Save result to appropriate attribute
        if statement == 'income':
            self.income_statements = result
        elif statement == 'balance':
            self.balance_sheets = result
        elif statement == 'cashflow':
            self.cash_flow_statements = result
        
        return result

    def get_income_statement(self):
            return self.income_statements
        
  
def validate_compustat_identities(df, ticker=None, tol=0.01):
    """
    Check Compustat accounting identities on mapped IS data.
    tol: relative tolerance (default 1%). Uses NaN where columns are missing.
    Returns a dict of {identity_name: pass_rate}.
    """
    label = f"[{ticker}] " if ticker else ""
    results = {}

    def _col(name):
        """Return column if exists, else Series of NaN (meaning concept doesn't apply)."""
        return df[name] if name in df.columns else pd.Series(np.nan, index=df.index)

    def _check(name, lhs, rhs):
        # Skip rows where either side is NaN (concept doesn't apply) or both are zero
        valid = lhs.notna() & rhs.notna() & ((lhs != 0) | (rhs != 0))
        if valid.sum() == 0:
            print(f"  {label}{name}: NO DATA")
            results[name] = None
            return
        diff = (lhs - rhs).abs()
        denom = rhs.abs().clip(lower=1)
        ok = (diff / denom < tol) | ~valid
        rate = ok.mean()
        n_fail = (~ok).sum()
        results[name] = rate
        status = "PASS" if rate > 0.90 else "FAIL"
        print(f"  {label}{name}: {status} ({rate:.1%}, {n_fail} mismatches)")
        if n_fail > 0 and n_fail <= 3:
            for idx in df.index[~ok][:3]:
                print(f"    row {idx}: LHS={lhs.loc[idx]:.0f}  RHS={rhs.loc[idx]:.0f}")

    print(f"\n{label}Compustat Identity Checks ({len(df)} rows):")

    # 1) SALE - COGS = GP
    _check("SALE-COGS=GP",
           _col('sale') - _col('cogs'),
           _col('gp'))

    # 2) GP - XSGA - XRD = OIADP
    _check("GP-XSGA-XRD=OIADP",
           _col('gp') - _col('xsga') - _col('xrd'),
           _col('oiadp'))

    # 3) OIADP + DP = OIBDP
    _check("OIADP+DP=OIBDP",
           _col('oiadp') + _col('dp'),
           _col('oibdp'))

    # 4) OIADP + NOPI = PI
    _check("OIADP+NOPI=PI",
           _col('oiadp') + _col('nopi'),
           _col('pi'))

    # 5) PI - TXT = NI
    _check("PI-TXT=NI",
           _col('pi') - _col('txt'),
           _col('ni'))

    # 6) NI / CSHO_BASIC ~ EPSPX
    if 'epspx' in df.columns and 'csho_basic' in df.columns and 'ni' in df.columns:
        shares = _col('csho_basic')
        valid = shares.abs() > 0
        calc_eps = pd.Series(0.0, index=df.index)
        calc_eps[valid] = _col('ni')[valid] / shares[valid]
        _check("NI/CSHO~EPSPX", calc_eps, _col('epspx'))
    else:
        print(f"  {label}NI/CSHO~EPSPX: SKIPPED (missing columns)")

    return results



if __name__=="__main__":
     
    #data, col_freq = GetDataFromFiles(BASE_DIR)
    base_path = BASE_DIR
    
    
    mappings = {
        'income': IS_Hard_Mapping(),
        'balance': BS_Hard_Mapping(),
        'cashflow': CS_Hard_Mapping() }

    aggregator = SECDataAggregator(base_path, mappings)
    df_income = aggregator.load_and_standardize('income',tickers=['AAPL', 'GOOGL', 'XOM', 'JPM'])
    df_balance = aggregator.load_and_standardize("balance",tickers=['AAPL', 'GOOGL', 'XOM', 'JPM'])
    df_cash = aggregator.load_and_standardize("cashflow",tickers=['AAPL', 'GOOGL', 'XOM', 'JPM'])

    path = os.path.join(base_path, "summary_statement")
    #==================== PRINT THE DATA FRAMES TO CSV FILES =====================#
    df_income.to_csv(os.path.join(path, "income_statement.csv"))
    df_balance.to_csv(os.path.join(path, "balance_sheet.csv"))
    df_cash.to_csv(os.path.join(path, "cashflow_statement.csv"))
