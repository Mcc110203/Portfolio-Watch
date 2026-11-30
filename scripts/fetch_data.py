"""Fetch free market data + news for every ticker in tickers.txt and write docs/data.json.

Uses yfinance (free, no API key). Runs on GitHub Actions on a schedule, or locally:
    pip install -r requirements.txt
    python scripts/fetch_data.py
"""
from __future__ import annotations

import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import yfinance as yf

ROOT = Path(__file__).resolve().parent.parent
TICKERS_FILE = ROOT / "tickers.txt"
OUT_FILE = ROOT / "docs" / "data.json"
BASE_CURRENCY = "GBP"  # currency the dashboard totals are shown in
MAX_NEWS = 8


def read_tickers() -> list[str]:
    out = []
    for line in TICKERS_FILE.read_text().splitlines():
        line = line.split("#", 1)[0].strip().upper()
        if line and line not in out:
            out.append(line)
    return out


def clean(x):
    """Make a value JSON-safe (no NaN/inf, plain floats)."""
    if x is None:
        return None
    try:
        f = float(x)
    except (TypeError, ValueError):
        return x
    if math.isnan(f) or math.isinf(f):
        return None
    return round(f, 4)


def rsi(close: pd.Series, period: int = 14):
    if len(close) < period + 1:
        return None
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / period, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / period, adjust=False).mean()
    rs = gain / loss.replace(0, float("nan"))
    val = 100 - 100 / (1 + rs.iloc[-1])
    if pd.isna(val):  # no losses in window
        return 100.0
    return val


def pct(a, b):
    if a is None or b in (None, 0):
        return None
    return (a / b - 1) * 100


def parse_news(raw) -> list[dict]:
    """yfinance has used two news formats; handle both."""
    items = []
    for n in raw or []:
        c = n.get("content") if isinstance(n, dict) else None
        if c:  # newer format
            url = (c.get("canonicalUrl") or {}).get("url") or (c.get("clickThroughUrl") or {}).get("url")
            items.append({
                "title": c.get("title"),
                "publisher": (c.get("provider") or {}).get("displayName"),
                "link": url,
                "time": c.get("pubDate") or c.get("displayTime"),
                "summary": (c.get("summary") or "")[:280],
            })
        elif isinstance(n, dict):  # older format
            ts = n.get("providerPublishTime")
            items.append({
                "title": n.get("title"),
                "publisher": n.get("publisher"),
                "link": n.get("link"),
                "time": datetime.fromtimestamp(ts, timezone.utc).isoformat() if ts else None,
                "summary": "",
            })
    items = [i for i in items if i.get("title") and i.get("link")]
    return items[:MAX_NEWS]


def next_earnings(t: yf.Ticker):
    try:
        cal = t.calendar
        dates = cal.get("Earnings Date") if isinstance(cal, dict) else None
        if dates:
            d = dates[0]
            return d.isoformat() if hasattr(d, "isoformat") else str(d)
    except Exception:
        pass
    return None


