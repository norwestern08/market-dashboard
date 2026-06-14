"""
Data fetching layer. All network I/O lives here so the rest of the
pipeline can be tested with cached/mock data.
"""

import time
import pandas as pd
import yfinance as yf

from config import (
    EQUITY_RISK, BOND_MARKET, CREDIT_PAIRS, DOLLAR, DOLLAR_FALLBACK,
    COMMODITIES, SECTOR_ETFS, MAG7, THEME_BASKETS, BENCHMARK, HISTORY_DAYS,
)


def _all_tickers():
    """Collect every ticker symbol referenced anywhere in config."""
    tickers = set()
    tickers.update(EQUITY_RISK.keys())
    tickers.update(BOND_MARKET.keys())
    for num, den, _ in CREDIT_PAIRS.values():
        tickers.add(num)
        tickers.add(den)
    tickers.update(DOLLAR.keys())
    tickers.update(DOLLAR_FALLBACK.keys())
    tickers.update(COMMODITIES.keys())
    tickers.update(SECTOR_ETFS.keys())
    tickers.update(MAG7.keys())
    for basket in THEME_BASKETS.values():
        tickers.update(basket)
    tickers.add(BENCHMARK)
    # breadth proxy needs SPY constituents; we approximate breadth with
    # sector ETF members is too heavy, so use a small representative
    # S&P breadth proxy ETF set instead (handled separately in breadth.py)
    return sorted(tickers)


def fetch_price_history(period_days: int = HISTORY_DAYS, retries: int = 3) -> pd.DataFrame:
    """
    Fetch daily OHLC history for every ticker in the universe.

    Returns a DataFrame of adjusted close prices, columns = tickers,
    index = trading dates (ascending).
    """
    tickers = _all_tickers()
    period = f"{period_days}d"

    last_err = None
    for attempt in range(retries):
        try:
            raw = yf.download(
                tickers,
                period=period,
                interval="1d",
                group_by="ticker",
                auto_adjust=True,
                progress=False,
                threads=True,
            )
            break
        except Exception as e:  # noqa: BLE001
            last_err = e
            time.sleep(2 * (attempt + 1))
    else:
        raise RuntimeError(f"Failed to fetch price history after {retries} attempts: {last_err}")

    # raw has a MultiIndex column structure (ticker, field) when multiple
    # tickers are requested. Extract the Close field for each ticker.
    closes = {}
    if isinstance(raw.columns, pd.MultiIndex):
        for ticker in tickers:
            try:
                closes[ticker] = raw[ticker]["Close"]
            except KeyError:
                # ticker may have failed to download (delisted, bad symbol, etc.)
                closes[ticker] = pd.Series(dtype=float)
    else:
        # single ticker fallback shape
        closes[tickers[0]] = raw["Close"]

    df = pd.DataFrame(closes)
    df = df.dropna(how="all")
    return df


def resolve_dollar_index(price_df: pd.DataFrame) -> pd.Series:
    """
    Return the dollar series, preferring DX-Y.NYB and falling back to UUP
    if the primary symbol failed to download.
    """
    primary = list(DOLLAR.keys())[0]
    fallback = list(DOLLAR_FALLBACK.keys())[0]

    if primary in price_df.columns and price_df[primary].dropna().shape[0] > 5:
        return price_df[primary].rename("DXY")

    if fallback in price_df.columns and price_df[fallback].dropna().shape[0] > 5:
        return price_df[fallback].rename("DXY")

    raise RuntimeError("Could not resolve a usable dollar index series (DX-Y.NYB or UUP)")
