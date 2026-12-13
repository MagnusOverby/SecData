# -*- coding: utf-8 -*-
import os
from model_migration_story import build_score_card

BASE_DIR = os.environ.get("SEC_FUNDAMENTALS_DIR", r"D:\code\SEC_Fundamentals")
DB_PATH  = os.path.join(BASE_DIR, "sec_fundamentals.duckdb")
OUT_PATH = os.path.join(BASE_DIR, "model_score_card.csv")

if __name__ == "__main__":
    build_score_card(DB_PATH, OUT_PATH)
