"""
This is the code for the future research note.

"Migratory patterns of US firms year XX to YY,
as told by XX" 


"""

import pandas as pd
import duckdb as db





def CreateFeatures(db_hook):

    pass


def fetch_clean_data(db_hook):

    #Fetches cleaned data from duckdb
    #merges everything into a new dataframe
    #everything from balancesheet is now getting the label [oldlabel]_bs, incomestatement [oldlabel]_is, cashflow statement [oldlabel]_cs
    pass


def DefineFeatures():

    """
    Profitability

    Investment/Asset Growth
    
    Leverage/ Financial health

    Accruals / Eearnings Quality
    
    """
    pass



if __name__=="_main__":

    db_path = f"D:\code\SEC_Fundamentals\sec_fundamentals.duckdb"
    