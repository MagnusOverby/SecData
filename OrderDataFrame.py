import io
import os
import contextlib
import glob
import pandas as pd
from collections import Counter
import numpy as np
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
    """
    Balance Sheet: label text -> field (FALLBACK for concepts not in BS_Concept_Map).
    Keys use the same Compustat names as BS_Concept_Map so both paths land in
    one column.
    """
    balance_sheet_mapping = {
    "date": ["date"],
    "CHE": [
        "Cash and cash equivalents", "Cash and Cash Equivalents",
        "Cash", "Cash equivalents"
    ],
    "IVST": [
        "Short-term investments", "Short Term Investments", "Marketable securities, current"
    ],
    "RECT": [
        "Accounts receivable, net", "Accounts Receivable", "Receivables, net"
    ],
    "INVT": [
        "Inventories", "Inventory", "Total inventories"
    ],
    "ACO": [
        "Prepaid expenses", "Prepaid Expenses and Other Current Assets", "Prepaid expenses and other assets",
        "Other current assets", "Other Current Assets"
    ],
    "ACT": [
        "Total current assets", "Current Assets"
    ],
    "PPENT": [
        "Property, plant and equipment, net", "Property, plant and equipment—net",
        "Property and equipment, net", "Property and Equipment, net"
    ],
    "GDWL": [
        "Goodwill"
    ],
    "INTAN": [
        "Intangible assets, net", "Intangible Assets, net"
    ],
    "AO": [
        "Other noncurrent assets", "Other Noncurrent Assets", "Other assets"
    ],
    "AT": [
        "Total assets", "Assets"
    ],
    "AP": [
        "Accounts payable", "Accounts Payable", "Payables"
    ],
    "LCO": [
        "Accrued expenses", "Accrued Expenses and Other Current Liabilities", "Accrued liabilities",
        "Other current liabilities", "Other Current Liabilities"
    ],
    "DLC": [
        "Short-term debt", "Short Term Debt", "Current portion of long-term debt"
    ],
    "LCT": [
        "Total current liabilities", "Current Liabilities"
    ],
    "DLTT": [
        "Long-term debt", "Long Term Debt", "Long-term borrowings"
    ],
    "TXDB": [
        "Deferred income taxes", "Deferred Income Taxes", "Deferred tax liabilities"
    ],
    "LO": [
        "Other noncurrent liabilities", "Other Noncurrent Liabilities"
    ],
    "LT": [
        "Total liabilities", "Liabilities"
    ],
    "CSTK": [
        "Common stock", "Common Stock", "Common shares"
    ],
    "CAPS": [
        "Additional paid-in capital", "Paid-in capital"
    ],
    "RE": [
        "Retained earnings", "Retained Earnings"
    ],
    "AOCI": [
        "Accumulated other comprehensive income (loss)", "Accumulated Other Comprehensive Income (Loss)"
    ],
    "TSTK": [
        "Treasury stock", "Treasury Stock"
    ],
    "SEQ": [
        "Total stockholders’ equity", "Total shareholders’ equity", "Stockholders’ equity", "Shareholders’ equity"
    ],
    "TEQ": [
        "Total equity"
    ],
    "LSEQ": [
        "Total liabilities and stockholders’ equity", "Total liabilities and shareholders’ equity", "Total liabilities and equity"
    ],
    "IVAEQ": [
        "Long-term investments",
        "Investments in equity method investees",
        "Available-for-sale securities, noncurrent"
    ],
    "TXDBA": [
        "Deferred tax assets, noncurrent",
        "Deferred income tax assets"
    ],
    "MIB": [
        "Noncontrolling interests",
        "Minority interest"
    ],
    "PSTK": [
        "Preferred stock",
        "Preferred shares"
    ],
    # Not a balance sheet field: keep these labels from matching anything else.
    "other": [
        "Share-based compensation",
        "Stock compensation"
    ],
    }
    return balance_sheet_mapping

