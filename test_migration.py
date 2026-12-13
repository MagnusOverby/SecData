# -*- coding: utf-8 -*-
import pandas as pd
from model_migration_story import build_migration_matrices

df = pd.read_csv(r"D:\code\SEC_Fundamentals\model_score_card.csv", parse_dates=["filing_date"])
df_named, matrices = build_migration_matrices(df)

named = df_named["state_name"].notna().sum()
print(f"Rows with named state: {named:,} / {len(df_named):,}\n")

for lag, mat in matrices.items():
    print(f"--- Lag {lag} quarter(s) ---")
    print(mat.to_string())
    print()
