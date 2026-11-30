"""Aktien-Universum aufbauen: USA (S&P 500, Nasdaq 100) + Europa (MSCI Europe IMI
über iShares IEUR, DAX, MDAX).

Jede Quelle wird einzeln geladen. Scheitert eine Quelle, werden ihre Werte aus dem
letzten erfolgreichen Lauf übernommen (cache/universe.csv), damit ein Ausfall von
Wikipedia oder iShares nie die ganze Analyse leert.
"""
from __future__ import annotations

import io
import logging
import re

import pandas as pd
import requests

from .config import CACHE

log = logging.getLogger(__name__)
UA = {"User-Agent": "Mozilla/5.0 (aktien-analyse; GitHub Actions) Python requests"}

WIKI = "https://en.wikipedia.org/wiki/"
ISHARES = "https://www.ishares.com/us/products/{id}/x/latest-holdings.csv"
IEUR_ID = 264617   # iShares Core MSCI Europe ETF (~1.000 europ. Aktien inkl. Mid/Small Caps)
IVV_ID = 239726    # iShares Core S&P 500 ETF (Ersatzquelle für S&P 500)

# Börsenname (iShares) -> Yahoo-Suffix
EXCHANGE_SUFFIX = [
    ("london", ".L"), ("xetra", ".DE"), ("deutsche b", ".DE"), ("frankfurt", ".DE"),
    ("paris", ".PA"), ("amsterdam", ".AS"), ("brussels", ".BR"), ("lisbon", ".LS"),
    ("swiss", ".SW"), ("italiana", ".MI"), ("milan", ".MI"), ("madrid", ".MC"),
    ("stockholm", ".ST"), ("copenhagen", ".CO"), ("helsinki", ".HE"), ("oslo", ".OL"),
    ("irish", ".IR"), ("dublin", ".IR"), ("wiener", ".VI"), ("vienna", ".VI"),
    ("warsaw", ".WA"), ("athens", ".AT"),
]


def _get(url: str) -> str:
    r = requests.get(url, headers=UA, timeout=60)
    r.raise_for_status()
    return r.text


def _wiki_tables(page: str) -> list[pd.DataFrame]:
    return pd.read_html(io.StringIO(_get(WIKI + page)))


def _find_table(tables, col_candidates, min_rows):
    for t in tables:
        cols = {str(c).strip(): c for c in t.columns}
        for cand in col_candidates:
            if cand in cols and len(t) >= min_rows:
                return t, cols[cand]
    raise ValueError(f"Keine Tabelle mit Spalte {col_candidates}")


def _name_col(t):
    for c in ("Security", "Company", "Name"):
        if c in t.columns:
            return c
    return None


def sp500() -> pd.DataFrame:
    t, col = _find_table(_wiki_tables("List_of_S%26P_500_companies"), ["Symbol"], 400)
    return pd.DataFrame({
        "ticker": t[col].astype(str).str.strip().str.replace(".", "-", regex=False),
        "name": t[_name_col(t)].astype(str),
        "index": "S&P 500", "region": "USA",
    })


def sp500_ishares() -> pd.DataFrame:
    df = _ishares(IVV_ID)
    df = df[df["Exchange"].str.contains("NYSE|Nasdaq|Cboe", case=False, na=False)]
    return pd.DataFrame({
        "ticker": df["Ticker"].astype(str).str.strip().str.replace(".", "-", regex=False).str.replace(" ", "-", regex=False),
        "name": df["Name"].astype(str).str.title(),
        "index": "S&P 500", "region": "USA",
    })


def nasdaq100() -> pd.DataFrame:
    t, col = _find_table(_wiki_tables("Nasdaq-100"), ["Ticker", "Symbol"], 90)
    return pd.DataFrame({
        "ticker": t[col].astype(str).str.strip().str.replace(".", "-", regex=False),
        "name": t[_name_col(t)].astype(str),
        "index": "Nasdaq 100", "region": "USA",
    })


