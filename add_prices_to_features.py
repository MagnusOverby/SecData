# -*- coding: utf-8 -*-
"""
Add stock prices to your summary_statement_with_features.csv
Matches closing price for each (ticker, filing_date) pair
"""

import pandas as pd
import numpy as np
from pathlib import Path

# ==============================================================================
# OPTION 1: Use CSV data you purchased/downloaded
# ==============================================================================

def add_prices_from_csv(df_features, price_data_dir):
    """
    Add prices from CSV files (one CSV per ticker or one combined CSV)

    Parameters:
    -----------
    df_features : pd.DataFrame
        Your summary_statement_with_features.csv loaded as DataFrame
    price_data_dir : str
        Directory containing price CSV files

    Expected CSV format (per ticker):
        Date,Open,High,Low,Close,Volume
        2020-01-02,100,105,99,104,1000000
        ...
    """

    df = df_features.copy()
    df['filing_date'] = pd.to_datetime(df['filing_date'])

    # Create a column for the price
    df['close_price'] = np.nan
    df['price_date'] = pd.NaT  # Actual date price was taken from

    # Check if there's a single combined CSV or multiple files
    price_dir = Path(price_data_dir)

    # Option A: One CSV per ticker (e.g., AAPL.csv, MSFT.csv)
    if (price_dir / f"{df['ticker'].iloc[0]}.csv").exists():
        print("Detected individual ticker CSV files...")

        for ticker in df['ticker'].unique():
            ticker_file = price_dir / f"{ticker}.csv"

            if not ticker_file.exists():
                print(f"WARNING: No price file for {ticker}")
                continue

            # Load price data for this ticker
            prices = pd.read_csv(ticker_file, parse_dates=['Date'])
            prices = prices.sort_values('Date')
            prices.set_index('Date', inplace=True)

            # Get rows for this ticker
            mask = df['ticker'] == ticker
            filing_dates = df.loc[mask, 'filing_date']

            # Match each filing date to closest prior price
            for idx, filing_date in filing_dates.items():
                # Find last price <= filing_date (forward fill)
                price_row = prices[prices.index <= filing_date].last_valid_index()

                if price_row is not None:
                    df.loc[idx, 'close_price'] = prices.loc[price_row, 'Close']
                    df.loc[idx, 'price_date'] = price_row

    # Option B: Single combined CSV with all tickers
    elif (price_dir / "all_prices.csv").exists():
        print("Detected combined price CSV file...")

        prices = pd.read_csv(price_dir / "all_prices.csv", parse_dates=['Date'])
        prices = prices.sort_values(['Ticker', 'Date'])

        for ticker in df['ticker'].unique():
            ticker_prices = prices[prices['Ticker'] == ticker].copy()
            ticker_prices.set_index('Date', inplace=True)

            mask = df['ticker'] == ticker
            filing_dates = df.loc[mask, 'filing_date']

            for idx, filing_date in filing_dates.items():
                price_row = ticker_prices[ticker_prices.index <= filing_date].last_valid_index()

                if price_row is not None:
                    df.loc[idx, 'close_price'] = ticker_prices.loc[price_row, 'Close']
                    df.loc[idx, 'price_date'] = price_row

    else:
        raise FileNotFoundError(f"No price CSV files found in {price_data_dir}")

    # Summary statistics
    total = len(df)
    matched = df['close_price'].notna().sum()
    print(f"\n{'='*60}")
    print(f"Price Matching Results:")
    print(f"  Total rows: {total:,}")
    print(f"  Successfully matched: {matched:,} ({matched/total*100:.1f}%)")
    print(f"  Missing prices: {total-matched:,}")
    print(f"{'='*60}\n")

    return df


# ==============================================================================
# OPTION 2: Fetch from Polygon.io API (requires subscription)
# ==============================================================================

def add_prices_from_polygon(df_features, api_key):
    """
    Fetch prices from Polygon.io API
    Requires Polygon.io subscription ($30/month)

    Parameters:
    -----------
    df_features : pd.DataFrame
        Your features dataframe
    api_key : str
        Your Polygon.io API key
    """
    import requests
    import time

    df = df_features.copy()
    df['filing_date'] = pd.to_datetime(df['filing_date'])
    df['close_price'] = np.nan

    base_url = "https://api.polygon.io/v2/aggs/ticker"

    # Get unique tickers
    tickers = df['ticker'].unique()

    print(f"Fetching historical data for {len(tickers)} tickers from Polygon.io...")

    for i, ticker in enumerate(tickers, 1):
        try:
            # Get date range for this ticker
            ticker_dates = df[df['ticker'] == ticker]['filing_date']
            min_date = ticker_dates.min().strftime('%Y-%m-%d')
            max_date = ticker_dates.max().strftime('%Y-%m-%d')

            # Fetch all data for this ticker in one call
            url = f"{base_url}/{ticker}/range/1/day/{min_date}/{max_date}"
            params = {'apiKey': api_key, 'limit': 50000}

            response = requests.get(url, params=params)
            response.raise_for_status()
            data = response.json()

            if 'results' in data:
                # Convert to DataFrame
                prices = pd.DataFrame(data['results'])
                prices['date'] = pd.to_datetime(prices['t'], unit='ms')
                prices = prices.set_index('date').sort_index()

                # Match filing dates
                mask = df['ticker'] == ticker
                for idx, row in df[mask].iterrows():
                    filing_date = row['filing_date']

                    # Find closest prior price
                    prior_prices = prices[prices.index <= filing_date]
                    if not prior_prices.empty:
                        df.loc[idx, 'close_price'] = prior_prices.iloc[-1]['c']  # c = close

            if i % 50 == 0:
                print(f"  Progress: {i}/{len(tickers)} tickers...")

            time.sleep(0.1)  # Rate limiting

        except Exception as e:
            print(f"  Error fetching {ticker}: {e}")
            continue

    print(f"\nCompleted! Matched {df['close_price'].notna().sum():,} prices")
    return df


# ==============================================================================
# Main execution
# ==============================================================================

if __name__ == "__main__":

    # Load your features
    features_path = r"D:\code\SEC_Fundamentals\summary_statement\summary_statement_with_features.csv"
    df = pd.read_csv(features_path)

    print(f"Loaded {len(df):,} rows with {df['ticker'].nunique()} unique tickers")
    print(f"Date range: {df['filing_date'].min()} to {df['filing_date'].max()}\n")

    # =========================================================================
    # CHOOSE YOUR METHOD:
    # =========================================================================

    # METHOD 1: Use CSV files you purchased
    # Uncomment this if you have CSV price data
    # price_data_directory = r"D:\code\SEC_Fundamentals\price_data"
    # df_with_prices = add_prices_from_csv(df, price_data_directory)

    # METHOD 2: Use Polygon.io API
    # Uncomment this if you have a Polygon.io subscription
    # polygon_api_key = "YOUR_POLYGON_API_KEY_HERE"
    # df_with_prices = add_prices_from_polygon(df, polygon_api_key)

    print("Please uncomment one of the methods above!")
    print("\nOptions:")
    print("1. Buy CSV data and use METHOD 1")
    print("2. Subscribe to Polygon.io ($30/month) and use METHOD 2")

    # Save the result
    # output_path = r"D:\code\SEC_Fundamentals\summary_statement\features_with_prices.csv"
    # df_with_prices.to_csv(output_path, index=False)
    # print(f"\nSaved to: {output_path}")
