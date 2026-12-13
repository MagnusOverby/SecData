# -*- coding: utf-8 -*-
"""
Run the fundamental model on both SimFin and Edgar data sources.
Compare feature importance and model performance.
"""
import warnings
warnings.filterwarnings('ignore')
import pandas as pd
import numpy as np
import sys

sys.path.insert(0, r"D:\code\SEC_Fundamentals")
from start_fundamentalmodel import (
    Normalize_X, Classifier, GetEndDates, ic_by_qtr
)
from scipy.stats import spearmanr

BASE_DIR = r"D:\code\SEC_Fundamentals"


def run_model(df, label, Y_col="rev_growth_next_ys", cutoff="2024-01-01"):
    """Run the XGBoost classifier on a dataset and return results."""
    print(f"\n{'='*70}")
    print(f"  {label}")
    print(f"{'='*70}")

    df = df.copy()
    df['filing_date'] = pd.to_datetime(df['filing_date'], errors='coerce')
    df = df.dropna(subset=['filing_date', 'ticker'])

    # Create end_date
    df["end_date"] = GetEndDates(df["filing_date"])

    # Target: sign of next-period growth
    Y = np.sign(df[Y_col])

    # Features
    X = Normalize_X(df)

    xs_cols = [c for c in X.columns if c.endswith("_xs")]
    print(f"  Features: {len(xs_cols)}")
    print(f"  Observations: {len(X)}")
    print(f"  Tickers: {X['ticker'].nunique()}")
    print(f"  Date range: {df['filing_date'].min().date()} to {df['filing_date'].max().date()}")
    print(f"  Target: {Y_col} -> binary (sign)")
    print(f"  Target distribution: {(Y==1).sum()} positive, {(Y==0).sum()} zero, {(Y==-1).sum()} negative")
    print(f"  Cutoff: {cutoff}")

    try:
        model, X_test, y_test, y_prob, y_pred = Classifier(X, Y, cutoff=cutoff)

        # Accuracy
        from sklearn.metrics import accuracy_score, roc_auc_score, classification_report
        acc = accuracy_score(y_test, y_pred)
        print(f"\n  Results:")
        print(f"    Test size: {len(y_test)}")
        print(f"    Accuracy: {acc:.3f}")

        try:
            auc = roc_auc_score(y_test, y_prob)
            print(f"    AUC: {auc:.3f}")
        except Exception:
            print(f"    AUC: N/A")

        # IC by quarter
        X_test_ic = X_test.copy()
        X_test_ic["end_date"] = X.loc[X_test.index, "end_date"]
        ic_series = ic_by_qtr(X_test_ic, y_test, y_prob)
        print(f"    IC mean: {ic_series.mean():.4f}")
        print(f"    IC std:  {ic_series.std():.4f}")
        if ic_series.std() > 0:
            print(f"    IC t-stat: {ic_series.mean()/ic_series.std():.2f}")

        # Feature importance (gain)
        importance = model.get_booster().get_score(importance_type="gain")
        imp_df = pd.Series(importance).sort_values(ascending=False)
        print(f"\n  Top 10 features (gain):")
        for feat, gain in imp_df.head(10).items():
            print(f"    {feat:40s} {gain:.1f}")

        return {
            'model': model,
            'accuracy': acc,
            'ic_mean': ic_series.mean(),
            'ic_std': ic_series.std(),
            'importance': imp_df,
            'X_test': X_test,
            'y_test': y_test,
            'y_prob': y_prob,
        }

    except Exception as e:
        import traceback
        print(f"\n  ERROR: {e}")
        traceback.print_exc()
        return None


# ============================================================
# Load data
# ============================================================
print("Loading datasets...")
simfin = pd.read_csv(f'{BASE_DIR}/simfin_unified_with_features.csv')
edgar = pd.read_csv(f'{BASE_DIR}/edgar_unified_with_features.csv')

print(f"  SimFin: {simfin.shape}")
print(f"  Edgar:  {edgar.shape}")

# ============================================================
# Run models with rev_growth target
# ============================================================
Y_col = "rev_growth_next_ys"

# SimFin has shorter date range, use earlier cutoff
simfin_result = run_model(simfin, f"SimFin ({Y_col})", Y_col=Y_col, cutoff="2024-06-01")
edgar_result = run_model(edgar, f"Edgar ({Y_col})", Y_col=Y_col, cutoff="2024-06-01")

# ============================================================
# Also try ni_growth target
# ============================================================
Y_col2 = "ni_growth_next_ys"
simfin_result2 = run_model(simfin, f"SimFin ({Y_col2})", Y_col=Y_col2, cutoff="2024-06-01")
edgar_result2 = run_model(edgar, f"Edgar ({Y_col2})", Y_col=Y_col2, cutoff="2024-06-01")

# ============================================================
# Compare feature importance
# ============================================================
print("\n" + "="*70)
print("  FEATURE IMPORTANCE COMPARISON (rev_growth)")
print("="*70)

if simfin_result and edgar_result:
    imp_s = simfin_result['importance']
    imp_e = edgar_result['importance']

    all_feats = sorted(set(imp_s.index) | set(imp_e.index))
    print(f"\n  {'Feature':40s} {'SimFin':>10s} {'Edgar':>10s} {'Diff':>10s}")
    print(f"  {'-'*72}")
    rows = []
    for f in all_feats:
        s = imp_s.get(f, 0)
        e = imp_e.get(f, 0)
        rows.append((f, s, e, e - s))

    rows.sort(key=lambda x: abs(x[3]), reverse=True)
    for f, s, e, d in rows[:15]:
        print(f"  {f:40s} {s:10.1f} {e:10.1f} {d:+10.1f}")

# ============================================================
# Summary
# ============================================================
print("\n" + "="*70)
print("  SUMMARY")
print("="*70)
print(f"\n  {'Metric':25s} {'SimFin':>12s} {'Edgar':>12s}")
print(f"  {'-'*51}")

for y_col, sr, er in [(Y_col, simfin_result, edgar_result),
                       (Y_col2, simfin_result2, edgar_result2)]:
    print(f"\n  Target: {y_col}")
    if sr and er:
        print(f"  {'Accuracy':25s} {sr['accuracy']:12.3f} {er['accuracy']:12.3f}")
        print(f"  {'IC mean':25s} {sr['ic_mean']:12.4f} {er['ic_mean']:12.4f}")
        print(f"  {'IC t-stat':25s} {sr['ic_mean']/max(sr['ic_std'],1e-6):12.2f} {er['ic_mean']/max(er['ic_std'],1e-6):12.2f}")
    else:
        print(f"  One or both models failed to run")