def CS_Hard_Mapping():
    """
    Cash Flow: label text -> field (FALLBACK for concepts not in CS_Concept_Map).
    Keys use the same Compustat names as CS_Concept_Map.
    """
    cashflow_statement_mapping = {
    "date": ["date"],
    "OANCF": [
        "Net cash provided by operating activities",
        "Net cash used in operating activities",
        "Net cash provided by (used in) operating activities",
        "Net cash from operating activities",
        "Cash generated by operating activities", "Net cash from operations",
    ],
    "IVNCF": [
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
    "FINCF": [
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
    "DPC": [
        "Depreciation and amortization",
        "Depreciation", "Amortization",
        "Depreciation, amortization, and other",
        "Depreciation, amortization, and other noncash items",
        "Depreciation and depletion",
        "Depreciation, depletion and amortization"
    ],
    "STKCO": [
        "Stock-based compensation", "Share-based compensation"
    ],
    "TXDC": [
        "Deferred income taxes", "Deferred tax (benefit) provision", "Deferred tax expense"
    ],
    "RECCH": [
        "Accounts receivable", "Change in accounts receivable", "Decrease (increase) in accounts receivable"
    ],
    "INVCH": [
        "Inventories", "Change in inventories", "Decrease (increase) in inventories"
    ],
    "APALCH": [
        "Accounts payable", "Change in accounts payable", "Increase (decrease) in accounts payable",
        "Accrued expenses", "Change in accrued expenses", "Increase (decrease) in accrued expenses"
    ],
    "CAPX": [
        "Purchases of property and equipment",
        "Capital expenditures", "Additions to property, plant and equipment",
        "Payments for acquisition of property, plant and equipment",
        "Payment for acquisition of property, plant and equipment",
        "Additions to property and equipment"
    ],
    "DLTIS": [
        "Proceeds from issuance of long-term debt", "Proceeds from issuance of debt"
    ],
    "DLTR": [
        "Repayments of long-term debt", "Repayment of debt", "Payments of long-term debt"
    ],
    "SSTK": [
        "Proceeds from issuance of common stock", "Proceeds from issuance of stock"
    ],
    "PRSTKC": [
        "Repurchase of common stock", "Repurchase of stock", "Purchase of treasury stock"
    ],
    "DV": [
        "Dividends paid", "Dividends paid to shareholders", "Dividends paid to stockholders"
    ],
    "EXRE": [
        "Effect of exchange rate changes on cash and cash equivalents",
        "Effect of exchange rates on cash", "Effect of exchange rate changes on cash"
    ],
    "CHECH": [
        "Net increase (decrease) in cash and cash equivalents",
        "Net increase in cash and cash equivalents",
        "Net decrease in cash and cash equivalents"
    ],
    "CHE_BEG": [
        "Cash and cash equivalents at beginning of period", "Cash and cash equivalents, beginning of period"
    ],
    "CHE_END": [
        "Cash and cash equivalents at end of period", "Cash and cash equivalents, end of period"
    ]
    }
    return cashflow_statement_mapping

# ============================================================================
# CONCEPT-TAG MAPPING: us-gaap XBRL concept → standardized field name
# These map directly from the SEC XBRL taxonomy concept tags, which are
# consistent across all companies and industries. This is the PRIMARY mapping
# path; label-based fuzzy matching is only used as a FALLBACK.
# ============================================================================

def IS_Concept_Map():
    """Income Statement: XBRL concept tag → standardized field."""
    return {
        # --- Revenue (SALE) ---
        'us-gaap_Revenues': 'SALE',
        'us-gaap_RevenueFromContractWithCustomerExcludingAssessedTax': 'SALE',
        'us-gaap_RevenueFromContractWithCustomerIncludingAssessedTax': 'SALE',
        'us-gaap_SalesRevenueNet': 'SALE',
        'us-gaap_SalesRevenueGoodsNet': 'SALE',
        'us-gaap_SalesRevenueServicesNet': 'SALE',
        # Bank/financial revenue
        'us-gaap_InterestIncomeExpenseNet': 'NIINT',           # Net interest income (banks)
        'us-gaap_InterestAndDividendIncomeOperating': 'IDIT',  # Interest & dividend income
        'us-gaap_InterestExpense': 'XINT',
        'us-gaap_InterestExpenseNonoperating': 'XINT',
        'us-gaap_InterestExpenseOperating': 'XINT',
        # Insurance revenue
        'us-gaap_PremiumsEarnedNet': 'PIDOM',                  # Premiums earned
        'us-gaap_PremiumsEarnedNetPropertyAndCasualty': 'PIDOM',

        # --- Cost of Goods Sold (COGS) ---
        'us-gaap_CostOfGoodsAndServicesSold': 'COGS',
        'us-gaap_CostOfGoodsSold': 'COGS',
        'us-gaap_CostOfRevenue': 'COGS',
        'us-gaap_CostOfServices': 'COGS',

        # --- Gross Profit (GP) ---
        'us-gaap_GrossProfit': 'GP',

        # --- R&D (XRD) ---
        'us-gaap_ResearchAndDevelopmentExpense': 'XRD',

        # --- SG&A (XSGA) ---
        'us-gaap_SellingGeneralAndAdministrativeExpense': 'XSGA',
        'us-gaap_GeneralAndAdministrativeExpense': 'XSGA',
        'us-gaap_SellingAndMarketingExpense': 'XSGA',
        'us-gaap_LaborAndRelatedExpense': 'XSGA',

        # --- Total Operating Expenses ---
        'us-gaap_OperatingExpenses': 'OPEX_TOTAL',
        'us-gaap_CostsAndExpenses': 'OPEX_TOTAL',

        # --- Operating Income (OIADP) ---
        'us-gaap_OperatingIncomeLoss': 'OIADP',

        # --- Depreciation & Amortization on IS (DP) ---
        'us-gaap_DepreciationAndAmortization': 'DP',
        'us-gaap_DepreciationDepletionAndAmortization': 'DP',
        'us-gaap_AmortizationOfIntangibleAssets': 'DP',

        # --- Non-operating Income (NOPI) ---
        'us-gaap_NonoperatingIncomeExpense': 'NOPI',
        'us-gaap_OtherNonoperatingIncomeExpense': 'NOPI',
        'us-gaap_OtherNonoperatingIncome': 'NOPI',
        'us-gaap_OtherNonoperatingExpense': 'NOPI',
        'us-gaap_InterestIncomeExpenseNonoperatingNet': 'NOPI',

        # --- Interest Income (INTINC) ---
        'us-gaap_InvestmentIncomeInterest': 'INTINC',
        'us-gaap_InvestmentIncomeNet': 'INTINC',

        # --- Pretax Income (PI) ---
        'us-gaap_IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest': 'PI',
        'us-gaap_IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments': 'PI',

        # --- Income Taxes (TXT) ---
        'us-gaap_IncomeTaxExpenseBenefit': 'TXT',

        # --- Net Income (NI) ---
        'us-gaap_NetIncomeLoss': 'NI',
        'us-gaap_ProfitLoss': 'NI_TOTAL',  # includes NCI
        'us-gaap_NetIncomeLossAvailableToCommonStockholdersBasic': 'NI_COMMON',
        'us-gaap_NetIncomeLossAttributableToNoncontrollingInterest': 'NCI',

        # --- EPS ---
        'us-gaap_EarningsPerShareBasic': 'EPSPX',
        'us-gaap_EarningsPerShareDiluted': 'EPSFX',
        'us-gaap_EarningsPerShareBasicAndDiluted': 'EPSPX',
        'us-gaap_IncomeLossFromContinuingOperationsPerBasicShare': 'EPSPX',
        'us-gaap_IncomeLossFromContinuingOperationsPerDilutedShare': 'EPSFX',

        # --- Shares Outstanding ---
        'us-gaap_WeightedAverageNumberOfSharesOutstandingBasic': 'CSHO_BASIC',
        'us-gaap_WeightedAverageNumberOfDilutedSharesOutstanding': 'CSHO_DILUTED',
        'us-gaap_WeightedAverageNumberOfShareOutstandingBasicAndDiluted': 'CSHO_BASIC',

        # --- Other common items ---
        'us-gaap_IncomeLossFromEquityMethodInvestments': 'ESUB',  # Equity method earnings
        'us-gaap_IncomeLossFromContinuingOperations': 'IBC',      # Income before extraordinary
        'us-gaap_RestructuringCharges': 'RCP',                    # Restructuring charges
        'us-gaap_GoodwillImpairmentLoss': 'GDWLIP',              # Goodwill impairment
        'us-gaap_AssetImpairmentCharges': 'WDP',                  # Asset impairment
        'us-gaap_GainsLossesOnExtinguishmentOfDebt': 'other',     # Debt extinguishment
        'us-gaap_GainLossOnSaleOfBusiness': 'other',
        'us-gaap_ForeignCurrencyTransactionGainLossBeforeTax': 'other',
        'us-gaap_GainLossOnInvestments': 'other',

        # Insurance-specific
        'us-gaap_PolicyholderBenefitsAndClaimsIncurredNet': 'XINS',  # Insurance claims
        'us-gaap_ProvisionForLoanLeaseAndOtherLosses': 'PCL',        # Provision for credit losses (banks)

        # Dividends per share (informational, not P&L flow)
        'us-gaap_CommonStockDividendsPerShareDeclared': 'DVPSX_F',
        'us-gaap_CommonStockDividendsPerShareCashPaid': 'DVPSX_C',
    }


def BS_Concept_Map():
    """Balance Sheet: XBRL concept tag → standardized field."""
    return {
        # --- Assets ---
        'us-gaap_CashAndCashEquivalentsAtCarryingValue': 'CHE',
        'us-gaap_ShortTermInvestments': 'IVST',
        'us-gaap_MarketableSecuritiesCurrent': 'IVST',
        'us-gaap_AccountsReceivableNetCurrent': 'RECT',
        'us-gaap_ReceivablesNetCurrent': 'RECT',
        'us-gaap_InventoryNet': 'INVT',
        'us-gaap_PrepaidExpenseAndOtherAssetsCurrent': 'ACO',
        'us-gaap_PrepaidExpenseCurrent': 'ACO',
        'us-gaap_OtherAssetsCurrent': 'ACO',
        'us-gaap_AssetsCurrent': 'ACT',
        'us-gaap_PropertyPlantAndEquipmentNet': 'PPENT',
        'us-gaap_PropertyPlantAndEquipmentAndFinanceLeaseRightOfUseAssetAfterAccumulatedDepreciationAndAmortization': 'PPENT',
        'us-gaap_PropertyPlantAndEquipmentGross': 'PPEGT',
        'us-gaap_AccumulatedDepreciationDepletionAndAmortizationPropertyPlantAndEquipment': 'DPACT',
        'us-gaap_Goodwill': 'GDWL',
        'us-gaap_IntangibleAssetsNetExcludingGoodwill': 'INTAN',
        'us-gaap_FiniteLivedIntangibleAssetsNet': 'INTAN',
        'us-gaap_OtherAssetsNoncurrent': 'AO',
        'us-gaap_OperatingLeaseRightOfUseAsset': 'ROUA',
        'us-gaap_DeferredIncomeTaxAssetsNet': 'TXDBA',
        'us-gaap_DeferredTaxAssetsNetNoncurrent': 'TXDBA',
        'us-gaap_DeferredTaxAssetsNetCurrent': 'TXDBA',
        'us-gaap_Assets': 'AT',
        'us-gaap_LongTermInvestments': 'IVAEQ',
        'us-gaap_EquityMethodInvestments': 'IVAEQ',

        # --- Liabilities ---
        'us-gaap_AccountsPayableCurrent': 'AP',
        'us-gaap_AccountsPayableAndAccruedLiabilitiesCurrent': 'AP',
        'us-gaap_AccruedLiabilitiesCurrent': 'LCO',
        'us-gaap_OtherLiabilitiesCurrent': 'LCO',
        'us-gaap_EmployeeRelatedLiabilitiesCurrent': 'LCO',
        'us-gaap_ContractWithCustomerLiabilityCurrent': 'DRC',
        'us-gaap_DeferredRevenueCurrent': 'DRC',
        'us-gaap_LongTermDebtCurrent': 'DLC',
        'us-gaap_DebtCurrent': 'DLC',
        'us-gaap_LongTermDebtAndCapitalLeaseObligationsCurrent': 'DLC',
        'us-gaap_ShortTermBorrowings': 'DLC',
        'us-gaap_AccruedIncomeTaxesCurrent': 'TXP',
        'us-gaap_TaxesPayableCurrent': 'TXP',
        'us-gaap_LiabilitiesCurrent': 'LCT',
        'us-gaap_LongTermDebtNoncurrent': 'DLTT',
        'us-gaap_LongTermDebt': 'DLTT',
        'us-gaap_LongTermDebtAndCapitalLeaseObligations': 'DLTT',
        'us-gaap_DeferredIncomeTaxLiabilitiesNet': 'TXDB',
        'us-gaap_DeferredTaxLiabilitiesNoncurrent': 'TXDB',
        'us-gaap_OtherLiabilitiesNoncurrent': 'LO',
        'us-gaap_OperatingLeaseLiabilityNoncurrent': 'LORL',
        'us-gaap_OperatingLeaseLiabilityCurrent': 'LORLC',
        'us-gaap_Liabilities': 'LT',
        'us-gaap_LiabilitiesNoncurrent': 'LNCA',
        'us-gaap_ContractWithCustomerLiabilityNoncurrent': 'DRNC',
        'us-gaap_DeferredRevenueNoncurrent': 'DRNC',

        # --- Equity ---
        'us-gaap_CommonStockValue': 'CSTK',
        'us-gaap_PreferredStockValue': 'PSTK',
        'us-gaap_AdditionalPaidInCapital': 'CAPS',
        'us-gaap_AdditionalPaidInCapitalCommonStock': 'CAPS',
        'us-gaap_RetainedEarningsAccumulatedDeficit': 'RE',
        'us-gaap_AccumulatedOtherComprehensiveIncomeLossNetOfTax': 'AOCI',
        'us-gaap_TreasuryStockValue': 'TSTK',
        'us-gaap_TreasuryStockCommonValue': 'TSTK',
        'us-gaap_StockholdersEquity': 'SEQ',
        'us-gaap_StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest': 'TEQ',
        'us-gaap_MinorityInterest': 'MIB',
        'us-gaap_LiabilitiesAndStockholdersEquity': 'LSEQ',

        # Mezzanine (temporary) equity: between liabilities and equity, needed for LT + equity = AT
        'us-gaap_TemporaryEquityCarryingAmountIncludingPortionAttributableToNoncontrollingInterests': 'TEMPEQ',
        'us-gaap_TemporaryEquityCarryingAmountAttributableToParent': 'TEMPEQ',
        'us-gaap_TemporaryEquityCarryingAmount': 'TEMPEQ',
        'us-gaap_RedeemableNoncontrollingInterestEquityCarryingAmount': 'RNCI',
        'us-gaap_RedeemableNoncontrollingInterestEquityCommonCarryingAmount': 'RNCI',
        'us-gaap_RedeemableNoncontrollingInterestEquityPreferredCarryingAmount': 'RNCI',
        'us-gaap_RedeemableNoncontrollingInterestEquityOtherCarryingAmount': 'RNCI',
        'us-gaap_RedeemableNoncontrollingInterestEquityFairValue': 'RNCI',

        # Share counts
        'us-gaap_CommonStockSharesOutstanding': 'CSHO',
        'us-gaap_CommonStockSharesIssued': 'CSHI',
        'us-gaap_CommonStockSharesAuthorized': 'CSHA',
        'us-gaap_CommonStockParOrStatedValuePerShare': 'CPAR',

        # Restricted cash
        'us-gaap_RestrictedCashAndCashEquivalentsAtCarryingValue': 'RCHEQ',

        # Bank-specific assets
        'us-gaap_LoansAndLeasesReceivableNetReportedAmount': 'LOANS',
        'us-gaap_DepositsTotal': 'DPTB',
    }


def CS_Concept_Map():
    """Cash Flow Statement: XBRL concept tag → standardized field."""
    return {
        # --- Operating Activities ---
        'us-gaap_NetCashProvidedByUsedInOperatingActivities': 'OANCF',
        'us-gaap_NetCashProvidedByUsedInOperatingActivitiesContinuingOperations': 'OANCF',

        # --- Investing Activities ---
        'us-gaap_NetCashProvidedByUsedInInvestingActivities': 'IVNCF',
        'us-gaap_NetCashProvidedByUsedInInvestingActivitiesContinuingOperations': 'IVNCF',

        # --- Financing Activities ---
        'us-gaap_NetCashProvidedByUsedInFinancingActivities': 'FINCF',
        'us-gaap_NetCashProvidedByUsedInFinancingActivitiesContinuingOperations': 'FINCF',

        # --- Depreciation & Amortization (in CF) ---
        'us-gaap_DepreciationDepletionAndAmortization': 'DPC',
        'us-gaap_DepreciationAndAmortization': 'DPC',
        'us-gaap_Depreciation': 'DPC',

        # --- CapEx ---
        'us-gaap_PaymentsToAcquirePropertyPlantAndEquipment': 'CAPX',

        # --- Operating items ---
        'us-gaap_ShareBasedCompensation': 'STKCO',
        'us-gaap_DeferredIncomeTaxExpenseBenefit': 'TXDC',
        'us-gaap_DeferredIncomeTaxesAndTaxCredits': 'TXDC',
        'us-gaap_ProfitLoss': 'NI_CF',
        'us-gaap_NetIncomeLoss': 'NI_CF',

        # --- Working capital changes ---
        'us-gaap_IncreaseDecreaseInAccountsReceivable': 'RECCH',
        'us-gaap_IncreaseDecreaseInInventories': 'INVCH',
        'us-gaap_IncreaseDecreaseInAccountsPayable': 'APALCH',
        'us-gaap_IncreaseDecreaseInAccountsPayableAndAccruedLiabilities': 'APALCH',
        'us-gaap_IncreaseDecreaseInAccruedLiabilities': 'APALCH',
        'us-gaap_IncreaseDecreaseInOtherOperatingCapitalNet': 'WCAPCH',
        'us-gaap_IncreaseDecreaseInPrepaidDeferredExpenseAndOtherAssets': 'AOLOCH',
        'us-gaap_IncreaseDecreaseInOtherOperatingAssets': 'AOLOCH',
        'us-gaap_IncreaseDecreaseInOtherOperatingLiabilities': 'AOLOCH',
        'us-gaap_IncreaseDecreaseInAccruedIncomeTaxesPayable': 'TXACH',
        'us-gaap_IncreaseDecreaseInContractWithCustomerLiability': 'DRCH',
        'us-gaap_IncreaseDecreaseInDeferredRevenue': 'DRCH',

        # --- Investing items ---
        'us-gaap_PaymentsToAcquireBusinessesNetOfCashAcquired': 'AQC',
        'us-gaap_ProceedsFromDivestitureOfBusinesses': 'SPPE',
        'us-gaap_ProceedsFromDivestitureOfBusinessesNetOfCashDivested': 'SPPE',
        'us-gaap_ProceedsFromSaleOfPropertyPlantAndEquipment': 'SPPE',
        'us-gaap_ProceedsFromSaleOfProductiveAssets': 'SPPE',
        'us-gaap_PaymentsToAcquireInvestments': 'IVACO',
        'us-gaap_PaymentsToAcquireAvailableForSaleSecuritiesDebt': 'IVACO',
        'us-gaap_PaymentsToAcquireMarketableSecurities': 'IVACO',
        'us-gaap_PaymentsToAcquireIntangibleAssets': 'IVACO',
        'us-gaap_PaymentsToAcquireEquityMethodInvestments': 'IVACO',

        # --- Financing items ---
        'us-gaap_ProceedsFromIssuanceOfLongTermDebt': 'DLTIS',
        'us-gaap_RepaymentsOfLongTermDebt': 'DLTR',
        'us-gaap_ProceedsFromIssuanceOfCommonStock': 'SSTK',
        'us-gaap_ProceedsFromStockOptionsExercised': 'SSTK',
        'us-gaap_PaymentsForRepurchaseOfCommonStock': 'PRSTKC',
        'us-gaap_PaymentsOfDividendsCommonStock': 'DV',
        'us-gaap_PaymentsOfDividends': 'DV',
        'us-gaap_PaymentsRelatedToTaxWithholdingForShareBasedCompensation': 'other',

        # --- FX / Cash reconciliation ---
        'us-gaap_EffectOfExchangeRateOnCashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents': 'EXRE',
        'us-gaap_EffectOfExchangeRateOnCashAndCashEquivalents': 'EXRE',
        'us-gaap_CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalentsPeriodIncreaseDecreaseIncludingExchangeRateEffect': 'CHECH',
        'us-gaap_CashAndCashEquivalentsPeriodIncreaseDecrease': 'CHECH',
        'us-gaap_CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents': 'CHE_END',
        'us-gaap_CashAndCashEquivalentsAtCarryingValue': 'CHE_END',

        # --- Non-cash items in operating section ---
        'us-gaap_GoodwillImpairmentLoss': 'GDWLIP_CF',
        'us-gaap_AssetImpairmentCharges': 'WDP_CF',
        'us-gaap_GainsLossesOnExtinguishmentOfDebt': 'other',
        'us-gaap_AmortizationOfFinancingCosts': 'other',
        'us-gaap_AmortizationOfFinancingCostsAndDiscounts': 'other',
        'us-gaap_GainLossOnSaleOfPropertyPlantEquipment': 'other',
        'us-gaap_GainLossOnSaleOfBusiness': 'other',
        'us-gaap_GainLossOnDispositionOfAssets1': 'other',
        'us-gaap_ProvisionForDoubtfulAccounts': 'other',
        'us-gaap_OtherNoncashIncomeExpense': 'other',
        'us-gaap_OtherOperatingActivitiesCashFlowStatement': 'other',
        'us-gaap_IncomeLossFromEquityMethodInvestments': 'other',
        'us-gaap_PaymentsForProceedsFromOtherInvestingActivities': 'other',
        'us-gaap_ProceedsFromPaymentsForOtherFinancingActivities': 'other',
        'us-gaap_ProceedsFromRepaymentsOfShortTermDebt': 'other',
        'us-gaap_ProceedsFromLinesOfCredit': 'other',
        'us-gaap_RepaymentsOfLinesOfCredit': 'other',
        'us-gaap_PaymentsOfDebtIssuanceCosts': 'other',
        'us-gaap_PaymentsOfFinancingCosts': 'other',
        'us-gaap_PaymentsToMinorityShareholders': 'other',
        'us-gaap_ExcessTaxBenefitFromShareBasedCompensationFinancingActivities': 'other',
        'us-gaap_ExcessTaxBenefitFromShareBasedCompensationOperatingActivities': 'other',
        'us-gaap_IncreaseDecreaseInRestrictedCash': 'other',

        # Supplemental disclosures
        'us-gaap_InterestPaidNet': 'INTPD',
        'us-gaap_InterestPaid': 'INTPD',
        'us-gaap_IncomeTaxesPaidNet': 'TXPD',
        'us-gaap_IncomeTaxesPaid': 'TXPD',
        'us-gaap_CapitalExpendituresIncurredButNotYetPaid': 'other',
    }


# ============================================================================
# PIPELINE CONSTANTS
# ============================================================================

# Expense fields built from additive components (S&M + G&A = XSGA). Rows mapped
# to these are summed after duplicates and parent totals are removed. Every
# other field is one reported number: when several rows map to it, one is
# picked (concept-map order first, then the largest absolute value).
SUM_FIELDS = {'xsga', 'xrd', 'dp', 'capx', 'txt', 'xint'}

# IS/CF fields that are levels, not flows: never YTD-differenced.
# EPS and dividends per share ARE reported YTD in 10-Qs (AAPL DPS 2.65, 5.30,
# 8.35, 11.40) and are differenced like flows.
NON_FLOW_FIELDS = {'csho_basic', 'csho_diluted', 'che_beg', 'che_end'}

# Per-share amounts: YTD-differenced like flows, but not across a stock split.
PER_SHARE_FIELDS = ['epspx', 'epsfx', 'dvpsx_f', 'dvpsx_c']

# Share counts and per-share amounts: excluded from the dollar scale guard.
PER_SHARE_OR_COUNT_FIELDS = set(PER_SHARE_FIELDS) | {'csho_basic', 'csho_diluted',
                                                     'csho', 'cshi', 'csha', 'cpar'}

# Share count change between consecutive quarters treated as a stock split.
SPLIT_RATIO = 1.5

# Identifier columns carried through the pipeline (not financial fields).
ID_COLS = ['ticker', 'filing_date', 'form', 'period_date']
LONG_COLS = ID_COLS + ['concept', 'label', 'value', 'parent_concept']

# Series that vote on whether a fiscal year's 10-Q income statement values are
# YTD. Revenue-like series vote first; profit series are too seasonal (retailers
# earn most of their profit in Q4) and only vote when no revenue-like series exists.
YTD_INDICATORS = {
    'income': (['sale', 'cogs', 'niint', 'idit', 'xsga', 'xint'],
               ['pi', 'ni', 'ni_total', 'oiadp', 'txt']),
}
# 10-Q cash flow statements only present YTD periods (Reg S-X 10-01): always YTD.
ALWAYS_YTD = {'cashflow'}
# When no fiscal year of a ticker can be decided: 10-Q income statements as
# extracted carry YTD values in the current column (AAPL, MSFT; 99% of years).
YTD_DEFAULT = {'income': True, 'cashflow': True}

# Stable series used to detect filer scale errors (first one with data is used).
SCALE_ANCHORS = {
    'income':   ['sale', 'niint', 'idit', 'pidom'],
    'balance':  ['at', 'lseq'],
    'cashflow': ['che_end'],
}

DAYS_PER_QUARTER = 365.25 / 4
MAX_SCALE_RUN = 4          # longest run of consecutive filings with one filer scale error
STALE_STATEMENT_DAYS = 45  # a statement this far behind its filing's other statements lost its own column


# ============================================================================
# LOADING: raw rows in long format (one row per line item of a filing)
# ============================================================================

def _latest_period_rows(long):
    """Keep, per filing, only the rows of the most recent period column."""
    latest = long.groupby(['ticker', 'filing_date', 'form'])['period_date'].transform('max')
    return long[long['period_date'] == latest]


def _drop_stale_statements(long, filing_latest):
    """
    Drop a filing's statement whose newest period is more than
    STALE_STATEMENT_DAYS behind the newest period of the whole filing (all
    statements). Its own column was lost in the download and what is left is a
    comparative: SYNA's 10-Q filed 2015-02-05 has an IS with only 2013-12-31
    while its BS is at 2014-12; KR's Q1 10-Qs have a CF with only the prior
    fiscal year end. Kept, such a row passes old figures off as the statement
    of its filing date. filing_latest: ticker, filing_date, form, filing_latest.
    """
    if long.empty:
        return long
    m = long.merge(filing_latest, on=['ticker', 'filing_date', 'form'], how='left')
    behind = (pd.to_datetime(m['filing_latest'], errors='coerce')
              - pd.to_datetime(m['period_date'], errors='coerce')).dt.days
    return m[~(behind > STALE_STATEMENT_DAYS)].drop(columns='filing_latest')


def load_long_from_duckdb(db_path, statement_type, tickers=None):
    """
    Load non-dimensional, non-abstract rows of the latest period of every
    filing from DuckDB, in long format. A statement that is behind the rest of
    its filing is dropped (_drop_stale_statements).

    Returns a DataFrame with LONG_COLS:
        ticker, filing_date, form, period_date, concept, label, value, parent_concept
    """
    import duckdb
    con = duckdb.connect(db_path, read_only=True)
    try:
        ticker_filter = ""
        if tickers:
            con.register("_tickers", pd.DataFrame({"ticker": list(tickers)}))
            ticker_filter = "AND ticker IN (SELECT ticker FROM _tickers)"
        base_filter = f"""
                  dimension = 'false'
                  AND (abstract = 'false' OR abstract IS NULL)
                  {ticker_filter}"""
        query = f"""
            WITH rows AS (
                SELECT ticker, filing_date, form, period_date, concept, label,
                       value, parent_concept,
                       MAX(period_date) OVER (PARTITION BY ticker, filing_date, form) AS latest
                FROM raw_filings
                WHERE statement_type = ? AND {base_filter}
            )
            SELECT * EXCLUDE (latest) FROM rows WHERE period_date = latest
        """
        long = con.execute(query, [statement_type]).df()
        filing_latest = con.execute(f"""
            SELECT ticker, filing_date, form, MAX(period_date) AS filing_latest
            FROM raw_filings WHERE {base_filter}
            GROUP BY ticker, filing_date, form
        """).df()
    finally:
        con.close()
    return _drop_stale_statements(long, filing_latest)[LONG_COLS].reset_index(drop=True)


def load_long_from_csv(base_path, statement_type, tickers):
    """Same output as load_long_from_duckdb, read from the per-filing CSVs."""
    from migrate_to_duckdb import parse_filename, read_and_normalize

    def _clean(df):
        for flag in ("dimension", "abstract"):
            if flag in df.columns:
                df = df[df[flag].astype(str).str.lower() != "true"]
        df = df.assign(value=pd.to_numeric(df["value"], errors="coerce"))
        return df.dropna(subset=["value"])

    parts, latest = [], []
    for ticker in tickers:
        folder = os.path.join(base_path, ticker)
        for fpath in sorted(glob.glob(os.path.join(folder, "*_*.csv"))):
            stmt, filing_date, form = parse_filename(os.path.basename(fpath))
            if stmt not in ("IS", "BS", "CF"):
                continue
            df = read_and_normalize(fpath, ticker, stmt, filing_date, form)
            if df is None:
                continue
            df = _clean(df)
            if df.empty:
                continue
            latest.append((ticker, filing_date, form, df["period_date"].max()))
            if stmt == statement_type:
                parts.append(df)
    if not parts:
        return pd.DataFrame(columns=LONG_COLS)

    long = pd.concat(parts, ignore_index=True)
    if "parent_concept" not in long.columns:
        long["parent_concept"] = None
    filing_latest = (pd.DataFrame(latest, columns=["ticker", "filing_date", "form", "filing_latest"])
                     .groupby(["ticker", "filing_date", "form"], as_index=False)["filing_latest"].max())
    long = _drop_stale_statements(_latest_period_rows(long), filing_latest)
    return long[LONG_COLS].reset_index(drop=True)


def _scale_power(log_ratio):
    """Map log10 ratios to the filer scale error they indicate: ±3, ±6 or 0."""
    out = pd.Series(0, index=log_ratio.index)
    for k in (3, 6, -3, -6):
        out[(log_ratio - k).abs() < 0.5] = k
    return out


class SECDataAggregator:
    def __init__(self, base_path, mappings, db_path=None):
        self.base_path = base_path
        self.mappings = mappings
        self.db_path = db_path  # path to sec_fundamentals.duckdb (None = use CSVs)
        self.balance_sheets = None
        self.income_statements = None
        self.cash_flow_statements = None
        self.sector_mapping = None
        # Concept-tag maps: XBRL concept → standardized field (primary mapping path)
        self.concept_maps = {
            'income': IS_Concept_Map(),
            'balance': BS_Concept_Map(),
            'cashflow': CS_Concept_Map(),
        }
        self._load_sector_mapping()

    def _load_sector_mapping(self):
        df = pd.read_csv(os.path.join(self.base_path, "sector_map.csv"))
        df = df.set_index("ticker")
        df = df["sector"]
        self.sector_mapping = df.to_dict()

    def get_sector_from_ticker(self, ticker):
        try:
            return self.sector_mapping[ticker]
        except KeyError:
            return "N/A"

    # ── 1. map every row to a standardized field ───────────────────────────
    def _map_long(self, long, statement):
        """
        Attach a standardized 'field' to every row from that row's own concept
        (primary), or from its label when the concept is not in the concept map
        (fallback). Mapping per row, rather than per label-keyed column, keeps a
        label that is reused for different concepts across filings (ALKS:
        'Basic and diluted' = shares in one filing, EPS in another) apart.
        """
        concept_map = self.concept_maps[statement]
        reverse_map = ReverseMap(self.mappings[statement])

        # Percentages and ratios are not amounts, whatever their label says
        # (LOW: low_NetIncomeLossAttributableToParentPercent labelled "Net earnings")
        ratio = long['concept'].astype(str).str.contains(r'(?:Percent|Percentage|Ratio)$')
        long = long[~ratio].copy()
        long['label'] = long['label'].astype(str).str.strip()
        field = long['concept'].map(concept_map)
        need = field.isna()
        labels = long.loc[need, 'label'].unique()
        with contextlib.redirect_stdout(io.StringIO()):   # fuzzy_map_col prints diagnostics
            label_map = {lab: fuzzy_map_col(lab, reverse_map) for lab in labels}
        field[need] = long.loc[need, 'label'].map(label_map)
        long['field'] = field.str.lower()

        order = {c: i for i, c in enumerate(concept_map)}
        long['prio'] = long['concept'].map(order).fillna(len(order))
        return long[~long['field'].isin(['other', 'date'])]

    # ── 2. collapse to one value per filing and field ──────────────────────
    def _collapse_to_fields(self, long):
        """
        Reduce the mapped rows to one value per (filing, field) without double
        counting:
          a) the same fact presented twice (same concept and value) counts once;
          b) a row whose parent total maps to the same field is dropped
             (Total SG&A + its G&A and S&M children);
          c) in additive fields, a row equal to the sum of the other rows is
             their total and is kept alone;
          d) additive fields (SUM_FIELDS) are summed, others are picked.
        Returns a wide DataFrame: ID_COLS + one column per field.
        """
        key = ID_COLS
        long = long.drop_duplicates(subset=key + ['concept', 'value'])
        long['parent_concept'] = long['parent_concept'].astype(object)   # all-NaN from CSVs

        parents = (long.loc[long['concept'].notna(), key + ['field', 'concept']]
                   .drop_duplicates()
                   .rename(columns={'concept': 'parent_concept'})
                   .assign(_parent_present=True))
        long = long.merge(parents, on=key + ['field', 'parent_concept'], how='left')
        is_child = (long['_parent_present'].eq(True)
                    & (long['parent_concept'] != long['concept']))
        long = long[~is_child].drop(columns='_parent_present')

        is_sum = long['field'].isin(SUM_FIELDS)
        sums = long[is_sum]
        size = sums.groupby(key + ['field'], sort=False)['value'].transform('size')
        drop_idx = []
        for _, g in sums[size > 1].groupby(key + ['field'], sort=False):
            v = g['value'].to_numpy()
            hit = np.isclose(v, v.sum() - v, rtol=0.005, atol=0)
            if hit.any():
                keep = g.index[int(np.argmax(hit))]
                drop_idx.extend(i for i in g.index if i != keep)
        long = long.drop(index=drop_idx)

        is_sum = long['field'].isin(SUM_FIELDS)
        summed = long[is_sum].groupby(key + ['field'], sort=False)['value'].sum()
        picked = (long[~is_sum]
                  .assign(_neg_abs=lambda d: -d['value'].abs())
                  .sort_values(['prio', '_neg_abs'], kind='stable')
                  .groupby(key + ['field'], sort=False)['value'].first())
        wide = pd.concat([summed, picked]).unstack('field').reset_index()
        wide.columns.name = None
        return wide

    # ── 3. one filing per fiscal period ─────────────────────────────────────
    @staticmethod
    def _select_filings(df):
        """
        Keep one row per period end, as the company stated it at the time.
          - Originals win over amendments (first-reported values, no look-ahead);
            an amendment is used only when its original is missing.
          - A 10-K wins over a 10-Q for the same period.
          - A row filed after a later period had already been filed is dropped:
            it was not the current statement on its filing date. (CORT: the CSV
            of the FY2011 10-K holds only its 2009 column, which otherwise showed
            up as the newest statement on 2012-03-13.) Rows filed on the same day
            as the later period are kept, so catch-up filings stay.
        Rows are keyed by period, not filing date, so a 10-K filed the same day
        as a 10-Q or 10-Q-A is no longer dropped. The result is ordered by
        period and, after the stale-row drop, also by filing date.
        """
        form = df['form'].astype(str).str.upper()
        df = df.assign(_amend=form.str.endswith('-A'),
                       _not_k=~form.str.startswith('10-K'))
        df = (df.sort_values(['period_date', '_amend', '_not_k', 'filing_date'], kind='stable')
                .drop_duplicates('period_date', keep='first')
                .drop(columns=['_amend', '_not_k']))
        df = df.sort_values(['period_date', 'filing_date'], kind='stable').reset_index(drop=True)
        filed = df['filing_date']
        first_later = filed.iloc[::-1].cummin().iloc[::-1].shift(-1)   # earliest filing of a later period
        return df[~(filed > first_later)].reset_index(drop=True)

    # ── 4. filer scale errors ──────────────────────────────────────────────
    def _apply_scale_guard(self, df, statement):
        """
        Repair values a filer tagged 1,000x or 1,000,000x off.
          1) If the anchor series (revenue, assets, cash) of a filing, or of a
             run of up to MAX_SCALE_RUN filings, is 10^3 or 10^6 off the filings
             on BOTH sides, every dollar field in it is rescaled (KMB 10-Q
             2010-05-07: whole balance sheet 1e-6).
          2) Income statement: EPS and share counts are checked against NI
             (see _repair_per_share).
        """
        df = df.copy()
        skip = set(ID_COLS) | {'sector'} | PER_SHARE_OR_COUNT_FIELDS
        dollar_cols = [c for c in df.columns
                       if c not in skip and pd.api.types.is_numeric_dtype(df[c])]

        for anchor in SCALE_ANCHORS.get(statement, []):
            if anchor not in df.columns:
                continue
            s = df[anchor].abs()
            s = s[s > 0]
            if len(s) < 3:
                continue
            k_prev = _scale_power(np.log10(s / s.shift(1))).to_numpy()
            k_next = _scale_power(np.log10(s / s.shift(-1))).to_numpy()
            # A run of 1-4 filings that jumps 10^k away from its neighbours and
            # comes back by the same factor (LUV 10-Qs 2011-08 and 2011-10 both
            # in millions). A jump that stays (SPAC merger) is real.
            def _confirmed(inside, outside, k):
                # A unit error moves every amount of the filing, a one-off
                # payment (CRSP, APLS collaboration revenue) only the anchor
                a = df.loc[inside, dollar_cols].astype(float)
                b = df.loc[outside, dollar_cols].astype(float)
                both = a.notna() & b.notna() & (a != 0) & (b != 0)
                if not both.any():
                    return False
                ratio = np.log10((a[both] / b[both]).abs())
                return (_scale_power(ratio) == k).mean() >= 0.5

            i = 0
            while i < len(s):
                k, end = k_prev[i], None
                if k != 0:
                    for j in range(i, min(i + MAX_SCALE_RUN, len(s))):
                        if j > i and k_prev[j] != 0:
                            break
                        if k_next[j] == k:
                            end = j
                            break
                if end is not None and not (_confirmed(s.index[i], s.index[i - 1], k)
                                            and _confirmed(s.index[end], s.index[end + 1], k)):
                    end = None
                if end is None:
                    i += 1
                    continue
                rows = s.index[i:end + 1]
                df.loc[rows, dollar_cols] = df.loc[rows, dollar_cols] / 10.0 ** k
                i = end + 1
            break

        if statement == 'income':
            with np.errstate(divide='ignore', invalid='ignore'):
                df = self._repair_per_share(df)
        return df

    @staticmethod
    def _repair_per_share(df):
        """
        Make EPS and share counts consistent with net income. Runs per ticker on
        as-reported (still YTD) values, so NI, EPS and shares cover the same period.
          a) A share count of 0 is missing, not zero (WGS, HTZ diluted shares 0).
          b) EPS x NI/shares off by 10^3/10^6: the ticker's typical share count
             (median NI/EPS) tells whether EPS (BBWI EPS 1,600,000) or the share
             count (ACHC in thousands, SHW 1000x too many) is off; that one is
             rescaled. EPS only if it also stands out from the ticker's usual
             EPS: else NI was tagged in thousands and EPS is fine. Dividends per
             share are rescaled only when every EPS on the row has the same error.
          c) |EPS| > shares is impossible. If the "EPS" looks like the ticker's
             share count and the product still equals NI, the filer swapped the
             tags (STRL 2012: shares -0.29, EPS 16.3M) -> swap back; else -> NaN.
          d) EPS that is no rescaling of NI/shares: another fact sits under the
             EPS tag (ORA: net income in thousands) -> NaN. Needs >$1 and >100x
             off the reported share count, or >10,000x off the ticker's typical
             share count (share counts can grow ~100x over a company's life).
          e) Share counts below 1/10,000 of the ticker's median belong to a shell
             or pre-IPO entity (RH, VTRS: 100 shares) -> shares and EPS NaN.
        NI reference: NI to common, else NI, else NI incl. minority interest.
        """
        ni = None
        for c in ('ni_common', 'ni', 'ni_total'):
            if c in df.columns:
                ni = df[c] if ni is None else ni.fillna(df[c])
        if ni is None:
            return df
        ni = ni.where(ni != 0)
        nan = pd.Series(np.nan, index=df.index)
        dps_k = []

        for eps_col, sh_col in (('epspx', 'csho_basic'), ('epsfx', 'csho_diluted')):
            if eps_col not in df.columns:
                continue
            has_sh = sh_col in df.columns
            if has_sh:
                df.loc[df[sh_col] == 0, sh_col] = np.nan                       # a)

            # b) 10^3 / 10^6 scale errors. Reference share count: reported shares,
            #    else the ticker's median NI/EPS (robust to a few bad rows)
            eps = df[eps_col].where(df[eps_col] != 0)
            shares = (df[sh_col] if has_sh else nan).where(lambda x: x > 0)
            implied = (ni / eps).where(lambda x: x > 0)
            ref = implied.median() if implied.notna().sum() >= 3 else np.nan
            k_rep = _scale_power(np.log10((eps * shares / ni).abs()))
            k_ref = _scale_power(np.log10((eps * ref / ni).abs()))
            # Which of EPS and shares is off? The typical share count decides:
            # EPS off -> EPS * typical shares misses NI by the same 10^k (HAL EPS
            # 2,930,000); shares off -> EPS * typical shares matches NI (ACHC
            # shares in thousands, SHW 113,514,000,000 shares).
            if pd.notna(ref):
                k_eps = k_rep.where(shares.notna() & (k_rep == k_ref), 0)
                k_sh = k_rep.where(shares.notna() & (k_ref == 0), 0)
            else:   # no typical share count: a large product is EPS, a small one shares
                k_eps, k_sh = k_rep.clip(lower=0), k_rep.clip(upper=0)
            k_eps = k_eps.where(shares.notna(), k_ref).clip(lower=0)
            # ...and only if EPS itself stands out from the ticker's usual EPS;
            # otherwise NI is the fact tagged in thousands (BKU, MLM, IESC)
            if eps.notna().sum() >= 3:
                usual = np.log10(eps.abs() / eps.abs().median())
                k_eps = k_eps.where(usual > k_eps - 1, 0)
            fix_sh = k_sh != 0
            if fix_sh.any():
                df.loc[fix_sh, sh_col] = df.loc[fix_sh, sh_col] / 10.0 ** k_sh[fix_sh]
            big = k_eps > 0
            df.loc[big, eps_col] = df.loc[big, eps_col] / 10.0 ** k_eps[big]
            checked = eps.notna() & ni.notna() & (shares.notna() | pd.notna(ref))
            dps_k.append(k_eps.where(checked))

            # c) swapped or impossible EPS / share pairs
            if has_sh:
                eps, sh = df[eps_col].copy(), df[sh_col].copy()
                med_sh = sh.where(sh > 0).median()
                pair = sh.notna() & (eps.abs() > sh.abs())
                swap = (pair & (eps > 0)
                        & (np.log10(eps / med_sh).abs() < 1)
                        & (np.log10((eps * sh / ni).abs()).abs() < 0.3))
                # one column at a time: under pandas 3 copy-on-write a two-column
                # .loc swap of .values is silently dropped while views of df exist
                df.loc[swap, eps_col] = sh[swap]
                df.loc[swap, sh_col] = eps[swap]
                df.loc[pair & ~swap, eps_col] = np.nan
                df.loc[pair & ~swap, sh_col] = np.nan

            # d) EPS that is no rescaling of NI / shares
            eps = df[eps_col]
            rep = (df[sh_col] if has_sh else nan).where(lambda x: x > 0)
            off = (eps - ni / rep.fillna(ref)).abs() > 1
            ratio = (eps * rep.fillna(ref) / ni).abs()
            wrong = off & ((rep.notna() & (ratio > 100)) | (rep.isna() & (ratio > 1e4)))
            df.loc[wrong, eps_col] = np.nan

            # e) shell / pre-IPO share counts
            if has_sh:
                sh = df[sh_col]
                tiny = sh.abs() < 1e-4 * sh.where(sh > 0).median()
                df.loc[tiny, eps_col] = np.nan
                df.loc[tiny, sh_col] = np.nan

        # Dividends per share: same filer scale error as EPS (BBWI DPS x1e6)
        if dps_k:
            k = pd.concat(dps_k, axis=1).min(axis=1)
            bad = k > 0
            for c in ('dvpsx_f', 'dvpsx_c'):
                if c in df.columns:
                    df.loc[bad, c] = df.loc[bad, c] / 10.0 ** k[bad]
        return df

    # ── 5. YTD → quarterly ─────────────────────────────────────────────────
    @staticmethod
    def _fiscal_positions(period, is_annual):
        """
        Place each row in a fiscal year and quarter (1-4), using the period ends
        of 10-K rows as fiscal-year boundaries. Handles quarters after the last
        10-K, quarters before the first 10-K, a missing 10-K and short
        transition years. Returns (fiscal_year_keys, quarters); a row gets
        (None, NaN) when the ticker has no 10-K to anchor on.
        """
        pv = period.to_numpy(dtype='datetime64[ns]')
        k_ends = np.sort(np.unique(pv[np.asarray(is_annual) & ~np.isnat(pv)]))
        fy_keys, quarters = [], []
        for p in pv:
            if np.isnat(p) or len(k_ends) == 0:
                fy_keys.append(None)
                quarters.append(np.nan)
                continue
            prev = k_ends[k_ends < p]
            if len(prev):
                m = int(round((p - prev[-1]) / np.timedelta64(1, 'D') / DAYS_PER_QUARTER))
                if m < 1:
                    fy_keys.append(None)
                    quarters.append(np.nan)
                    continue
                years = (m - 1) // 4
                fy_keys.append(('after', prev[-1], years))
                quarters.append(m - 4 * years)
            else:
                r = int(round((k_ends[0] - p) / np.timedelta64(1, 'D') / DAYS_PER_QUARTER))
                fy_keys.append(('before', k_ends[0], r // 4))
                quarters.append(4 - r % 4)
        return fy_keys, quarters

    @staticmethod
    def _fy_is_ytd(values, rows, statement_type):
        """
        Decide whether one fiscal year's 10-Q values are YTD. The latest 10-Q of
        quarter q holds about q/A of the annual value if YTD and 1/A if
        standalone (A = quarters in the year, normally 4). The threshold is the
        geometric midpoint sqrt(q)/A, which tolerates seasonal businesses.
        Revenue-like series vote; profit series only when none is available.
        Returns None when the year has no 10-K or no Q2/Q3.
        """
        if statement_type in ALWAYS_YTD:
            return True
        annual = rows[rows['annual']]
        if annual.empty:
            return None
        a_idx = annual.index[-1]
        a_q = annual.at[a_idx, 'q']
        quarters = rows[~rows['annual'] & (rows['q'] >= 2) & (rows['q'] < a_q)]
        if quarters.empty:
            return None
        last = quarters['q'].idxmax()
        threshold = np.sqrt(quarters.at[last, 'q']) / a_q
        for tier in YTD_INDICATORS.get(statement_type, ([],)):
            votes = []
            for col in tier:
                if col not in values.columns:
                    continue
                a, v = values.at[a_idx, col], values.at[last, col]
                if pd.notna(a) and pd.notna(v) and a != 0:
                    votes.append(abs(v) / abs(a) > threshold)
            if votes:
                return 2 * sum(votes) >= len(votes)
        return None

    def _detect_and_convert_ytd(self, df, statement_type):
        """
        Convert YTD 10-Q values and annual 10-K values to standalone quarters.

        Each row is placed in a fiscal year and quarter from its period end (see
        _fiscal_positions). For each fiscal year:
          - YTD value:        Q_n = YTD_n - YTD_(n-1)
          - standalone value: kept
          - 10-K:             Q4 = FY - (Q1 + Q2 + Q3)
        Durations follow the fiscal year's decision (_fy_is_ytd). A filer can mix
        durations within a year, so each 10-Q is also classified on its own; that
        version is used when it gives a cleaner year (all revenue-like quarters
        positive, smaller spread). A value whose previous quarters are missing
        becomes NaN rather than a multi-quarter figure. Fiscal years without a
        10-K yet (the latest quarters) reuse the nearest decided year's decision.
        Share counts and the cash balance (NON_FLOW_FIELDS) are not touched.

        Returns (converted_df, was_converted_bool).
        """
        if statement_type == 'balance' or df is None or df.empty or 'form' not in df.columns:
            return df, False

        df = df.copy()
        if 'period_date' in df.columns:
            period = pd.to_datetime(df['period_date'])
        elif 'filing_date' in df.columns:
            period = pd.to_datetime(df['filing_date'])
        else:
            period = pd.Series(pd.to_datetime(df.index), index=df.index)

        form = df['form'].astype(str).str.strip().str.upper()
        is_annual = form.str.startswith('10-K')
        fy_keys, quarters = self._fiscal_positions(period, is_annual)
        pos = pd.DataFrame({'fy': fy_keys, 'q': quarters, 'annual': is_annual.to_numpy()},
                           index=df.index)

        skip = set(ID_COLS) | {'sector', 'date'} | NON_FLOW_FIELDS
        flow_cols = [c for c in df.columns
                     if c not in skip and pd.api.types.is_numeric_dtype(df[c])]
        if not flow_cols:
            return df, False
        values = df[flow_cols].astype(float)
        out = values.copy()

        # Decide per fiscal year, then fill undecided years from the nearest decided one
        fy_order = list(dict.fromkeys(k for k in pos['fy'] if k is not None))
        decided = {fy: self._fy_is_ytd(values, pos[pos['fy'] == fy], statement_type)
                   for fy in fy_order}
        known = [i for i, fy in enumerate(fy_order) if decided[fy] is not None]
        for i, fy in enumerate(fy_order):
            if decided[fy] is None:
                if known:
                    nearest = min(known, key=lambda j: (abs(j - i), j > i))
                    decided[fy] = decided[fy_order[nearest]]
                else:
                    decided[fy] = YTD_DEFAULT.get(statement_type, True)

        # Per-share values cannot be differenced across a stock split (AAPL 7:1 in
        # 2014 gave Q3 EPS = post-split YTD - pre-split YTD = -21.25).
        per_share = [c for c in PER_SHARE_FIELDS if c in flow_cols]
        share_col = next((c for c in ('csho_basic', 'csho_diluted') if c in df.columns), None)

        def _split_between(idx, others):
            if not per_share or share_col is None:
                return False
            s = df.loc[[idx] + list(others), share_col].astype(float)
            s = s[s > 0]
            return len(s) > 1 and s.max() / s.min() > SPLIT_RATIO

        # Per-row duration. Some filers mix durations within one year (PFGC: Q1
        # and Q3 10-Qs 3-month, Q2 10-Q 6-month YTD). Against the running total
        # of the year so far, a YTD value is ~q/(q-1) of it, a standalone quarter
        # ~1/(q-1); the midpoint is sqrt(q)/(q-1). Revenue-like series decide
        # when at least two agree.
        row_ind = [c for c in YTD_INDICATORS.get(statement_type, ([],))[0] if c in flow_cols]

        def _row_is_ytd(idx, total, q):
            votes = []
            for c in row_ind:
                v, base = values.at[idx, c], total[c]
                if pd.notna(v) and pd.notna(base) and v > 0 and base > 0:
                    votes.append(bool(v / base > np.sqrt(q) / (q - 1)))
            if len(votes) >= 2 and len(set(votes)) == 1:
                return votes[0]
            return None

        def _convert_year(rows, year_ytd, per_row):
            """{row: (quarter values, split) or None (=NaN)} for the converted rows."""
            res, running = {}, {}   # running[q] = (YTD through quarter q, its rows)
            for idx, q in rows['q'].sort_values(kind='stable').items():
                q, v = int(q), values.loc[idx]
                if q == 1:
                    running.setdefault(1, (v, [idx]))
                    continue
                prev = running.get(q - 1)
                if rows.at[idx, 'annual']:
                    ytd = True                      # a 10-K covers the whole year
                else:
                    ytd = _row_is_ytd(idx, prev[0], q) if per_row and prev is not None else None
                    if ytd is None:
                        ytd = year_ytd
                if ytd:
                    # Q_n = YTD_n - YTD_(n-1); NaN rather than a multi-quarter value
                    res[idx] = None if prev is None else (v - prev[0], _split_between(idx, prev[1]))
                    running.setdefault(q, (v, [idx]))
                elif prev is not None:              # standalone: kept, added to the total
                    running.setdefault(q, (prev[0] + v, prev[1] + [idx]))
            return res

        def _quality(rows, res):
            """(revenue-like quarters all positive, largest max/min spread)."""
            q = values.loc[rows.index, row_ind].copy()
            for idx, r in res.items():
                q.loc[idx] = np.nan if r is None else r[0][row_ind]
            pos_ok = bool(((q > 0) | q.isna()).all().all())
            spread = max([q[c].max() / q[c].min() for c in row_ind if (q[c] > 0).sum() >= 2] or [1.0])
            return pos_ok, spread

        for fy in fy_order:
            rows = pos[pos['fy'] == fy]
            res = _convert_year(rows, decided[fy], per_row=False)
            if row_ind:
                # Per-row only when it gives a cleaner year: a restatement within
                # the year (DD 2019: Dow spun off after Q1) breaks the running
                # total, and the year-level chain keeps the damage to one quarter.
                alt = _convert_year(rows, decided[fy], per_row=True)
                ok_alt, spread_alt = _quality(rows, alt)
                ok_res, spread_res = _quality(rows, res)
                if ok_alt and (not ok_res or spread_alt < spread_res):
                    res = alt
            for idx, r in res.items():
                if r is None:
                    out.loc[idx] = np.nan
                else:
                    out.loc[idx] = r[0]
                    if r[1]:
                        out.loc[idx, per_share] = np.nan

        # Rows that cannot be placed in a fiscal year (no 10-K at all) cannot be converted
        out.loc[pos['fy'].isna()] = np.nan

        df[flow_cols] = out
        return df, bool(fy_order)

    # ── orchestration ──────────────────────────────────────────────────────
    def load_and_standardize(self, statement: str, tickers=None):
        """
        Loads and remaps all tickers for the specified statement type.
        statement: 'income', 'balance', or 'cashflow'
        Returns the combined standardized DataFrame with columns
        filing_date, form, period_date, <fields...>, ticker, sector.

        Data source: DuckDB (if self.db_path is set) or per-filing CSVs (fallback).
        """
        stmt_tag = {"income": "IS", "balance": "BS", "cashflow": "CF"}[statement]

        if tickers is None:
            tickers = [name for name in os.listdir(self.base_path)
                       if os.path.isdir(os.path.join(self.base_path, name))]

        if self.db_path and os.path.exists(self.db_path):
            long = load_long_from_duckdb(self.db_path, stmt_tag, tickers)
        else:
            long = load_long_from_csv(self.base_path, stmt_tag, tickers)

        result = pd.DataFrame()
        if not long.empty:
            long['filing_date'] = pd.to_datetime(long['filing_date'], errors='coerce')
            long['period_date'] = pd.to_datetime(long['period_date'], errors='coerce')
            long = long.dropna(subset=['filing_date', 'period_date'])
            wide = self._collapse_to_fields(self._map_long(long, statement))

            data = []
            for ticker, df in wide.groupby('ticker', sort=True):
                df = df.dropna(axis=1, how='all')       # only fields this ticker reports
                df = self._select_filings(df)
                df = self._apply_scale_guard(df, statement)
                df, _ = self._detect_and_convert_ytd(df, statement)

                # Calculated fallbacks for Compustat identities
                if 'gp' not in df.columns and 'sale' in df.columns and 'cogs' in df.columns:
                    df['gp'] = df['sale'] - df['cogs']
                if 'oibdp' not in df.columns and 'oiadp' in df.columns and 'dp' in df.columns:
                    df['oibdp'] = df['oiadp'] + df['dp']

                df['ticker'] = ticker
                df['sector'] = self.get_sector_from_ticker(ticker)
                data.append(df)

            if data:
                result = pd.concat(data, ignore_index=True, join="outer")
                lead, tail = ['filing_date', 'form', 'period_date'], ['ticker', 'sector']
                fields = sorted(c for c in result.columns if c not in lead + tail)
                result = result[lead + fields + tail]

        if statement == 'income':
            self.income_statements = result
        elif statement == 'balance':
            self.balance_sheets = result
        elif statement == 'cashflow':
            self.cash_flow_statements = result

        return result

    def get_income_statement(self):
            return self.income_statements
        
  
def _identity_checker(df, label, tol, results):
    """Return (_col, _check, _check_any) helpers bound to one DataFrame."""

    def _col(name):
        """Column if it exists, else NaN (concept does not apply)."""
        return df[name] if name in df.columns else pd.Series(np.nan, index=df.index)

    def _report(name, ok, valid, lhs, rhs):
        if valid.sum() == 0:
            print(f"  {label}{name}: NO DATA")
            results[name] = None
            return
        ok = ok | ~valid
        rate = ok[valid].mean()
        n_fail = int((~ok).sum())
        results[name] = rate
        status = "PASS" if rate > 0.90 else "FAIL"
        print(f"  {label}{name}: {status} ({rate:.1%} of {int(valid.sum())}, {n_fail} mismatches)")
        if 0 < n_fail <= 3:
            for idx in df.index[~ok][:3]:
                print(f"    row {idx}: LHS={lhs.loc[idx]:.0f}  RHS={rhs.loc[idx]:.0f}")

    def _close(lhs, rhs):
        return (lhs - rhs).abs() / rhs.abs().clip(lower=1) < tol

    def _check(name, lhs, rhs):
        """Rows where either side is NaN, or both are zero, are skipped."""
        valid = lhs.notna() & rhs.notna() & ((lhs != 0) | (rhs != 0))
        _report(name, _close(lhs, rhs), valid, lhs, rhs)

    def _check_any(name, candidates, rhs):
        """Pass a row if ANY candidate LHS matches (alternative reconciliations)."""
        valid = pd.Series(False, index=df.index)
        ok = pd.Series(False, index=df.index)
        for lhs in candidates:
            v = lhs.notna() & rhs.notna() & ((lhs != 0) | (rhs != 0))
            valid |= v
            ok |= v & _close(lhs, rhs)
        _report(name, ok, valid, candidates[0], rhs)

    return _col, _check, _check_any


def validate_compustat_identities(df, ticker=None, tol=0.01):
    """
    Check Compustat accounting identities on mapped IS data.
    tol: relative tolerance (default 1%). Uses NaN where columns are missing.
    Returns a dict of {identity_name: pass_rate}.
    """
    label = f"[{ticker}] " if ticker else ""
    results = {}
    _col, _check, _check_any = _identity_checker(df, label, tol, results)

    print(f"\n{label}Compustat Identity Checks ({len(df)} rows):")

    # 1) SALE - COGS = GP
    _check("SALE-COGS=GP", _col('sale') - _col('cogs'), _col('gp'))

    # 2) GP - XSGA - XRD = OIADP
    _check("GP-XSGA-XRD=OIADP", _col('gp') - _col('xsga') - _col('xrd'), _col('oiadp'))

    # 3) OIADP + DP = OIBDP
    _check("OIADP+DP=OIBDP", _col('oiadp') + _col('dp'), _col('oibdp'))

    # 4) OIADP -> PI. NOPI is total non-operating income for some filers and
    #    excludes interest for others, so either reconciliation passes.
    nopi = _col('nopi').fillna(0)
    _check_any("OIADP+NOPI(-XINT)=PI",
               [_col('oiadp') + nopi,
                _col('oiadp') + nopi - _col('xint'),
                _col('oiadp') + nopi - _col('xint') + _col('intinc')],
               _col('pi'))

    # 5) PI - TXT = net income incl. noncontrolling interests (ProfitLoss);
    #    NI (attributable to parent) when ProfitLoss is not reported. Equity-
    #    method income is often booked after tax (KMB), so PI - TXT + ESUB also passes.
    _check_any("PI-TXT(+ESUB)=NI_TOTAL",
               [_col('pi') - _col('txt'), _col('pi') - _col('txt') + _col('esub')],
               _col('ni_total').fillna(_col('ni')))

    # 6) NI to common / CSHO_BASIC ~ EPSPX. 5% tolerance: quarterly EPS comes
    #    from differencing cent-rounded YTD EPS, shares are YTD weighted averages.
    if 'epspx' in df.columns and 'csho_basic' in df.columns and 'ni' in df.columns:
        shares = _col('csho_basic').where(_col('csho_basic') > 0)
        _, _check_eps, _ = _identity_checker(df, label, max(tol, 0.05), results)
        _check_eps("NI/CSHO~EPSPX", _col('ni_common').fillna(_col('ni')) / shares, _col('epspx'))
    else:
        print(f"  {label}NI/CSHO~EPSPX: SKIPPED (missing columns)")

    return results


def validate_bs_identities(df, ticker=None, tol=0.01):
    """
    Balance sheet identities:
      AT = LSEQ
      AT = LT + total equity (+ mezzanine equity TEMPEQ / RNCI when reported)
      ACT <= AT
    """
    label = f"[{ticker}] " if ticker else ""
    results = {}
    _col, _check, _check_any = _identity_checker(df, label, tol, results)
    print(f"\n{label}Balance Sheet Identity Checks ({len(df)} rows):")

    _check("AT=LSEQ", _col('at'), _col('lseq'))

    equity = _col('teq').fillna(_col('seq') + _col('mib').fillna(0))
    mezz = _col('tempeq').fillna(0) + _col('rnci').fillna(0)
    _check_any("LT+EQUITY(+MEZZ)=AT",
               [_col('lt') + equity, _col('lt') + equity + mezz,
                _col('lt') + equity + _col('tempeq').fillna(0),
                _col('lt') + equity + _col('rnci').fillna(0)],
               _col('at'))

    _check("ACT<=AT", np.minimum(_col('act'), _col('at')), _col('act'))
    return results


def validate_cf_identities(df, ticker=None, tol=0.01):
    """Cash flow identity: OANCF + IVNCF + FINCF + EXRE = CHECH."""
    label = f"[{ticker}] " if ticker else ""
    results = {}
    _col, _check, _check_any = _identity_checker(df, label, tol, results)
    print(f"\n{label}Cash Flow Identity Checks ({len(df)} rows):")
    _check("OANCF+IVNCF+FINCF+EXRE=CHECH",
           _col('oancf') + _col('ivncf') + _col('fincf') + _col('exre').fillna(0),
           _col('chech'))
    return results

def FourTickerTest():
    pass


def write_cleaned_to_duckdb(df_income, df_balance, df_cash, db_path):
    """
    Write the three cleaned statement DataFrames to DuckDB tables:
      cleaned_income, cleaned_balance, cleaned_cashflow
    Each table is replaced on every run (CREATE OR REPLACE).
    """
    import duckdb
    con = duckdb.connect(db_path)
    try:
        for name, df in [("cleaned_income", df_income),
                         ("cleaned_balance", df_balance),
                         ("cleaned_cashflow", df_cash)]:
            con.execute(f"DROP TABLE IF EXISTS {name}")
            con.register("_frame", df)
            con.execute(f"CREATE TABLE {name} AS SELECT * FROM _frame")
            con.unregister("_frame")
            n = con.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
            print(f"  wrote {name}: {n:,} rows")
    finally:
        con.close()


def load_cleaned_from_duckdb(db_path):
    """
    Read back the three cleaned statement tables.
    Returns (df_income, df_balance, df_cashflow).
    """
    import duckdb
    con = duckdb.connect(db_path, read_only=True)
    try:
        df_income   = con.execute("SELECT * FROM cleaned_income").df()
        df_balance  = con.execute("SELECT * FROM cleaned_balance").df()
        df_cashflow = con.execute("SELECT * FROM cleaned_cashflow").df()
    finally:
        con.close()
    return df_income, df_balance, df_cashflow


def test_duckdb_roundtrip(db_path, summary_path, tol=1e-6):
    """
    Compare CSVs in summary_path against the DuckDB cleaned tables.
    Sorts both sides by (ticker, filing_date) before comparing numeric columns.
    Prints a pass/fail report per statement.
    """
    csv_files = {
        "cleaned_income":   os.path.join(summary_path, "income_statement.csv"),
        "cleaned_balance":  os.path.join(summary_path, "balance_sheet.csv"),
        "cleaned_cashflow": os.path.join(summary_path, "cashflow_statement.csv"),
    }

    db_frames = dict(zip(
        ["cleaned_income", "cleaned_balance", "cleaned_cashflow"],
        load_cleaned_from_duckdb(db_path)
    ))

    sort_key = ["ticker", "filing_date"]

    for name, csv_path in csv_files.items():
        print(f"\n  {name}")
        if not os.path.exists(csv_path):
            print(f"    SKIP — CSV not found: {csv_path}")
            continue

        df_csv = pd.read_csv(csv_path)
        df_db  = db_frames[name]

        # Row count
        if len(df_csv) != len(df_db):
            print(f"    FAIL — row count: CSV={len(df_csv):,}  DB={len(df_db):,}")
            continue
        print(f"    rows: {len(df_csv):,} ✓")

        # Sort both by (ticker, filing_date)
        def _sort(df):
            cols = [c for c in sort_key if c in df.columns]
            return df.sort_values(cols).reset_index(drop=True)

        df_csv = _sort(df_csv)
        df_db  = _sort(df_db)

        # Compare shared numeric columns
        num_cols = [c for c in df_csv.columns
                    if c in df_db.columns
                    and pd.api.types.is_numeric_dtype(df_csv[c])]

        failures = []
        for col in num_cols:
            a = pd.to_numeric(df_csv[col], errors="coerce")
            b = pd.to_numeric(df_db[col],  errors="coerce")
            # Where both non-null, check relative tolerance
            both = a.notna() & b.notna()
            if both.sum() == 0:
                continue
            diff = (a[both] - b[both]).abs()
            denom = b[both].abs().clip(lower=1)
            if (diff / denom > tol).any():
                max_err = (diff / denom).max()
                failures.append(f"{col} (max_rel_err={max_err:.2e})")

        if failures:
            print(f"    FAIL — mismatched columns: {', '.join(failures)}")
        else:
            print(f"    numeric columns: {len(num_cols)} checked ✓")
            print(f"    PASS")


if __name__=="__main__":
     
    #data, col_freq = GetDataFromFiles(BASE_DIR)
    base_path = BASE_DIR
    DB_PATH = os.path.join(BASE_DIR, "sec_fundamentals.duckdb")
    
    mappings = {
        'income': IS_Hard_Mapping(),
        'balance': BS_Hard_Mapping(),
        'cashflow': CS_Hard_Mapping() }

    aggregator = SECDataAggregator(base_path, mappings,db_path=DB_PATH)
    
    df_income = aggregator.load_and_standardize('income')
    df_balance = aggregator.load_and_standardize("balance")
    df_cash = aggregator.load_and_standardize("cashflow")
    
    path = os.path.join(base_path, "summary_statement")
    os.makedirs(path, exist_ok=True)   # not in git (data); missing in a fresh clone
    df_income.to_csv(os.path.join(path, "income_statement.csv"))
    df_balance.to_csv(os.path.join(path, "balance_sheet.csv"))
    df_cash.to_csv(os.path.join(path, "cashflow_statement.csv"))