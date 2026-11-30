"""Kurse und Fundamentaldaten von Yahoo Finance (über yfinance) laden.

Kurse: jeden Tag komplett (2 Jahre, Sammelabruf – schnell).
Fundamentaldaten: pro Aktie, zwischengespeichert in cache/fundamentals.json und
nur neu geladen, wenn älter als FUNDAMENTAL_MAX_AGE_DAYS. Kursabhängige Kennzahlen
(KGV, KBV, EV/EBITDA, FCF-Rendite, PEG) werden täglich mit dem aktuellen Kurs
hochgerechnet (siehe scoring.reprice), sind also trotzdem tagesaktuell.
"""
from __future__ import annotations

import json
import logging
import math
import random
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone

import pandas as pd
import yfinance as yf

from .config import (CACHE, FUNDAMENTAL_MAX_AGE_DAYS, FUNDAMENTAL_MAX_PER_RUN,
                     FUNDAMENTAL_WORKERS, PRICE_CHUNK, PRICE_PERIOD)

log = logging.getLogger(__name__)
FUND_FILE = CACHE / "fundamentals.json"


# --------------------------------------------------------------------------- Kurse
def download_prices(tickers: list[str]) -> dict[str, pd.Series]:
    out: dict[str, pd.Series] = {}
    for i in range(0, len(tickers), PRICE_CHUNK):
        chunk = tickers[i:i + PRICE_CHUNK]
        for attempt in range(3):
            try:
                df = yf.download(chunk, period=PRICE_PERIOD, interval="1d", auto_adjust=True,
                                 group_by="ticker", threads=True, progress=False)
                break
            except Exception as e:  # noqa: BLE001
                log.warning("Kursabruf Block %d Versuch %d: %s", i, attempt + 1, e)
                time.sleep(10 * (attempt + 1))
        else:
            continue
        for t in chunk:
            try:
                s = df[t]["Close"] if isinstance(df.columns, pd.MultiIndex) else df["Close"]
                s = s.dropna()
                if len(s) > 30:
                    out[t] = s.astype(float)
            except KeyError:
                pass
        log.info("Kurse: %d/%d Werte geladen", len(out), min(i + PRICE_CHUNK, len(tickers)))
        time.sleep(1.5)
    return out


# ------------------------------------------------------------------ Fundamentaldaten
def _f(v):
    try:
        v = float(v)
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def extract(info: dict) -> dict:
    g = info.get
    trailing_eps, forward_eps = _f(g("trailingEps")), _f(g("forwardEps"))
    mcap, fcf = _f(g("marketCap")), _f(g("freeCashflow"))
    cur = (g("currency") or "").upper()
    fin_cur = (g("financialCurrency") or cur).upper()
    fcf_yield = fcf / mcap if (fcf is not None and mcap and cur == fin_cur) else None
    if fcf_yield is not None and abs(fcf_yield) > 0.4:      # Währungs-/Datenfehler abfangen
        fcf_yield = None
    de = _f(g("debtToEquity"))
    summary = (g("longBusinessSummary") or "")
    return {
        "name": g("longName") or g("shortName"),
        "sector": g("sector"), "industry": g("industry"), "country": g("country"),
        "currency": g("currency"), "website": g("website"),
        "summary": summary[:700] + ("…" if len(summary) > 700 else ""),
        "price_ref": _f(g("currentPrice")) or _f(g("regularMarketPrice")) or _f(g("previousClose")),
        "market_cap": mcap, "enterprise_value": _f(g("enterpriseValue")),
        "pe_ttm": _f(g("trailingPE")), "pe_fwd": _f(g("forwardPE")),
        "ev_ebitda": _f(g("enterpriseToEbitda")), "pb": _f(g("priceToBook")),
        "fcf_yield": fcf_yield, "peg": _f(g("trailingPegRatio")) or _f(g("pegRatio")),
        "roe": _f(g("returnOnEquity")), "op_margin": _f(g("operatingMargins")),
        "gross_margin": _f(g("grossMargins")), "net_margin": _f(g("profitMargins")),
        "debt_equity": de / 100 if de is not None else None,
        "current_ratio": _f(g("currentRatio")),
        "rev_growth": _f(g("revenueGrowth")), "earn_growth": _f(g("earningsGrowth")),
        "eps_growth_fwd": (forward_eps / trailing_eps - 1) if (forward_eps and trailing_eps and trailing_eps > 0) else None,
        "target_mean": _f(g("targetMeanPrice")), "rec_mean": _f(g("recommendationMean")),
        "n_analysts": _f(g("numberOfAnalystOpinions")),
        "div_yield": _f(g("trailingAnnualDividendYield")), "beta": _f(g("beta")),
    }


def _fetch_one(t: str) -> dict | None:
    for attempt in range(3):
        try:
            info = yf.Ticker(t).info
            if not info or (info.get("quoteType") not in (None, "EQUITY")):
                return None
            return extract(info)
        except Exception as e:  # noqa: BLE001
            wait = (2 ** attempt) * 5 + random.random() * 3
            if "Rate" in type(e).__name__ or "429" in str(e):
                wait *= 4
            log.debug("Info %s Versuch %d: %s", t, attempt + 1, e)
            time.sleep(wait)
    return None


def load_cache() -> dict:
    if FUND_FILE.exists():
        return json.loads(FUND_FILE.read_text())
    return {}


def update_fundamentals(tickers: list[str]) -> dict:
    CACHE.mkdir(parents=True, exist_ok=True)
    cache = load_cache()
    now = datetime.now(timezone.utc)

    def age(t):
        ts = cache.get(t, {}).get("_ts")
        return (now - datetime.fromisoformat(ts)).total_seconds() / 86400 if ts else 1e9

    stale = sorted([t for t in tickers if age(t) > FUNDAMENTAL_MAX_AGE_DAYS], key=age, reverse=True)
    todo = stale[:FUNDAMENTAL_MAX_PER_RUN]
    log.info("Fundamentaldaten: %d veraltet, lade %d", len(stale), len(todo))

    done = 0
    with ThreadPoolExecutor(max_workers=FUNDAMENTAL_WORKERS) as ex:
        futs = {ex.submit(_fetch_one, t): t for t in todo}
        for fut in as_completed(futs):
            t = futs[fut]
            res = fut.result()
            if res:
                res["_ts"] = now.isoformat()
                cache[t] = res
            done += 1
            if done % 100 == 0:
                log.info("Fundamentaldaten: %d/%d", done, len(todo))
                FUND_FILE.write_text(json.dumps(cache))
    FUND_FILE.write_text(json.dumps(cache))
    return {t: cache[t] for t in tickers if t in cache}