def dax() -> pd.DataFrame:
    t, col = _find_table(_wiki_tables("DAX"), ["Ticker", "Symbol"], 35)
    tick = t[col].astype(str).str.strip()
    tick = tick.where(tick.str.contains(r"\."), tick + ".DE")
    return pd.DataFrame({"ticker": tick, "name": t[_name_col(t)].astype(str),
                         "index": "DAX", "region": "Europa"})


def mdax() -> pd.DataFrame:
    t, col = _find_table(_wiki_tables("MDAX"), ["Symbol", "Ticker"], 40)
    tick = t[col].astype(str).str.strip()
    tick = tick.where(tick.str.contains(r"\."), tick + ".DE")
    return pd.DataFrame({"ticker": tick, "name": t[_name_col(t)].astype(str),
                         "index": "MDAX", "region": "Europa"})


def _ishares(fund_id: int) -> pd.DataFrame:
    text = _get(ISHARES.format(id=fund_id))
    lines = text.splitlines()
    start = next(i for i, l in enumerate(lines) if l.startswith("Ticker,"))
    df = pd.read_csv(io.StringIO("\n".join(lines[start:])), on_bad_lines="skip")
    df = df[df.get("Asset Class", "Equity") == "Equity"]
    return df


def _yahoo_suffix(exchange: str) -> str | None:
    e = (exchange or "").lower()
    for key, suf in EXCHANGE_SUFFIX:
        if key in e:
            return suf
    return None


def europe() -> pd.DataFrame:
    df = _ishares(IEUR_ID)
    rows = []
    for _, r in df.iterrows():
        suf = _yahoo_suffix(str(r.get("Exchange", "")))
        if not suf:
            continue
        t = str(r["Ticker"]).strip().rstrip(".")
        t = re.sub(r"[ .]+", "-", t)
        if not t or t == "-" or t.lower() == "nan":
            continue
        rows.append({"ticker": t + suf, "name": str(r["Name"]).title(),
                     "index": "MSCI Europe IMI", "region": "Europa"})
    return pd.DataFrame(rows)


SOURCES = [
    ("S&P 500", [sp500, sp500_ishares]),
    ("Nasdaq 100", [nasdaq100]),
    ("DAX", [dax]),
    ("MDAX", [mdax]),
    ("MSCI Europe IMI", [europe]),
]


def build_universe() -> pd.DataFrame:
    CACHE.mkdir(parents=True, exist_ok=True)
    cache_file = CACHE / "universe.csv"
    previous = pd.read_csv(cache_file) if cache_file.exists() else pd.DataFrame(columns=["ticker", "name", "index", "region"])

    frames = []
    for label, funcs in SOURCES:
        got = None
        for f in funcs:
            try:
                got = f()
                if len(got) < 20:
                    raise ValueError(f"nur {len(got)} Zeilen")
                log.info("Universum: %s -> %d Werte (%s)", label, len(got), f.__name__)
                break
            except Exception as e:  # noqa: BLE001
                log.warning("Quelle %s/%s fehlgeschlagen: %s", label, f.__name__, e)
                got = None
        if got is None:
            got = previous[previous["index"] == label]
            log.warning("Universum: %s aus Cache übernommen (%d Werte)", label, len(got))
        frames.append(got)

    # zusätzliche Wunschwerte: config/extra_tickers.csv (ticker,name,region)
    extra = CACHE.parent / "config" / "extra_tickers.csv"
    if extra.exists():
        ex = pd.read_csv(extra)
        ex["index"] = "Eigene Auswahl"
        frames.append(ex)

    uni = pd.concat(frames, ignore_index=True)
    uni = uni[uni["ticker"].astype(str).str.len() > 0]
    # Indexzugehörigkeiten je Ticker zusammenfassen
    agg = (uni.groupby("ticker")
              .agg(name=("name", "first"), region=("region", "first"),
                   indices=("index", lambda s: "|".join(sorted(set(s)))))
              .reset_index())
    # Cache: jede (ticker, index)-Kombination, damit Quellen einzeln ersetzbar sind
    if len(agg) > 100:
        uni.drop_duplicates(["ticker", "index"])[["ticker", "name", "index", "region"]].to_csv(cache_file, index=False)
    log.info("Universum gesamt: %d eindeutige Werte", len(agg))
    return agg
