# -*- coding: utf-8 -*-
"""
Tests for the No Man's Land bucketing logic.

Assumes rank_and_bucket uses lower_cut=0.2, upper_cut=0.8 (ternary: +1/0/-1)
and build_migration_matrices fills unmatched non-null rows with "No Man's Land".
"""
import numpy as np
import pandas as pd
from model_migration_story import (
    build_migration_matrices, STATE_NAMES, SIGNAL_COLS
)

PATH = r"D:\code\SEC_Fundamentals\model_score_card.csv"


def load():
    return pd.read_csv(PATH, parse_dates=["filing_date"])


# ── Test 1: coverage adds up ──────────────────────────────────────────────────
def test_coverage_adds_up(df, df_named):
    """named + no_mans_land + nulls == total rows for every filing date."""
    print("Test 1 — coverage adds up...")

    all_null    = df[SIGNAL_COLS].isna().any(axis=1).sum()
    named       = (df_named["state_name"] != "No Man's Land") & df_named["state_name"].notna()
    nml         = (df_named["state_name"] == "No Man's Land")

    total_check = named.sum() + nml.sum() + all_null
    assert total_check == len(df), \
        f"FAIL: {named.sum()} + {nml.sum()} + {all_null} = {total_check} != {len(df)}"

    print(f"  Total rows:      {len(df):,}")
    print(f"  Named states:    {named.sum():,}")
    print(f"  No Man's Land:   {nml.sum():,}")
    print(f"  Nulls (dropped): {all_null:,}")
    print(f"  Sum:             {total_check:,}")
    print("  PASS\n")


# ── Test 2: NML shrinks as named states are added ────────────────────────────
def test_nml_shrinks_with_more_states(df):
    """No Man's Land count decreases as more named states are added."""
    print("Test 2 — No Man's Land shrinks as named states are added...")

    all_states  = list(STATE_NAMES.items())
    prev_nml    = None

    for n in [2, 8, 16]:
        subset   = dict(all_states[:n])
        df_n, _  = build_migration_matrices(df, state_names=subset)
        nml      = (df_n["state_name"] == "No Man's Land").sum()
        print(f"  {n:2d} named states → No Man's Land: {nml:,}")
        if prev_nml is not None:
            assert nml < prev_nml, \
                f"FAIL: NML did not shrink going from fewer to {n} states ({prev_nml} → {nml})"
        prev_nml = nml

    print("  PASS\n")


# ── Test 3: NML is less persistent than named states ─────────────────────────
def test_nml_less_persistent(df, df_named, matrices):
    """No Man's Land diagonal should be weaker than the average named state diagonal."""
    print("Test 3 — No Man's Land is less persistent than named states...")

    lag1 = matrices[1]

    if "No Man's Land" not in lag1.index:
        print("  SKIP — No Man's Land not present in lag-1 matrix\n")
        return

    def persistence(name, mat):
        row = mat.loc[name]
        total = row.sum()
        return row[name] / total if total > 0 else np.nan

    nml_p    = persistence("No Man's Land", lag1)
    named_ps = [persistence(n, lag1) for n in STATE_NAMES.values() if n in lag1.index]
    avg_named = np.nanmean(named_ps)

    print(f"  No Man's Land persistence:    {nml_p:.3f}")
    print(f"  Avg named state persistence:  {avg_named:.3f}")

    assert nml_p < avg_named, \
        f"FAIL: NML persistence ({nml_p:.3f}) >= avg named ({avg_named:.3f})"
    print("  PASS\n")


if __name__ == "__main__":
    df = load()
    df_named, matrices = build_migration_matrices(df)

    test_coverage_adds_up(df, df_named)
    test_nml_shrinks_with_more_states(df)
    test_nml_less_persistent(df, df_named, matrices)