def ticker_data(symbol: str, hist: pd.DataFrame) -> dict:
    t = yf.Ticker(symbol)
    out: dict = {"symbol": symbol, "ok": False}

    close = hist["Close"].dropna() if hist is not None and not hist.empty else pd.Series(dtype=float)
    if close.empty:
        out["error"] = "no price history (check the ticker on finance.yahoo.com)"
        return out

    info = {}
    try:
        fi = t.fast_info
        info["currency"] = fi.get("currency")
        info["last"] = fi.get("last_price")
        info["prev"] = fi.get("previous_close")
    except Exception:
        pass
    try:
        full = t.info or {}
        out["name"] = full.get("shortName") or full.get("longName")
        out["sector"] = full.get("sector") or full.get("quoteType")
        out["pe"] = clean(full.get("trailingPE"))
        out["forward_pe"] = clean(full.get("forwardPE"))
        out["dividend_yield"] = clean(full.get("dividendYield"))
        out["target_price"] = clean(full.get("targetMeanPrice"))
        out["recommendation"] = full.get("recommendationKey")
        info.setdefault("currency", full.get("currency"))
        if not info.get("currency"):
            info["currency"] = full.get("currency")
    except Exception:
        pass

    price = info.get("last") or close.iloc[-1]
    prev = info.get("prev") or (close.iloc[-2] if len(close) > 1 else None)
    year = close[close.index >= close.index[-1] - pd.Timedelta(days=365)]
    ytd = close[close.index.year == close.index[-1].year]

    def back(days):
        s = close[close.index <= close.index[-1] - pd.Timedelta(days=days)]
        return s.iloc[-1] if not s.empty else None

    out.update({
        "ok": True,
        "currency": info.get("currency") or "USD",
        "price": clean(price),
        "prev_close": clean(prev),
        "day_change_pct": clean(pct(price, prev)),
        "ret_1m": clean(pct(price, back(30))),
        "ret_3m": clean(pct(price, back(91))),
        "ret_1y": clean(pct(price, back(365))),
        "ret_ytd": clean(pct(price, ytd.iloc[0] if not ytd.empty else None)),
        "high_52w": clean(year.max()),
        "low_52w": clean(year.min()),
        "ma50": clean(close.tail(50).mean()) if len(close) >= 50 else None,
        "ma200": clean(close.tail(200).mean()) if len(close) >= 200 else None,
        "rsi14": clean(rsi(close)),
        "spark": [clean(v) for v in close.tail(90).tolist()],
        "next_earnings": next_earnings(t),
    })
    try:
        out["news"] = parse_news(t.news)
    except Exception:
        out["news"] = []
    return out


def fx_rates(currencies: set[str]) -> tuple[dict, dict]:
    """(today, previous close) rates to multiply a price in currency X by to get BASE_CURRENCY.
    The previous-close rate lets the dashboard include currency moves in 'today'."""
    rates, prev = {BASE_CURRENCY: 1.0}, {BASE_CURRENCY: 1.0}
    for cur in currencies:
        if not cur or cur in rates or cur in ("GBp", "GBX"):
            continue
        try:
            h = yf.Ticker(f"{cur}{BASE_CURRENCY}=X").history(period="5d")["Close"].dropna()
            if not h.empty:
                rates[cur] = clean(h.iloc[-1])
                prev[cur] = clean(h.iloc[-2]) if len(h) > 1 else rates[cur]
        except Exception as e:
            print(f"FX {cur}: {e}", file=sys.stderr)
    if BASE_CURRENCY == "GBP":
        rates["GBp"] = rates["GBX"] = prev["GBp"] = prev["GBX"] = 0.01
    return rates, prev


def main():
    tickers = read_tickers()
    if not tickers:
        sys.exit("tickers.txt is empty")
    print(f"Fetching {len(tickers)} tickers: {', '.join(tickers)}")

    hist_all = yf.download(tickers, period="2y", interval="1d", group_by="ticker",
                           auto_adjust=True, progress=False, threads=True)

    data = {}
    for sym in tickers:
        try:
            h = hist_all[sym] if len(tickers) > 1 else hist_all
            if isinstance(h.columns, pd.MultiIndex):
                h = h.droplevel(0, axis=1)
            data[sym] = ticker_data(sym, h)
        except Exception as e:
            data[sym] = {"symbol": sym, "ok": False, "error": str(e)[:200]}
        status = "ok" if data[sym].get("ok") else data[sym].get("error")
        print(f"  {sym}: {status}")

    currencies = {d.get("currency") for d in data.values() if d.get("ok")}
    fx, fx_prev = fx_rates(currencies)
    payload = {
        "updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "base_currency": BASE_CURRENCY,
        "fx": fx,
        "fx_prev": fx_prev,
        "tickers": data,
    }
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(payload, indent=1))
    ok = sum(1 for d in data.values() if d.get("ok"))
    print(f"Wrote {OUT_FILE} ({ok}/{len(tickers)} ok)")
    if ok == 0:
        sys.exit("No data fetched — Yahoo may be rate-limiting; try again later.")


if __name__ == "__main__":
    main()
