import pandas as pd
import sklearn as sk


def GetEndDates(filing_date):
    dts = pd.to_datetime(filing_date)
    yrs = dts.dt.year.astype(str)
    qtrs = "Q" + (((dts.dt.month - 1) // 3) + 1).astype(str)
    return yrs + qtrs

if __name__=="__main__":

    path = r"D:\code\SEC_Fundamentals\summary_statement\summary_statement_with_features.csv"
    df_ready = pd.read_csv(path)
    df_ready["end_date"] = GetEndDates(df_ready["filing_date"])