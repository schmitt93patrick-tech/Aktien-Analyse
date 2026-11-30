"""Einstiegspunkt: python -m pipeline.run [--demo]

Erzeugt site/data/*.json für die Web-App.
"""
from __future__ import annotations

import argparse
import json
import logging
import math
import re
import shutil
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from .analysis import CATEGORY_LABELS, medians, reasons, reprice, score, technicals
from .config import (BENCHMARKS, CACHE, DATA_OUT, HISTORY_DAYS, METRICS, VERDICTS,
                     WEIGHTS, benchmark_for)

log = logging.getLogger("pipeline")
FX = {"EUR": "EURUSD=X", "GBP": "GBPUSD=X", "CHF": "CHFUSD=X", "SEK": "SEKUSD=X",
      "DKK": "DKKUSD=X", "NOK": "NOKUSD=X", "PLN": "PLNUSD=X"}


def safe_name(t: str) -> str:
    return re.sub(r"[^A-Za-z0-9.\-]", "_", t)


def clean(v):
    if isinstance(v, (np.floating, float)):
        if math.isnan(v) or math.isinf(v):
            return None
        v = float(v)
        return round(v, 4) if abs(v) < 1000 else round(v, 1)
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, dict):
        return {k: clean(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [clean(x) for x in v]
    return v


def dump(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(clean(obj), ensure_ascii=False, separators=(",", ":")))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", action="store_true", help="synthetische Testdaten statt Yahoo")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    if args.demo:
        from .demo import generate
        uni, prices, funds = generate()
    else:
        from .fetch import download_prices, update_fundamentals
        from .universe import build_universe
        uni = build_universe()
        tickers = uni["ticker"].tolist()
        prices = download_prices(tickers + list(BENCHMARKS) + list(FX.values()))
        have = [t for t in tickers if t in prices]
        log.info("Kurse vorhanden für %d von %d Aktien", len(have), len(tickers))
        funds = update_fundamentals(have)

    fx = {cur: float(prices[t].iloc[-1]) for cur, t in FX.items() if t in prices}
    fx["USD"] = 1.0

    rows, hists = [], {}
    for _, u in uni.iterrows():
        t = u["ticker"]
        s = prices.get(t)
        if s is None or len(s) < 60:
            continue
        f = funds.get(t, {})
        region = u["region"]
        country = f.get("country") or ("United States" if region == "USA" else None)
        bench = benchmark_for(country, region)
        tech = technicals(s, prices.get(bench))
        rf = reprice(f, tech["price"])
        cur = (f.get("currency") or ("USD" if region == "USA" else "EUR"))
        rate = fx.get(cur.upper())
        row = {
            "ticker": t, "name": f.get("name") or u["name"], "region": region,
            "country": country, "indices": u["indices"], "sector": f.get("sector"),
            "industry": f.get("industry"), "currency": cur, "bench": bench,
            "mcap_usd": rf.get("market_cap") * rate if (rf.get("market_cap") and rate) else None,
            "n_analysts": f.get("n_analysts"), "div_yield": f.get("div_yield"),
            "beta": f.get("beta"), "target_mean": f.get("target_mean"),
            "fund_date": (f.get("_ts") or "")[:10] or None,
        }
        row.update(tech)
        for m in METRICS:
            if m["key"] in rf:
                row[m["key"]] = rf[m["key"]]
        rows.append(row)
        h = s.iloc[-HISTORY_DAYS:]
        hists[t] = {"t": [d.strftime("%Y-%m-%d") for d in h.index], "c": [round(float(x), 4) for x in h.values],
                    "summary": f.get("summary"), "website": f.get("website")}

    df = score(pd.DataFrame(rows))

    # Veränderung zum letzten Lauf
    last_file = CACHE / "last_scores.json"
    hist_state = json.loads(last_file.read_text()) if last_file.exists() else {}
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    cur_state = hist_state.get("current", {})
    if cur_state.get("day") and cur_state["day"] != today:
        hist_state["previous"] = cur_state          # neuer Tag: gestern wird Vergleichsbasis
    prev = hist_state.get("previous", {}).get("data", {})
    df["score_prev"] = df["ticker"].map(lambda t: prev.get(t, {}).get("s"))
    df["verdict_prev"] = df["ticker"].map(lambda t: prev.get(t, {}).get("v"))
    hist_state["current"] = {"day": today, "data": {r.ticker: {"s": clean(r.score), "v": r.verdict} for r in df.itertuples()}}
    CACHE.mkdir(parents=True, exist_ok=True)
    if not args.demo:
        last_file.write_text(json.dumps(hist_state))

    stocks = []
    keep = (["ticker", "name", "region", "country", "indices", "sector", "industry", "currency", "bench",
             "mcap_usd", "n_analysts", "div_yield", "beta", "target_mean", "fund_date", "price", "chg1d",
             "ret1m", "ret3m", "ret6m", "ret1y", "b_ret1m", "b_ret3m", "b_ret6m", "b_ret1y", "vol1y",
             "last_date", "peer_group", "peer_level", "peer_rank", "peer_n", "market_pct", "coverage",
             "score", "verdict", "score_prev", "verdict_prev"]
            + [m["key"] for m in METRICS] + ["s_" + m["key"] for m in METRICS] + ["c_" + c for c in WEIGHTS])
    for _, r in df.iterrows():
        pros, cons, warn = reasons(r)
        rec = {k: r.get(k) for k in keep if k in r and not (r.get(k) is None or (isinstance(r.get(k), float) and math.isnan(r.get(k))))}
        rec.update(pros=pros, cons=cons, warn=warn)
        stocks.append(rec)

    # Ausgabe
    if DATA_OUT.exists():
        shutil.rmtree(DATA_OUT)
    groups = {"Branche:" + k: v for k, v in medians(df, "industry").items()}
    groups.update({"Sektor:" + k: v for k, v in medians(df, "sector").items()})
    markets = medians(df, "region")
    markets.update(medians(df, None))

    bench_out = {}
    for b, name in BENCHMARKS.items():
        s = prices.get(b)
        if s is None:
            continue
        h = s.iloc[-HISTORY_DAYS:]
        ytd_base = s[s.index.year < s.index[-1].year]
        bench_out[b] = {
            "name": name, "last": float(s.iloc[-1]),
            "chg1d": float(s.iloc[-1] / s.iloc[-2] - 1),
            "ret1m": float(s.iloc[-1] / s.iloc[-22] - 1) if len(s) > 22 else None,
            "ret3m": float(s.iloc[-1] / s.iloc[-64] - 1) if len(s) > 64 else None,
            "ret1y": float(s.iloc[-1] / s.iloc[-253] - 1) if len(s) > 253 else None,
            "ytd": float(s.iloc[-1] / ytd_base.iloc[-1] - 1) if len(ytd_base) else None,
            "above200": bool(s.iloc[-1] > s.iloc[-200:].mean()),
            "t": [d.strftime("%Y-%m-%d") for d in h.index], "c": [round(float(x), 2) for x in h.values],
        }

    breadth = {}
    for reg, sub in df.groupby("region"):
        breadth[reg] = {
            "n": int(len(sub)),
            "above200": float((sub["dist_sma200"] > 0).mean()),
            "uptrend": float((sub["trend_flag"] == 2).mean()),
            "verdicts": sub["verdict"].value_counts().to_dict(),
        }

    meta = {
        "generated": datetime.now(timezone.utc).isoformat(timespec="minutes"),
        "demo": bool(args.demo),
        "n": len(stocks),
        "weights": WEIGHTS, "categories": CATEGORY_LABELS,
        "metrics": [{k: m[k] for k in ("key", "label", "cat", "dir", "scope", "fmt")} for m in METRICS],
        "verdicts": [v for _, v in VERDICTS] + ["Zu wenig Daten"],
        "thresholds": {v: th for th, v in VERDICTS},
        "breadth": breadth,
    }
    dump(DATA_OUT / "stocks.json", {"meta": meta, "stocks": stocks, "groups": groups, "markets": markets})
    dump(DATA_OUT / "bench.json", bench_out)
    for t, h in hists.items():
        dump(DATA_OUT / "d" / f"{safe_name(t)}.json", h)
    log.info("Fertig: %d Aktien bewertet, %s", len(stocks), df["verdict"].value_counts().to_dict())


if __name__ == "__main__":
    main()
