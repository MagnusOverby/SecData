# -*- coding: utf-8 -*-
"""
Created on Sun Nov 23 20:47:58 2025

@author: lambe
"""

import xgboost as xg
import pandas as pd
import sklearn as sk
import numpy as np



def get_calendar_quarter(filing_date):
    dt = pd.to_datetime(filing_date)
    return dt.dt.year.astype(str) + "Q" + (((dt.dt.month - 1) // 3) + 1).astype(str)


def Normalize_X(df):
    """
    Cross-sectional z-score using the PRIOR calendar quarter's
    complete cross-section as the reference distribution.
    No look-ahead: Q-1 is fully filed by the time Q filings start.
    """
    df_t = df.copy()
    xs_cols = [x for x in df_t.columns if x.endswith("_xs")]
    df_t["filing_date"] = pd.to_datetime(df_t["filing_date"])

    # Replace inf with NaN before computing stats
    df_t[xs_cols] = df_t[xs_cols].replace([np.inf, -np.inf], np.nan)

    # Assign calendar quarter based on filing date
    df_t["cal_q"] = get_calendar_quarter(df_t["filing_date"])

    # Build ordered list and prev-quarter mapping
    cal_quarters = sorted(df_t["cal_q"].unique())
    prev_q = dict(zip(cal_quarters[1:], cal_quarters[:-1]))

    # Precompute mean/std for each calendar quarter
    q_stats = {}
    for q in cal_quarters:
        mask = df_t["cal_q"] == q
        q_stats[q] = {
            "mean": df_t.loc[mask, xs_cols].mean(),
            "std":  df_t.loc[mask, xs_cols].std(),
        }

    # Normalize each quarter using PRIOR quarter's stats
    normed = df_t[xs_cols].copy()
    normed[:] = np.nan

    for q in cal_quarters:
        if q not in prev_q:
            continue
        mu = q_stats[prev_q[q]]["mean"]
        sigma = q_stats[prev_q[q]]["std"]
        mask = df_t["cal_q"] == q
        normed.loc[mask] = (df_t.loc[mask, xs_cols] - mu) / sigma

    df_t[xs_cols] = normed
    df_t = df_t.drop(columns=["cal_q"])
    return df_t


def PrePareDataSet(X,Y):
    
    c = [i for i in X.columns if i.endswith("_xs")]
    c.append("filing_date")
    c.append("ticker")
    # this messes it up.
    X = X[c]
    
    Y_drop = Y.dropna()
    X_drop= X.loc[Y_drop.index,:]
    Y_drop= Y_drop.loc[X_drop.index]
    Y_drop[Y_drop==-1] = 0

    return  X_drop,Y_drop

def TrainTestSplit(X,Y,cutoff="2020-01-01"):
    
    
    X,Y = PrePareDataSet(X,Y) #ADD THIS ROW!

    df = X.copy()
    df["Y"] = Y
    df["filing_date"] = pd.to_datetime(df["filing_date"])

   
    df = df.sort_values(["filing_date", "ticker"])

    cutoff = pd.to_datetime(cutoff)
    train = df[df["filing_date"] <= cutoff]
    test  = df[df["filing_date"] >  cutoff]

    
    y_train = train["Y"]
    y_test  = test["Y"]
    X_train = train.drop(columns=["Y"])
    X_test  = test.drop(columns=["Y"])

    return X_train, X_test, y_train, y_test


from xgboost import XGBClassifier

def Classifier(X,Y,cutoff="2018-01-01"):
    
    X_train,X_test,y_train,y_test = TrainTestSplit(X,Y,cutoff)
    
    feature_cols = [c for c in X_train.columns if c.endswith("_xs")]
    
    model = XGBClassifier(
        max_depth=10,
        learning_rate=0.05,
        n_estimators=300,
        subsample=0.8,
        colsample_bytree=0.8,
        objective="binary:logistic",
        eval_metric="logloss",
    )
    
    model.fit(X_train[feature_cols],y_train)
    
    y_prob_test = model.predict_proba(X_test[feature_cols])[:,1]
    y_pred_test = (y_prob_test>=0.5).astype(int)
    
    return model,X_test,y_test,y_prob_test,y_pred_test
    

from sklearn.linear_model import LogisticRegression





def Classifier_Logit(X, Y, cutoff="2020-01-01"):
    
    X = X.copy()

    feature_cols = [c for c in X.columns if c.endswith("_xs")]
    X[feature_cols] = X.groupby("end_date")[feature_cols].transform(lambda g: g.fillna(g.median()))
    X_clean = X.dropna(subset=feature_cols)
    Y  = Y.loc[X_clean.index]
    
    X_train, X_test, y_train, y_test = TrainTestSplit(X_clean, Y, cutoff)

    model = LogisticRegression(
        penalty="l2",
        C=1.0,
        solver="lbfgs",
        max_iter=1000,
        n_jobs=-1,
    )

    model.fit(X_train[feature_cols], y_train)

    y_prob_test = model.predict_proba(X_test[feature_cols])[:, 1]
    y_pred_test = (y_prob_test >= 0.5).astype(int)

    return model, X_test, y_test, y_prob_test, y_pred_test

from scipy.stats import spearmanr


def ic_by_qtr(X_test,y_test,y_prob):
    
    
    df_test = pd.DataFrame({"end_date":X_test["end_date"],"y_test":y_test,"y_pred":y_prob})
    
    ic_by_qtr = (df_test.groupby("end_date")[["y_pred","y_test"]].apply(lambda x:spearmanr(x["y_pred"],x["y_test"])[0]))

    
    return ic_by_qtr
    



def MDA(X,Y):
    
    
    # get the base line for MDA.
    # What is a decent performance baseline?
    
    model, X_test, y_test, y_prob, _ = Classifier(X, Y)
    
    X_test["end_date"] = X.loc[X_test.index,"end_date"]
    
    C_ser = ic_by_qtr(X_test,y_test,y_prob)
    
    IC_mean = C_ser.mean()
    IC_std = C_ser.std()
    
    IC_p_base = IC_mean/IC_std
    
    

    feature_cols = [x for x in X.columns if x.endswith("_xs")]
    
    
    
    output = {}
    p_values = {}
    #output["base"] = base_IC
    
    for feat in feature_cols:
        #Shuffle this columns
        X_shuf = X_test.copy()
        
        X_shuf[feat] = shuffle_feature(X_shuf[feat])
        
        y_prob_shuf = model.predict_proba(X_shuf[feature_cols])[:, 1]
        
        IC_shuf =  ic_by_qtr(X_shuf,y_test,y_prob_shuf)
        
        IC_shuf_mean = IC_shuf.mean()
        
        IC_shuf_std = IC_shuf.std()
        
        p_val= IC_shuf_mean/IC_shuf_std
        
        print(f"checking without {feat:30s} : {IC_shuf_mean:.4f} vs {IC_mean:.4f} drop={IC_mean - IC_shuf_mean: .4f}")
        #print(f"p value of shuffled IC : {p_val: .4f}")
        output[feat]=IC_mean-IC_shuf_mean
        p_values[feat] = p_val
    
    return output,p_values
        
def shuffle_feature(col):
    return np.random.permutation(col.values)        


def MDI(model):
    
    print(model.get_booster().get_score(importance_type="gain"))
    
    

def GetEndDates(filing_date):
    dts = pd.to_datetime(filing_date)
    yrs = dts.dt.year.astype(str)
    qtrs = "Q" + (((dts.dt.month - 1) // 3) + 1).astype(str)
    return yrs + qtrs



import matplotlib.pyplot as plt


def MDA_logit(X, Y, cutoff="2018-01-01"):
    """MDA using logistic regression as the model."""

    model, X_test, y_test, y_prob, _ = Classifier_Logit(X, Y, cutoff)

    X_test["end_date"] = X.loc[X_test.index, "end_date"]

    C_ser = ic_by_qtr(X_test, y_test, y_prob)
    IC_mean = C_ser.mean()

    feature_cols = [x for x in X_test.columns if x.endswith("_xs")]

    output = {}
    for feat in feature_cols:
        X_shuf = X_test.copy()
        X_shuf[feat] = shuffle_feature(X_shuf[feat])
        y_prob_shuf = model.predict_proba(X_shuf[feature_cols])[:, 1]
        IC_shuf = ic_by_qtr(X_shuf, y_test, y_prob_shuf)
        IC_shuf_mean = IC_shuf.mean()
        print(f"  [Logit] without {feat:30s} : {IC_shuf_mean:.4f} vs {IC_mean:.4f} drop={IC_mean - IC_shuf_mean: .4f}")
        output[feat] = IC_mean - IC_shuf_mean

    return IC_mean, output


def univariate_ic(X, Y, f):
    """Spearman correlation of each feature vs target — shows direction."""
    feature_cols = [c for c in X.columns if c.endswith("_xs")]
    Y_aligned = Y.loc[X.index]
    results = {}
    for feat in feature_cols:
        mask = X[feat].notna() & Y_aligned.notna()
        if mask.sum() < 30:
            continue
        rho, pval = spearmanr(X.loc[mask, feat], Y_aligned[mask])
        results[feat] = {"rho": rho, "pval": pval}

    W = 70
    f.write(f"\n{'='*W}\n")
    f.write(f"  Univariate Feature-Target Correlation (Spearman)\n")
    f.write(f"{'='*W}\n")
    f.write(f"  {'Feature':<35s} {'rho':>8s} {'p-val':>10s} {'Dir':>5s}\n")
    f.write(f"  {'─'*58}\n")
    sorted_feats = sorted(results.items(), key=lambda x: abs(x[1]["rho"]), reverse=True)
    for feat, vals in sorted_feats:
        sign = "+" if vals["rho"] > 0 else "-"
        f.write(f"  {feat:<35s} {vals['rho']:8.4f} {vals['pval']:10.2e} {sign:>5s}\n")

    return results


def subperiod_stability(X, Y, f, cutoffs=None):
    """
    Run XGBoost + MDA for multiple train/test cutoffs.
    Returns a dict of base ICs and per-feature MDA drops.
    """
    if cutoffs is None:
        cutoffs = ["2019-01-01", "2020-01-01", "2021-01-01", "2022-01-01", "2023-01-01"]

    W = 70
    all_results = {}

    for cutoff in cutoffs:
        print(f"  Training cutoff: {cutoff} ...")
        f.write(f"\n{'─'*W}\n")
        f.write(f"  Training cutoff: {cutoff}\n")
        f.write(f"{'─'*W}\n")

        model, X_test, y_test, y_prob, _ = Classifier(X, Y, cutoff=cutoff)
        X_test["end_date"] = X.loc[X_test.index, "end_date"]
        C_ser = ic_by_qtr(X_test, y_test, y_prob)
        base_ic = C_ser.mean()
        n_train = len(X) - len(X_test)
        n_test  = len(X_test)

        # Run MDA with this cutoff
        feature_cols = [x for x in X.columns if x.endswith("_xs")]
        mda_drops = {}
        for feat in feature_cols:
            X_shuf = X_test.copy()
            X_shuf[feat] = shuffle_feature(X_shuf[feat])
            y_prob_shuf = model.predict_proba(X_shuf[feature_cols])[:, 1]
            IC_shuf = ic_by_qtr(X_shuf, y_test, y_prob_shuf)
            mda_drops[feat] = base_ic - IC_shuf.mean()

        f.write(f"  Train: {n_train:,} rows | Test: {n_test:,} rows\n")
        f.write(f"  Base IC: {base_ic:.4f}\n")
        f.write(f"  Top 10 features by MDA drop:\n")
        f.write(f"  {'Feature':<35s} {'dIC':>8s}\n")
        f.write(f"  {'─'*43}\n")
        top10 = sorted(mda_drops.items(), key=lambda x: x[1], reverse=True)[:10]
        for feat, drop in top10:
            f.write(f"  {feat:<35s} {drop:8.4f}\n")

        all_results[cutoff] = {"base_ic": base_ic, "mda": mda_drops,
                               "n_train": n_train, "n_test": n_test}

    # Summary table
    f.write(f"\n{'='*W}\n")
    f.write(f"  TABLE 1 — Subperiod Stability (XGBoost)\n")
    f.write(f"{'='*W}\n")
    f.write(f"  {'Cutoff':<15s} {'Base IC':>8s} {'Train':>8s} {'Test':>8s}\n")
    f.write(f"  {'─'*39}\n")
    for cutoff in cutoffs:
        r = all_results[cutoff]
        f.write(f"  {cutoff:<15s} {r['base_ic']:8.4f} {r['n_train']:>8,} {r['n_test']:>8,}\n")

    # Cross-cutoff feature consistency
    f.write(f"\n{'='*W}\n")
    f.write(f"  TABLE 2 — Feature MDA Across Cutoffs (XGBoost)\n")
    f.write(f"{'='*W}\n")
    all_feats = list(all_results[cutoffs[0]]["mda"].keys())
    avg_mda = {ft: np.mean([all_results[c]["mda"][ft] for c in cutoffs]) for ft in all_feats}
    top15 = sorted(avg_mda.items(), key=lambda x: x[1], reverse=True)[:15]

    header = f"  {'Feature':<30s}" + "".join(f" {c[:4]:>6s}" for c in cutoffs) + f" {'Avg':>7s}"
    f.write(header + "\n")
    f.write(f"  {'─'*(len(header)-2)}\n")
    for feat, avg in top15:
        row = f"  {feat:<30s}"
        for c in cutoffs:
            row += f" {all_results[c]['mda'][feat]:6.4f}"
        row += f" {avg:7.4f}"
        f.write(row + "\n")

    return all_results


def run_logit_benchmark(X, Y, f, cutoff="2018-01-01"):
    """Run logistic regression and report IC + MDA."""

    W = 70
    print(f"  Running logit benchmark (cutoff={cutoff}) ...")
    f.write(f"\n{'='*W}\n")
    f.write(f"  LOGISTIC REGRESSION BENCHMARK (cutoff={cutoff})\n")
    f.write(f"{'='*W}\n")

    logit_ic, logit_mda = MDA_logit(X, Y, cutoff)

    f.write(f"\n  Logit Base IC: {logit_ic:.4f}\n")
    f.write(f"\n  {'Feature':<35s} {'dIC':>8s}\n")
    f.write(f"  {'─'*43}\n")
    sorted_mda = sorted(logit_mda.items(), key=lambda x: x[1], reverse=True)
    for feat, drop in sorted_mda:
        f.write(f"  {feat:<35s} {drop:8.4f}\n")

    return logit_ic, logit_mda


if __name__=="__main__":

    W = 70
    path = r"D:\code\SEC_Fundamentals\edgar_unified_with_features.csv"

    df_ready = pd.read_csv(path)
    df_ready["end_date"] = GetEndDates(df_ready["filing_date"])
    df_ready = df_ready.sort_values(["ticker", "filing_date"], ascending=[True, True])

    # ── Target 1: EPS growth ──
    g = df_ready.groupby("ticker")
    eps = df_ready["epsdiluted_is"]
    eps_next = g["epsdiluted_is"].shift(-1)
    df_ready["eps_growth_next"] = (
        (eps_next / eps) - 1
    ).replace([np.inf, -np.inf], np.nan).clip(-5, 5)

    # ── Target 2: Revenue growth ──
    rev = df_ready["totalrevenue_is"]
    rev_next = g["totalrevenue_is"].shift(-1)
    df_ready["rev_growth_next"] = (
        (rev_next / rev) - 1
    ).replace([np.inf, -np.inf], np.nan).clip(-5, 5)

    # ── Target 3: CROA growth (OCF / Total Assets) ──
    ta = df_ready["totalassets_bs"].astype(float).replace(0, np.nan)
    ocf = df_ready["netcashprovidedbyoperatingactivities_cs"]
    croa = ocf / ta
    croa_next = g["netcashprovidedbyoperatingactivities_cs"].shift(-1) / g["totalassets_bs"].shift(-1).astype(float).replace(0, np.nan)
    df_ready["croa_growth_next"] = (
        (croa_next / croa) - 1
    ).replace([np.inf, -np.inf], np.nan).clip(-5, 5)

    # Print coverage
    for t in ["eps_growth_next", "rev_growth_next", "croa_growth_next"]:
        n = df_ready[t].notna().sum()
        print(f"  {t:<25s}: {n:,} non-null rows")

    Y_col = "eps_growth_next"  # primary target
    Y_col_secondary = "croa_growth_next"  # secondary target: Cash ROA growth

    # Filter to rows where both targets are available
    idx = df_ready[Y_col].dropna().index.intersection(df_ready[Y_col_secondary].dropna().index)
    df_ready = df_ready.loc[idx, :]

    n_tickers = df_ready["ticker"].nunique()

    X = Normalize_X(df_ready)

    outpath = r"D:\code\SEC_Fundamentals\model_results.txt"
    with open(outpath, "w", encoding="utf-8") as f:

        f.write(f"{'='*W}\n")
        f.write(f"  Accounting Signal Analysis\n")
        f.write(f"{'='*W}\n")
        f.write(f"  Data:      {path}\n")
        f.write(f"  Primary:   {Y_col} (binary: sign of EPS growth)\n")
        f.write(f"  Secondary: {Y_col_secondary} (Cash ROA growth)\n")
        f.write(f"  Tickers:   {n_tickers:,}\n")
        f.write(f"  Rows:      {len(df_ready):,}\n")
        f.write(f"  Period:    {df_ready['filing_date'].min()} to {df_ready['filing_date'].max()}\n")

        # ════════════════════════════════════════════════════════════════
        #  PRIMARY TARGET: EPS Growth
        # ════════════════════════════════════════════════════════════════
        print(f"\n  PRIMARY TARGET: {Y_col}")
        f.write(f"\n{'='*W}\n")
        f.write(f"  PRIMARY TARGET: {Y_col}\n")
        f.write(f"{'='*W}\n")

        Y = np.sign(df_ready[Y_col])

        # A) Univariate direction
        univariate_ic(X, Y, f)

        # B) Subperiod stability: 5 cutoffs
        all_results = subperiod_stability(X, Y, f)

        # B) Logistic regression benchmark
        logit_ic, logit_mda = run_logit_benchmark(X, Y, f, cutoff="2020-01-01")

        # C) Head-to-head comparison
        xgb_ic = all_results["2020-01-01"]["base_ic"]
        xgb_mda = all_results["2020-01-01"]["mda"]

        f.write(f"\n{'='*W}\n")
        f.write(f"  TABLE 3 — XGBoost vs Logistic Regression (cutoff=2020)\n")
        f.write(f"{'='*W}\n")
        f.write(f"  {'Model':<20s} {'IC':>8s}\n")
        f.write(f"  {'─'*28}\n")
        f.write(f"  {'XGBoost':<20s} {xgb_ic:8.4f}\n")
        f.write(f"  {'Logistic Regression':<20s} {logit_ic:8.4f}\n")
        f.write(f"  {'Non-linear gain':<20s} {xgb_ic - logit_ic:8.4f}\n")
        pct_linear = (logit_ic / xgb_ic * 100) if xgb_ic != 0 else 0
        f.write(f"  Linear captures {pct_linear:.0f}% of XGBoost IC\n")

        f.write(f"\n  {'Feature':<35s} {'XGB':>8s} {'Logit':>8s} {'Diff':>8s}\n")
        f.write(f"  {'─'*59}\n")
        top15_xgb = sorted(xgb_mda.items(), key=lambda x: x[1], reverse=True)[:15]
        for feat, xgb_drop in top15_xgb:
            logit_drop = logit_mda.get(feat, 0.0)
            diff = xgb_drop - logit_drop
            f.write(f"  {feat:<35s} {xgb_drop:8.4f} {logit_drop:8.4f} {diff:8.4f}\n")

        # ════════════════════════════════════════════════════════════════
        #  SECONDARY TARGET: CROA Growth (OCF / Total Assets)
        # ════════════════════════════════════════════════════════════════
        print(f"\n  SECONDARY TARGET: {Y_col_secondary}")
        f.write(f"\n\n{'='*W}\n")
        f.write(f"  SECONDARY TARGET: {Y_col_secondary} (OCF / Total Assets growth)\n")
        f.write(f"{'='*W}\n")

        Y_comp = np.sign(df_ready[Y_col_secondary])

        # A) Univariate direction
        univariate_ic(X, Y_comp, f)

        # B) Subperiod stability
        comp_results = subperiod_stability(X, Y_comp, f)

        # B) Logistic benchmark
        comp_logit_ic, comp_logit_mda = run_logit_benchmark(X, Y_comp, f, cutoff="2020-01-01")

        # C) Comparison
        comp_xgb_ic = comp_results["2020-01-01"]["base_ic"]
        comp_xgb_mda = comp_results["2020-01-01"]["mda"]

        f.write(f"\n{'='*W}\n")
        f.write(f"  TABLE 6 — XGBoost vs Logistic (CROA Growth, cutoff=2020)\n")
        f.write(f"{'='*W}\n")
        f.write(f"  {'Model':<20s} {'IC':>8s}\n")
        f.write(f"  {'─'*28}\n")
        f.write(f"  {'XGBoost':<20s} {comp_xgb_ic:8.4f}\n")
        f.write(f"  {'Logistic Regression':<20s} {comp_logit_ic:8.4f}\n")

        f.write(f"\n  {'Feature':<35s} {'XGB':>8s} {'Logit':>8s}\n")
        f.write(f"  {'─'*51}\n")
        top15_comp = sorted(comp_xgb_mda.items(), key=lambda x: x[1], reverse=True)[:15]
        for feat, drop in top15_comp:
            logit_drop = comp_logit_mda.get(feat, 0.0)
            f.write(f"  {feat:<35s} {drop:8.4f} {logit_drop:8.4f}\n")

        # ════════════════════════════════════════════════════════════════
        #  CROSS-TARGET COMPARISON
        # ════════════════════════════════════════════════════════════════
        f.write(f"\n{'='*W}\n")
        f.write(f"  TABLE 7 — Cross-Target IC Comparison (cutoff=2020)\n")
        f.write(f"{'='*W}\n")
        f.write(f"  {'Target':<35s} {'XGB IC':>8s} {'Logit IC':>9s}\n")
        f.write(f"  {'─'*52}\n")
        f.write(f"  {'EPS Growth':<35s} {xgb_ic:8.4f} {logit_ic:9.4f}\n")
        f.write(f"  {'CROA Growth (OCF/Assets)':<35s} {comp_xgb_ic:8.4f} {comp_logit_ic:9.4f}\n")

    print(f"\n  Results written to: {outpath}")
